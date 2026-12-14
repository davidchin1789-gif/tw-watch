"""資料來源：證交所、櫃買、期交所、Stooq、Google News RSS。
每個函式都不會丟出例外：取不到就回傳 None / []，由頁面顯示「暫時取不到」。
端點與欄位依作者記憶整理且未在連網環境實測，請先跑 `python tw_watch.py --selftest`。"""
import csv, io, re, sys, time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import requests

TZ = timezone(timedelta(hours=8))
UA = {"User-Agent": "Mozilla/5.0 (tw-watch)"}

TWSE_OPEN = "https://openapi.twse.com.tw/v1"
TPEX_OPEN = "https://www.tpex.org.tw/openapi/v1"

# ---- 端點設定（若 --selftest 失敗，只需改這裡）----
EP = {
    "material": [TWSE_OPEN + "/opendata/t187ap04_L", TPEX_OPEN + "/mopsfin_t187ap04_O"],
    "revenue": [TWSE_OPEN + "/opendata/t187ap05_L", TPEX_OPEN + "/mopsfin_t187ap05_O"],
    "income": [TWSE_OPEN + "/opendata/t187ap06_L_ci", TPEX_OPEN + "/mopsfin_t187ap06_O_ci"],
    "twse_inst": "https://www.twse.com.tw/rwd/zh/fund/BFI82U?type=day&dayDate={ymd}&response=json",
    "twse_margin": "https://www.twse.com.tw/rwd/zh/marginTrading/MI_MARGN?date={ymd}&selectType=MS&response=json",
    # 櫃買：新舊兩種網址都試（作者無法確認哪個仍可用）
    "tpex_inst": [
        "https://www.tpex.org.tw/www/zh-tw/insti/summary?type=Daily&date={y}%2F{m}%2F{d}&id=&response=json",
        "https://www.tpex.org.tw/web/stock/3insti/3insti_summary/3itrade_summary_result.php?l=zh-tw&t=D&d={roc}/{m}/{d}&o=json",
    ],
    "tpex_margin": [
        "https://www.tpex.org.tw/www/zh-tw/margin/balance?date={y}%2F{m}%2F{d}&id=&response=json",
        "https://www.tpex.org.tw/web/stock/margin_trading/margin_balance/margin_bal_result.php?l=zh-tw&d={roc}/{m}/{d}&o=json",
    ],
    "tpex_margin_open": TPEX_OPEN + "/tpex_mainboard_margin_balance",
    "taifex_fut_open": "https://openapi.taifex.com.tw/v1/MarketDataOfMajorInstitutionalTradersDetailsOfFuturesContractsBytheDate",
    "taifex_pc_open": "https://openapi.taifex.com.tw/v1/PutCallRatio",
    "taifex_fut_page": "https://www.taifex.com.tw/cht/3/futContractsDate",
    "taifex_pc_page": "https://www.taifex.com.tw/cht/3/pcRatio",
    "taifex_fut": "https://www.taifex.com.tw/cht/3/futContractsDateDown",
    "taifex_pc": "https://www.taifex.com.tw/cht/3/pcRatioDown",
}
STOOQ = {"道瓊": "^dji", "標普 500": "^spx", "那斯達克": "^ndq", "費城半導體": "^sox"}
FUT_CONTRACTS = ["臺股期貨", "小型臺指期貨", "微型臺指期貨", "股票期貨"]
FUT_ROLES = ["自營商", "投信", "外資及陸資"]


def log(*a):
    print(*a, file=sys.stderr)


# ---------- 小工具 ----------
def num(x):
    """'1,234' -> 1234.0；'(12)' / '-12' -> -12；無法轉換回 None。"""
    if x is None:
        return None
    s = str(x).strip().replace(",", "").replace("，", "")
    if not s or s in ("-", "--", "N/A"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace("+", "")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def fuzzy(row, *subs, default=""):
    for k, v in row.items():
        if all(s in k for s in subs) and v not in (None, ""):
            return v
    return default


def code_of(row):
    for k in ("公司代號", "SecuritiesCompanyCode", "Code", "代號"):
        if row.get(k):
            return str(row[k]).strip()
    return ""


def _get(url, **kw):
    for verify in (True, False):
        try:
            r = requests.request(kw.pop("method", "GET"), url, headers=UA, timeout=40, verify=verify, **kw)
            r.raise_for_status()
            return r
        except requests.exceptions.SSLError:
            if not verify:
                return None
        except Exception as e:
            log(f"[warn] {url[:90]}... {e}")
            return None
    return None


def get_json(url):
    r = _get(url)
    if r is None:
        return None
    try:
        return r.json()
    except Exception:
        return None


def decode_csv(raw):
    for enc in ("utf-8-sig", "cp950", "big5"):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode("utf-8", "ignore")


def iter_rows(obj):
    """遞迴找出 JSON 裡所有『一列』（list），用來容忍不同的 JSON 版面。"""
    if isinstance(obj, list):
        if obj and all(not isinstance(x, (list, dict)) for x in obj):
            yield obj
        else:
            for x in obj:
                yield from iter_rows(x)
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from iter_rows(v)


def nums(row):
    return [v for v in (num(c) for c in row[1:]) if v is not None]


# ---------- 交易日 ----------
def candidate_dates(n=8):
    d = datetime.now(TZ)
    out = []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out


def fmt(d):
    return {"ymd": d.strftime("%Y%m%d"), "y": d.strftime("%Y"), "m": d.strftime("%m"),
            "d": d.strftime("%d"), "roc": str(d.year - 1911)}


# ---------- 三大法人 ----------
INST_KEYS = [("外資及陸資", ["外資及陸資", "外資"]), ("投信", ["投信"]),
             ("自營商", ["自營商"]), ("合計", ["合計"])]


def parse_inst(obj):
    """回傳 {名稱:{buy,sell,net}} 單位：元。找不到回 None。"""
    out = {}
    for row in iter_rows(obj):
        name = str(row[0])
        v = nums(row)
        if len(v) < 3:
            continue
        buy, sell, net = v[0], v[1], v[2]
        if name.startswith("外資及陸資") or ("外資" in name and "不含" in name):
            out["外資及陸資"] = {"buy": buy, "sell": sell, "net": net}
        elif "外資自營商" in name:
            out["外資自營商"] = {"buy": buy, "sell": sell, "net": net}
        elif "投信" in name:
            out["投信"] = {"buy": buy, "sell": sell, "net": net}
        elif "自營商" in name and "自行" in name:
            out["自營商(自行買賣)"] = {"buy": buy, "sell": sell, "net": net}
        elif "自營商" in name and "避險" in name:
            out["自營商(避險)"] = {"buy": buy, "sell": sell, "net": net}
        elif "自營商" in name:
            out.setdefault("自營商", {"buy": buy, "sell": sell, "net": net})
        elif "合計" in name or "總計" in name:
            out["合計"] = {"buy": buy, "sell": sell, "net": net}
    return out if len(out) >= 3 else None


def fetch_inst(market):
    """market: 'twse' | 'tpex'；回傳 (日期字串, 資料) 或 (None, None)。"""
    for d in candidate_dates():
        f = fmt(d)
        urls = [EP["twse_inst"]] if market == "twse" else EP["tpex_inst"]
        for u in urls:
            data = parse_inst(get_json(u.format(**f)))
            if data:
                return d.strftime("%Y-%m-%d"), data
    return None, None


# ---------- 融資融券 ----------
def _identity_blocks(v):
    """在一串數字中找出符合『前日 + 增 − 減 − 償還 = 今日』的 5 欄區塊，回傳起點清單。
    融資：前日+買進−賣出−現金償還=今日；融券：前日+賣出−買進−現券償還=今日（算式同型）。"""
    hits, i = [], 0
    while i + 4 < len(v):
        if v[i] > 0 and v[i + 4] > 0 and abs(v[i] + v[i + 1] - v[i + 2] - v[i + 3] - v[i + 4]) < 0.5:
            hits.append(i)
            i += 5
        else:
            i += 1
    return hits


def parse_margin(obj):
    """回傳 {margin_lots, margin_lots_chg, margin_amt, margin_amt_chg, short_lots, short_lots_chg, ...}。
    先依列名（融資(交易單位) 等）解析；失敗再用『合計』列＋餘額恆等式自動找欄位。金額單位仟元。"""
    res = {}
    for row in iter_rows(obj):
        name = str(row[0])
        v = nums(row)
        if len(v) < 5:
            continue
        prev, today = v[-2], v[-1]
        if "融資" in name and "金額" in name:
            res["margin_amt"], res["margin_amt_chg"] = today * 1000, (today - prev) * 1000
        elif "融資" in name and ("交易單位" in name or "張" in name):
            res["margin_lots"], res["margin_lots_chg"] = today, today - prev
        elif "融券" in name and "金額" in name:
            res["short_amt"], res["short_amt_chg"] = today * 1000, (today - prev) * 1000
        elif "融券" in name and ("交易單位" in name or "張" in name):
            res["short_lots"], res["short_lots_chg"] = today, today - prev
    if "margin_lots" in res or "margin_amt" in res:
        return res
    # 後備：合計列 + 恆等式
    for row in iter_rows(obj):
        name = str(row[0])
        if not any(k in name for k in ("合計", "總計", "融資金", "全市場")):
            continue
        v = nums(row)
        hits = _identity_blocks(v)
        if not hits:
            continue
        is_amt = "金" in name and "合計(張)" not in name
        mult = 1000 if is_amt else 1
        a = hits[0]
        key = "margin_amt" if is_amt else "margin_lots"
        res[key], res[key + "_chg"] = v[a + 4] * mult, (v[a + 4] - v[a]) * mult
        if len(hits) > 1 and not is_amt:
            b = hits[1]
            res["short_lots"], res["short_lots_chg"] = v[b + 4], v[b + 4] - v[b]
    return res if ("margin_lots" in res or "margin_amt" in res) else None


def tpex_margin_openapi():
    """櫃買 OpenAPI 是逐檔資料，欄位名稱不固定：用『餘額恆等式』自動找出融資、融券各 5 欄後，全市場加總。"""
    rows = get_json(EP["tpex_margin_open"])
    if not isinstance(rows, list) or not rows:
        return None, None
    lists = [[num(v) for v in r.values()] for r in rows if isinstance(r, dict)]
    lists = [[x for x in L if x is not None] for L in lists]
    from collections import Counter
    pos = Counter()
    for L in lists:
        h = _identity_blocks(L)
        if len(h) >= 2:
            pos[(h[0], h[1])] += 1
    if not pos:
        log("[warn] 櫃買 OpenAPI：找不到符合餘額恆等式的欄位，第一列內容：", rows[0])
        return None, None
    a, b = pos.most_common(1)[0][0]
    tot = {"mp": 0.0, "mt": 0.0, "sp": 0.0, "st": 0.0}
    for L in lists:
        if len(L) > b + 4:
            tot["mp"] += L[a]; tot["mt"] += L[a + 4]; tot["sp"] += L[b]; tot["st"] += L[b + 4]
    date = ""
    for k, v in rows[0].items():
        if "date" in k.lower() and str(v).isdigit():
            d = str(v)
            date = f"{int(d[:-4]) + 1911 if len(d) == 7 else d[:4]}-{d[-4:-2]}-{d[-2:]}"
            break
    return date or datetime.now(TZ).strftime("%Y-%m-%d"), {
        "margin_lots": tot["mt"], "margin_lots_chg": tot["mt"] - tot["mp"],
        "short_lots": tot["st"], "short_lots_chg": tot["st"] - tot["sp"]}


def fetch_margin(market):
    if market == "tpex":
        d, v = tpex_margin_openapi()
        if v:
            return d, v
    for d in candidate_dates():
        f = fmt(d)
        urls = [EP["twse_margin"]] if market == "twse" else EP["tpex_margin"]
        for u in urls:
            data = parse_margin(get_json(u.format(**f)))
            if data:
                return d.strftime("%Y-%m-%d"), data
    return None, None


# ---------- 期交所 ----------
def _post_csv(url, start, end, page=None, down_type=True, quiet=False):
    """期交所下載：先開查詢頁取得 cookie，再帶 Referer 送出表單；回傳網頁（被擋或日期錯誤）時回傳空清單。"""
    form = {"queryStartDate": start, "queryEndDate": end, "commodityId": ""}
    if down_type:
        form["down_type"] = "1"
    try:
        ses = requests.Session()
        ses.headers.update(UA)
        if page:
            ses.get(page, timeout=30)
        r = ses.post(url, data=form, timeout=40, headers={"Referer": page or url})
        r.raise_for_status()
    except Exception as e:
        if not quiet:
            log(f"[warn] 期交所下載失敗 {url}: {e}")
        return []
    text = decode_csv(r.content)
    if text.lstrip().startswith("<") or "alert(" in text[:300]:
        if not quiet:
            import re as _re
            log("[warn] 期交所回傳的是網頁而不是 CSV：", _re.sub(r"\s+", " ", _re.sub(r"<[^>]+>", " ", text))[:160])
        return []
    return list(csv.reader(io.StringIO(text)))


def download_range(url, page, span_days=6):
    """期交所對日期很挑剔（收盤資料未公布、非交易日、區間過長都會回『日期時間錯誤』），
    所以依序嘗試：最近幾個交易日當區間結尾 × 有/無 down_type，成功就停。"""
    tries = 0
    for end in candidate_dates(5):
        for dt in (True, False):
            start = end - timedelta(days=span_days)
            rows = _post_csv(url, start.strftime("%Y/%m/%d"), end.strftime("%Y/%m/%d"), page, down_type=dt, quiet=True)
            tries += 1
            if len(rows) >= 2:
                log(f"[info] 期交所下載成功（結尾 {end:%Y/%m/%d}，down_type={dt}）")
                return rows
            time.sleep(0.5)
    log(f"[warn] 期交所 CSV 嘗試 {tries} 次都失敗（回傳日期時間錯誤或網頁），改用 OpenAPI")
    return []


def _col(header, *subs, exclude=()):
    for i, h in enumerate(header):
        if all(s in h for s in subs) and not any(x in h for x in exclude):
            return i
    return None


def fetch_futures_csv(days=6):
    """三大法人-區分各期貨契約。回傳 {date, prev_date, rows:[...]}，每列含當日與未平倉、淨額日增減。"""
    rows = download_range(EP["taifex_fut"], EP["taifex_fut_page"], span_days=days)
    if len(rows) < 2:
        return None
    hdr = [h.strip() for h in rows[0]]
    ix = {
        "date": _col(hdr, "日期"), "prod": _col(hdr, "商品"), "role": _col(hdr, "身份"),
        "tl": _col(hdr, "多方", "交易口數"), "ts": _col(hdr, "空方", "交易口數"),
        "tn": _col(hdr, "交易口數", "淨額", exclude=("金額",)),
        "ol": _col(hdr, "多方", "未平倉口數"), "os": _col(hdr, "空方", "未平倉口數"),
        "on": _col(hdr, "未平倉口數", "淨額", exclude=("金額",)),
    }
    if None in ix.values():
        log("[warn] 期貨 CSV 欄位對不上：", hdr)
        return None
    by = {}
    for r in rows[1:]:
        if len(r) <= max(ix.values()):
            continue
        d = r[ix["date"]].strip().replace("/", "-")
        prod, role = r[ix["prod"]].strip(), r[ix["role"]].strip()
        role = "外資及陸資" if role.startswith("外資") else role
        by.setdefault(d, {})[(prod, role)] = {
            k: num(r[ix[k]]) for k in ("tl", "ts", "tn", "ol", "os", "on")}
    if not by:
        return None
    dates = sorted(by)
    cur = dates[-1]
    prev = dates[-2] if len(dates) > 1 else None
    out = []
    for prod in FUT_CONTRACTS:
        for role in FUT_ROLES:
            now = by[cur].get((prod, role))
            if not now:
                continue
            chg = None
            if prev and (prod, role) in by[prev] and now["on"] is not None and by[prev][(prod, role)]["on"] is not None:
                chg = now["on"] - by[prev][(prod, role)]["on"]
            out.append({"prod": prod, "role": role, **now, "chg": chg})
    return {"date": cur, "prev": prev, "rows": out} if out else None


def fetch_pc_csv(days=6):
    rows = download_range(EP["taifex_pc"], EP["taifex_pc_page"], span_days=days)
    if len(rows) < 2:
        return None
    hdr = [h.strip() for h in rows[0]]
    ix = {"date": _col(hdr, "日期"),
          "pv": _col(hdr, "賣權成交量"), "cv": _col(hdr, "買權成交量"),
          "vr": _col(hdr, "成交量比率"),
          "po": _col(hdr, "賣權未平倉"), "co": _col(hdr, "買權未平倉"),
          "oi": _col(hdr, "未平倉量比率")}
    if None in ix.values():
        log("[warn] P/C CSV 欄位對不上：", hdr)
        return None
    data = []
    for r in rows[1:]:
        if len(r) > max(ix.values()) and r[ix["date"]].strip():
            data.append({k: (r[v].strip().replace("/", "-") if k == "date" else num(r[v])) for k, v in ix.items()})
    data.sort(key=lambda x: x["date"])
    if not data:
        return None
    last = data[-1]
    last["prev_oi_ratio"] = data[-2]["oi"] if len(data) > 1 else None
    last["prev_vol_ratio"] = data[-2]["vr"] if len(data) > 1 else None
    return last


# ---------- 美股指數 ----------
YAHOO = {"道瓊": "^DJI", "標普 500": "^GSPC", "那斯達克": "^IXIC", "費城半導體": "^SOX"}


def _yahoo_one(sym):
    r = _get(f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(sym)}?range=10d&interval=1d")
    if r is None:
        return None
    try:
        res = r.json()["chart"]["result"][0]
        ts = res["timestamp"]
        closes = res["indicators"]["quote"][0]["close"]
        pts = [(t, c) for t, c in zip(ts, closes) if c is not None]
        (t0, prev), (t1, last) = pts[-2], pts[-1]
        return last, last - prev, (last / prev - 1) * 100, datetime.utcfromtimestamp(t1).strftime("%Y-%m-%d")
    except Exception as e:
        log(f"[warn] Yahoo {sym} 解析失敗：{e}")
        return None


def _stooq_one(sym):
    r = _get(f"https://stooq.com/q/d/l/?s={quote(sym.lower())}&i=d")
    if r is None:
        return None
    rows = list(csv.reader(io.StringIO(r.text)))
    if len(rows) < 3 or "Close" not in rows[0]:
        return None
    ci = rows[0].index("Close")
    try:
        prev, last = float(rows[-2][ci]), float(rows[-1][ci])
    except ValueError:
        return None
    return last, last - prev, (last / prev - 1) * 100, rows[-1][0]


def fetch_us():
    out = []
    for name, sym in YAHOO.items():
        got = _yahoo_one(sym) or _stooq_one(sym)
        if got:
            out.append({"name": name, "date": got[3], "close": got[0], "chg": got[1], "pct": got[2]})
    return out


# ---------- 新聞 RSS ----------
def rss(query, max_age_h=26, limit=8, must_contain=None):
    url = f"https://news.google.com/rss/search?q={quote(query)}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"
    r = _get(url)
    if r is None:
        return []
    try:
        items = ET.fromstring(r.text).findall("./channel/item")
    except Exception:
        return []
    now = datetime.now(TZ)
    out = []
    for it in items:
        title = it.findtext("title") or ""
        if must_contain and not any(k in title for k in must_contain):
            continue
        try:
            ts = parsedate_to_datetime(it.findtext("pubDate")).astimezone(TZ)
            if now - ts > timedelta(hours=max_age_h):
                continue
            tstr = ts.isoformat()
        except Exception:
            tstr = now.isoformat()
        out.append({"title": title, "link": it.findtext("link") or "", "ts": tstr})
        if len(out) >= limit:
            break
    return out


# ---------- 追蹤清單：OpenAPI ----------
def collect_openapi(watch):
    """watch: {code: name}。回傳 (material, revenue, income)。"""
    material, revenue, income = [], {}, {}
    for u in EP["material"]:
        for row in get_json(u) or []:
            c = code_of(row)
            if c in watch:
                material.append({"code": c, "name": watch[c], "date": fuzzy(row, "發言日期"),
                                 "time": fuzzy(row, "發言時間"), "subject": fuzzy(row, "主旨"),
                                 "desc": str(fuzzy(row, "說明")).replace("\r", " ").replace("\n", " ")[:200]})
    for u in EP["revenue"]:
        for row in get_json(u) or []:
            c = code_of(row)
            if c in watch:
                revenue[c] = {"ym": fuzzy(row, "資料年月"), "cur": num(fuzzy(row, "當月營收")),
                              "yoy": num(fuzzy(row, "去年同月增減")), "mom": num(fuzzy(row, "上月比較增減")),
                              "acc": num(fuzzy(row, "累計", "當月累計營收")),
                              "accyoy": num(fuzzy(row, "累計", "前期比較增減"))}
    for u in EP["income"]:
        for row in get_json(u) or []:
            c = code_of(row)
            if c in watch:
                income[c] = {"year": fuzzy(row, "年度"), "season": fuzzy(row, "季別"),
                             "rev": num(fuzzy(row, "營業收入")), "op": num(fuzzy(row, "營業利益")),
                             "eps": num(fuzzy(row, "基本每股盈餘"))}
    return material, revenue, income


# ---------- 期交所 OpenAPI 後備（只有最新一日；日增減由 tw_watch 用上次存的資料計算）----------
ROLE_MAP = [("dealer", "自營商"), ("自營", "自營商"), ("trust", "投信"), ("投信", "投信"),
            ("foreign", "外資及陸資"), ("fini", "外資及陸資"), ("外資", "外資及陸資")]
PROD_MAP = [("小型", "小型臺指期貨"), ("mini", "小型臺指期貨"), ("mtx", "小型臺指期貨"), ("mxf", "小型臺指期貨"),
            ("微型", "微型臺指期貨"), ("micro", "微型臺指期貨"), ("tmf", "微型臺指期貨"),
            ("股票期貨", "股票期貨"), ("stock fut", "股票期貨"), ("ssf", "股票期貨"),
            ("臺股期貨", "臺股期貨"), ("台股期貨", "臺股期貨"), ("taiex fut", "臺股期貨"), ("tx", "臺股期貨")]


def _map(text, table):
    t = str(text).lower()
    for k, v in table:
        if k in t:
            return v
    return None


def _field(row, long=None, short=None, net=None, oi=None):
    """依欄名關鍵字（中英文）挑出數值欄：long/short/net 三選一，oi 表示未平倉(True)或成交(False)。"""
    for k, v in row.items():
        kl = k.lower().replace(" ", "")
        if any(x in kl for x in ("amount", "value", "金額", "契約金")):
            continue
        is_oi = any(x in kl for x in ("openinterest", "未平倉"))
        if is_oi != oi:
            continue
        is_long = any(x in kl for x in ("long", "多方"))
        is_short = any(x in kl for x in ("short", "空方"))
        is_net = any(x in kl for x in ("net", "淨"))
        if net and is_net or (long and is_long and not is_net) or (short and is_short and not is_net):
            return num(v)
    return None


def fetch_futures_openapi():
    rows = get_json(EP["taifex_fut_open"])
    if not isinstance(rows, list) or not rows:
        return None
    out, date = [], ""
    for r in rows:
        if not isinstance(r, dict):
            continue
        prod = role = None
        for k, v in r.items():
            kl = k.lower()
            if "date" in kl or "日期" in kl:
                d = str(v)
                date = f"{d[:4]}-{d[4:6]}-{d[6:]}" if d.isdigit() and len(d) == 8 else d.replace("/", "-")
            elif isinstance(v, str) and any(ch.isalpha() or "\u4e00" <= ch <= "\u9fff" for ch in v):
                role = role or _map(v, ROLE_MAP)      # 不依賴欄名：看文字內容判斷身份別與契約
                prod = prod or _map(v, PROD_MAP)
        if not (prod and role):
            continue
        out.append({"prod": prod, "role": role,
                    "tl": _field(r, long=True, oi=False), "ts": _field(r, short=True, oi=False), "tn": _field(r, net=True, oi=False),
                    "ol": _field(r, long=True, oi=True), "os": _field(r, short=True, oi=True), "on": _field(r, net=True, oi=True)})
    out = [o for o in out if o["on"] is not None or o["ol"] is not None]
    if not out:
        log("[warn] 期交所 OpenAPI：欄位對不上，第一列內容：", rows[0])
        return None
    for o in out:
        for k in ("tl", "ts", "tn", "ol", "os", "on"):
            o[k] = o[k] if o[k] is not None else 0.0
        o["chg"] = None
    order = {(p, r): i for i, (p, r) in enumerate((p, r) for p in FUT_CONTRACTS for r in FUT_ROLES)}
    out.sort(key=lambda o: order.get((o["prod"], o["role"]), 99))
    return {"date": date or datetime.now(TZ).strftime("%Y-%m-%d"), "prev": None, "rows": out}


def fetch_pc_openapi():
    rows = get_json(EP["taifex_pc_open"])
    if not isinstance(rows, list) or not rows:
        return None
    r = rows[-1]
    g = lambda *subs: next((num(v) for k, v in r.items() if all(s in k.lower().replace(" ", "") for s in subs)), None)
    res = {"date": str(next((v for k, v in r.items() if "date" in k.lower() or "日期" in k), "")),
           "pv": g("putvol") or g("賣權成交量"), "cv": g("callvol") or g("買權成交量"),
           "vr": g("volumeratio") or g("成交量比率"), "po": g("putoi") or g("賣權未平倉"),
           "co": g("calloi") or g("買權未平倉"), "oi": g("oiratio") or g("未平倉量比率")}
    if res["vr"] is None and res["oi"] is None:
        log("[warn] Put/Call OpenAPI 欄位對不上，第一列內容：", r)
        return None
    for k in ("pv", "cv", "po", "co"):
        res[k] = res[k] or 0.0
    d = res["date"]
    res["date"] = f"{d[:4]}-{d[4:6]}-{d[6:]}" if d.isdigit() and len(d) == 8 else d.replace("/", "-")
    res["prev_oi_ratio"] = res["prev_vol_ratio"] = None
    return res


def fetch_futures():
    return fetch_futures_csv() or fetch_futures_openapi()


def fetch_pc():
    return fetch_pc_csv() or fetch_pc_openapi()


# ---------- 美股新聞：CNBC / CNN RSS ----------
CNBC = "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id="
US_FEEDS = [
    ("CNBC", CNBC + "100003114"),   # Top News
    ("CNBC", CNBC + "15839069"),    # Investing
    ("CNBC", CNBC + "19854910"),    # Technology
    ("CNN", "http://rss.cnn.com/rss/money_markets.rss"),
    ("CNN", "http://rss.cnn.com/rss/money_latest.rss"),
]
US_SITE_FALLBACK = {"CNBC": "site:cnbc.com", "CNN": "site:cnn.com/business"}
DEFAULT_US_KEYWORDS = ["Nvidia", "TSMC", "Taiwan", "AMD", "Broadcom", "Micron", "Marvell", "Intel", "Apple",
                       "Tesla", "Fed", "chip", "chips", "semiconductor", "AI", "Huang", "export controls"]


def feed_items(url, source, max_age_h=36, limit=15):
    r = _get(url)
    if r is None:
        return []
    try:
        items = ET.fromstring(r.content).findall(".//item")
    except Exception:
        return []
    now = datetime.now(TZ)
    out = []
    for it in items:
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        if not title or not link:
            continue
        try:
            ts = parsedate_to_datetime(it.findtext("pubDate")).astimezone(TZ)
            if now - ts > timedelta(hours=max_age_h):
                continue
            tstr = ts.isoformat()
        except Exception:
            tstr = now.isoformat()
        out.append({"source": source, "title": title, "link": link, "ts": tstr})
        if len(out) >= limit:
            break
    return out


def fetch_us_news(keywords=None, per_source=10):
    """CNBC、CNN 美股相關新聞；RSS 取不到時退回 Google News 的 site: 搜尋。標記是否命中關鍵字（hit）。"""
    kws = keywords or DEFAULT_US_KEYWORDS
    pat = re.compile(r"\b(" + "|".join(re.escape(k) for k in kws) + r")\b", re.I)
    got = {"CNBC": [], "CNN": []}
    seen = set()
    for source, url in US_FEEDS:
        for it in feed_items(url, source):
            if it["link"] not in seen and it["title"] not in seen:
                seen.add(it["link"]); seen.add(it["title"])
                got[source].append(it)
    for source in got:
        if not got[source]:
            for it in rss(f"{US_SITE_FALLBACK[source]} when:1d", limit=per_source):
                got[source].append({"source": source, "title": it["title"], "link": it["link"], "ts": it["ts"]})
    out = []
    for source, items in got.items():
        items.sort(key=lambda x: x["ts"], reverse=True)
        for it in items[:per_source * 2]:
            it["hit"] = bool(pat.search(it["title"]))
            out.append(it)
    return out


# ---------- CDS：從新聞標題自動擷取 ----------
# 公司債 CDS 沒有免費、穩定的報價 API（Markit/Bloomberg/S&P 皆收費），
# 所以改成每天搜尋新聞標題，抓出「公司 + 數字 + bp/basis points」。準確度有限，表格會標示為『自動擷取』。
CDS_TARGETS = {
    "Microsoft": {"ticker": "MSFT", "aliases": ["Microsoft", "微軟"]},
    "Alphabet (Google)": {"ticker": "GOOGL", "aliases": ["Alphabet", "Google", "谷歌"]},
    "Amazon (AWS 母公司)": {"ticker": "AMZN", "aliases": ["Amazon", "AWS", "亞馬遜"]},
    "Meta": {"ticker": "META", "aliases": ["Meta", "Facebook"]},
    "Oracle": {"ticker": "ORCL", "aliases": ["Oracle", "甲骨文"]},
    "SpaceX": {"ticker": "SPCX", "aliases": ["SpaceX"]},
    "CoreWeave": {"ticker": "CRWV", "aliases": ["CoreWeave"]},
    "Nebius": {"ticker": "NBIS", "aliases": ["Nebius"]},
    "Anthropic": {"ticker": "ANT", "aliases": ["Anthropic"]},
}
BP_RE = re.compile(r"(\d{1,2},\d{3}(?:\.\d+)?|\d{2,4}(?:\.\d+)?)\s*(?:bp|bps|basis points|個基點|基點)", re.I)
CDS_WORDS = ("cds", "credit default swap", "credit-default", "違約交換", "信用違約")


def _cds_from_title(title):
    """從單一標題抽出 [(公司名, bp)]。標題需含 CDS 關鍵字；數字歸給它前面最近的公司別名，
    若前面沒有公司、而標題只提到一家公司，則歸給那家。"""
    tl = title.lower()
    if not any(w in tl for w in CDS_WORDS):
        return []
    mentions = []   # (位置, 公司名)
    for name, meta in CDS_TARGETS.items():
        for al in meta["aliases"]:
            for m in re.finditer(re.escape(al), title, re.I):
                mentions.append((m.start(), name))
    companies = {n for _, n in mentions}
    out = []
    for m in BP_RE.finditer(title):
        try:
            bp = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        if not 5 <= bp <= 5000:
            continue
        before = [(p, n) for p, n in mentions if p < m.start() and m.start() - p <= 90]
        if before:
            out.append((max(before)[1], bp))
        elif len(companies) == 1:
            out.append((next(iter(companies)), bp))
    return out


def fetch_cds_news(days=7):
    """回傳 [{name,ticker,date,cds_bp,source,note,link}]；每家公司只取最新的一筆。"""
    found = {}
    seen_titles = set()
    for name, meta in CDS_TARGETS.items():
        al = meta["aliases"][0]
        queries = [f'"{al}" (CDS OR "credit default swap") "basis points" when:{days}d',
                   f'"{al}" CDS DTCC "Capex Report" when:{days}d']
        items = []
        for q in queries:
            items += rss(q, max_age_h=24 * days, limit=20)
        for it in items:
            if it["title"] in seen_titles:
                continue
            seen_titles.add(it["title"])
            for who, bp in _cds_from_title(it["title"]):
                cur = found.get(who)
                if cur is None or it["ts"] > cur["ts"]:
                    found[who] = {"name": who, "ticker": CDS_TARGETS[who]["ticker"], "date": it["ts"][:10], "ts": it["ts"],
                                  "cds_bp": f"{bp:g}", "source": "新聞自動擷取（需人工確認）",
                                  "note": it["title"][:90], "link": it["link"], "auto": "1"}
        time.sleep(0.6)
    return list(found.values())


# ---------- irates.today：SEC 掉期申報（DTCC 公開成交帶）每日 5 年期 CDS ----------
IRATES_SLUGS = {"Microsoft": "microsoft", "Alphabet (Google)": "alphabet", "Amazon (AWS 母公司)": "amazon",
                "Meta": "meta", "Oracle": "oracle", "CoreWeave": "coreweave"}
IRATES_SOURCE = "irates.today（SEC 掉期申報／DTCC 成交帶）"


def _irates_rows_from_html(text):
    """解析頁面中的『Daily record』表格：日期 | 5y CDS bp | 成交筆數 ...；回傳 [(date, bp, prints)]（只含有 5 年期報價的日子）。"""
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S | re.I):
        cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
        if cells:
            rows.append(cells)
    if not rows:                                   # 頁面若是 markdown 風格的 | 分隔表格
        for line in text.splitlines():
            if line.lstrip().startswith("|"):
                rows.append([c.strip() for c in line.strip().strip("|").split("|")])
    out = []
    for c in rows:
        if len(c) >= 2 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", c[0]):
            bp = num(c[1])
            if bp is not None:
                out.append((c[0], bp, c[2] if len(c) > 2 else ""))
    return out


def _irates_rows_from_csv(text):
    rows = list(csv.reader(io.StringIO(text)))
    if len(rows) < 2:
        return []
    hdr = [h.strip().lower() for h in rows[0]]
    di = next((i for i, h in enumerate(hdr) if "date" in h), None)
    bi = next((i for i, h in enumerate(hdr) if ("5y" in h or "cds" in h or "bp" in h) and "print" not in h and "notional" not in h), None)
    pi = next((i for i, h in enumerate(hdr) if "print" in h), None)
    if di is None or bi is None:
        return []
    out = []
    for r in rows[1:]:
        if len(r) > max(di, bi):
            bp = num(r[bi])
            if bp is not None and re.fullmatch(r"\d{4}-\d{2}-\d{2}", r[di].strip()):
                out.append((r[di].strip(), bp, r[pi] if pi is not None and len(r) > pi else ""))
    return out


def fetch_irates(keep=3):
    """每家公司取最近 keep 個有 5 年期成交的日子（越舊越前），回傳 CDS 資料列清單。"""
    out = []
    for name, slug in IRATES_SLUGS.items():
        pts = []
        r = _get(f"https://irates.today/name/{slug}.csv")
        if r is not None and "<html" not in r.text[:200].lower():
            pts = _irates_rows_from_csv(r.text)
        if not pts:
            r = _get(f"https://irates.today/name/{slug}.html")
            if r is not None:
                pts = _irates_rows_from_html(r.text)
        pts.sort()
        for d, bp, prints in pts[-keep:]:
            out.append({"name": name, "ticker": CDS_TARGETS[name]["ticker"], "date": d, "cds_bp": f"{bp:g}",
                        "source": IRATES_SOURCE, "note": (f"5年期成交 {prints} 筆" if str(prints).strip() else ""),
                        "link": f"https://irates.today/name/{slug}.html", "auto": "1"})
        time.sleep(0.5)
    return out


# ---------- 美股季報：SEC EDGAR XBRL（官方、免費、需在 User-Agent 留聯絡信箱）----------
SEC_CIK = {"Microsoft": "0000789019", "Alphabet (Google)": "0001652044", "Amazon (AWS 母公司)": "0001018724",
           "Meta": "0001326801", "Oracle": "0001341439", "CoreWeave": "0001769628"}
SEC_TAGS = {
    "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"],
    "op_income": ["OperatingIncomeLoss"],
    "ocf": ["NetCashProvidedByUsedInOperatingActivities"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "interest": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"],
}
SEC_INSTANT = {"cash": ["CashAndCashEquivalentsAtCarryingValue"],
               "debt": ["LongTermDebt", "LongTermDebtNoncurrent", "DebtLongtermAndShorttermCombinedAmount"]}


def _d(x):
    return datetime.strptime(x, "%Y-%m-%d")


def _facts(cf, tags, unit="USD"):
    for tag in tags:
        for ns in ("us-gaap", "ifrs-full"):
            node = cf.get("facts", {}).get(ns, {}).get(tag)
            if node and unit in node.get("units", {}):
                f = [x for x in node["units"][unit] if x.get("form") in ("10-Q", "10-K") and x.get("end")]
                if f:
                    return f
    return []


def _quarter_value(facts, end):
    """單季數值：財報若直接給 3 個月數字就用；現金流等累計數字（YTD／全年）則減去上一個累計。"""
    disc = [f for f in facts if f["end"] == end and f.get("start") and 80 <= (_d(end) - _d(f["start"])).days <= 100]
    if disc:
        return max(disc, key=lambda f: f.get("filed", ""))["val"]
    cum = [f for f in facts if f["end"] == end and f.get("start") and (_d(end) - _d(f["start"])).days > 100]
    if not cum:
        return None
    c = max(cum, key=lambda f: f.get("filed", ""))
    prev = [f for f in facts if f.get("start") == c["start"] and f["end"] < end and 80 <= (_d(end) - _d(f["end"])).days <= 100]
    if not prev:
        return None
    p = max(prev, key=lambda f: (f["end"], f.get("filed", "")))
    return c["val"] - p["val"]


def _instant(facts_all, end):
    inst = [f for f in facts_all if not f.get("start")]
    at = [f for f in inst if f["end"] == end]
    pool = at or sorted(inst, key=lambda f: f["end"])[-1:]
    return max(pool, key=lambda f: f.get("filed", ""))["val"] if pool else None


def parse_sec_company(cf):
    """從 companyfacts JSON 取出最近一季的營收、營業利益、營運現金流、資本支出、利息費用、現金、債務（單位：美元）。"""
    ocf = _facts(cf, SEC_TAGS["ocf"])
    if not ocf:
        return None
    end = max(f["end"] for f in ocf)
    out = {"period": end}
    for key in ("revenue", "op_income", "ocf", "capex", "interest"):
        out[key] = _quarter_value(_facts(cf, SEC_TAGS[key]), end)
    for key, tags in SEC_INSTANT.items():
        node_facts = []
        for tag in tags:
            node_facts = [x for x in cf.get("facts", {}).get("us-gaap", {}).get(tag, {}).get("units", {}).get("USD", []) if x.get("end")]
            if node_facts:
                break
        out[key] = _instant(node_facts, end) if node_facts else None
    if out.get("ocf") is not None and out.get("capex") is not None:
        out["fcf"] = out["ocf"] - abs(out["capex"])
    fy = [f for f in ocf if f["end"] == end]
    out["fp"] = (fy[-1].get("fp") or "") if fy else ""
    out["fy"] = (fy[-1].get("fy") or "") if fy else ""
    return out


def fetch_sec_financials(user_agent=None):
    ua = user_agent or "tw-watch contact@example.com"
    out = {}
    for name, cik in SEC_CIK.items():
        try:
            r = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
                             headers={"User-Agent": ua, "Accept-Encoding": "gzip, deflate"}, timeout=60)
            r.raise_for_status()
            res = parse_sec_company(r.json())
        except Exception as e:
            log(f"[warn] SEC 財報 {name} 取得失敗：{e}")
            res = None
        if res:
            out[name] = res
        time.sleep(0.4)       # SEC 限制每秒 10 次以內
    return out

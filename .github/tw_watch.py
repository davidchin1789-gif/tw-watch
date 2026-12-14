#!/usr/bin/env python3
"""每日自動更新：抓資料 → 產生網頁 site/index.html → Telegram 推播新資料。

  python tw_watch.py --selftest        # 逐一測試各資料源，印出成功/失敗（第一次請先跑）
  python tw_watch.py --discover 重大訊息 # 列出證交所/櫃買/期交所 OpenAPI 端點，核對 sources.py 的 EP
  python tw_watch.py --init            # 第一次：把目前資料標為已讀，不推播（避免洗版）
  python tw_watch.py --dry-run         # 抓資料並產生網頁，Telegram 只印出不送
  python tw_watch.py                   # 正式執行（有設 TELEGRAM_* 環境變數才會推播）
"""
import argparse, hashlib, html, json, os, sys, time
from datetime import datetime, timedelta

import requests

import render
import sources as S

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE, "data.json")
SITE_FILE = os.path.join(BASE, "site", "index.html")
ESC = lambda x: html.escape(str(x), quote=False)


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def now_str():
    return datetime.now(S.TZ).strftime("%Y-%m-%d %H:%M")


def key_of(*parts):
    return hashlib.sha1("|".join(map(str, parts)).encode("utf-8")).hexdigest()[:16]



def cds_alerts(cfg, seen, auto_rows=None):
    """cds.csv 最新兩筆比較：等級升高、或利差擴大超過門檻（bp 或 %，任一成立）就通報。"""
    rule = (cfg or {}).get("cds_alert", {})
    abs_bp = float(rule.get("abs_bp", 50))
    pct = float(rule.get("pct", 20))
    out = []
    for name, tic, latest, prev, _ in render.cds_table_rows(render.merge_cds(render.load_cds(os.path.join(BASE, "cds.csv")), auto_rows)):
        if not latest or not prev:
            continue
        now_bp, old_bp = float(latest["cds_bp"]), float(prev["cds_bp"])
        d = now_bp - old_bp
        lv_now, lv_old = render.cds_level(now_bp), render.cds_level(old_bp)
        reasons = []
        if lv_now > lv_old:
            reasons.append(f"等級升高：{lv_old} {render.LV_NAMES[lv_old]} → {lv_now} {render.LV_NAMES[lv_now]}")
        if d >= abs_bp or (old_bp > 0 and d / old_bp * 100 >= pct):
            reasons.append(f"利差擴大 {d:+,.1f} bp（{d / old_bp * 100:+.0f}%）")
        if not reasons:
            continue
        k = f"cds:{name}:{latest['date']}:{now_bp}"
        if k in seen:
            continue
        pd = render.cds_pd5(now_bp) * 100
        text = (f"⚠️ <b>{ESC(name)} {ESC(tic)}</b>　5Y CDS {now_bp:,.1f} bp（前次 {old_bp:,.1f}，{ESC(prev['date'])}）\n"
                + "；".join(reasons) + f"\n目前 {lv_now} {render.LV_NAMES[lv_now]}｜隱含 5 年違約機率約 {pd:.0f}%｜資料：{ESC(latest.get('source', ''))}")
        out.append((k, "信用風險", text))
    return out

# ---------- 蒐集 ----------
def collect(data, watch, cfg=None):
    flat = {c: n for cat in watch.values() for c, n in cat.items()}
    new_items = []          # (key, 類別, telegram 文字)
    seen = data.setdefault("seen", {})
    ts = time.time()

    # 市場籌碼
    mk = data.setdefault("market", {})
    for name, fn in (("twse_inst", lambda: S.fetch_inst("twse")), ("tpex_inst", lambda: S.fetch_inst("tpex")),
                     ("twse_margin", lambda: S.fetch_margin("twse")), ("tpex_margin", lambda: S.fetch_margin("tpex"))):
        d, v = fn()
        if v:
            mk[name] = {"date": d, "data": v}
        S.log(f"[info] {name}: {'OK ' + d if v else '取不到（保留舊資料）'}")
    for name, fn in (("futures", S.fetch_futures), ("pc", S.fetch_pc)):
        v = fn()
        if v:
            data[name] = v
            if name == "futures":
                hist = data.setdefault("fut_oi", {})
                cur = {f"{r['prod']}|{r['role']}": r["on"] for r in v["rows"]}
                earlier = sorted(d for d in hist if d < v["date"])
                if earlier:
                    base = hist[earlier[-1]]
                    for r in v["rows"]:
                        if r.get("chg") is None and f"{r['prod']}|{r['role']}" in base:
                            r["chg"] = r["on"] - base[f"{r['prod']}|{r['role']}"]
                    v["prev"] = v.get("prev") or earlier[-1]
                hist[v["date"]] = cur
                for d in sorted(hist)[:-10]:
                    del hist[d]
        S.log(f"[info] {name}: {'OK' if v else '取不到（保留舊資料）'}")
    us = S.fetch_us()
    if us:
        data["us"] = us
    S.log(f"[info] us: {len(us)} 檔指數")
    usn = S.fetch_us_news((cfg or {}).get("us_keywords"))
    if usn:
        data["us_src_news"] = usn
    S.log(f"[info] CNBC/CNN 新聞：{len(usn)} 則（命中關鍵字 {sum(1 for x in usn if x['hit'])}）")
    for n in usn:
        if n["hit"]:
            k = "usn:" + key_of(n["link"])
            if k not in seen:
                new_items.append((k, "美股新聞", f"<b>{ESC(n['source'])}</b>　<a href='{ESC(n['link'])}'>{ESC(n['title'])}</a>"))
    data["tw_news"] = S.rss("台股 收盤 when:1d", limit=8) or data.get("tw_news", [])
    data["us_news"] = S.rss("美股 收盤 OR 輝達 OR 費半 when:1d", limit=8) or data.get("us_news", [])

    # 追蹤清單：OpenAPI
    mats, rev, inc = S.collect_openapi(flat)
    S.log(f"[info] openapi: 重大訊息 {len(mats)}、月營收 {len(rev)}、季報 {len(inc)}")
    today = datetime.now(S.TZ).strftime("%Y-%m-%d")
    store = data.setdefault("material", [])
    exist = {key_of(m["code"], m["date"], m["time"], m["subject"]) for m in store}
    for m in mats:
        k = key_of(m["code"], m["date"], m["time"], m["subject"])
        if k not in exist:
            m["first_seen"] = today
            store.append(m)
            exist.add(k)
        if "mat:" + k not in seen:
            body = f"\n<i>{ESC(m['desc'][:160])}</i>" if m["desc"] else ""
            new_items.append(("mat:" + k, "重大訊息",
                              f"<b>{ESC(m['code'])} {ESC(m['name'])}</b>　{render.roc_md(m['date'])} {ESC(m['time'])}\n{ESC(m['subject'])}{body}"))
    cutoff = (datetime.now(S.TZ) - timedelta(days=14)).strftime("%Y-%m-%d")
    data["material"] = sorted([m for m in store if m.get("first_seen", today) >= cutoff],
                              key=lambda m: (m["date"], m["time"]), reverse=True)
    revs = data.setdefault("revenue", {})
    for c, r in rev.items():
        revs[c] = r
        k = f"rev:{c}:{r['ym']}"
        if k not in seen and r.get("cur") is not None:
            new_items.append((k, "月營收", f"<b>{ESC(c)} {ESC(flat[c])}</b>　{ESC(r['ym'])} 月營收 {r['cur']/1e5:,.2f} 億｜年增 {r.get('yoy')}%｜累計年增 {r.get('accyoy')}%"))
    incs = data.setdefault("income", {})
    for c, i in inc.items():
        incs[c] = i
        k = f"inc:{c}:{i['year']}:{i['season']}"
        if k not in seen and i.get("eps") is not None:
            new_items.append((k, "季報", f"<b>{ESC(c)} {ESC(flat[c])}</b>　{ESC(i['year'])} 年第 {ESC(i['season'])} 季 EPS {i['eps']} 元"))

    # 追蹤清單：個股新聞
    nw = data.setdefault("news", {})
    cutoff_dt = datetime.now(S.TZ) - timedelta(days=3)
    for c, name in flat.items():
        got = S.rss(f'"{name}" OR {c} when:1d', must_contain=[name, c], limit=3)
        old = nw.get(c, [])
        links = {n["link"] for n in old}
        for n in got:
            if n["link"] not in links:
                old.insert(0, n)
                links.add(n["link"])
            k = "news:" + key_of(n["title"])
            if k not in seen:
                new_items.append((k, "個股新聞", f"<b>{ESC(c)} {ESC(name)}</b>　<a href='{ESC(n['link'])}'>{ESC(n['title'])}</a>"))
        nw[c] = [n for n in old if datetime.fromisoformat(n["ts"]) >= cutoff_dt][:6]
        time.sleep(0.6)

    # 年報提醒
    nowd = datetime.now(S.TZ)
    if nowd.month in (3, 4) and nowd.weekday() == 0:
        new_items.append((f"annual:{nowd.year}:{nowd.isocalendar()[1]}", "年報",
                          "<b>年報提醒</b>　請至 <a href='https://mops.twse.com.tw/'>公開資訊觀測站</a> 查詢追蹤清單年報"))
    try:
        manual = render.load_cds(os.path.join(BASE, "cds.csv"))
        store = data.setdefault("cds_auto", [])
        known = {(a["name"], a["date"], a["cds_bp"]) for a in store}
        cand = S.fetch_irates() + S.fetch_cds_news()
        S.log(f"[info] CDS 候選：irates.today {sum(1 for a in cand if 'irates' in a['source'])} 筆、新聞 {sum(1 for a in cand if 'irates' not in a['source'])} 筆")
        for a in cand:
            base = [float(r["cds_bp"]) for r in sorted(manual + store, key=lambda r: r.get("date") or "")
                    if r["name"] == a["name"] and (r.get("cds_bp") or "").strip()]
            if base and not (base[-1] / 3 <= float(a["cds_bp"]) <= base[-1] * 3):
                S.log(f"[warn] CDS 自動擷取數字與前次差太多，略過：{a['name']} {a['cds_bp']}bp（前次 {base[-1]}）")
                continue
            if (a["name"], a["date"], a["cds_bp"]) not in known:
                store.append({k: a[k] for k in ("name", "ticker", "date", "cds_bp", "source", "note", "link")})
        data["cds_auto"] = sorted(store, key=lambda a: a["date"])[-120:]
        S.log(f"[info] CDS 自動擷取：累計 {len(data['cds_auto'])} 筆")
        new_items += cds_alerts(cfg, seen, data["cds_auto"])
        fin = S.fetch_sec_financials((cfg or {}).get("sec_user_agent"))
        S.log(f"[info] SEC 財報：{len(fin)} 家")
        fstore = data.setdefault("financials", {})
        for name, f in fin.items():
            fstore[name] = f
            k = f"fin:{name}:{f['period']}"
            if k not in seen and f.get("revenue") is not None:
                bn = lambda v: "—" if v is None else f"{v / 1e9:,.1f}"
                new_items.append((k, "美股財報", f"<b>{ESC(name)}</b>　{ESC(f['period'])}（{ESC(f.get('fp', ''))}）最新一季：營收 {bn(f.get('revenue'))}、營運現金流 {bn(f.get('ocf'))}、資本支出 {bn(abs(f['capex']) if f.get('capex') is not None else None)}、自由現金流 {bn(f.get('fcf'))}（十億美元）"))
    except Exception as e:      # 信用風險通知出錯時不要讓整個更新失敗
        S.log(f"[warn] 信用風險通知略過：{e!r}（請確認 render.py、cds.csv 都是最新版）")
    data["updated"] = now_str()
    return new_items


# ---------- Telegram ----------
def send(text, dry):
    if dry:
        print("-" * 40 + "\n" + text)
        return True
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        return False
    r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", timeout=30, data={
        "chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": "true"})
    if not r.ok:
        S.log(f"[error] Telegram {r.status_code} {r.text[:200]}")
    return r.ok


def notify(new_items, dry):
    stamp = datetime.now(S.TZ).strftime("%m/%d %H:%M")
    done = set()
    for cat in ("信用風險", "重大訊息", "月營收", "季報", "美股財報", "年報", "個股新聞", "美股新聞"):
        items = [(k, t) for k, c, t in new_items if c == cat]
        if not items:
            continue
        buf, ok = f"📌 <b>{cat}</b>（{stamp}）\n", True
        for k, t in items:
            if len(buf) + len(t) + 2 > 3900:
                ok &= send(buf, dry)
                buf = f"📌 <b>{cat}</b>（續）\n"
            buf += "\n" + t + "\n"
        ok &= send(buf, dry)
        if ok:
            done |= {k for k, _ in items}
    return done


# ---------- 自我測試 / 探索 ----------
def selftest():
    f = S.fmt(S.candidate_dates(1)[0])
    checks = [
        ("證交所 三大法人", lambda: S.fetch_inst("twse")[1]),
        ("櫃買 三大法人", lambda: S.fetch_inst("tpex")[1]),
        ("證交所 融資融券", lambda: S.fetch_margin("twse")[1]),
        ("櫃買 融資融券", lambda: S.fetch_margin("tpex")[1]),
        ("期交所 三大法人期貨", S.fetch_futures),
        ("期交所 Put/Call", S.fetch_pc),
        ("美股指數 Yahoo/Stooq", S.fetch_us),
        ("OpenAPI 重大訊息", lambda: S.get_json(S.EP["material"][0])),
        ("OpenAPI 月營收", lambda: S.get_json(S.EP["revenue"][0])),
        ("OpenAPI 季報", lambda: S.get_json(S.EP["income"][0])),
        ("新聞 RSS", lambda: S.rss("台積電 when:7d")),
        ("CNBC/CNN 新聞", S.fetch_us_news),
        ("irates.today CDS", S.fetch_irates),
        ("SEC EDGAR 財報", lambda: S.fetch_sec_financials(json.load(open(os.path.join(BASE, "config.json"), encoding="utf-8")).get("sec_user_agent"))),
    ]
    for name, fn in checks:
        try:
            v = fn()
            print(("✅ " if v else "❌ ") + name, "" if v else "← 取不到或格式不符，可執行 python tw_watch.py --probe 名稱 查看原始回應（tpex_margin / yahoo / stooq）")
        except Exception as e:
            print("❌ " + name, e)


def probe(name):
    """印出某資料源的原始回應（前 1500 字），用來除錯。名稱：tpex_margin / tpex_margin_open / tpex_inst / twse_margin / taifex_fut / taifex_pc / yahoo / stooq"""
    d = S.candidate_dates(1)[0]
    f = S.fmt(d)
    urls = {
        "tpex_margin": [u.format(**f) for u in S.EP["tpex_margin"]] + [S.EP["tpex_margin_open"]],
        "tpex_inst": [u.format(**f) for u in S.EP["tpex_inst"]],
        "twse_margin": [S.EP["twse_margin"].format(**f)],
        "taifex_fut": [S.EP["taifex_fut_open"]],
        "taifex_pc": [S.EP["taifex_pc_open"]],
        "tpex_margin_open": [S.EP["tpex_margin_open"]],
        "cnbc": [S.US_FEEDS[0][1]],
        "cnn": [S.US_FEEDS[3][1]],
        "yahoo": ["https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC?range=10d&interval=1d"],
        "stooq": ["https://stooq.com/q/d/l/?s=%5Espx&i=d"],
    }.get(name, [])
    for u in urls:
        print("URL:", u)
        try:
            r = requests.get(u, headers=S.UA, timeout=40)
            print("HTTP", r.status_code, "長度", len(r.text))
            print(r.text[:1500])
        except Exception as e:
            print("失敗：", e)
        print("-" * 60)


def discover(keyword):
    for u in (S.TWSE_OPEN + "/swagger.json", "https://www.tpex.org.tw/openapi/swagger.json", "https://openapi.taifex.com.tw/v1/swagger.json"):
        try:
            spec = requests.get(u, headers=S.UA, timeout=30, verify=False).json()
        except Exception as e:
            print(f"取得 {u} 失敗：{e}")
            continue
        print("==", u)
        for path, info in spec.get("paths", {}).items():
            summ = " ".join(str(v.get("summary", "")) for v in info.values() if isinstance(v, dict))
            if keyword in summ or keyword in path:
                print(f"{path}\t{summ}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--discover", metavar="關鍵字")
    ap.add_argument("--probe", metavar="名稱", help="印出資料源原始回應：tpex_margin / tpex_margin_open / tpex_inst / twse_margin / taifex_fut / taifex_pc / yahoo / stooq")
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-site", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.discover:
        return discover(a.discover)
    if a.probe:
        return probe(a.probe)

    watch = load_json(os.path.join(BASE, "watchlist.json"), {})
    cfg = load_json(os.path.join(BASE, "config.json"), {})
    data = load_json(DATA_FILE, {})
    new_items = collect(data, watch, cfg)
    seen = data.setdefault("seen", {})

    if a.init:
        for k, _, _ in new_items:
            seen[k] = time.time()
        print(f"已建立基準：{len(new_items)} 筆標為已讀")
    else:
        done = notify(new_items, a.dry_run)
        if not a.dry_run:
            for k in done:
                seen[k] = time.time()
        print(f"新資料 {len(new_items)} 筆，已推播 {len(done)} 筆")
    cut = time.time() - 45 * 86400
    data["seen"] = {k: t for k, t in seen.items() if t > cut}

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    if not a.no_site:
        render.build(data, watch, cfg, SITE_FILE)
        print("已產生", SITE_FILE)


if __name__ == "__main__":
    main()

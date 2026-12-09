"""把 data.json 轉成靜態網頁 site/index.html。"""
import csv, glob, html, os, re
from datetime import datetime

E = lambda x: html.escape(str(x), quote=False)

CSS = """
:root{--bg:#f6f8fb;--surface:#fff;--ink:#16202e;--muted:#5b6778;--line:#dde3ec;--link:#0b5cad;--up:#c8322d;--dn:#1a8a4a;--head:#e9eef5;
box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}
@media (prefers-color-scheme:dark){:root{--bg:#10161f;--surface:#171f2b;--ink:#e6ebf2;--muted:#9aa6b6;--line:#2b3646;--link:#7db4f0;--up:#ff7a73;--dn:#5fd08a;--head:#202a39}}
html{scroll-padding-top:env(safe-area-inset-top,0px)}*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 "Noto Sans TC","PingFang TC","Microsoft JhengHei",system-ui,sans-serif}
main{max-width:980px;margin:0 auto;padding:20px 16px 48px}
h1{font-size:1.6rem;margin:8px 0 4px}.meta{color:var(--muted);font-size:.85rem;margin:0 0 14px}
nav{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:20px}
nav a{padding:4px 12px;border:1px solid var(--line);border-radius:999px;background:var(--surface);color:var(--ink);text-decoration:none;font-size:.85rem}
h2{font-size:1.15rem;margin:32px 0 10px;padding-left:10px;border-left:4px solid var(--up)}
h3{font-size:1rem;margin:20px 0 8px}
.wrap{overflow-x:auto;background:var(--surface);border:1px solid var(--line);border-radius:8px;margin-bottom:8px}
table{border-collapse:collapse;width:100%;min-width:560px}
th,td{text-align:left;vertical-align:top;padding:8px 12px;border-bottom:1px solid var(--line)}
th{background:var(--head);font-weight:500;font-size:.85rem;color:var(--muted)}tr:last-child td{border-bottom:0}
td.n,th.n{text-align:right;white-space:nowrap}.up{color:var(--up);font-weight:500}.dn{color:var(--dn);font-weight:500}
a{color:var(--link)}ul{margin:6px 0;padding-left:20px;color:var(--muted);font-size:.9rem}
.bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:0 0 10px}
.btn{font:inherit;font-size:.85rem;padding:5px 14px;border:1px solid var(--line);border-radius:6px;background:var(--surface);color:var(--ink);cursor:pointer;text-decoration:none}
.btn.primary{background:var(--link);border-color:var(--link);color:var(--bg)}
.small{font-size:.85rem;color:var(--muted)}.cell li{margin:0 0 4px;color:var(--ink);font-size:.88rem}.cell ul{padding-left:16px;margin:0}
footer{margin-top:32px;color:var(--muted);font-size:.8rem}
"""


def yi(v):
    return "—" if v is None else f"{v/1e8:,.2f}"


def sgn(v, fmt="{:,.0f}"):
    if v is None:
        return "—"
    return ("+" if v > 0 else "") + fmt.format(v)


def cls(v):
    return "" if not v else ("up" if v > 0 else "dn")


def roc_md(d):
    d = str(d)
    return f"{d[-4:-2]}/{d[-2:]}" if len(d) >= 6 else d


class Page:
    def __init__(self, cfg):
        self.cfg = cfg
        self.parts = []

    def add(self, s):
        self.parts.append(s)

    def bar(self, label="此區"):
        act = self.cfg.get("actions_url")
        b = f"<div class='bar'><button class='btn primary' onclick='location.reload()'>重新整理{E(label)}</button>"
        if act:
            b += f"<a class='btn' href='{E(act)}' target='_blank' rel='noopener'>立即更新資料（開啟 Actions → Run workflow）</a>"
        return b + "</div>"

    def table(self, head, rows, nums=()):
        h = "".join(f"<th class='n'>{E(x)}</th>" if i in nums else f"<th>{E(x)}</th>" for i, x in enumerate(head))
        out = f"<div class='wrap'><table><thead><tr>{h}</tr></thead><tbody>"
        for r in rows:
            out += "<tr>" + "".join(c if c.startswith("<td") else f"<td>{c}</td>" for c in r) + "</tr>"
        return out + "</tbody></table></div>"


def td(v, n=True, c=""):
    return f"<td class='{'n ' if n else ''}{c}'>{v}</td>"


def missing(name, link):
    return f"<p class='small'>{E(name)}：這次沒取得資料，請至 <a href='{E(link)}'>官方網站</a> 查看。</p>"


def render_market(pg, d):
    m = d.get("market", {})
    pg.add("<h2 id='chip'>籌碼與期貨</h2>" + pg.bar("籌碼與期貨"))
    # 三大法人
    pg.add("<h3>三大法人買賣超金額（億元）</h3>")
    names = ["外資及陸資", "投信", "自營商(自行買賣)", "自營商(避險)", "自營商", "外資自營商", "合計"]
    tw, tp = m.get("twse_inst"), m.get("tpex_inst")
    if tw or tp:
        rows = []
        for n in names:
            a = (tw or {}).get("data", {}).get(n)
            b = (tp or {}).get("data", {}).get(n)
            if not a and not b:
                continue
            rows.append([n, td(yi(a and a["buy"])), td(yi(a and a["sell"])), td(sgn(a and a["net"] and a["net"] / 1e8, "{:,.2f}"), c=cls(a and a["net"])),
                         td(yi(b and b["buy"])), td(yi(b and b["sell"])), td(sgn(b and b["net"] and b["net"] / 1e8, "{:,.2f}"), c=cls(b and b["net"]))])
        pg.add(pg.table(["身份別", "上市買進", "上市賣出", "上市買賣超", "上櫃買進", "上櫃賣出", "上櫃買賣超"], rows, nums=range(1, 7)))
        pg.add(f"<p class='small'>上市資料日 {E((tw or {}).get('date', '—'))}；上櫃資料日 {E((tp or {}).get('date', '—'))}</p>")
    else:
        pg.add(missing("三大法人", "https://www.twse.com.tw/zh/trading/foreign/bfi82u.html"))
    # 融資融券
    pg.add("<h3>融資融券增減（張數、金額）</h3>")
    mt, mp = m.get("twse_margin"), m.get("tpex_margin")
    if mt or mp:
        rows = []
        for label, k, ch, amt in (("融資餘額（張）", "margin_lots", "margin_lots_chg", False), ("融資餘額（億元）", "margin_amt", "margin_amt_chg", True),
                                   ("融券餘額（張）", "short_lots", "short_lots_chg", False), ("融券餘額（億元）", "short_amt", "short_amt_chg", True)):
            cells = [label]
            have = False
            for src in (mt, mp):
                dd = (src or {}).get("data", {})
                if k in dd:
                    have = True
                    cells.append(td(yi(dd[k]) if amt else f"{dd[k]:,.0f}"))
                    c = dd.get(ch)
                    cells.append(td(sgn(c / 1e8 if amt and c is not None else c, "{:,.2f}" if amt else "{:,.0f}"), c=cls(c)))
                else:
                    cells += [td("—"), td("—")]
            if have:
                rows.append(cells)
        pg.add(pg.table(["項目", "上市餘額", "上市增減", "上櫃餘額", "上櫃增減"], rows, nums=range(1, 5)))
        pg.add(f"<p class='small'>上市資料日 {E((mt or {}).get('date', '—'))}；上櫃資料日 {E((mp or {}).get('date', '—'))}。「—」代表來源沒有提供該欄位。</p>")
    else:
        pg.add(missing("融資融券", "https://www.twse.com.tw/zh/trading/exchange/MI_MARGN.html"))
    # 期貨
    fut = d.get("futures")
    pg.add("<h3>期交所三大法人期貨（口數）</h3>")
    if fut:
        rows = []
        for r in fut["rows"]:
            rows.append([E(r["prod"]), E(r["role"]), td(f"{r['tl']:,.0f}"), td(f"{r['ts']:,.0f}"), td(sgn(r["tn"]), c=cls(r["tn"])),
                         td(f"{r['ol']:,.0f}"), td(f"{r['os']:,.0f}"), td(sgn(r["on"]), c=cls(r["on"])), td(sgn(r["chg"]), c=cls(r["chg"]))])
        pg.add(pg.table(["契約", "身份別", "當日多方", "當日空方", "當日淨額", "未平倉多方", "未平倉空方", "未平倉淨額", "淨額日增減"], rows, nums=range(2, 9)))
        pg.add(f"<p class='small'>資料日 {E(fut['date'])}；日增減對照 {E(fut.get('prev') or '—')}。大台 1 口 = 小台 4 口 = 微台 20 口。<a href='https://www.taifex.com.tw/cht/3/futContractsDate'>期交所來源</a></p>")
    else:
        pg.add(missing("期貨三大法人", "https://www.taifex.com.tw/cht/3/futContractsDate"))
    # 選擇權
    pc = d.get("pc")
    pg.add("<h3>臺指選擇權 Put/Call 比</h3>")
    if pc:
        def delta(a, b):
            return "—" if a is None or b is None else sgn(a - b, "{:,.2f}")
        rows = [["成交量比率 %", td(f"{pc['vr']:,.2f}"), td(delta(pc["vr"], pc.get("prev_vol_ratio")))],
                ["未平倉量比率 %", td(f"{pc['oi']:,.2f}"), td(delta(pc["oi"], pc.get("prev_oi_ratio")))],
                ["賣權／買權成交量", td(f"{pc['pv']:,.0f} / {pc['cv']:,.0f}"), td("—")],
                ["賣權／買權未平倉", td(f"{pc['po']:,.0f} / {pc['co']:,.0f}"), td("—")]]
        pg.add(pg.table(["項目", pc["date"], "較前一日"], rows, nums=(1, 2)))
    else:
        pg.add(missing("Put/Call 比", "https://www.taifex.com.tw/cht/3/pcRatio"))


def render_us(pg, d):
    pg.add("<h2 id='us'>美股與市場新聞</h2>" + pg.bar("美股與新聞"))
    us = d.get("us") or []
    if us:
        rows = [[E(u["name"]), td(f"{u['close']:,.2f}"), td(sgn(u["chg"], "{:,.2f}"), c=cls(u["chg"])), td(sgn(u["pct"], "{:,.2f}") + "%", c=cls(u["pct"])), E(u["date"])] for u in us]
        pg.add(pg.table(["指數", "收盤", "漲跌", "漲跌幅", "日期"], rows, nums=(1, 2, 3)))
    else:
        pg.add(missing("美股指數", "https://stooq.com/"))
    src = d.get("us_src_news") or []
    pg.add("<h3>CNBC、CNN 美股相關新聞（近 36 小時）</h3>")
    if src:
        for name in ("CNBC", "CNN"):
            items = [n for n in src if n["source"] == name]
            if not items:
                continue
            items.sort(key=lambda n: (not n.get("hit"), ""), reverse=False)
            rows = []
            for n in items[:12]:
                mark = "<span class='up'>★</span> " if n.get("hit") else ""
                rows.append([f"{mark}<a href='{E(n['link'])}'>{E(n['title'])}</a>", E(n["ts"][5:16].replace("T", " "))])
            pg.add(pg.table([f"{name} 新聞", "時間"], rows))
        pg.add("<p class='small'>★ 代表標題含追蹤關鍵字（Nvidia、TSMC、AMD、Broadcom、Micron、Fed 等，可在 config.json 的 us_keywords 修改）；新聞為英文原文。</p>")
    else:
        pg.add(missing("CNBC / CNN 新聞", "https://www.cnbc.com/"))
    for title, key in (("台股新聞", "tw_news"), ("美股中文新聞", "us_news")):
        items = d.get(key) or []
        pg.add(f"<h3>{title}（近 26 小時）</h3>")
        if items:
            pg.add("<ul>" + "".join(f"<li><a href='{E(i['link'])}'>{E(i['title'])}</a></li>" for i in items[:8]) + "</ul>")
        else:
            pg.add("<p class='small'>這次沒取得新聞。</p>")


def render_watch(pg, d, watch):
    rev, inc = d.get("revenue", {}), d.get("income", {})
    mats, news = d.get("material", []), d.get("news", {})
    for gi, (cat, stocks) in enumerate(watch.items()):
        pg.add(f"<h2 id='w{gi}'>追蹤清單：{E(cat)}</h2>" + pg.bar(cat))
        rows = []
        for c, name in stocks.items():
            r, i = rev.get(c), inc.get(c)
            rc = "—"
            if r and r.get("cur") is not None:
                rc = (f"{E(r['ym'])}<br>{r['cur']/1e5:,.2f} 億<br><span class='{cls(r.get('yoy'))}'>年增 {sgn(r.get('yoy'), '{:,.1f}')}%</span>"
                      f"<br><span class='small'>累計年增 {sgn(r.get('accyoy'), '{:,.1f}')}%</span>")
            ic = "—"
            if i and i.get("eps") is not None:
                ic = f"{E(i['year'])}Q{E(i['season'])}<br>EPS {i['eps']:,.2f} 元"
            ms = [m for m in mats if m["code"] == c][:4]
            mc = "<ul class='cell'>" + "".join(f"<li>{roc_md(m['date'])} {E(m['subject'])}</li>" for m in ms) + "</ul>" if ms else "—"
            ns = (news.get(c) or [])[:3]
            nc = "<ul class='cell'>" + "".join(f"<li><a href='{E(n['link'])}'>{E(n['title'])}</a></li>" for n in ns) + "</ul>" if ns else "—"
            rows.append([f"<b>{E(c)}</b> {E(name)}", f"<td>{rc}</td>", f"<td>{ic}</td>", f"<td class='cell'>{mc}</td>", f"<td class='cell'>{nc}</td>"])
        pg.add(pg.table(["個股", "最新月營收", "最新季報", "重大訊息（近 14 天）", "新聞（近 3 天）"], rows))
    pg.add("<p class='small'>年報不在公開 API，請至 <a href='https://mops.twse.com.tw/'>公開資訊觀測站</a> 查詢；金額依證交所資料換算。</p>")


def _isstock(n):
    return bool(re.search(r"\((\d{4})\)$", n))


def _split(n):
    m = re.match(r"(.*)\((.*)\)$", n)
    return (m.group(2), m.group(1)) if m else ("", n)


def parse_etf_csv(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp950"):
        try:
            t = raw.decode(enc)
            break
        except Exception:
            continue
    rows = []
    for r in csv.reader(t.splitlines()[2:]):
        if r:
            rows.append([re.sub(r'^="?|"$', "", c) for c in r])
    return rows


def render_etf(pg, cfg):
    pg.add("<h2 id='etf'>主動式 ETF 持股變動（前 20 大）</h2>" + pg.bar("ETF"))
    d = cfg.get("etf_dir", "etf")
    base = os.path.dirname(os.path.abspath(__file__))
    d = d if os.path.isabs(d) else os.path.join(base, d)
    names = cfg.get("etf_names", {})
    any_ = False
    for code, title in names.items():
        files = sorted(glob.glob(os.path.join(d, f"{code}-*.csv")))
        if not files:
            continue
        any_ = True
        path = files[-1]
        date = re.search(r"-(\d{8})", os.path.basename(path)).group(1)
        rows = parse_etf_csv(path)
        stocks = [r for r in rows if _isstock(r[0])]
        top = [r for r in stocks if r[5] != "出清持股"][:20]
        pg.add(f"<h3>{code.upper()} {E(title)}　資料日 {date[:4]}/{date[4:6]}/{date[6:]}　{len(stocks)} 檔個股</h3>")
        body = []
        for i, r in enumerate(top, 1):
            c, nm = _split(r[0])
            dl = int(float(r[4] or 0)) // 1000
            body.append([str(i), f"{E(c)} {E(nm)}", td(f"{r[1]}%"), td(f"{float(r[2])/1000:,.0f}"), td(sgn(float(r[3]), "{:,.2f}"), c=cls(float(r[3]))),
                         td(sgn(dl) if dl else "—", c=cls(dl))])
        pg.add(pg.table(["#", "代號・名稱", "權重", "持股（張）", "權重增減", "當日增減（張）"], body, nums=(2, 3, 4, 5)))
        ch = [r for r in stocks if r[5] in ("加碼", "減碼", "出清持股", "新增持有")]
        order = {"新增持有": 0, "加碼": 1, "減碼": 2, "出清持股": 3}
        lab = {"加碼": "買進（加碼）", "減碼": "賣出（減碼）", "出清持股": "賣出（出清）", "新增持有": "買進（新增）"}
        body = []
        for r in sorted(ch, key=lambda r: (order[r[5]], -abs(int(float(r[4] or 0))))):
            c, nm = _split(r[0])
            buy = r[5] in ("加碼", "新增持有")
            if r[5] == "出清持股":
                body.append([f"<span class='dn'>{lab[r[5]]}</span>", f"{E(c)} {E(nm)}", td("出清", c="dn"), td("0"), td("0%")])
            else:
                dl = int(float(r[4])) // 1000
                body.append([f"<span class='{'up' if buy else 'dn'}'>{lab[r[5]]}</span>", f"{E(c)} {E(nm)}", td(sgn(dl), c="up" if buy else "dn"),
                             td(f"{float(r[2])/1000:,.0f}"), td(f"{r[1]}%")])
        pg.add(pg.table([f"{code.upper()} 全部買賣", "代號・名稱", "增減（張）", "持股（張）", "權重"], body, nums=(2, 3, 4)))
        der = [r for r in rows if not _isstock(r[0])]
        if der:
            body = [[E(r[0]), td(f"{r[1]}%"), td(f"{float(r[2]):,.0f}"), td(sgn(float(r[4] or 0)))] for r in der if r[5] != "出清持股"]
            pg.add(pg.table(["衍生品・避險部位", "權重", "部位（口）", "增減（口）"], body, nums=(1, 2, 3)))
    if not any_:
        pg.add("<p class='small'>etf/ 資料夾還沒有 CSV。請放入 00981a-YYYYMMDD.csv 等檔案後重新執行。</p>")


def build(data, watch, cfg, out_path):
    pg = Page(cfg)
    title = cfg.get("page_title", "台股・美股每日新聞摘要")
    upd = data.get("updated", "")
    pg.add(f"<h1>{E(title)}</h1><p class='meta'>資料更新時間：{E(upd)}（台北時間）　排程：每日 07:00、15:00、21:00</p>")
    pg.add(pg.bar("整頁"))
    nav = ["<a href='#chip'>籌碼・期貨</a>", "<a href='#us'>美股・新聞</a>"]
    nav += [f"<a href='#w{i}'>{E(c)}</a>" for i, c in enumerate(watch)] + ["<a href='#etf'>ETF 持股</a>"]
    pg.add("<nav>" + "".join(nav) + "</nav>")
    render_market(pg, data)
    render_us(pg, data)
    render_watch(pg, data, watch)
    render_etf(pg, cfg)
    pg.add("<footer>資料來源：證交所、櫃買中心、期交所、Stooq、Google News；僅為資訊整理，非投資建議。</footer>")
    doc = ("<!DOCTYPE html><html lang='zh-Hant'><head><meta charset='utf-8'>"
           "<meta name='viewport' content='width=device-width, initial-scale=1, viewport-fit=cover'>"
           f"<title>{E(title)}</title><style>{CSS}</style></head><body><main>" + "\n".join(pg.parts) + "</main></body></html>")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(doc)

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
.lv{display:inline-block;padding:1px 9px;border-radius:999px;font-size:.8rem;font-weight:600;color:#fff;white-space:nowrap}
.lv1{background:#2e9e5b}.lv2{background:#7aa02e}.lv3{background:#d89a1d}.lv4{background:#e0662b}.lv5{background:#c8322d}

/* ---- 響應式：手機卡片式、電腦表格式 ---- */
html{-webkit-text-size-adjust:100%}
nav{position:sticky;top:0;z-index:5;background:var(--bg);padding:8px 0;margin-left:-4px;margin-right:-4px}
tbody tr:nth-child(even) td{background:color-mix(in srgb,var(--head) 35%,transparent)}
@media (min-width:1100px){main{max-width:1180px}table{font-size:.95rem}}
@media (max-width:720px){
  body{font-size:14px;line-height:1.55}
  main{padding:10px 10px 36px}
  h1{font-size:1.25rem;margin:4px 0}
  .meta{font-size:.78rem}
  h2{font-size:1.02rem;margin:22px 0 8px;padding-left:8px;border-left-width:3px}
  h3{font-size:.95rem;margin:16px 0 6px}
  nav{flex-wrap:nowrap;overflow-x:auto;-webkit-overflow-scrolling:touch;gap:6px;padding:6px 2px;margin:0 -2px 12px;scrollbar-width:none}
  nav::-webkit-scrollbar{display:none}
  nav a{white-space:nowrap;padding:5px 11px;font-size:.8rem}
  .bar{gap:6px;margin-bottom:8px}
  .bar .btn,.bar button,button{min-height:36px;padding:6px 12px;font-size:.85rem;border-radius:8px}
  .msg{font-size:.75rem;flex-basis:100%}
  ul{padding-left:18px;font-size:.82rem;margin:6px 0 10px}
  .wrap{overflow:visible;background:transparent;border:0;margin-bottom:6px}
  table,thead,tbody,tr,td{display:block;width:100%;min-width:0}
  thead{display:none}
  tbody tr{background:var(--surface);border:1px solid var(--line);border-radius:12px;margin:0 0 8px;padding:8px 12px;overflow:hidden}
  tbody tr:nth-child(even) td{background:transparent}
  td{padding:3px 0;border:0!important;text-align:left!important;white-space:normal!important;word-break:break-word;font-size:.88rem}
  td::before{content:attr(data-label);display:block;color:var(--muted);font-size:.7rem;letter-spacing:.02em;margin-bottom:1px}
  td:first-child,td[data-label="#"]+td{font-size:.98rem;font-weight:600;padding-bottom:5px;margin-bottom:3px;border-bottom:1px solid var(--line)!important}
  td:first-child::before,td[data-label="#"]+td::before{content:none}
  td[data-label="#"]{display:none}
  td.n{display:flex;justify-content:space-between;align-items:baseline;gap:10px;text-align:right!important}
  td.n::before{margin:0;flex:0 0 auto}
  td:last-child a{font-size:.82rem}
  td ul,td.cell ul{padding-left:16px;margin:2px 0;font-size:.85rem}
  td[data-label=""]::before,td:not([data-label])::before{content:none}
}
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



LV_NAMES = {1: "低風險", 2: "關注", 3: "警戒", 4: "高風險", 5: "危急"}
LV_BANDS = [("1 低風險", "< 75 bp", "財務體質強、市場幾乎不擔心違約"), ("2 關注", "75 – 150 bp", "利差偏高，需追蹤現金流與資本支出"),
            ("3 警戒", "150 – 300 bp", "市場開始明顯計入信用風險"), ("4 高風險", "300 – 600 bp", "接近垃圾債水準，融資成本壓力大"),
            ("5 危急", "≥ 600 bp", "市場定價已是財務困境（1,000 bp 以上為 distressed）")]


def cds_level(bp):
    return 1 if bp < 75 else 2 if bp < 150 else 3 if bp < 300 else 4 if bp < 600 else 5


def cds_pd5(bp, recovery=0.4):
    import math
    return 1 - math.exp(-5 * (bp / 10000) / (1 - recovery))


def load_cds(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def merge_cds(csv_rows, auto_rows):
    """手動 cds.csv 優先；自動擷取的資料若與手動資料同公司同日，就略過。"""
    have = {(r["name"].strip(), (r.get("date") or "").strip()) for r in csv_rows}
    out = list(csv_rows)
    for a in auto_rows or []:
        if (a["name"].strip(), a["date"]) not in have:
            out.append({"name": a["name"], "ticker": a.get("ticker", ""), "date": a["date"], "cds_bp": a["cds_bp"],
                        "source": a.get("source", ""), "note": a.get("note", ""), "auto": "1"})
    return out


def cds_table_rows(rows):
    """依名稱取最新與前一筆有數字的資料。回傳 [(name,ticker,latest,prev,note)]，保留檔案出現順序。"""
    order, by = [], {}
    for r in rows:
        k = r["name"].strip()
        if k not in by:
            order.append(k)
            by[k] = []
        by[k].append(r)
    out = []
    for k in order:
        rs = sorted(by[k], key=lambda r: r.get("date") or "")
        nums_ = [r for r in rs if (r.get("cds_bp") or "").strip()]
        latest = nums_[-1] if nums_ else None
        prev = nums_[-2] if len(nums_) > 1 else None
        out.append((k, rs[-1].get("ticker", ""), latest, prev, rs[-1]))
    return out


def render_cds(pg, rows, bar_html=None):
    pg.add("<h2 id='cds'>信用風險監控（5 年期 CDS）</h2>" + (bar_html if bar_html is not None else pg.bar("信用風險")))
    body = []
    for name, tic, latest, prev, last in cds_table_rows(rows):
        if latest:
            bp = float(latest["cds_bp"])
            lv = cds_level(bp)
            chg = "—"
            chg_cls = ""
            if prev:
                d = bp - float(prev["cds_bp"])
                chg, chg_cls = sgn(d, "{:,.1f}"), cls(d)
            body.append([f"<b>{E(name)}</b> {E(tic)}", td(f"{bp:,.1f}"), td(chg, c=chg_cls),
                         f"<span class='lv lv{lv}'>{lv} {LV_NAMES[lv]}</span>", td(f"{cds_pd5(bp)*100:,.0f}%"),
                         E(latest["date"]), E("；".join(x for x in (latest.get("source"), latest.get("note")) if x))])
        else:
            body.append([f"<b>{E(name)}</b> {E(tic)}", td("—"), td("—"), "<span class='small'>無法評等</span>", td("—"), "—",
                         E("；".join(x for x in (last.get("source"), last.get("note")) if x))])
    pg.add(pg.table(["公司", "5Y CDS (bp)", "較前次 (bp)", "五級風險", "隱含 5 年違約機率", "資料日", "來源／備註"], body, nums=(1, 2, 4)))
    leg = [[E(a), E(b), E(c)] for a, b, c in LV_BANDS]
    pg.add("<h3>五級風險標準</h3>" + pg.table(["等級", "5Y CDS 區間", "意義"], leg))
    pg.add("<ul><li>CDS 是場外交易，各資料商（S&P Global、Markit、Barclays、LSEG）報價不同；表中「較前次」可能比較到不同資料商，只供參考。</li>"
           "<li>隱含違約機率 = 1 − exp(−5 × 利差 ÷ (1 − 回收率 40%))，為風險中性估算，通常高於實際違約率。</li>"
           "<li>Nebius 沒有公開可交易的 CDS；Anthropic 查無公開 CDS 報價。AWS 屬於 Amazon，使用 Amazon 的 CDS。</li>"
           "<li>CDS 沒有免費穩定的報價來源：程式每天從新聞標題自動擷取（標示「新聞自動擷取」，可能誤判，請以原報導為準）；你也可以編輯 <code>cds.csv</code> 手動新增一行，手動資料優先。</li></ul>")



FIN_ORDER = ["Microsoft", "Alphabet (Google)", "Amazon (AWS 母公司)", "Meta", "Oracle", "CoreWeave"]
HYPER4 = FIN_ORDER[:4]


def load_fin_seed(path):
    out = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            def g(k):
                v = (r.get(k) or "").strip()
                return float(v) * 1e9 if v else None
            out[r["name"].strip()] = {"period": r.get("period", ""), "revenue": g("revenue_bn"), "capex": g("capex_bn"),
                                      "ocf": g("ocf_bn"), "op_income": g("op_income_bn"), "src": "手動備援"}
    return out


def fin_table_rows(data, seed):
    rows = dict(seed)
    for name, f in (data.get("financials") or {}).items():
        if f.get("revenue") is not None and f.get("capex") is not None and f.get("ocf") is not None:
            rows[name] = {**f, "capex": abs(f["capex"]), "src": "SEC EDGAR",
                          "period": f"{f['period']}（{f.get('fp') or ''}）"}
    return rows


def render_fin(pg, data, seed_path, cds_rows, bar_html=None):
    pg.add("<h3>最新一季財報 × CDS（加總與平均）</h3>" + (bar_html if bar_html is not None else pg.bar("財報")))
    rows = fin_table_rows(data, load_fin_seed(seed_path))
    cds_latest = {n: float(l["cds_bp"]) for n, _, l, _, _ in cds_table_rows(cds_rows) if l}
    names = [n for n in FIN_ORDER if n in rows]
    if not names:
        pg.add("<p class='small'>這次沒有取得財報資料。</p>")
        return

    def calc(n):
        f = rows[n]
        rev, cap, ocf = f["revenue"], f["capex"], f["ocf"]
        return {"rev": rev, "cap": cap, "ocf": ocf, "fcf": ocf - cap, "cap_rev": cap / rev * 100, "cap_ocf": cap / ocf * 100 if ocf else None,
                "opm": (f.get("op_income") / rev * 100) if f.get("op_income") is not None else None,
                "debt": f.get("debt"), "cash": f.get("cash"), "cds": cds_latest.get(n)}
    c = {n: calc(n) for n in names}
    body = []
    for n in names:
        v = c[n]
        f = rows[n]
        body.append([f"<b>{E(n)}</b>", E(f.get("period", "")), td(f"{v['rev']/1e9:,.1f}"), td(f"{v['cap']/1e9:,.1f}"), td(f"{v['ocf']/1e9:,.1f}"),
                     td(sgn(v["fcf"] / 1e9, "{:,.1f}"), c=cls(v["fcf"])), td(f"{v['cap_rev']:,.0f}%"),
                     td("—" if v["cap_ocf"] is None else f"{v['cap_ocf']:,.0f}%"), td("—" if v["opm"] is None else f"{v['opm']:,.0f}%"),
                     td("—" if v["debt"] is None else f"{v['debt']/1e9:,.1f}"), td("—" if v["cds"] is None else f"{v['cds']:,.0f}"), E(f.get("src", ""))])

    def summary(label, group):
        g = [c[n] for n in group if n in c]
        if not g:
            return
        k = len(g)
        tot = lambda key: sum(x[key] for x in g)
        avg = lambda key: (lambda vs: sum(vs) / len(vs) if vs else None)([x[key] for x in g if x[key] is not None])
        fmt = lambda x, p="{:,.1f}": "—" if x is None else p.format(x)
        debts = [x["debt"] for x in g if x["debt"] is not None]
        body.append([f"<b>{E(label)}合計（{k} 家）</b>", "", td(fmt(tot('rev') / 1e9)), td(fmt(tot('cap') / 1e9)), td(fmt(tot('ocf') / 1e9)),
                     td(sgn(tot('fcf') / 1e9, "{:,.1f}"), c=cls(tot('fcf'))), td(f"{tot('cap') / tot('rev') * 100:,.0f}%"),
                     td(f"{tot('cap') / tot('ocf') * 100:,.0f}%"), td("—"), td(fmt(sum(debts) / 1e9) if debts else "—"), td("—"), ""])
        body.append([f"<b>{E(label)}平均（{k} 家）</b>", "", td(fmt(tot('rev') / k / 1e9)), td(fmt(tot('cap') / k / 1e9)), td(fmt(tot('ocf') / k / 1e9)),
                     td(sgn(tot('fcf') / k / 1e9, "{:,.1f}"), c=cls(tot('fcf'))), td(fmt(avg('cap_rev'), "{:,.0f}%")), td(fmt(avg('cap_ocf'), "{:,.0f}%")),
                     td(fmt(avg('opm'), "{:,.0f}%")), td(fmt(sum(debts) / len(debts) / 1e9) if debts else "—"), td(fmt(avg('cds'), "{:,.1f}")), ""])
    summary("四大雲端" if len(names) > 4 else "", HYPER4)
    if len(names) > 4:
        summary("全部", names)
    pg.add(pg.table(["公司", "最近一季", "營收（十億美元）", "資本支出", "營運現金流", "自由現金流", "資本支出／營收", "資本支出／營運現金流",
                     "營業利益率", "債務", "5Y CDS（bp）", "來源"], body, nums=range(2, 11)))
    pg.add("<ul><li>單位為十億美元；自由現金流 = 營運現金流 − 資本支出。合計為加總，平均為簡單平均；比率的合計用總額相除，平均則是各家比率的平均，兩者會略有差異。</li>"
           "<li>財報數字優先使用美國證券交易委員會（SEC EDGAR）的公開財報資料，單季由累計數字相減而得；取不到時用 financials.csv 的手動備援資料。"
           "各家資本支出口徑不同（是否含融資租賃等），Oracle 與 CoreWeave 財年或業務型態不同，跨公司比較僅供參考。</li></ul>")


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
    return bool(re.search(r"\((\d{4,6}|[A-Za-z0-9\-]+\.(?!TF\))[A-Za-z]{2,3})\)$", n))


def _foreign(n):
    m = re.search(r"\(([^()]*)\)$", n)
    return bool(m and "." in m.group(1) and not m.group(1).endswith(".TF"))


def _chg(r):
    v = int(float(r[4] or 0))
    return v if _foreign(r[0]) else v // 1000


def _hold(r):
    v = float(r[2])
    return f"{v:,.0f}" if _foreign(r[0]) else f"{v / 1000:,.0f}"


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


def _etf_files(cfg):
    d = cfg.get("etf_dir", "etf")
    base = os.path.dirname(os.path.abspath(__file__))
    d = d if os.path.isabs(d) else os.path.join(base, d)
    found = {}
    for code in cfg.get("etf_names", {}):
        files = sorted(glob.glob(os.path.join(d, f"{code.lower()}-*.csv")))
        if files:
            found[code] = files[-1]
    return found


def _etf_title(path, fallback):
    """CSV 第一行通常是『持股狀況-主動統一台股增長(00981A)』，從這裡取名稱。"""
    try:
        raw = open(path, "rb").read()
        for enc in ("utf-8-sig", "cp950"):
            try:
                line = raw.decode(enc).splitlines()[0]
                break
            except Exception:
                continue
        m = re.search(r"持股狀況[-－](.*?)\(", line)
        if m and m.group(1).strip():
            return m.group(1).strip()
    except Exception:
        pass
    return fallback


def render_etf_overview(pg, cfg, files=None):
    """依設定的順序列出所有 ETF 與資料狀態（有資料的顯示買賣檔數）。"""
    files = files if files is not None else _etf_files(cfg)
    notes = cfg.get("etf_notes", {})
    body = []
    for i, (code, name) in enumerate(cfg.get("etf_names", {}).items(), 1):
        path = files.get(code)
        if path:
            rows = parse_etf_csv(path)
            stocks = [x for x in rows if _isstock(x[0])]
            buys = sum(1 for x in stocks if x[5] in ("加碼", "新增持有"))
            sells = sum(1 for x in stocks if x[5] in ("減碼", "出清持股"))
            date = re.search(r"-(\d{8})", os.path.basename(path)).group(1)
            body.append([str(i), f"<b>{E(code)}</b>", E(_etf_title(path, name)), f"{date[:4]}/{date[4:6]}/{date[6:]}",
                         td(str(len(stocks))), td(str(buys), c="up" if buys else ""), td(str(sells), c="dn" if sells else ""), "有資料"])
        else:
            st = "尚無資料：請上傳 " + f"{code.lower()}-YYYYMMDD.csv" + (f"（{notes[code]}）" if notes.get(code) else "")
            body.append([str(i), f"<b>{E(code)}</b>", E(name or "（名稱待確認）"), "—", td("—"), td("—"), td("—"), E(st)])
    pg.add("<h3>ETF 清單與資料狀態</h3>" + pg.table(["#", "代號", "名稱", "資料日", "個股數", "買進檔數", "賣出檔數", "狀態"], body, nums=(4, 5, 6)))


def render_etf(pg, cfg):
    pg.add("<h2 id='etf'>主動式 ETF 持股變動（前 20 大）</h2>" + pg.bar("ETF"))
    files = _etf_files(cfg)
    render_etf_overview(pg, cfg, files)
    names = cfg.get("etf_names", {})
    any_ = False
    for code, fallback in names.items():
        path = files.get(code)
        if not path:
            continue
        any_ = True
        title = _etf_title(path, fallback)
        date = re.search(r"-(\d{8})", os.path.basename(path)).group(1)
        rows = parse_etf_csv(path)
        stocks = [r for r in rows if _isstock(r[0])]
        top = [r for r in stocks if r[5] != "出清持股"][:20]
        pg.add(f"<h3>{code.upper()} {E(title)}　資料日 {date[:4]}/{date[4:6]}/{date[6:]}　{len(stocks)} 檔個股</h3>")
        body = []
        for i, r in enumerate(top, 1):
            c, nm = _split(r[0])
            dl = _chg(r)
            body.append([str(i), f"{E(c)} {E(nm)}", td(f"{r[1]}%"), td(_hold(r)), td(sgn(float(r[3]), "{:,.2f}"), c=cls(float(r[3]))),
                         td(sgn(dl) if dl else "—", c=cls(dl))])
        pg.add(pg.table(["#", "代號・名稱", "權重", "持股（張；海外個股為股）", "權重增減", "當日增減（張；海外為股）"], body, nums=(2, 3, 4, 5)))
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
                dl = _chg(r)
                body.append([f"<span class='{'up' if buy else 'dn'}'>{lab[r[5]]}</span>", f"{E(c)} {E(nm)}", td(sgn(dl), c="up" if buy else "dn"),
                             td(_hold(r)), td(f"{r[1]}%")])
        pg.add(pg.table([f"{code.upper()} 全部買賣", "代號・名稱", "增減（張；海外為股）", "持股（張；海外為股）", "權重"], body, nums=(2, 3, 4)))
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
    nav = ["<a href='#chip'>籌碼・期貨</a>", "<a href='#cds'>信用風險</a>", "<a href='#us'>美股・新聞</a>"]
    nav += [f"<a href='#w{i}'>{E(c)}</a>" for i, c in enumerate(watch)] + ["<a href='#etf'>ETF 持股</a>"]
    pg.add("<nav>" + "".join(nav) + "</nav>")
    render_market(pg, data)
    _base = os.path.dirname(os.path.abspath(__file__))
    _cds_rows = merge_cds(load_cds(os.path.join(_base, "cds.csv")), data.get("cds_auto", []))
    render_cds(pg, _cds_rows)
    render_fin(pg, data, os.path.join(_base, "financials.csv"), _cds_rows)
    render_us(pg, data)
    render_watch(pg, data, watch)
    render_etf(pg, cfg)
    pg.add("<footer>資料來源：證交所、櫃買中心、期交所、Stooq、Google News；僅為資訊整理，非投資建議。</footer>")
    doc = ("<!DOCTYPE html><html lang='zh-Hant'><head><meta charset='utf-8'>"
           "<meta name='viewport' content='width=device-width, initial-scale=1, viewport-fit=cover'>"
           f"<title>{E(title)}</title><style>{CSS}</style></head><body><main>" + "\n".join(pg.parts) + "</main><script> (function(){   var tables=document.querySelectorAll('table');   for(var a=0;a<tables.length;a++){     var t=tables[a],hs=t.querySelectorAll('thead th'),h=[];     for(var i=0;i<hs.length;i++){h.push(hs[i].textContent.trim());}     var rows=t.querySelectorAll('tbody tr');     for(var r=0;r<rows.length;r++){       var cs=rows[r].children;       for(var c=0;c<cs.length;c++){if(h[c]){cs[c].setAttribute('data-label',h[c]);}}     }   } })(); </script></body></html>")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(doc)

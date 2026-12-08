# 台股・美股每日自動更新網頁 + Telegram 推播

每天台北時間 07:00、15:00、21:00 自動：
1. 抓資料：三大法人（上市／上櫃）、融資融券、期交所三大法人期貨（大台／小台／微台／個股期貨）與未平倉日增減、臺指選擇權 Put/Call、美股指數、台股與美股新聞，以及 32 檔追蹤股的重大訊息、月營收、季報、新聞。
2. 產生網頁 `site/index.html`，發布到 GitHub Pages（網址固定，開啟就是最新資料；每個區塊的「重新整理」按鈕會重新載入）。
3. 有新的重大訊息／月營收／季報／個股新聞時，推播到 Telegram（可不設定，只更新網頁）。

ETF 持股（00981A、00403A、00406A）沒有穩定的免費 API：把每日 CSV 放進 `etf/` 資料夾，檔名 `00981a-20261203.csv`，commit 後會自動重新產生網頁。

## 一、本機先測試（Python 3.9+）
```bash
pip install -r requirements.txt
python tw_watch.py --selftest      # 逐一測試資料源，✅/❌
python tw_watch.py --dry-run       # 抓資料、產生 site/index.html，Telegram 只印出
```
- 有 ❌ 的項目，把整段輸出貼給我，我幫你修端點或欄位（程式開頭的設定集中在 `sources.py` 的 `EP`）。
- `python tw_watch.py --discover 重大訊息` 可列出官方 OpenAPI 的端點名稱。
- 用瀏覽器打開 `site/index.html` 看結果。

## 二、上線（GitHub，免費）
1. 建立 GitHub repo，把整個資料夾（含 `.github/workflows/watch.yml`）放上去。
2. repo → Settings → Pages → Source 選 **GitHub Actions**。
3. （要 Telegram 才做）Settings → Secrets and variables → Actions 新增 `TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID`。
   取得方式：Telegram 找 @BotFather 傳 `/newbot` 拿 token；對機器人說句話後開 `https://api.telegram.org/bot<token>/getUpdates` 找 `chat` 的 `id`。
4. 本機先跑一次 `python tw_watch.py --init`，把產生的 `data.json` 一起 commit（避免第一天洗版推播）。
5. Actions 頁面按 **Run workflow** 試跑。網址通常是 `https://<帳號>.github.io/<repo>/`。
6. 想要頁面上出現「立即更新資料」按鈕：把 `config.json` 的 `actions_url` 填成 `https://github.com/<帳號>/<repo>/actions/workflows/watch.yml`（點進去按 Run workflow）。

## 注意
- **網頁是公開網址**（GitHub Pages）。私人 repo 的 Pages 需付費方案；網站內容含你的追蹤清單與 ETF 持股，介意的話請改在自己的電腦或主機執行，只看 `site/index.html`。
- **開發環境無法連網，端點與欄位未實測**：證交所／櫃買／期交所的網址與欄位名稱依記憶整理，櫃買（上櫃）網址最不確定。取不到的區塊會顯示「這次沒取得資料」並附官方連結，不會讓整個網頁壞掉。請先跑 `--selftest`。
- 融券金額多數來源沒有提供，會顯示「—」。
- 年報不在公開 API，3～4 月每週一會提醒你去公開資訊觀測站查。
- GitHub 排程可能延遲數分鐘。資料僅為整理，非投資建議。

name: tw-watch
on:
  schedule:
    # 台北 07:00 / 15:00 / 21:00 = UTC 23:00(前一日) / 07:00 / 13:00
    - cron: "0 23,7,13 * * *"
  workflow_dispatch: {}
  push:
    paths: ["etf/*.csv", "watchlist.json", "config.json"]
permissions:
  contents: write
  pages: write
  id-token: write
concurrency:
  group: tw-watch
  cancel-in-progress: false
jobs:
  build:
    runs-on: ubuntu-latest
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt
      - name: 抓資料、產生網頁、Telegram 推播
        run: python tw_watch.py
        env:
          TELEGRAM_BOT_TOKEN: ${{ secrets.TELEGRAM_BOT_TOKEN }}
          TELEGRAM_CHAT_ID: ${{ secrets.TELEGRAM_CHAT_ID }}
      - name: 儲存資料（供下次比較增減、避免重複推播）
        continue-on-error: true
        run: |
          git config user.name "tw-watch"
          git config user.email "tw-watch@users.noreply.github.com"
          git add data.json
          if ! git diff --cached --quiet; then
            git commit -m "update data"
            for i in 1 2 3; do
              git pull --rebase -X theirs origin main && git push && break
              sleep 5
            done
          fi
      - uses: actions/configure-pages@v5
      - uses: actions/upload-pages-artifact@v3
        with:
          path: site
      - id: deployment
        uses: actions/deploy-pages@v4

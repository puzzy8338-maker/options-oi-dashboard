# 台美股選擇權籌碼分析 | V22 GitHub Pages

將原 V22 Colab 單 Cell 改為「Python 批次擷取 → Plotly JSON/CSV/Excel/ZIP → 靜態 GitHub Pages」，免開啟 Colab。保留台股 7 組（外資／投信／自營商 BC/SC、BP/SP 及 TXO P/C）與美股 78 組（5 組純 Half 歷史、70 組 Half 歷史 + OCC 獨立快照、3 組 OCC 市場歷史）。選擇權標的代碼、比率與來源口徑沿用 V22；不是成交量比率。

ETF 擴充：新增 XLU（公用事業）、CIBR、HACK、BUG（資安）、XLC（通訊服務）、XLB（原物料）；XLV 原已納入，XLK 保留原科技 ETF 圖表並增加 OCC 快照。八檔均使用原始根代碼查詢，無資料時保持缺值。

## 1. GitHub 部署（第一次）

1. GitHub 建立新 repository，例如 `options-oi-dashboard`，預設分支 `main`。
2. **將本 ZIP 解壓後的所有檔案**上傳到 repository 根目錄，包含隱藏的 `.github/workflows/pages.yml`。不要只上傳 `web/`，也不要把整個 ZIP 上傳而不解壓。可用下方 Git CLI。
3. Settings → Pages → Build and deployment → Source 選 **GitHub Actions**。
4. 先確認你具備 Half on a Double、OCC、TAIFEX、TWSE、Yahoo Finance 等相關資料的網站公開再散布權利。原 V22 為個人研究；GitHub Pages 可能公開可讀，即使 repository 是私有的，也不可假定網站為私密。**未確認授權前，請只執行本機版本。**
5. 確認後，Settings → Secrets and variables → Actions → Variables → New repository variable，名稱 `ALLOW_DATA_PUBLISH`，值 `true`。這是刻意加入的防止意外公開資料開關。
6. Actions → Update OI dashboard → Run workflow → Branch: main → Run workflow。首次會擷取三年歷史，可能需要較長時間，查看 Actions log。
7. 成功後在 Settings → Pages 點 Visit site。一般專案網址為 `https://<GitHub帳號>.github.io/options-oi-dashboard/`，實際網址以部署結果為準。

若使用 Git CLI，在解壓目錄執行（替換帳號及 repo 名稱）：

```bash
git init
git add .
git commit -m "Convert Colab V22 to GitHub Pages"
git branch -M main
git remote add origin https://github.com/<YOUR_ACCOUNT>/options-oi-dashboard.git
git push -u origin main
```

未替你登入 GitHub、建立 repo 或實際發布。若 repository 不是空的，請先 clone 它再複製檔案，避免覆蓋既有專案。

## 2. 自動更新／自選標的

- 每週一至五台灣時間 08:30、15:30、18:30、22:30（UTC 00:30、07:30、10:30、14:30）排程，由 Actions 執行，無須開電腦。這是預設選擇，可編輯 `.github/workflows/pages.yml`；GitHub 排程不保證準點、可能延遲，各來源發布時間不同。不是即時行情。
- 手動更新：Actions → Update OI dashboard → Run workflow。
- 長期增加自選股：修改 `config.json`。例如：

```json
{
  "us_only": false,
  "extra_symbols": ["BBAI", "PLTR", "ARM"]
}
```

- 一次性查詢：手動 Run workflow 的 `extra_symbols` 欄位輸入 `BBAI,PLTR,ARM`；完成後會納入本次部署，下一次排程只保留 config 中的設定。
- 網頁直接搜尋已建置的代碼、切換台股／美股／OCC 市場、收藏（存在瀏覽器 localStorage）、查看圖例及日期區間、下載個別 CSV 或原格式完整報告 ZIP（含離線 HTML、CSV、XLSX、核驗表）。不必一次載入 85 張圖。
- APPL → AAPL；BRK.B／BRK-B → BRKB 沿用別名。原 BAI、SKHY 等未擅自更名。自選代碼限英文字母開頭的字母數字組合（10 字元內）。
- 只看美股：`config.json` 中設 `"us_only": true`，或手動執行勾選 us_only。選項會替換整個網站資料集。

GitHub Pages 是靜態網站，因此無法像 Colab widget 一樣，直接在公開網頁即時執行 Python、抓取任意新代碼。新增代碼須經 Actions 建置一次；這也能避免 CORS、在前端放入 GitHub token 或 API 密鑰。

## 3. 本機執行（不發布）

Python 3.11，Linux/Windows/macOS 均可使用。此專案不需要 Colab、Drive、ipywidgets。

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python build.py --demo
python -m http.server 8000 --directory _site
```

瀏覽器開啟 http://localhost:8000 。`--demo` 為空資料測試模式，無外部行情請求，不製造假行情。不要直接雙擊 index.html（fetch 需要 HTTP）。

停止 HTTP server，執行正式資料：

```bash
python build.py
# 或只分析美股
python build.py --us-only
# 增加本次自選股
python build.py --extra-symbols "BBAI,PLTR"
python -m http.server 8000 --directory _site
```

完整報告在 `_site/report.zip`，解壓後使用其中的互動 HTML（與同層 plotly.min.js 一起保存）。正式 build 若全部 OI 無有效資料即退出失敗，不部署空網站；若部分來源失敗，保留空值、圖表最後資料日與原下載核驗報告。

## 4. 資料與快取（重要）

- Half on a Double：公開 CSV，近三年；SPX＋SPXW 同日加總。用先前有效快取時，保留資料來源標記；不可將歷史快取當即時值。
- OCC Series Search：以紐約時區記錄快照擷取日、UTC，沿用 V22 的市場日曆推定結算日（非官方個別商品結算日）；VIX 與 VIX＋VIXW 分開。缺失不補零、不捏造歷史。
- OCC 市場彙總：24 個月份含本月，Equity／Index/Other／Total；不含 Futures，使用 Put OI / Call OI。
- TAIFEX/TWSE：原有 TXO 公開端點、備援與加權指數；BC/SC、BP/SP 未平倉契約金額單位億元。P/C 未平倉量分開計算。
- 本機 `.cache/` 保存歷史、月報及聚合根代碼快照；GitHub Actions 以每次執行 ID 作 cache key，並恢復最近快取，避免 OCC 每次只保留一天。**Actions cache 不是永久資料庫**，可能因清理、容量或不活躍而被移除。應定期下載完整 report.zip（含 OCC_快照及市場根代碼OI_V22.csv）、本機備份 .cache。若已有 Colab `occ_series_market_v15` 聚合快取 CSV，可複製到本機 `.cache/occ_series_market_v15/`。
- 若想將既有 OCC 聚合報表還原為快取，執行 `python restore_occ.py "/path/to/OCC_快照及市場根代碼OI_V22.csv"`。上傳資料至任何 GitHub repo 之前仍須確認授權。預設不把 .cache 放入 Git 歷史。
- 新建 repository 時不自動帶入過去 Colab 擷取的快照；沒有你提供的舊快取便從第一個成功擷取日累積。原始 V22 的資料來源錯誤、格式變動、GitHub runner IP 被拒、速率限制等仍有可能發生。
- Python parser 使用者提供的 V22 為基礎；未變更主要 P/C 與法人淨額計算。固定歷史批次邊界以便重用快取；市場期間明確為 24 個月（含本月）。不保存 OCC 原始契約明細 TXT，只保存聚合快照與原驗證資訊。
- 網頁不包含憑證，也不直接呼叫市場端點；不要將 API key 或私密資料放進 repository / Pages。

## 5. 檔案結構

```
.github/workflows/pages.yml  # 排程、手動建置、快取、Pages 部署
market.py                    # 原 V22 資料擷取、解析、圖表、報表
build.py                     # Pages 產生器、參數、資料索引
restore_occ.py               # 還原既有 OCC 聚合快取
config.json                  # 持久標的及 US_ONLY 設定
requirements.txt             # Python 套件
web/index.html               # 靜態介面
web/style.css
web/app.js
tests/test_market.py         # 離線合成單元測試
_site/                       # 建置輸出（不提交）
.cache/                      # 快取（不提交）
```

參考 GitHub 官方部署文件：https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages

## 6. 本次驗證紀錄（2026-12-24）

- 4 項離線單元測試通過；Python 編譯與 JavaScript 語法檢查通過。
- 前版空資料建置：台美共 83 組（ID 唯一）、US-only 76 組，未生成假行情；新增 XLC、XLB 後預設為 85 組（美股 78 組）。
- 台股實際來源縮小區間測試：2026-12-17～12-24，6 張法人圖與 1 張 P/C 圖皆有 5 個有效交易日。
- 美股實際來源縮小標的範圍測試：SPX＋SPXW 677 日（最後資料日 12/23），TSM Half 679 日（12/23）與 1 次 OCC 快照；OCC Total 12 月報表 16 日（截至 12/22）。3 組成功產生 JSON、CSV、Excel、完整報告 ZIP；ZIP CRC 檢查通過。此為測試環境擷取結果，不是已發布網頁。
- 尚未在 GitHub runner 跑完整 79 組全歷史，也未實際部署至使用者 GitHub；不同 runner 來源連線狀態可能有差異。
# options-oi-dashboard

### 十二類期貨三大法人（TAIFEX）

網站新增「十二類期貨三大法人」獨立分頁，包含 TX、MTX、TMF、TE、TF、STF、ETF、UNF、SXF、G2F、M1F、SOF 與 TX＋MTX＋TMF 大台等值（共 13 張互動圖）。近三年資料以期交所法人歷史月檔為主，外資、投信、自營商的多空交易及未平倉淨口數分別加總；任一類法人欄位缺值就保留空值，不用零或前一天補齊。合併圖 = TX + MTX/4 + TMF/20，三個商品缺一即不計。價格線各自採指數或近月期貨（跟隨附件的對照）；NASDAQ-100 與費城半導體使用 Yahoo Finance 日線，日期不是與台灣同步結算。ETF 期貨在台灣時間 18:00 後納入當日資料。三軸圖：左側參考價格、右側內軸淨未平倉（紅色零線）、右側外軸買賣超長條（買超紅、賣超綠）。

首次建置查詢近三年月份，之後經 GitHub Actions 的 `.cache` 保留已下載的歷史月份，當月定期重抓、上個月跨月重新確認；歷史失敗／不完整依排程限頻重試，保留先前有效值，缺漏在圖表與下載紀錄呈現。價格／法人日期各自統計，未取得資料不標示為今日更新。既有更新時間、OCC、台股 TXO 及資料公開 opt-in 保持不變。完整 ZIP 新增 13 個 CSV、Excel 及下載紀錄；保留網頁互動圖表，不搬移 Colab PDF 或其他功能。

個別來源測試（不需建置全部選擇權）：
```bash
python futures.py --start 2026-12-01 --end 2026-12-30 --out futures_daily.csv
```

#### 期貨永久月資料備份（Git）

`data/futures/monthly/` 是永久備份，依月份存放經驗證的期交所資料：

- `futures_YYYY-MM.csv`：12 類期貨的每日三大法人淨交易口數、淨未平倉口數及法人類別數。欄位保留實際交易日，缺值不補零，不儲存 TX_EQ（由三個現有商品當日計算）。
- `TE_YYYY-MM.csv`、`TF_YYYY-MM.csv`、`SOF_YYYY-MM.csv`：電子、金融及半導體30期貨一般交易時段近月參考結算價；不是整份日行情原始檔。
- `manifest.json`：各檔案來源、查詢範圍、實際資料起訖、有效日期數、SHA-256、關帳狀態及各商品日期數；缺少官方資料的月份不製造空檔。

既有 Pages 要求近三年可視範圍，Repo 歷史檔則不刪除，跨月後繼續新增。當月定期更新、跨月確定上一月的歸檔，歷史已完成月份優先直接使用 Repo，僅缺漏或未完成才重抓。若 GitHub Actions 快取遭清除，直接以 Git 備份復原。備份先於較耗時的網站建置提交至 main，只提交此資料目錄有變更的檔案，資料提交本身不觸發 Pages 建置。現有資料發布 opt-in 不變。參考指數（加權／櫃買／美國指數）仍使用原本的來源和快取；此備份範圍是期交所期貨資料。

手動 Workflow 可勾選 `archive_only`，只執行月檔備份而不重新發布網站。若同時啟用 `us_only`，以 `archive_only` 優先。

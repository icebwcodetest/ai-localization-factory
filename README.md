# AI Localization Factory

可重複使用的應用程式臺灣繁體中文化平台核心。平台把翻譯記憶與語系覆蓋層放在獨立 Git Repository，預設採用增量流程；只更新語系時不安裝 App 依賴，也不建置 App。

## 目前可用範圍

- 建立獨立語系專案骨架，初始化 Git、設定上游與語系 Repository，並產生 GitHub Actions 維護流程。
- 盤點常見語系目錄及 React、Vue、Electron、Python 專案中繼資料，不安裝 App 依賴。
- 增量擷取 JSON、YAML（選用依賴）、PO、POT、MO、XLIFF、RESX、ARB、Properties。
- 永久保存來源、譯文、位置、上下文、狀態、人工確認與時間；人工確認譯文優先，來源變更時保留舊譯並標記待複核。
- 安全重用完全相同來源及上下文的舊譯作為候選，不會自行標成已確認或直接發布。
- 透過可替換 provider 外掛翻譯待處理項目，驗證佔位符及術語；預設不連外、不呼叫翻譯服務，也不允許付費呼叫。
- 將已確認譯文發布成獨立 JSON／ARB 覆蓋檔，版本化保存並支援回滾；可執行翻譯記憶及發布檔健康檢查。
- 產生每六小時增量同步與發布、每日健康檢查、每週完整語系盤點、每月記憶整理，以及手動同步、健康檢查、發布、回滾、暫停與恢復工作流程。

## 快速開始

需求：Python 3.11 以上、Git。核心套件使用標準函式庫；YAML 擷取需要安裝 `.[yaml]` 選用依賴。

```sh
python -m unittest discover -s tests -v
python -m ai_localization_factory validate-config examples/project.json
python -m ai_localization_factory analyze /path/to/app-source
python -m ai_localization_factory create-project https://github.com/owner/app \
  --owner your-github-owner --workspace ../localization-projects
```

`create-project` 只需 App GitHub URL 和語系 Repository 擁有者，即會在工作目錄建立獨立本機 Git 專案、設定 `origin` 並建立初始提交。預設不 Clone 上游，也不建立遠端 Repository；加入 `--create-remote` 會用已登入的 GitHub CLI 檢查／建立 Repository 並推送。使用前需讓 `gh auth status` 通過；若需公開語系 Repository，可加 `--visibility public`。

若需明確指定語系 Repository：

```sh
python -m ai_localization_factory init-project https://github.com/owner/app \
  --translation-repository your-github-owner/app-zh-tw \
  --destination ../app-zh-tw
```

## 核心流程

1. `analyze` 盤點上游來源和可用語系目錄。初始化設定的 `catalog_path` 預設為 `auto`，Actions 會在淺層 Checkout 後挑選最合適的既有語系目錄。
2. `sync` 只比較新增、變更及移除的字串；無差異時不寫入記憶庫或佇列。人工確認譯文不會被機器翻譯覆寫。
3. `translate` 只傳送待翻譯項目。provider 可透過 Python Entry Point 或 `module:factory` 插入；未設定 provider 時保留佇列、不連外。沒有隨平台附贈或設定任何 AI 服務金鑰。
4. `release` 只輸出已確認或已驗證的 JSON／ARB 譯文；來源檔已變更但尚未同步時會拒絕發布。版本內容不變時略過發布。
5. `health` 驗證記憶資料及目前發布版本；`rollback` 切回先前版本指標並保留歷史版本。

常用命令：

```sh
python -m ai_localization_factory sync --source-root upstream/locales
python -m ai_localization_factory translate
python -m ai_localization_factory release --source-root upstream/locales
python -m ai_localization_factory health
python -m ai_localization_factory rollback
```

## 格式與 Adapter 邊界

目前支援格式擷取：JSON、YAML、PO、POT、MO、XLIFF、RESX、ARB、Properties。發布寫回僅支援 JSON／ARB；其他格式目前是唯讀擷取器。React、Vue、Electron 與 Python 可由中繼資料辨識，但尚未提供從原始碼抽取內嵌字串、App 執行期掛載語系或各框架專屬整合的 Adapter。沒有既有語系目錄的 App，Workflow 會明確停止該次同步並指出需加入來源 Adapter，不會假裝已完成翻譯。

建置最佳化器預設略過 App 建置；只有 Adapter 明確要求且專案政策允許時才可建置。現階段發布為獨立覆蓋檔，並不保證每個 App 都能直接載入該覆蓋檔，需由對應 Adapter 或 App 外掛完成整合。

## 自動化與安全預設

初始化器會在語系 Repository 產生 `.github/workflows/語系維護.yml`。每六小時只同步有差異的上游文字，執行已設定的 provider，並驗證後發布覆蓋層；每日執行健康檢查，每月正規化記憶資料並重建待翻譯佇列。工作流程以淺層方式取得上游來源，不安裝 App 套件、不編譯 App；利用 GitHub Actions 的工作目錄完成分析、同步及發佈檔案。翻譯記憶與術語表由 Git 版本控制永久保存，Actions 快取不是資料來源。

每個產生的 App 語系專案也會建立 `APP_CONFIG.yaml`、`CHANGELOG.md`、`SYNC_STATUS.json`、`TEST_REPORT.md`／`TEST_REPORT.json`、`RELEASE_HISTORY.json` 及 `TASK_STATE.json`。實際記憶庫在 `localization/translation-memory.json`，臺灣術語表在 `localization/術語表.json`。上游有變更時才將翻譯資料及變更紀錄納入檢視 PR；每次雲端執行則上傳 90 天保存的執行紀錄，無變更時不建立空 PR。

新專案預設 `translation.provider=none`、`translation.allow_paid=false`。內建 Codex CLI provider 僅能在已安裝且登入 Codex CLI 的 runner 執行；GitHub-hosted runner 不會自動取得本機登入。每次執行最多送出一批（預設 80 筆），完成即保存進度，下次排程接續未翻譯項目；並標記為可能使用付費額度，必須明確設為 `translation.allow_paid=true` 才會呼叫。平台不會自行建立金鑰或啟用付費服務，也不會把已登入誤判為免費額度。個別 App 產生的維護 Workflow 尚未在語系 Repository 實際執行，因此同步、PR、發布和回滾仍需以第一個 App 專案驗證。

## Hermes WebUI 驗證

已對照現有 Hermes WebUI 繁中覆蓋成果與上游語系檔：284 個翻譯鍵均相符，沒有衝突。驗證紀錄位於 [`docs/Hermes-WebUI繁中驗證紀錄.md`](docs/Hermes-WebUI繁中驗證紀錄.md)。Factory、Hermes 與 Codex 整合狀態及未完成的自動化範圍，見 [`docs/整合交付狀態.md`](docs/整合交付狀態.md)。

## GitHub 遠端狀態

核心 Repository 位於 `https://github.com/icebwcodetest/ai-localization-factory`，已建立為公開 Repository；`main` 分支已推送，GitHub Actions 核心測試已實際執行成功。語系專案產生的維護 Workflow 可從此 Repository 取用平台核心。

AI 翻譯 provider 仍預設為 `none`，不可付費呼叫。要在 GitHub Actions 中自動翻譯，必須在個別語系 Repository 設定相容 provider 外掛及其必要憑證；未設定時平台會保留佇列，不會假裝完成翻譯。

# AI Localization Factory

可重複使用的應用程式繁體中文化平台核心。平台以獨立語系 Repository 維護翻譯，預設採用增量流程；原始 App 不會因語系更新而自動重新編譯。

## 目前狀態

Phase 1–5 已建立 Python 套件骨架、專案設定驗證器、永久翻譯記憶、增量差異、翻譯供應者介面、品質檢查、格式擷取 Adapter 與測試。Phase 6 的核心 CI 已建立；App 專案的上游排程、翻譯供應者呼叫、發布及回滾尚未接通，尚未實作的能力不會視為已完成。

使用者已有 Hermes Agent 繁中語系 Repository，位於 `../hermes-agent-zh-hant`。其中的上游盤點、人工鎖定譯文、語系覆蓋層與驗證流程是後續 Hermes 驗證的參考來源；該 Repository 不屬於本核心專案，也不會由本專案直接修改。

## 開發與驗證

需求：Python 3.11 以上；核心套件只使用標準函式庫。

```sh
python -m unittest discover -s tests -v
python -m ai_localization_factory validate-config examples/project.json
python -m ai_localization_factory sync --source-root upstream/locales
python -m ai_localization_factory init-project https://github.com/owner/app \
  --translation-repository owner/app-zh-tw --destination ../app-zh-tw
```

## 專案設定

請參考 [`examples/project.json`](examples/project.json)。上游只需提供 HTTPS GitHub Repository 網址或 `owner/name`；本機設定驗證不會 Clone 原始 App。設定會明確標示來源 Repository、目標語系、同步分支及建置策略。

## 設計原則

- App 原始碼、官方建置產物與語系資料分開管理。
- 僅對受影響字串執行提取、翻譯與驗證；沒有變更就略過。
- 人工確認譯文優先，翻譯提供者必須可替換，且不得預設呼叫付費服務。
- 先使用外部語系檔、外掛或覆蓋層；只有 Adapter 明確要求時才考慮封裝或建置。
- Git 保存可審核的翻譯歷史；執行環境快取不是永久記憶庫。

## 目前可用格式擷取器

`extract_catalog()` 可讀取 JSON、ARB、Properties、PO/POT、XLIFF、RESX、MO；YAML 需安裝 `.[yaml]` 選用依賴。這一階段提供唯讀字串提取，尚未提供各格式的語系檔寫回器或二進位 MO 編譯器。React、Vue、Electron 與 Python 會透過專案中繼資料辨識；實際程式碼字串掃描與執行期語系覆蓋仍需各自 Adapter。

## GitHub Repository

本機核心 Repository 路徑為 `workspace/ai-localization-factory`。目前 GitHub 連線能讀取 Repository、分支及檔案，但沒有建立 Repository 的操作；同名公開 Repository `Eugene-Brodskiy/ai-localization-factory` 不屬於使用者且無推送權限。請勿把本專案推送至該 Repository。

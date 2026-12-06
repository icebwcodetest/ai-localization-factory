# Hermes WebUI 繁中覆蓋驗證

日期：2026-12-06

## 驗證範圍

- 上游：`nesquena/hermes-webui` 的 `master`，GitHub 檔案版本 `5744af53cf1fc20938ff4e49502aaf63968f5880`。
- 既有覆蓋：`hermes-agent-zh-hant/localization/補丁/WebUI靜態語系.patch`。
- 本機 Hermes WebUI 工作目錄仍有使用者未提交修改；本次沒有修改、重設或更新該目錄，也沒有 Clone 上游。

## 結果

- 將補丁中的 284 個鍵與 GitHub 上游目前 `static/i18n.js` 的 `zh-Hant` 區段逐筆比對：284 個完全吻合，沒有缺鍵、舊原文不符或新增鍵衝突。
- Hermes 語系專案 Python 測試：18 項通過；WebUI 語系檢查 Node 測試：3 項通過。
- Hermes WebUI 本機繁中語系優先順序測試：8 項通過；動態語系覆蓋測試：4 項通過。
- 未重新編譯 Hermes WebUI，未安裝 App 依賴，也未呼叫付費翻譯服務。

## 限制

這些檢查證明既有靜態覆蓋補丁可套用於目前上游版本，且既有局部測試通過；不代表 WebUI 每一個使用者可見字串都已完成臺灣繁體中文翻譯。Hermes 語系 Repository 目前仍有使用者未提交變更，本次保留原狀。

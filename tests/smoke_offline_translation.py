from ai_localization_factory.adapters.base import ExtractedMessage
from ai_localization_factory.providers.offline_mt import OfflineOpusMTProvider

message = ExtractedMessage(key="smoke", source="Open settings to configure your account.", location="smoke.json")
translated = OfflineOpusMTProvider().translate([message], target_locale="zh-TW", terminology={})
value = translated.get(message.key, "")
repeated_run = any(character * 4 in value for character in set(value))
if (
    not value
    or not any("\u4e00" <= character <= "\u9fff" for character in value)
    or "cmn_Hans" in value
    or repeated_run
    or len(value) > len(message.source) * 5
):
    raise SystemExit("離線翻譯輸出未通過基本可讀性檢查：" + repr(value))
print("離線模型推論成功：" + value)

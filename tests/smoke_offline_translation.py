from ai_localization_factory.adapters.base import ExtractedMessage
from ai_localization_factory.providers.offline_mt import OfflineOpusMTProvider

message = ExtractedMessage(key="smoke", source="Open settings to configure your account.", location="smoke.json")
translated = OfflineOpusMTProvider().translate([message], target_locale="zh-TW", terminology={})
value = translated.get(message.key, "")
if not value or not any("\u4e00" <= character <= "\u9fff" for character in value):
    raise SystemExit("離線翻譯模型未產生繁體中文輸出")
print("離線模型推論成功：" + value)

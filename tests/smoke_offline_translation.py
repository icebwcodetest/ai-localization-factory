from ai_localization_factory.adapters.base import ExtractedMessage
from ai_localization_factory.providers.offline_mt import OfflineOpusMTProvider

message = ExtractedMessage(key="smoke", source="Open settings to configure your account.", location="smoke.json")
translated = OfflineOpusMTProvider().translate([message], target_locale="zh-TW", terminology={})
value = translated.get(message.key, "")
if not value or not any("\u4e00" <= character <= "\u9fff" for character in value):
    raise SystemExit("離線模型沒有提供可讀繁體中文譯文")
if "cmn_Hans" in value or len(value) > max(24, len(message.source) * 4):
    raise SystemExit("離線模型輸出未通過品質檢查：" + repr(value))
print("離線模型推論成功：" + value)

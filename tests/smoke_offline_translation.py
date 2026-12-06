from ai_localization_factory.providers.offline_mt import OfflineOpusMTProvider

provider = OfflineOpusMTProvider()
translator, source, target, opencc = provider._load_runtime()
text = "Open settings to configure your account."
source_prefix = source.encode(">>cmn_Hans<< " + text, out_type=str)
source_plain = source.encode(text, out_type=str)
target_prefix = source.encode(">>cmn_Hans<<", out_type=str)
for name, inputs, kwargs in [
    ("來源前綴", [source_prefix], {}),
    ("不加前綴", [source_plain], {}),
    ("目標前綴", [source_plain], {"target_prefix": [target_prefix]}),
]:
    result = translator.translate_batch(
        inputs, beam_size=3, max_decoding_length=96, no_repeat_ngram_size=3,
        repetition_penalty=1.15, **kwargs
    )[0].hypotheses[0]
    print(name + "：" + opencc.convert(target.decode(result)))

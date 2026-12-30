from pathlib import Path
import copy
import hashlib
import json
import sys
import tempfile
from unittest.mock import patch

CORE = Path('D:/天涯明月刀/analysis/codex_takeover')
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(CORE))
import weather_skill_text_compile as text
from static.mall.fashion_resources import parse_skill_logical_source as original

source_path = CORE / 'weather_skill_text_compile.py'
sha_before = hashlib.sha256(source_path.read_bytes()).hexdigest()
document = json.loads(text.DESCRIPTIONS.read_bytes())
spec = text.configuration()
processor = text.processor_source()
prefix = ';{const r=globalThis.__offlineLuaSourceProcessors.register('
suffix = ');if(!r.ok)throw Error("天地世相说明源注册失败:"+JSON.stringify(r));}\n'
assert processor.startswith(prefix) and processor.endswith(suffix)
assert json.loads(processor[len(prefix):-len(suffix)]) == spec
assert hashlib.sha256(bytes(spec['replacement'])).hexdigest() == spec['replacement_sha256']
observations = []
with tempfile.TemporaryDirectory(dir=OUT) as temp:
    descriptions = Path(temp) / 'descriptions.json'
    cases = [
        ('changed_source_sha', lambda d: d['sources'][0].update(sha256='0' * 64), '来源已改变'),
        ('changed_record_offset', lambda d: d['rows'][0]['source_record'].update(offset=0), '客户端原文不一致'),
        ('changed_record_sha', lambda d: d['rows'][0]['source_record'].update(sha256='0' * 64), '客户端原文不一致'),
        ('changed_field_offset', lambda d: d['rows'][0]['source_fields']['tips'].update(offset=0), '客户端原文不一致'),
        ('changed_field_name', lambda d: d['rows'][0]['source_fields']['name'].update(field='m_kTipsFunction'), '客户端原文不一致'),
        ('changed_name', lambda d: d['rows'][0].update(name='非原技能名'), '客户端原文不一致'),
        ('changed_tips', lambda d: d['rows'][0].update(tips='非原正文'), '客户端原文不一致'),
        ('changed_decorative', lambda d: d['rows'][0].update(decorative='非原装饰文案'), '客户端原文不一致'),
        ('missing_skill', lambda d: d['rows'].pop(), '原六技能说明不完整'),
    ]
    for name, mutate, expected in cases:
        changed = copy.deepcopy(document)
        mutate(changed)
        descriptions.write_text(json.dumps(changed, ensure_ascii=False), encoding='utf8')
        with patch.object(text, 'DESCRIPTIONS', descriptions):
            try:
                text.texts()
            except ValueError as error:
                assert expected in str(error), str(error)
                observations.append(dict(case=name, rejected=True, error=str(error)))
            else:
                raise AssertionError(name + ' was accepted')
    corrupted_source = Path(temp) / 'corrupted.bin'
    raw = bytearray(original.SOURCE.read_bytes())
    raw[-1] ^= 1
    corrupted_source.write_bytes(raw)
    with patch.object(original, 'SOURCE', corrupted_source):
        try:
            text.texts()
        except ValueError as error:
            assert '原 SkillLogical Fashion 载体已改变' in str(error)
            observations.append(dict(case='changed_binary_source', rejected=True, error=str(error)))
        else:
            raise AssertionError('changed binary source was accepted')

output = text.texts()
for row in document['rows']:
    from fashion_weather_skills import description_rules
    expected = '\n' + row['decorative'] + '\n\n本地使用说明：' + description_rules(row['id'])
    assert output[row['id']]['name'] == row['name']
    assert output[row['id']]['tips'].split('###') == [part + expected for part in row['tips'].split('###')]
sha_after = hashlib.sha256(source_path.read_bytes()).hexdigest()
assert sha_before == sha_after
result = dict(
    source_path=str(source_path), source_sha256=sha_after,
    source_unchanged_during_check=True,
    positive=dict(configuration=True, processor_source=True,
                  six_original_texts_and_real_rules=True,
                  source_count=len(document['sources']),
                  skill_ids=sorted(output),
                  original_bytes=len(spec['original']),
                  replacement_bytes=len(spec['replacement']),
                  replacement_sha256=spec['replacement_sha256']),
    negative=observations,
)
(OUT / 'verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
print(json.dumps(result, ensure_ascii=False, indent=2))

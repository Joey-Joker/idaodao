from pathlib import Path
import json,collections
p=Path('analysis/codex_takeover/static/cultivation/runtime_20261031_000943/events.jsonl');rows=[]
for s in p.open(encoding='utf8'):
 r=json.loads(s).get('payload',{})
 if r.get('kind')=='jingwei_item_rows':rows.extend(r['rows'])
 elif r.get('kind','').startswith('jingwei_'):print(r)
print('rows',len(rows))
for r in rows[:2]:print(json.dumps(r,ensure_ascii=False))
print('controls',collections.Counter((r['condition'],r['other_effect'],r['other_batch_effect'],r['client_effect'],r['use_num'],r['extra_type'],r['extra_param']) for r in rows))
Path('analysis/codex_takeover/static/ling_jingwei/item_rows.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')

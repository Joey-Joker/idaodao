import json
from pathlib import Path
p=Path('analysis/codex_takeover/static/feature_resources/runtime_20261029_082614/items.jsonl')
for line in p.open(encoding='utf8'):
 r=json.loads(line);r=r.get('payload',r)
 if r.get('id')==45000101:print(json.dumps(r,ensure_ascii=False))
 for key,val in r.items():
  if type(val)==list:
   for v in val:
    if type(v)==dict and v.get('id')==45000101:print(key,json.dumps(v,ensure_ascii=False))

from pathlib import Path
import json,re
p=Path('analysis/codex_takeover/static/ling_jingwei/build_catalog.py');s=p.read_text(encoding='utf8').replace("('Effect' in key or 'AttrId' in key)","('effect' in key.lower() or 'attrid' in key.lower())");p.write_text(s,encoding='utf8')
p=p.parent/'catalog.json';d=json.loads(p.read_text(encoding='utf8'));refs=set()
for table in d['tables'].values():
 for row in table:
  for key,value in row.items():
   if type(value) is str and ('effect' in key.lower() or 'attrid' in key.lower()) and re.fullmatch(r'[0-9;]+',value):refs.update(int(x) for x in value.split(';') if int(x))
(p.parent/'effect_ids.json').write_text(json.dumps(sorted(refs),indent=2),encoding='utf8')
print(len(refs))

"""Prepare a bounded pure-read probe for exact learned/branch behavior IDs."""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
profiles=json.loads((HERE/'career_runtime_profiles.json').read_text(encoding='utf-8'))['profiles']
targets=[]
for cid,p in profiles.items():
    rows={r['id']:r for r in p['resources']['rows']}
    for sid in sorted(set(p['skills'])|set(p['branches'].values())):
        r=rows.get(sid,{})
        if not r.get('behaviorID'):continue
        targets.append({'career':int(cid),'skill':sid,'behavior':r['behaviorID'],'selection':r.get('selection',{})})
(HERE/'rush_probe_targets.json').write_text(json.dumps(targets,ensure_ascii=False,indent=2),encoding='utf-8')
template=(HERE/'read_career_rush.template.js').read_text(encoding='utf-8')
(HERE/'read_career_rush.js').write_text(template.replace('__TARGETS__',json.dumps(targets,separators=(',',':'))),encoding='utf-8')
print('skills',len(targets),'unique behaviors',len({t['behavior'] for t in targets}))

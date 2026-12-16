from pathlib import Path
import json,re
p=Path(__file__).resolve().parent
profiles=json.loads((p/'career_runtime_profiles.json').read_text())['profiles']['1']
ids=[16105001,16105101,16105201,16105301]
rows={r['id']:r for r in profiles['resources']['rows']}
targets=[{'career':1,'skill':sid,'behavior':rows[sid]['behaviorID'],'selection':rows[sid]['selection']} for sid in ids]
s=(p/'read_all_career_motion.js').read_text()
s=re.sub(r'const targets=.*?;\ntry',lambda m:'const targets='+json.dumps(targets)+';\ntry',s,count=1,flags=re.S)
s=s.replace("kind:'career_motion_behavior'","kind:'taibai_first_motion_behavior'").replace("kind:'career_motion_scan_done'","kind:'taibai_first_motion_done'")
(p/'read_taibai_first_motion.js').write_text(s,encoding='utf-8')
# Produce a fixed-snapshot audit separate from any shared profile or core.
src=p.parent/'feature_resources/runtime_20261029_162012/items.jsonl'
row=next(j['payload'] for l in src.read_text().splitlines() if (j:=json.loads(l)).get('payload',{}).get('skill')==16105001)
events=[e for e in row['events'] if e['type']==3]
g=row['defaultCases'][0]['groups'][0]
active=[e for e in events if abs(e['length'])>=0.001]
assert {e['pointer'] for e in active}==set(g['members'])
assert abs(sum(e['length'] for e in active)-g['length'])<0.0001
out={'source':str(src),'skill':16105001,'behavior':161051,'native_group':g,'native_zero_threshold':0.001,'members_match_after_native_zero_filter':True,'signed_float64_sum':sum(e['length'] for e in active),'native_float32_sum':g['length'],'segments':events,'aliases':targets,'warnings':['Negative segment signature8 is intentional and retained.','Only 16105001 and16105101 share behavior161051; 16105201/16105301 await their own resource audit.','Actual live cast flow must come from current session capture.']}
(p/'taibai_first_motion_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print('active',len(active),'total',len(events),'net',g['length'])

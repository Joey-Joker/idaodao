import json,struct,pathlib
root=pathlib.Path('analysis/codex_takeover/static')
rows=[json.loads(x).get('payload',{}) for x in (root/'feature_resources/runtime_20261029_153927/items.jsonl').read_text().splitlines()]
f=lambda w:struct.unpack('<f',struct.pack('<I',w))[0]
out=[]
for r in rows:
 if r.get('kind')!='wudu_motion_behavior':continue
 ev=[]
 for e in r['events']:
  if e['group']!='attacker' or e['usage']!=1 or e['caseType']!=0 or e['strikeType']!=0:continue
  q={k:v for k,v in e.items() if k not in ['words','vtableVA']}
  if e['type']==3:q.update(resource='stMoveBehavior',length=f(e['words'][5]))
  if e['type']==5:
   w=e['words'];q.update(resource='stCurveBehavior',length=f(w[5]),height=f(w[6]),weaken_scale=f(w[7]),dynamic_curve=w[8]&255,last_dynamic_curve=(w[8]>>8)&255,scale_ratio=f(w[9]))
  ev.append(q)
 out.append({'skill':r['skill'],'behavior':r['behavior'],'direction':r['direction'],'directionOffset':r['directionOffset'],'default_attacker_events':ev,'signed_movement_total':sum(e.get('length',0) for e in ev)})
(root/'careers/wudu_motion_audit.json').write_text(json.dumps({'source':'runtime_20261029_153927/items.jsonl','reflection':'curve_reflection.txt','skills':out},ensure_ascii=False,indent=2),encoding='utf-8')
for x in out:print(x['skill'],x['signed_movement_total'],[(e.get('length'),e.get('height'),e.get('dynamic_curve'),e.get('scale_ratio')) for e in x['default_attacker_events'] if e['type']==5])

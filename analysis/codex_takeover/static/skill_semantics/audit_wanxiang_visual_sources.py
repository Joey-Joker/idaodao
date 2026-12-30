"""Bounded saved-source audit,not permission to issue unknown skill visuals."""
from pathlib import Path
import json,hashlib,sys,contextlib,io
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from native_knack_semantics import resources
from native_entry_skills import EntrySkills
from career_profiles import load_profiles

def sha(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def build():
 prefix=ROOT/'static/feature_resources/runtime_20261029_082307/skills.json';wanted={11160301,11160302,11160303,11160307,11160308,11160309,11160410,11160411,11160412}
 captured={r['id']:r for r in json.loads(prefix.read_bytes())['rows']if r['id']in wanted}
 e=EntrySkills(1,load_profiles(130)[13],lambda:100.);full=[]
 for sid in sorted(wanted|{11160401,11160403,11160406,11160404}):
  if sid not in e.rows:full.append(dict(skill=sid,full_row_available=False));continue
  r=e.row(sid);full.append(dict(skill=sid,full_row_available=True,behavior=r['behaviorID'],children=r.get('subSkills',{}).get('values',()),row_sha256=sha(r)))
 knobs=[];data=resources()
 for group in(11413200,11413201,11413202,11413203,11413204,11413301,11415100):
  d=data['catalog']['definitions'][str(group)];t=data['tails'][str(group)]
  knobs.append(dict(physical=group,fields=d['fields'],level_groups=d['level_group_ids'],tip_groups=d['level_group_tip_ids'],
   definition_sha256=sha(d),tail_sha256=sha(t),functions=t['functions']))
 # Saved code only,not reading a process or dereferencing historical pointers.
 sys.path.insert(0,str(ROOT/'static'));import current_listen_static as n
 out=io.StringIO()
 with contextlib.redirect_stdout(out):
  for label,va,size in(('ReplaceSkill class and size',0x4a43c21,0x90),('src/dest/input fields',0x4a43fa0,0x230),('FullSkill behavior field',0x49eed10,0xe0)):
   print(label);n.dis(va,size)
 native=ROOT/'static/skill_semantics/wanxiang_visual_native_fields.txt';native.write_text(out.getvalue(),encoding='utf8')
 return dict(schema='Wanxiang-original-visual-and-input-source-boundary-v1',client_started=False,native_calls=False,
  original_prefix_file=str(prefix.relative_to(ROOT)),original_prefix_sha256=hashlib.sha256(prefix.read_bytes()).hexdigest(),
  prefix_rows=[dict(skill=sid,bytes=128,words24_29=r['words'][24:29],row_sha256=sha(r),historical_definition_pointer_not_memory=r['definition'])for sid,r in sorted(captured.items())],
  full_rows=full,original_physical_bindings=knobs,native_fields=dict(path=str(native.relative_to(ROOT)),sha256=hashlib.sha256(native.read_bytes()).hexdigest()),
  exact_findings=[
   'Original stReplaceSkillBehavior has srcSkillId,destSkillId,refreshInput fields. Generic class presence is not a Luo instance.',
   'Physical11413200 targets11160303;11413201 root11160301 and11413202 numeric11160308 both point tooltip11160307.11160307 is a source-qualified UI-entry candidate,not a proved receivedC2S or learned permission.',
   'Physical11413301 is a DIFFERENT Pojun form and its original ChangeSkillBehavior11160308 is a behavior key,not permission to issue skill11160308 for Wuqu.',
   'QianQisha physical11415100 binds original skill10/11/12. Their retained positive five words do not include FullSkill behaviorID+0x1A0,selection/subSkill/Precast/Logic tails.',
   'Existing true issued Qian03/06/04 have actual original behaviors03/06/04. Current projection preserves them;it cannot be called proof of nativeQisha10/11/12 visuals.',
   'Knack original Wuqu icon Icon_Skill_WX_TuJin_2 is directly bound to option63302;it is not proved to be dedicated Luo skill07 icon.',
   'Retained mixed stream source-decoder schemas prove recorded deco links,not an arbitrary FullSkill parser. stReplaceSkillBehavior/ReplaceSkillTemplate literal row bodies were not present in the bounded literal search.',
  ],
  not_recovered=['Specific original Luo Buff/replace behavior instance with src/dest/InputRefresh','Luo skill07 FullSkill behavior+selection+callback closure and exact native icon','Actual original request07 versus root01 callback relation','Qian10/11/12 original FullSkill behavior/strike schedule/callback closures'],
  decision='Do not hidden-learn/issue07,08,10,11,12 or substitute Pojun11160308 behavior into Wuqu. Keep explicit LOCAL numeric/same-root fallback labels until missing original constructor/instance/FullSkill source is recovered.')

if __name__=='__main__':
 p=ROOT/'static/skill_semantics/wanxiang_original_visual_source_audit.json';p.write_text(json.dumps(build(),ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(hashlib.sha256(p.read_bytes()).hexdigest())

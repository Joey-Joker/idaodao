"""Saved-only geometry coverage; base roots and each of252 selected forms."""
from collections import Counter
from datetime import datetime
import copy, hashlib, json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from career_profiles import load_profiles
from native_career_enhancements import enhance_profile
from native_entry_skills import EntrySkills
from native_knack_effects import expand_groups
import native_career_area_owner as area
import native_career_sequence as sequence

def inspect(e,base=None):
 result=[]
 for item in sequence.audit_rows(e):
  root,sid=item['root'],item['skill']
  try:
   row=sequence._source_stage(e,root,sid);g=area.geometry(row)
   data=dict(root=root,skill=sid,status=g['shape'],complete_raw=g['complete_raw'],
    source_kind=g['source_kind'],range=g['range'],scalar_max=g['scalar_max'],
    model=g['modelType'],method=g['method'],source_raw_sha256=g['source_raw_sha256'])
   for k in('width','angle','height','distanceOffset','direction'):
    if k in g:data[k]=g[k]
  except ValueError as exc:data=dict(root=root,skill=sid,status='deferred',reason=str(exc))
  if base is None or data!=base.get((root,sid)):result.append(data)
 return result

def main():
 profiles=load_profiles(130);inventory=json.loads((ROOT/'static/skill_semantics/career_contract_inventory.json').read_bytes())
 careers=[];allcounts=Counter();form_count=0
 for c in inventory['careers']:
  career=c['career_id'];p=copy.deepcopy(profiles[career]);p['_description_semantics_enabled']=True
  base=inspect(EntrySkills(99,enhance_profile(p),lambda:100.));index={(r['root'],r['skill']):r for r in base}
  forms=[]
  for option in c['all_knack_options']:
   gid=option['decorator_group_id'];selected=copy.deepcopy(p)
   selected.update(_knack_deco_groups=[gid],deco_ids=expand_groups([gid]))
   changes=inspect(EntrySkills(99,enhance_profile(selected),lambda:100.),index)
   forms.append(dict(group=gid,name=option['name'],target_skill_groups=option['target_skill_groups'],
    changed_rows=changes,unchanged_geometry=len(base)-len(changes)))
   form_count+=1
  counts=Counter(r['status']for r in base);allcounts.update(counts)
  careers.append(dict(career=career,name=c['name'],root_count=len({r['root']for r in base}),
   counts=dict(counts),base=base,selected_forms=forms))
  print(json.dumps(dict(career=career,rows=len(base),counts=dict(counts),forms=len(forms)),ensure_ascii=False),flush=True)
 paths=['native_career_area_owner.py','native_career_sequence.py','native_career_target_registry.py',
  'static/careers/career_skill_profiles.json','static/careers/career_runtime_profiles.json',
  'static/world_mobs/targeting_resources.json','static/protocol/skill_resource_reflection_full.txt']
 out=dict(schema='career-issued-area-saved-coverage-v1',created=datetime.now().astimezone().isoformat(),policy=area.POLICY,
  process_access=False,real_store_writes=False,counts=dict(allcounts),selected_forms=form_count,
  sources={s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest()for s in paths},careers=careers,
  limits=['Base and each individually selected option inspected; multi-slot combinations still require runtime qualified-source checks.',
   'Geometry targets alone grant no damage, control, buff, heal, group permission or resource effect.',
   'Prefix-selected-only is a visible degraded fallback, not completed original area reconstruction.',
   'Deferred cooperator/refPoint/method/model/identity/angle rows require their own actual owner.',
   'Collision, SD_SELF=request facing, angle degrees, height0/3D envelope are explicitly local.'])
 path=Path(__file__).with_name('career_area_geometry_audit.json');path.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps(dict(path=str(path),counts=dict(allcounts),selected_forms=form_count),ensure_ascii=False),flush=True)

if __name__=='__main__':main()

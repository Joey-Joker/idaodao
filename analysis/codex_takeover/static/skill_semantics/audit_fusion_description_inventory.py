"""补充155级文心交融原文清单及真武实际入口观测，不把动画视为效果。"""
from pathlib import Path
import copy,datetime,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];HERE=Path(__file__).parent;sys.path.insert(0,str(ROOT))
import native_fusion as fusion
from native_career_mechanic_dispatch import module
from career_profiles import load_profiles
from static.combat import audit_normal_skill_routes as audit
FILES=['static/learning/fusion_catalog.json','static/learning/WenxinSpellMergeTable_rows.json',
 'static/skills/description_lua_audit.json','native_fusion.py','native_career_cast_bridge.py',
 'static/skill_semantics/audit_fusion_description_inventory.py']

def main():
 texts={r['id']:r for r in json.loads((ROOT/FILES[2]).read_bytes())['rows']};rows=[]
 for r in fusion.catalog()['rows']:
  t=texts[r['target']]
  rows.append(dict(serial=r['serial'],career=r['career'],skill_id=r['target'],name=t['name'],
   source_skills=r['source_skills'],required_level=r['required_level'],description=t['detailed'],source=FILES[2],
   cast_plan=r['cast_plan'],description_adapter_supported=r['target']in module(r['career']).ROOTS,
   status='awaiting_effect_audit',client_validated=False))
 audit.fixture.RuntimeTests.setUpClass();profiles=load_profiles(200);observations=[]
 saves={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}
 for row in rows:
  if row['career']!=0:continue
  q=fusion.quote(dict(actor_id=281475032260659,career=0,level=200),profiles[0],{},dict(action='merge',serial=row['serial'],op=0))
  f=audit.RouteCase(q['prepared_profile'])
  try:
   e=f.skills.entry_skills
   for pool in (3,9,10):f.effect.powers[pool]=(0,f.effect.powers[pool][1])
   before=copy.deepcopy(f.effect.powers);hp=f.r.boss['hp'];f.route(row['skill_id'],8300+row['serial']);f.drain()
   for _ in range(50):f.clock.advance(.1);f.r.accepted(f.skills.poll_replies())
   obs=dict(serial=row['serial'],skill_id=row['skill_id'],active_profile=e.profile['_fusion'],
    entry=e.data['entries'].get(row['skill_id']),last_entry_result=copy.deepcopy(e.last_result),
    before_powers=before,after_powers=copy.deepcopy(f.effect.powers),npc_hp_before=hp,npc_hp_after=f.r.boss['hp'],
    actual_damage_events=[v for k,v in f.events if k=='dungeon_player_hit'],events=f.events,
    description_statuses=copy.deepcopy((e.state or{}).get('career_semantics',{})),
    temporary_store=True,client_validated=False)
   observations.append(obs)
   print(json.dumps(dict(skill=row['skill_id'],powers_changed=before!=f.effect.powers,
    hits=len(obs['actual_damage_events']),entry_present=obs['entry']is not None),ensure_ascii=False))
  finally:f.close()
 if saves!={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in ROOT.glob('role_inventory_*.mall.json')}:raise ValueError('真实角色存档改变')
 out=dict(schema='fusion-description-audit-inventory-v1',created_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
  scope='208基础技能之外28个当前155级文心交融变体；原文与取得映射已确认，尚未完成逐效果修复',count=len(rows),rows=rows,
  zhenwu_initial_production_observations=observations,source_sha256={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest()for p in FILES},
  real_character_unchanged=True,goal_complete=False)
 (HERE/'fusion_description_inventory_20261108.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print('融合变体',len(rows),'已接描述适配器',sum(r['description_adapter_supported']for r in rows))

if __name__=='__main__':main()

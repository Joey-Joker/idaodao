"""Bounded read-only source/census/production-test audit;never enables wire gate."""
from pathlib import Path
import ast,hashlib,json
HERE=Path(__file__).resolve().parents[2];OUT=HERE/'static/skill_semantics'
RULES=OUT/'description_override_evidence.json'
MODULES={3:'native_gaibang_mechanics.py',8:'native_shendao_mechanics.py',10:'native_conglong_mechanics.py',12:'native_changsheng_mechanics.py'}
REQUIREMENTS={
 'gaibang.pishan_qisha_current':'Actual primary crit+50points and whole-skill self superarmor,normal/failed Store/expiry;old NPC/fulltech80percent excluded',
 'gaibang.lixian_pojun_current':'Both actual input stages drinking eligibility plus non-controlled actual CD-15sec;controlled branch negative',
 'shendao.yingji_wuqu_current':'Actual following DUAN hold reduction after Yingji;GCD retained;request emission alone insufficient',
 'shendao.yingji_qisha_current':'Real quote exactly+25percent across actual target types;old NPC50percent not doubled',
 'shendao.yingji_pojun_current':'Positive actual hit reduces seeded Kuang cooldown once;miss/multi-stage/IO negatives',
 'shendao.xiao_qisha_current':'Real following attack crit100percent once after XIAO;expiry/IO/source isolation',
 'shendao.kuang_qisha_current':'Actual300ms charge/shortened three body schedule plus exactlyx3 vs actual owned superarmor target;collateral separate',
 'restore_original_field:19113202:68':'Original physical target group19108101 actual charge DEFAULT PreCast ChangeSkillBehavior(19108401,ST_DEFAULT),single event59;not body19108201 or all stages',
 'shendao.tianjiang_qisha_current':'Actual immediate counter branch damage and no parry stance;learned source/IO/root retained',
 'shendao.zhuo_wuqu_current':'Actual all supported negative-status clear,normal50resource cost retained;unsupported status explicit',
 'shendao.zhuo_qisha_current':'Actual one-member SoloTeam/self critdamage+10percent lease30sec,expiry/IO;old freecost/CD13/no-blind/x4 excluded',
 'shendao.canghai_qisha_current':'Only real three-stack flaw nonplayer target gets20percent during actual stance;0..2/player/expiry negatives',
 'shendao.canghai_pojun_current':'Actual stance retained;Fenghuo multi-hit exact target pull plus speed/attack/defense scaling;no old90sec/no-stance fallback',
 'conglong.pulao_wuqu_current':'Actual exactly-one target damage+30percent;multi-target negative;no oldCD-3sec',
 'changsheng.core_wuqu_current':'Actual fengyi61..100 CD reduction reaching10sec;threshold60 negative;existing original charge once',
 'changsheng.core_qisha_current':'Actual stance exactly15sec independent Fengyi,normal-state NPC+30percent and player negative;old damage/CD/skip effects excluded',
 'changsheng.escape_wuqu_current':'Actual nearby enemies airborne/immunity checks plus self Dingli-break clear;oldarmor/fengyi not added',
 'changsheng.blood_wuqu_current':'Actual nonplayer large multiplier,player negative;old second-stage disorder excluded',
 'changsheng.blood_qisha_current':'Actual second-stage true-qi-disorder4sec restricts lightness,expiry/IO;current text label mismatch preserved;old CD/combo/x3 excluded',
 'changsheng.burst_qisha_current':'Actual nonplayer x2,player negative;old+170percent not stacked',
 'changsheng.right_wuqu_current':'Actual Dingli x1.3,HP unchanged;oldx1.5 excluded',
 'changsheng.high_qisha_current':'Actual whole owned channel nonplayer x1.5,player negative;oldx2 excluded'}

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def mentions(path,group):
 text=path.read_text('utf8');lines=text.splitlines();tree=ast.parse(text);found=[]
 for n in ast.walk(tree):
  if isinstance(n,ast.FunctionDef):
   hits=[i for i in range(n.lineno-1,n.end_lineno)if str(group)in lines[i]]
   if hits:found.append(dict(function=n.name,lines=[i+1 for i in hits]))
 return found
def build():
 rules=json.loads(RULES.read_text('utf8'))['rules'];census=[];census_sources=[]
 test_functions=[]
 for p in sorted(OUT.glob('test_*.py')):
  text=p.read_text('utf8');lines=text.splitlines();tree=ast.parse(text)
  for n in ast.walk(tree):
   if isinstance(n,ast.FunctionDef)and n.name.startswith('test_'):
    test_functions.append((p,n.name,'\n'.join(lines[n.lineno-1:n.end_lineno])))
 for name in('description_forms_cold_0-1-2-3.json','description_forms_cold_8-9-10-11-12-13.json'):
  p=OUT/name;data=json.loads(p.read_text('utf8'));census.extend(data['rows']);census_sources.append(dict(path=str(p.relative_to(HERE)),sha256=digest(p),boundary='Actual saved cold route only;does not assert conditional gameplay contract'))
 owners=[]
 for owner in sorted({o for r in rules for o in r['required_owners']}):
  rows=[r for r in rules if owner in r['required_owners']];r=rows[0];module=HERE/MODULES[r['career']]
  tests=[]
  for p,name,s in test_functions:
   if str(r['group_id'])in s:
    tests.append(dict(path=str(p.relative_to(HERE)),test=name,boundary='Source reference only;pure/request/stage existence is not a completed production assertion'))
  cold=[dict(group=q['group'],root=q['root'],state=q['state'],paid_cast=q.get('paid_cast'),hp_loss=q.get('hp_loss'),
    unexecuted=[a for a in q.get('unexecuted',[])if a.get('kind')not in('resource_owner_claim','contract_source_difference','source_difference','delegate_sequence')],
    phase_exceptions=q.get('phase_exceptions',[]))for q in census if q.get('group')==r['group_id']and q['root']==r['root']]
  owners.append(dict(owner=owner,career=r['career'],root=r['root'],group=r['group_id'],physical_rows=[x['row_id']for x in rows],
   required_production_assertions=REQUIREMENTS[owner],module=str(module.relative_to(HERE)),module_sha256=digest(module),pure_source_locations=mentions(module,r['group_id']),test_references=tests,cold_route=cold,
   closure='verified_exact_original_charge_default59_and_io'if owner=='restore_original_field:19113202:68'else'pending_exact_production_contract_assertions',
   replacement_or_collateral_proven=owner=='restore_original_field:19113202:68',ready_for_whole_physical_wire_removal=False,
   no_claim='Shared callback dispatch and accepted positive damage do not prove all current and collateral fields'))
 return dict(schema='description-physical-wire-closure-source-audit-v1',publication_enabled=False,client_started=False,source_evidence_sha256=digest(RULES),rules=len(rules),groups=len({r['group_id']for r in rules}),owners=owners,census_sources=census_sources,
  physical_send_boundaries=[dict(path='career_session.py',function='sync_shenbing_profile',codec='deco_protocol.build_deco_sync(actor,profile.deco_ids)',when='Knack/meridian/shenbing/resource profile replacement'),dict(path='career_session.py',function='decorate',codec='deco_protocol.build_deco_sync(actor,profile.deco_ids)',when='login320 decoration'),dict(path='gm_online_level.py',function='_apply',codec='deco_protocol.build_deco_sync(actor,profile.deco_ids)',when='GM actual committed level rebuild')],
  ui_boundaries=dict(paths=['native_knack.initial','native_knack.quote/info/notifications','native_skill_tooltip_config','knack_protocol.info'],policy='Do not filter INFO1966 pages,knack_ids or group-tail IDs;original native366e040 copies cache and2cb9970 tail consumer builds tooltips;physical active union is separate1B8',source='static/skills/knack_protocol_native_1031.txt'),
  proposed_hooks=['Only physical1B8 send sites use native_career_description_wire.ids_for_sync(profile),currently returns identical original IDs while gate held','Never assign filtered candidate into profile.deco_ids or _knack_deco_groups;server quote/selection/UI state remain canonical','No caller-supplied implemented_owners set;publication requires exact per-owner/collateral production closure,not all names copied from required_owners'],
  common_runtime_paths=['native_career_cast_bridge.prepare→Builder.add(cast)→actual original Cast Store','native_career_phase_bridge.prepare/resolved_hit→before_damage/hit→damage modifiers and ActionOwner sameStore','native_career_tick_owner existing poll/Store→expiry/status effects','native_career_effects/cooldown/view/motion/target owners must materialize each generated action;an action string alone is unexecuted'])
if __name__=='__main__':
 x=build();p=OUT/'description_wire_closure_audit.json';p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(json.dumps(dict(rules=x['rules'],groups=x['groups'],owners=len(x['owners']),publication_enabled=False,sha256=digest(p))))

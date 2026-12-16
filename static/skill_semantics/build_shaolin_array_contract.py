"""Source-bound paid-field handoff,not original coefficient recovery."""
from pathlib import Path
import hashlib,json,ast,sys
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static/combat')]
import native_shaolin_array_owner as owner
from native_knack_effects import resources

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ref(p):return dict(path=str(p.relative_to(ROOT)).replace('\\','/'),sha256=digest(p))
def build():
 prefix=ROOT/'static/feature_resources/runtime_20261029_082307/skills.json';rows=json.loads(prefix.read_bytes())['rows']
 raw=[]
 for sid in(11001800,11001810,11001811,11001812,11001820,11001821,11001823):
  selected=[r for r in rows if r['id']==sid]
  if len(selected)!=1:raise ValueError('Unique retained ARRAY prefix required')
  r=selected[0];raw.append(dict(skill=sid,words24_29=r['words'][24:29],capture_row_sha256=hashlib.sha256(json.dumps(r,sort_keys=True,separators=(',',':')).encode()).hexdigest(),definition_pointer_is_not_fullskill_binary=True,parent_edge_proved=False))
 matrix=ROOT/'static/skill_semantics/shaolin_full_feature_matrix.json';m=json.loads(matrix.read_bytes());knacks=resources()
 # Matrix structure is kept as provenance;canonical current form text is
 # retained explicitly rather than relabelling the old field72 callbacks.
 descriptions=dict(root='释放法阵，免疫大部分伤害和控制效果，对法阵内的敌人持续造成伤害。',wuqu='无我无妄命中单体目标时击退对方',qisha='无我无妄对非玩家目标造成额外50%伤害',pojun='无我无妄法阵中敌人越多伤害越高')
 tests=ROOT/'static/skill_semantics/test_shaolin_array_owner.py';tree=ast.parse(tests.read_text('utf8'))
 names=[n.name for n in ast.walk(tree)if isinstance(n,ast.FunctionDef)and n.name.startswith('test_')]
 return dict(schema='actual-paid-shaolin-array-owner-v1',client_started=False,original_server_coefficients_recovered=False,
  source_module=ref(ROOT/'native_shaolin_array_owner.py'),policy=owner.POLICY,
  retained_original_sources=[ref(prefix),ref(matrix),ref(ROOT/'static/knack/deco_groups.json'),ref(ROOT/'static/combat/basic_attack_entry_resources.json'),ref(ROOT/'static/combat/basic_attack_input_groups.json'),ref(ROOT/'static/combat/basic_attack_damage_policy.json')],
  original_prefix_boundary=raw,missing_parent='11001800 captured zero/Logic0/no subSkills.11001810/20 prefixes also zero;nearby positive11/12/21/23 have no captured root edge.FullSkill callbacks unavailable;number similarity is not authorization.',
  descriptions=descriptions,
  current_forms=[dict(group=g,physical=knacks['groups'][str(g)],original_metadata=knacks['server_meta'][str(g)],physical_definitions=[knacks['definitions'][str(i)]for i in knacks['groups'][str(g)]])for g in(owner.WUQU,owner.QISHA,owner.POJUN)],
  local_values=dict(seconds=6,interval_seconds=1,max_pulses=6,radius_cm=500,base_multiplier=1,terminal_poll_tolerance_seconds=.25,no_backlog=True,
    coefficient='Only approved BASIC11001001 firstinput11001101 five numeric words;that BASIC was itself an explicitly approved local zero-damage template.Original ARRAY and original BASIC damage are NOT claimed recovered.',
    forbid='No selected donor Knack/scalar/callback/behavior/hidden learned child',qisha_npc_multiplier=1.5,pojun_add_per_extra_enemy=.1,pojun_cap_add=.5,wuqu_knockback_cm=300),
  lifecycle=dict(grant='Real CastCommit after existing Store+installed ActionOwner token;preserves original Cast dict identity and cannot quote until original charged/controller/generation completion',scope='actual role/map/scene/instance,profile fingerprint,session nonce,alive caster,source lifetime;later unrelated current casts do not reset existing field',
    tick='Existing Entry poll/Builder/ActionOwner only;single current bounded pulse,actual registered circle+target generation;no timer,backlog,new writer or resource fee',
    damage='Cloned original RNG+current target defense/HP/DP,source root stays learnedARRAY,exact sealed numeric key;original World/private death/reward one Store',
    wuqu='Only positive alive solo-target current tick adds exact deferred push;real four terrain points pending stops Store;fresh complete requote binds final ActionOwner;original HP/world installs before Move7/Stop;failed geometry remains unexecuted and preserves valid damage',
    failure='Store failure installs neither HP/RNG/budget nor motion;retry fresh-seals quote;source/profile/nonce/scope/HP/pose drift fails before Store;expired own unsent geometry discarded only by exact source event',
    original_preference='Recovered original positive root/Logic/child source disables this missing-source adapter'),
  tests=dict(source=ref(tests),actual_tests=names,execution=dict(tests=13,seconds=9.662,result='OK'),shared_tick_regression=dict(module='static.skill_semantics.test_career_tick_owner',tests=32,together_with_previous11=dict(tests=43,seconds=17.858,result='OK'),updated_positive_and_unpaid_negative_tests=['test_real_shaolin_paid_array_has_positive_quote_original_hp_and_one_store','test_shaolin_manual_namespace_without_paid_field_cannot_create_array_damage'])),
  remaining=['Original ARRAY coefficient/parent callback and native field actor/visual constructor are unrecovered;approved LOCAL same-existing-template arithmetic is explicit.',
   'Wuqu original native knockback animation is not restored;actual original Move7 ground path/server pose lifecycle is executable,arrival not claimed observed.',
   'Old original field72 physical form metadata is evidence only.Wuqu targets11013007 but tips11001800;no original opaque callback reinterpretation/reflection double-write or wire gate activation.',
   'Hostile player/PVP registry and real multienemy>2 positive production fixture are not claimed;Pojun finite cap unit boundary and real two-NPC multiplier are tested.',
   'Unified final client visual/input acceptance remains pending by human instruction.'])

if __name__=='__main__':
 p=ROOT/'static/skill_semantics/shaolin_array_owner_contract.json';p.write_text(json.dumps(build(),ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(digest(p))

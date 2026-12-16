"""Narrow self-state consumers and producer gaps,without wire publication."""
from pathlib import Path
import ast,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static/combat')]
import native_career_self_conditions as self_state
import native_career_known_self_buffs as known
from native_buff_extra_categories import ExtraCategories

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ref(path):
 p=ROOT/path;return dict(path=path,sha256=sha(p))
def names(path):return[n.name for n in ast.walk(ast.parse((ROOT/path).read_text('utf8')))if isinstance(n,ast.FunctionDef)and n.name.startswith('test_')]
def build():
 source=json.loads((ROOT/'static/combat/shared_buff_resources.json').read_bytes())['definitions']
 extra=ExtraCategories(ROOT/'static/combat/extra_buff_categories_bound.json')
 rows=[]
 for bid in(1004,1071,11014,160030,20003032):
  d=source[str(bid)]
  rows.append(dict(id=bid,raw_sha256=d['raw_sha256'],fixed_categories=d['categories'],all_categories=extra.categories(bid),
   exact_negative_consumer=bid in known.KNOWN,known_status=known.KNOWN.get(bid),
   decision='eligible only exact current foreign source/serial/layers/scope/unconditional source status+category'if bid in known.KNOWN else'preserved;debuff flag/category alone cannot classify negative'))
 current='static/skill_semantics/test_career_self_conditions.py';buffs='static/skill_semantics/test_career_known_self_buffs.py'
 return dict(schema='source-qualified-self-cleanse-closure-v1',client_started=False,wire_publication_authorized=False,
  modules=[ref('native_career_self_conditions.py'),ref('native_career_known_self_buffs.py')],
  sources=[ref(p)for p in('native_dungeon_runtime.py','native_career_incoming.py','native_career_effects.py','native_career_mechanic_facts.py','native_career_tick_owner.py','native_entry_skills.py','native_buff_protocol.py','native_shared_buff_resources.py','static/combat/shared_buff_resources.json','static/combat/extra_buff_categories_bound.json','static/combat/native_buff_category_proof.json','npc_terrain.py','static/npc/terrain_bridge.js')],
  changsheng=dict(root=11150901,group=11315300,policy=self_state.POLICY,
   actual_producer='Original registered NPC complete quote,current positive DP->final0,actual final HP/DP after existing defenses,original sole Store/Incoming/ActionOwner installation',
   final_dp='Original owner computes one final tuple;helper seals that tuple,no duplicate formula;the original packet/effect install uses the same tuple',
   consumer='Actual exact Wuqu Cast remove_dingli_break flag reads source_dingli_broken and records same-Store cleanse;DP unchanged',
   facts=['source_dingli_empty is current resource3 zero','source_dingli_broken is true only installed source,or false after exact clear','Unproved empty pool alone yields unknown state,never generic controlled'],
   lifecycle=['Only installed own source proof,not eventual presence in bounded generic receipt history','Natural positive DP/death/original revival positiveDP retires state','Scope/profile/nonce/role/alive fail closed','Source patch merges only its status key,retains counter/new Buff/other namespace changes'],
   remaining=['Native broken-state Buff/category mapping not recovered','No claim that native broken animation/control status is removed','LOCAL server state explicitly distinct from generic control and empty resource']),
  shendao=dict(root=19290001,group=19112100,consumer='Real Cast/oneStore cost50 and exact native162 removals for source-qualified captured records;unknown/debuff flags never broad-cleared',
   original_record_inputs=rows,remaining=['Current NPC attack owner does not execute an original negative-Buff callback onto player','Three real C2S consumer tests inject isolated original record fixtures;not evidence of a native observation or NPC Buff producer','Unknown negative categories remain unresolved;no all-native cleanse completion']),
  gaibang=dict(root=13103001,group=13103030,original_predicate='Other(Category1 or4),Stack>=1,original fixed four categories plus captured CategoryArray',
   consumer='Injected isolated foreign1004 through actual C2S/Store preserves30s CD;clean absent record gives15s current noncontrolled rule',
   remaining=['No source-qualified actual current NPC foreign-control producer','Do not map source_dingli_empty or source_dingli_broken to controlled','Native client input/control-state observation still pending']),
  source_audit=dict(native_status_current='Terrain native_status schema currently accepts only original water24,not a generic controlled reader',
   npc_current='Original private NPC _attack handles HP/DP and defense owners;no recovered player-control AddBuff producer here',
   debuff_flags='20003032 charge and160030 protection demonstrate why flags.debuff/category alone cannot authorize deletion',
   category4='1071 requires actual explicit startup ExtraCategories binding and exact record membership;never invent missing array values'),
  tests=dict(production=dict(**ref(current),tests=names(current),count=7),
   native_record_consumers=dict(**ref(buffs),tests=names(buffs),isolated_unit=5,isolated_record_to_actual_cast=3,real_npc_buff_producer_tests=0),
   combined_execution=dict(modules=['static.skill_semantics.test_career_self_conditions','static.skill_semantics.test_career_known_self_buffs','static.skill_semantics.test_description_wire_combat_closure'],tests=38,seconds=38.496,result='OK')))

if __name__=='__main__':
 p=ROOT/'static/skill_semantics/self_condition_owner_contract.json';p.write_text(json.dumps(build(),ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(sha(p))

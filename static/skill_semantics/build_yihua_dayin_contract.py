"""Cold source/effective-owner boundary;execution results set only after tests."""
from pathlib import Path
import ast,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import native_yihua_dayin_owner as owner

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ref(path):
 p=ROOT/path
 return dict(path=path,sha256=digest(p))

def build(*,execution=None):
 if execution is None:
  proof=ROOT/'static/skill_semantics/yihua_dayin_production_execution.json'
  if proof.exists():
   record=json.loads(proof.read_bytes())
   if all(digest(ROOT/k)==v for k,v in record['sources'].items()):execution=record
 inventory=json.loads((ROOT/'static/skill_semantics/career_contract_inventory.json').read_bytes())
 career=next(v for v in inventory['careers']if v['career_id']==9)
 text=json.loads((ROOT/'static/skills/description_lua_audit.json').read_bytes())
 root=next(v for v in text['rows']if v['id']==owner.ROOT)
 forms=[dict(knack=k['knack_id'],group=k['decorator_group_id'],name=k['name'],text=k['description_original'],physical=k['physical_decorator_ids'])
  for k in career['all_knack_options']if k['decorator_group_id']in(owner.WUQU,owner.QISHA,owner.POJUN)]
 from native_knack_semantics import resources
 defs=resources()['catalog']['definitions']
 numeric=owner.numeric()
 tests=ROOT/'static/skill_semantics/test_yihua_dayin_owner.py'
 names=[n.name for n in ast.walk(ast.parse(tests.read_text('utf8')))if isinstance(n,ast.FunctionDef)and n.name.startswith('test_')]
 return dict(schema='actual-delivered-yihua-dayin-periodic-owner-v1',client_started=False,shared_production_modified_by_this_subtask=False,
  publication_enabled_by_this_subtask=False,source_module=ref('native_yihua_dayin_owner.py'),policy=owner.POLICY,
  original_numeric=dict(capture=ref(owner.SOURCE),skill=owner.LEAF,row_sha256=owner.ROW_SHA,words24_29=numeric['words'][24:29],
   physical_bindings=[dict(id=sid,level_group_ids=defs[str(sid)]['level_group_ids'],level_group_tip_ids=defs[str(sid)]['level_group_tip_ids'])for sid in(owner.WUQU,owner.QISHA,owner.POJUN)],
   boundary='Own original physical numerical-source/tip binding is proved;root FullSkill periodic callbacks and exact original cadence/area shape are not recovered.'),
  original_text=dict(root_id=owner.ROOT,detailed=root['detailed'],forms=forms),
  sources=[ref('static/skills/description_lua_audit.json'),ref('static/skill_semantics/career_contract_inventory.json'),ref('static/knack/deco_groups.json'),ref('native_career_image_subject_rebind.py'),ref('static/skill_semantics/test_career_image_subject_rebind.py')],
  before_fix_actual_proof=ref('static/skill_semantics/yihua_dayin_periodic_runtime_audit.json'),
  longzhu=dict(heart=29401,slot=4,skill_group=owner.ROOT,behavior=90401,resource_pool=9,gain=10,chance=.9,
   last_pulse_rule='LOCAL: the current one-second pulse is final when its next due pulse is at or beyond the actual delivered image expiry.',
   trigger='At least one real positive damage quote on the final pulse; consume one staged original-owner RNG roll; success iff roll < 0.9.',
   transaction='Successful gain is capped at current pool maximum and included in the existing Tick resource changes; RNG and gain install only after the original Store commit. Store failure leaves both unchanged; retry builds a fresh proposal and cannot replay an installed token.',
   source_text='珑铸：最后一段命中目标时，有90%几率回复自身10点玉灵',
   test='static/skill_semantics/test_yihua_dayin_owner.py::DayinProductionTests::test_longzhu_last_positive_pulse_gains_yuling_once_after_store_retry'),
  rules=dict(root=dict(interval_seconds=1,radius_cm=350,max_pulses=5,lifetime_seconds=5,
    provenance='350 is original root scalar;circle and1s cadence explicit LOCAL.Fixed5s is the already accepted image lifetime;first pulse requires real successful native sendall+same-Tick Store ACK.No lifetime extension or missed-pulse backfill.'),
   wuqu=dict(determination_multiplier=1.1,provenance='Current original text+10%;applied by only this actual periodic owner,not pure before_damage callback twice'),
   qisha=dict(condition='First actual positive boss hit per accepted image cast',cooldown_delta_ms=-1000,
    provenance='Text says reduce own cooldown but no value;existing approved Yihua offline1s once/cast.Original private boss owner is allowed explicit LOCAL rank fallback;public unknown ranks do not become bosses.'),
   pojun=dict(condition='Same actual pulse has at least2 positive hit quotes',seconds=10,tenacity_multiplier=.8,
    provenance='20%/10s original text;LOCAL proxy uses existing CombatStats.tenacity/fAntiCriticalHitRate/fight40 only.Full native韧劲,crit-damage resistance and unknown related stats are not asserted.',
    timing='Postquote primitive/state composition.Preserves triggering pulse HP/DP/rolls/RNG/death/reward proposals;new lease affects later quotes only.Surviving targets bind original registry generation.'),
   gather=dict(condition='First actual surviving positive hit per image+enemy generation',destination='Only current already-transported image physical position',
    provenance='Text describes gather;LOCAL one first-positive gather per image/enemy generation.Real original4terrain points+Move7+Stop used;no guessed native arrival or predicted follow endpoint.')),
  lifecycle=dict(source='Private sealed actual ImageOwner snapshot/profile/actor/map/scene/instance/nonce/role/parentpaidcast dictionary identity;untrusted image.exists flags alone never authorize damage',
   entry='Only existing Tick/ActionOwner original writer;learned root stays20003001.No hidden skill learning/issued phase/alias/mirror HP share/no newtimer.',
   transport='Unsent image,ground/follow transition or missing ACK suspends damage.No fabricated readback/native observed position.',
   motion='Ground pending returns no Tick proposal/no Store/no cost.No old HP proposal kept for install;retry fresh original RNG/HP/registry quote,then rebind geometry.Final Store and original HP/world owner install precede target Move.',
   rollback='Store failure installs no pulse,HP,RNG,CD,stat lease or movement;source/target/profile/nonce drift rejects.Pending geometry canceled only for sealed ownsource at expiry/follow/profile invalidation.',
   source_preference='Restored positive root/original Logic frames/declared children disable this missing-callback owner.'),
  tests=dict(source=ref('static/skill_semantics/test_yihua_dayin_owner.py'),names=names,execution=execution),
  remaining=['Original periodic callback timing/FullSkill parent edge is unrecovered;own numeric physical binding does not claim callback reconstruction.',
   'Pojun intentionally supports current anti-critical-hit field only;full native韧劲 semantics are not restored.',
   'Real hostile players/PvP recipient registry is unavailable;no invented player or team targets.',
   'Unified final client visual/input acceptance remains pending by human instruction.'])

if __name__=='__main__':
 p=ROOT/'static/skill_semantics/yihua_dayin_owner_contract.json'
 p.write_text(json.dumps(build(),ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(digest(p))

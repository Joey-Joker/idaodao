"""Exact world-copy lifecycle evidence,not a weaker NPC lifetime predicate."""
from pathlib import Path
import ast,hashlib,json
ROOT=Path(__file__).resolve().parents[2]
def ref(path):return dict(path=path,sha256=hashlib.sha256((ROOT/path).read_bytes()).hexdigest())
def build(*,execution=None):
 if execution is None:
  proof=ROOT/'static/skill_semantics/yihua_dayin_production_execution.json'
  if proof.exists():
   record=json.loads(proof.read_bytes())
   if all(ref(k)['sha256']==v for k,v in record['sources'].items()):execution=record
 tests='static/skill_semantics/test_career_image_subject_rebind.py'
 names=[v.name for v in ast.walk(ast.parse((ROOT/tests).read_text('utf8')))if isinstance(v,ast.FunctionDef)and v.name.startswith('test_')]
 return dict(schema='image-subject-exact-installed-public-world-rebind-v1',client_started=False,writer_added=False,
  helper=ref('native_career_image_subject_rebind.py'),handoff=ref('static/skill_semantics/IMAGE_SUBJECT_REBIND_MAIN_HOOKS.txt'),
  problem='Original World replaces the entire graph by deep copy after actual damage/effects.Image subject_identity=id(old live dict) then incorrectly treats same NPC as replaced,even when that subject was not hit.',
  authority='Only actual sealed installed ActionOwner,or actual issued PhaseCommit normalized to its installed ActionOwner.No raw quote,client actor claim,uninstalled source or same-generation assertion authorizes rebind.',
  proof=dict(before='Capture true owner.state object and each old live NPC dict,not IDs of source.before_world deep copies.Require exact before values/current scope/profile/nonce/Store/source token.',
   result='Exact source.after_world_state plus exact original primitive target patches;same full graph object must be installed by owner.',
   lifetime=['actor','generation','point_id','template_id','map_id','scene','original_definition','same original spawn-entry object and actor/generation/point tuple'],
   scope='Every live image purpose and every live subject in the whole copied graph,including unhit subject.No Dayin-only or quoted-target-only exemption.',
   after='Final original World installation and final Entry state assignment precede exact subject_identity substitution.Native image pose/lifetime/revision/actor/config/source/nonce/profile remain unchanged;installed ImageOwner blob updated to same namespace.',
   ledger='Only original World receipts/deaths[-512:] trim;actual PhaseCommit may append exactly entry:currentCast.entry_prefix:ordinal:skill,derived from source and actual Cast/controller/generation.Any unrelated receipt append remains forbidden.',
   reject='No implicit death/respawn/object replacement permission;source/entry/template/point change,arbitrary same-value graph object,uninstalled/forged source,replayed proof,NS mutation,or unknown newworld fail.'),
  production_consumers=[ref(v)for v in('native_entry_world.py','native_career_tick_owner.py','native_career_cast_bridge.py','native_career_incoming.py')],
  tests=dict(source=ref(tests),names=names,isolated_real_source_tests=4,production_tests=3,execution=execution),
  remaining=['Legacy world installation without actual sealed description ActionOwner/PhaseCommit remains unsupported;do not degrade to raw quote authority.',
   'A graph installed via a new unregistered owner must publish its exact source proof before any future rebind adapter can be added.',
   'Final unified native client visual/input acceptance remains pending by human instruction.'])
if __name__=='__main__':
 p=ROOT/'static/skill_semantics/image_subject_rebind_contract.json';p.write_text(json.dumps(build(),ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(hashlib.sha256(p.read_bytes()).hexdigest())

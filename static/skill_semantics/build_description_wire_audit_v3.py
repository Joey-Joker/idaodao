"""Preserve v2;add the human-approved LOCAL flaw producer/consumer evidence."""
from pathlib import Path
import ast,copy,hashlib,json
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'static/skill_semantics'
VERIFIED='verified_actual_offline_contract_in_declared_supported_context'
TEST='static/skill_semantics/test_shendao_flaw_production.py'

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def ref(path):return dict(path=path.relative_to(ROOT).as_posix(),sha256=digest(path))

def build():
 old=OUT/'description_wire_closure_audit_v2.json';old_sha=digest(old)
 d=copy.deepcopy(json.loads(old.read_bytes()))
 execution=OUT/'description_final_flaw_execution.json';proof=json.loads(execution.read_bytes())
 if not proof['success']or not proof['source_stable']:raise ValueError('Actual stable flaw production execution required')
 for path,stamp in proof['source_snapshot'].items():
  if digest(ROOT/path)!=stamp:raise ValueError('Flaw execution source changed: '+path)
 rulepath=OUT/'description_override_evidence.json';rules=json.loads(rulepath.read_bytes())['rules']
 if len(rules)!=28:raise ValueError('Exact original28 physical-row review required')
 testpath=ROOT/TEST;tree=ast.parse(testpath.read_text('utf8'))
 tests=[dict(path=TEST,sha256=digest(testpath),test=n.name,line=n.lineno,
  basis='Fresh exact real paid C2S/primary hit/oneStore/lifetime/IO LOCAL rule tests')
  for n in ast.walk(tree)if isinstance(n,ast.FunctionDef)and n.name.startswith('test_')]
 module=ROOT/'native_career_shendao_flaw.py'
 owner=next(r for r in d['owners']if r['owner']=='shendao.canghai_qisha_current')
 owner.update(offline_closure=VERIFIED,actual_test_references=owner['actual_test_references']+tests,
  tested_conditions=owner['tested_conditions']+['Human-approved LOCAL Zhan/Duan hit+1 cap3/refresh15sec;actual before-quote3 stacks yield exact NPC1.2;no invented native Buff'],
  remaining=[dict(kind='explicit_local_reconstruction',clause='Original producer remains unrecovered;human-approved producer is executable in supported single-player NPC contexts',blocks_full_current_contract=False)],
  partial_boundary=None,additional_real_consumers=[ref(module)],whole_native_contract_complete=False)
 d['owners'].append(dict(owner='shendao.kuang_wuqu_current',career=8,root=19108001,group=19113100,
  physical_rows=[19113100],original_requirement='Current description consumes one actual owned flaw on positive hit for suppression;old broken/airborne and extra Canghai slash excluded',
  offline_closure=VERIFIED,tested_conditions=['Actual charged cast-target once;quote reads old layers,post-quote consumption;original charge/body and HP/RNG/cost/CD preserved'],
  actual_test_references=tests,current_module=ref(module),partial_boundary=None,publication_authorized=False,
  whole_native_contract_complete=False,remaining=[dict(kind='native_visual_gap',clause='Actual existing NPC suppression lock is tested;no invented native flaw icon or recovered original actor control animation',blocks_full_current_contract=False)]))
 owners={r['owner']:r for r in d['owners']}
 if len(owners)!=23 or{v for r in rules for v in r['required_owners']}!=set(owners):raise ValueError('Exact23 replacement/collateral owners required')
 matrix=[]
 for index,r in enumerate(rules):
  held=any(owners[o]['offline_closure']!=VERIFIED for o in r['required_owners'])
  matrix.append(dict(row_id=r['row_id'],group=r['group_id'],career=r['career'],root=r['root'],
   target_groups=r['target_groups'],fields=r['fields'],suppressed_conflicting_fields=r['suppressed_fields'],
   retained_collateral_fields=r['wire_collateral_fields'],original_definition_sha256=r['definition_sha256'],
   original_tail_sha256=r['tail_sha256'],original_source_rows=r['source_rows'],
   rule_reference=dict(path=rulepath.relative_to(ROOT).as_posix(),sha256=digest(rulepath),json_pointer='/rules/'+str(index),current_contract_sha256=r['current_contract_sha256']),
   required_owners=r['required_owners'],offline_owner_states={o:owners[o]['offline_closure']for o in r['required_owners']},
   collateral_status='actual_original_charge_only59_once_and_sameStore_IO_retry_verified'if r['wire_collateral_fields']else'no_retained_collateral_fields',
   manual_review_class='holds_unfinished_current_clause'if held else'offline_supported_context_replacement_and_collateral_evidence_available_for_manual_review',
   publication_authorized=False))
 d.update(schema='description-physical-wire-closure-evidence-audit-v3',physical_matrix=matrix,
  legacy_v2_snapshot=ref(old),human_rule=ref(OUT/'shendao_flaw_user_rule.json'),
  fresh_flaw_execution=ref(execution),flaw_rule_boundary='Human-approved LOCAL trigger;not an original server producer recovery')
 partial=sum(r['offline_closure']!=VERIFIED for r in d['owners'])
 d['summary']=dict(required_owners=23,physical_rows=28,groups=22,retained_collateral_rows=1,
  actual_offline_supported_context_owners=23-partial,partial_or_blocked_owners=partial,
  positive_producer_blocked=[],automatic_gate_decision='Only later stable actual-test publication policy may project exact reviewed rows')
 d['canghai_flaw_source_boundary']['decision']='Original producer not recovered;explicit human-approved LOCAL producer now validated by the linked actual execution'
 if digest(old)!=old_sha:raise ValueError('Historical v2 changed')
 return d

if __name__=='__main__':
 data=build();path=OUT/'description_wire_closure_audit_v3.json'
 path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
 print(json.dumps(data['summary'],ensure_ascii=False))

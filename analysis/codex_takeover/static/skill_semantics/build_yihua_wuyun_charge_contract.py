"""Frozen actual-input charge proxy;original arithmetic remains distinguished."""
from pathlib import Path
import ast,hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import native_yihua_wuyun_charge as owner
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ref(path):return dict(path=path,sha256=digest(ROOT/path))
def build():
 proof='static/skill_semantics/yihua_wuyun_production_execution.json';execution=json.loads((ROOT/proof).read_bytes())
 execution['matches_current_tracked_sources']=all(digest(ROOT/k)==v for k,v in execution['source_after'].items())
 if execution['source_unstable']or not execution['matches_current_tracked_sources']or execution['exit_code']!=0:raise ValueError('Actual source-stable successful charge/manual execution required')
 tests='static/skill_semantics/test_yihua_wuyun_charge.py';names=[v.name for v in ast.walk(ast.parse((ROOT/tests).read_text('utf8')))if isinstance(v,ast.FunctionDef)and v.name.startswith('test_')]
 return dict(schema='yihua-wuyun-actual-input-charge-owner-v1',client_started=False,true_role_save_used=False,
  helper=ref('native_yihua_wuyun_charge.py'),policy=owner.POLICY,source_guard=owner.source(),
  source_evidence=[ref(v)for v in('static/skill_semantics/yihua_wuyun_charge_source_audit.json','static/skill_semantics/yihua_modifyeventskill_cpu_evidence.json','static/skill_semantics/yihua_modifyeventskill_handler_candidate.txt')],
  original=dict(root=owner.ROOT,stages=list(owner.STAGES),root_cd_ms=20000,root_mp_cost=0,original_group_type='MULTI_ENTRY6/MULTI7,original SN1..5',
   first_input='Original20001101 zero numeric/Logic0 remains utility;actual DEFAULT Store still required.Four remaining original positive stages,not five fabricated damage events.',
   third_stage=owner.THIRD,fourth_stage=owner.FOURTH,charge_buff=owner.BUFF,original_max_stack=11,raw_literals=list(owner.LITERALS)),
  local_rule=dict(original_server_arithmetic_recovered=False,native_hold_observed=False,original_stack_speed_recovered=False,
   elapsed='Fourth actually admitted C2S monotonic time minus third already-paid C2S actual Cast context time;does not use number of inputs as elapsed.',
   interval_ms=3000,interval_source='Existing offline3sec manual cursor/deferred_yihua_charge_spec,not original native charge speed.',
   tier_formula='min(11,1+floor(clamp(elapsed_ms,0,3000)*11/3000))',
   arithmetic='Human-authorized root-specific LOCAL damage factor1+max(original literals through current tier).Original tier7 literal.4 remains unchanged,effective+.45 after tier6;not a general native Mul interpretation.',
   observed_route=dict(first_second_third_hold_seconds=[.8,.8,.8],earliest_fourth_elapsed_ms=800.02,earliest_reachable_tier=3,
    real_fourth_probes=[dict(elapsed_ms=800.02,tier=3,factor=1.3),dict(elapsed_ms=1500,tier=6,factor=1.45),dict(elapsed_ms=1800,tier=7,raw_literal=.4,effective=.45,factor=1.45),dict(elapsed_ms=2999,tier=11,factor=2)],
    pure_kernel='All11 tiers/literals and monotonic effective envelope checked;tiers1/2 not claimed reachable under current normal800ms hold.'),
   factor_scope='Only actual fourth root input20001001/original leaf20001501;multiplies pre-existing sequence_damage_multiplier once,helper itself idempotent;fifth receives none.',
   native_buff_created=False,new_learned_or_hidden_permission=False,extra_cost=False,extra_hit=False),
  authority=dict(prepare='Typed current third Manual Source,index2/stage20001401,actual DEFAULT+Store+charged Cast/Action/Sequence receipts,eligible original hold/current3sec lease.All caller dictionaries rejected.',
   freeze='One fourth role/scope/profile/nonce/fullgeneration/flow key freezes elapsed/factor before original Store.IO same-request retry reuses quote and does not age into a higher tier.',
   activate='Only after original same Store successfully installs fourth actual Manual Source plus matching Cast/Action/Sequence.Proposals and contexts contain JSON keys,opaque Source/Charge stay private.',
   phase='Exact current valid non-done DEFAULT and original expiry/source row stamp/sequence;does not re-evaluate expired third cursor after legitimate fourth acceptance.Late DEFAULT+IO retry retains factor without extending combo window.',
   target='Charge is actor-owned;third/fourth target may change.Fourth actual accepted target/generation/point/template bound;actual death/original respawn cannot reuse it.',
   failure='Cast or DEFAULT StoreIO installs neither source activation/HP/RNG/resource/cursor changes;no native Buff20003032,no extra fee,no CD restart.'),
  production_consumers=[ref(v)for v in('native_career_sequence.py','native_career_cast_bridge.py','native_changsheng_five_source.py','native_career_manual_groups.py')],
  tests=dict(source=ref(tests),names=names,own_test_count=8,standalone_latest=dict(tests=8,seconds=32.877,result='OK'),mixed_record=ref(proof),mixed_execution=execution,
   composition_note='Real source/Store endpoint tests plus pure kernel and isolated context composition/forgery guards are distinguished by test names;not all are native-client visual observations.'),
  remaining=['Original server TotalDamage/Mul baseline and charge producer/tick/consume path are not recovered.The client handler only supportsRangeMax/RangeMin/ReadingTime and cannot prove original damage math.',
   'A future recovered original charge arithmetic owner must replace this exactLOCAL proxy before enabling,to avoid double application.',
   'Original held-key behavior/native charge animation/UI stack wire has not been observed or invented.Final unified client acceptance remains pending by human instruction.'])
if __name__=='__main__':
 p=ROOT/'static/skill_semantics/yihua_wuyun_charge_owner_contract.json';p.write_text(json.dumps(build(),ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(digest(p))

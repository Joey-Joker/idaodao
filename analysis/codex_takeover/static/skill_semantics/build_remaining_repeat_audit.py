"""Read-only12-career repeated-input/channel audit,not whole-form closure."""
from pathlib import Path
import copy,hashlib,json,re
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'static/skill_semantics'
PATTERN=re.compile(r'第[一二三四五六七八九十0-9].{0,8}式|共有.{0,5}式|再次|连续|多次|每秒|每隔|持续.{0,15}伤害|持续.{0,8}攻击')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ref(path):return dict(path=path,sha256=sha(ROOT/path))
def plain(s):return re.sub('<[^>]+>','',s)
def build():
 inv=json.loads((OUT/'career_contract_inventory.json').read_bytes());desc={r['id']:r for r in json.loads((ROOT/'static/skills/description_lua_audit.json').read_bytes())['rows']}
 text=json.loads((OUT/'original_knack_text_contracts.json').read_bytes());over={r['knack_id']:r['text']for r in text['rows']}
 runtime=json.loads((OUT/'remaining_chain_runtime_audit.json').read_bytes());actual={r['root']:r for r in runtime['rows']};matching=[];forms=[]
 for c in inv['careers']:
  if c['career_id']in(8,12):continue
  for s in c['skills']:
   value=plain(desc[s['root_skill_id']]['detailed'])
   if PATTERN.search(value):matching.append(dict(career=c['career_id'],root=s['root_skill_id'],name=s['name'],current_description=value,actual_probe_reference=('/rows/'+str(runtime['rows'].index(actual[s['root_skill_id']])))if s['root_skill_id']in actual else None))
  for k in c['all_knack_options']:
   value=plain(over.get(k['knack_id'],k['description_original']))
   if PATTERN.search(value):forms.append(dict(career=c['career_id'],knack_id=k['knack_id'],group=k['decorator_group_id'],name=k['name'],current_description=value,text_source='authorized original21 correction'if k['knack_id']in over else'current captured KNACK catalog'))
 # These are findings at the captured source checkpoint,not assumptions that
 # recent independent fixes have already passed this same probe again.
 gaps=[dict(priority=1,root=20003001,career=9,problem='Actual delivered active image through real native sendall+Tick ACK until5s expiry produced zero primary or periodic damage',
  evidence=ref('static/skill_semantics/yihua_dayin_periodic_runtime_audit.json'),consumer_gap='Historical no periodic action/quote;root numeric zero',resolution='Repaired via actual native_yihua_dayin_owner+sealed image subject rebind;56 mixed real production tests passed.See yihua_dayin_owner_contract.json.This old-source zero-DPS observation is retained as historical evidence.'),
  dict(priority=1,root=11012000,career=6,problem='Current five-input text but modevariant selects11012204 only;actual next C2S fails cooldown20s',consumer_gap='No five-input cursor/admission;five positive declared children are not sufficient to invent original SN ordering',resolution='Handed to shared manual-chain owner;strict original declared-order LOCAL policy only if original groupSN remains uncaptured')]
 automatic=(16101001,13101001,17102001,11008005,20001001,11112000,11118001,11141026,11160501)
 for root in automatic:
  r=actual[root];gaps.append(dict(priority=2,career=r['career'],root=root,problem='One actual input schedules several stages;next real C2S at.85s is rejected by original root cooldown',
   current_schedule=[s['skill']for s in r['first_issued_schedule']],consumer_gap='Current repeated-input text versus one-input automatic schedule requires source-qualified finite input review;early .85s rejection alone is not proof of absent admission after original GCD',
   original_cd_ms=r['original_cd_ms'],original_mp=r['original_mp'],auto_bytes=[d['auto_cast_byte40']for d in r['declared']],
   ordering_boundary='Raw groupSN only when raw>=0xa0;otherwise declared vector is captured but exact groupSN order is not claimed',resolution='YH third-charge source independent owner scope;SL Ash late-input admission still needs proof;other appointed roots shared chain owner scope.No per-career free-CD bypass introduced.'))
 covered=[dict(root=15304001,status='Actual6positive stages/.5s schedule verified;second input CD rejection is normal channel behavior'),
  dict(root=11160901,status='Actual first11160902 and second real C2S11160903 positive within owned lease;not a blocked follow-up'),
  dict(root=11003101,status='Actual two accepted paid/current-root LOCAL positive stages;followup admission works;original missing child animation not claimed'),
  dict(root=11009001,status='Actual two accepted positive stages/current local first-source reuse;followup admission works'),
  dict(root=14101001,status='Actual three automatic original children allpositive;all captured m_bAutoCast bytes1,so no source-backed manual split asserted from wording alone'),
  dict(root=11160101,status='Followup requires actual guard success;neutral no-NPC-attack next C2S CD failure is not evidence that counter lifecycle is broken'),
  dict(root=20009001,status='Actual probe rejected without authorized SoloTeam;real recipient prerequisite,not proof of missing second-hit owner')]
 covered.append(dict(root=16113001,status='CORRECTION: early .85s probe is below original860ms GCD,not a consumer gap.Current finite two-input owner is tested with real late C2S;selected Wuqu original GCD600ms also tested.',
  evidence=[dict(path='static/skill_semantics/test_career_missing_damage.py',case='MissingDamageTests.'+name)for name in(
   'test_yuluo_two_real_inputs_use_original_positive_children_and_second_bonus','test_yuluo_selected_wuqu_original_gcd_allows_second_at600ms_not860','test_yuluo_clock_alone_cannot_skip_uncommitted_first_default')]))
 reuse=[dict(scope=s,reason='Existing production owner/evidence reused;not rerun or counted as new completion')for s in(
  '13 original Basic input groups','Bianfu shield second cast','Wudu parasite14 actual tests','Feique grounded flight/landing owner','Taibai Feiyan finite attack source','Wanxiang Liuyun two real inputs/4ticks orPj24','Zhenwu Guixuan/gather and parent driver','Tianxiang umbrella/mark channels and finite return','Tangmen original puppet/channel/remaining-phase scheduler','Shaolin ARRAY13 actual tests','Wudu soul Tracking reimplant/expiry owner')]
 files=runtime['rows'][0]['source_after'];current={k:sha(ROOT/k)for k in files}
 return dict(schema='remaining12career-repeat-and-periodic-source-audit-v1',client_started=False,shared_production_modified=False,final_freeze=False,
  scope=dict(careers=[c['career_id']for c in inv['careers']if c['career_id']not in(8,12)],principal_descriptions_scanned=179,selectable_forms_scanned=216,
   matching_principal_descriptions=len(matching),matching_form_descriptions=len(forms),actual_targeted_root_probes=len(actual),all_216_form_combinations_actual_tested=False),
  sources=[ref('static/skill_semantics/career_contract_inventory.json'),ref('static/skills/description_lua_audit.json'),ref('static/skill_semantics/original_knack_text_contracts.json'),ref('static/combat/basic_attack_native_input_evidence.json')],
  exact_auto_field_evidence=dict(reflection_va='0x49ec605',field='SkillData+0x40 m_bAutoCast one byte',prefix_rule='Captured32words include byte40 at lowbyte words[16],even without raw_hex',bounds='Native flag meaning is proved;official trigger timing is not.Original group0x98/SN0x9c is unavailable in128-byte-only prefixes.'),
  actual_runtime_artifact=ref('static/skill_semantics/remaining_chain_runtime_audit.json'),actual_capture_source_unstable=any(r['source_unstable']for r in runtime['rows']),
  current_shared_source_differs_capture={k:dict(captured=files[k],current=current[k])for k in files if files[k]!=current[k]},
  current_new_gap_list=gaps,not_newly_broken=covered,reused_completed_scopes=reuse,matching_root_texts=matching,matching_form_texts=forms,
  limitations=['Neutral first-hit smoke is insufficient for manual/second-input or periodic closure','Current schema records read-only checkpoint observations;Main/dedicated shared source may change while integration proceeds','Raw0 damage stages may be control/logic stages;not labelled missing hits merely from fewer damage log lines','Team/PvP/native animation prerequisites are not reported as invented new consumer gaps','SL Ferry declared order is not a recovered original SN sequence;no numbering sort introduced'])
if __name__=='__main__':
 result=build();p=OUT/'remaining_repeat_consumers_audit.json';p.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(json.dumps(dict(scope=result['scope'],gaps=len(result['current_new_gap_list']),sha256=sha(p)),ensure_ascii=False))

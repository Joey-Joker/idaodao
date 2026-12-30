"""Offline source-bound motion coverage audit; never opens a process."""
import hashlib,json,struct
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).with_name('basic_attack_motion_audit_20261102.json')
SOURCES=(
 'native_skill_motion.py','native_basic_attack_motion.py','native_entry_motion.py',
 'static/careers/WUDU_NATIVE_MOVEMENT_AUDIT.txt',
 'static/careers/WUDU_MOTION_FINDINGS.txt','static/careers/TAIBAI_DASH_FINDINGS.txt',
 'static/careers/taibai_first_motion_audit.json','static/careers/all_motion_candidate_plan.json',
 'static/careers/audit_all_motion.py',
 'static/feature_resources/runtime_20261029_153927/items.jsonl',
 'static/feature_resources/runtime_20261029_162012/items.jsonl',
 'static/combat/gaibang_skill_lookup_native.json',
 'static/combat/gaibang_behavior_lookup_native.json',
 'static/combat/gaibang_phase_resource_reader.py',
 'static/combat/test_basic_attack_motion_20261102.py',
 'static/combat/basic_attack_motion_reader.py','read_basic_attack_motion_resources.py',
 'static/combat/test_basic_attack_motion_reader.py','static/combat/gaibang_xp_event_type_evidence.json')
FIRST=(
 dict(career=5,root=17100001,child=17100101,behavior=171001,native_f32_distance=82.81644439697266),
 dict(career=0,root=18101001,child=18101101,behavior=181011,native_f32_distance=232.10400390625),
 dict(career=1,root=16105001,child=16105101,behavior=161051,native_f32_distance=87.13580322265625))
MISSING=((18101301,181013),(18101401,181014),(16105201,161052),
         (16105301,161053),(17100201,171002),(17100301,171003))

def build():
 bindings=[]
 for name in SOURCES:
  raw=(ROOT/name).read_bytes()
  bindings.append(dict(path=name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
 ids={b for _,b in MISSING};hits=[];scanned=[]
 for path in sorted((ROOT/'static/feature_resources').glob('runtime*/items.jsonl')):
  scanned.append(str(path.relative_to(ROOT)).replace('\\','/'))
  for number,line in enumerate(path.read_text(encoding='utf8').splitlines(),1):
   try:record=json.loads(line)
   except json.JSONDecodeError:continue
   def walk(v):
    if isinstance(v,dict):
     # ID metadata alone does not prove retained movement event coverage.
     if type(v.get('behavior'))is int and v['behavior'] in ids and ('events'in v or 'defaultCases'in v):
      hits.append(dict(source=str(path.relative_to(ROOT)).replace('\\','/'),line=number,behavior=v['behavior']))
     for z in v.values():walk(z)
    elif isinstance(v,list):
     for z in v:walk(z)
   walk(record)
 plan=dict(status='IMPLEMENTED_PURE_TESTED_NOT_EXECUTED',fixed_skill_behavior_pairs=[dict(skill=s,behavior=b)for s,b in MISSING],
  reader='static/combat/basic_attack_motion_reader.py',owned_wrapper='read_basic_attack_motion_resources.py',
  batches=['later_basic_motion','gaibang_transition_phases'],
  gaibang_pairs=[dict(skill=s,behavior=b)for s,b in ((13118101,131181),(13118201,131182),(13118401,131184),(13118301,131183),(13118501,131185))],
  global_only=True,native_calls=False,process_writes=False,attach=False,getters=False,force_load=False,
  max_total_read_bytes=1048576,max_seconds=10,max_chain_nodes=128,
  lookup=dict(world_module_rva='0x6ae5058',skill_manager_world_offset='0x190',
   skill_bucket_pointer_offset='0x98',skill_bucket_count_offset='0xa0',
   behavior_manager_world_offset='0x1a0',behavior_bucket_pointer_offset='0xa0',behavior_bucket_count_offset='0xa8',
   positive_id_index='id % bucket_count',node_layout='<I4xQQ',full_table_scan=False),
  validation=['Exact session owner/game PID, creation time and original executable SHA256 before and after.',
   'Original 17 SkillData code guards plus 3 cached-Behavior guards before and after.',
   'Track and re-read resource context, exact bucket/chain nodes, headers, vectors, descriptors, pointers and known typed bodies.',
   'Reject missing resource, cyclic chain, partial read, nonfinite fields, unknown layout or mutation; never initialize a cache.'],
  layout=dict(behavior_header_bytes=128,elements_vector_offset='0x60',element_stride='0x68',max_elements=64,
   element_usage_offset=0,element_groups={'attacker':'0x8','defender':'0x20','puppet':'0x38','affected':'0x50'},
   strike_stride='0x60',strike_type_offset=4,case_vector_offset='0x48',case_stride='0x58',case_type_offset=0,
   atom_offset=8,event_pointer_vector_offset='0x8',descriptor_vector_offset='0x20',
   movement_groups_vector_offset='0x38',movement_group_stride='0x20',
   movement_group_type_offset=0,movement_group_signed_sum_offset=4,movement_group_members_vector_offset=8),
  event_reads={'3':dict(vtable_va='0x537fa20',bytes=24,signed_length_offset='0x14'),
   '5':dict(vtable_va='0x537fa50',bytes=40,signed_length_offset='0x14'),
   '6':dict(vtable_va='0x537fa38',bytes=56,distance_offset='0x1c'),
   '80':dict(vtable_va='0x537f708',bytes=24,signed_adjust_length_offset='0x14'),
   'other':dict(bytes=8,meaning='Vtable only; no guessed common object body size.')},
  default_selector=dict(group='attacker',usage=1,strike_type=0,case_type=0),
  result_policy=['Only exact plain SELF/CAMERA zero-offset, one native movement group with supported event semantics becomes a candidate.',
   'Type3 group length uses ordered float32 ADDSS and native abs(length)<0.001 zero filter; signed subsegments remain signed.',
   'Require actual filtered event pointer order equals native group member order and computed distance equals cached group length.',
   'Do not combine non-DEFAULT groups, authored movement times, root GCD or totals across stages.',
   'No/missing/uninitialized groups are UNKNOWN, never zero. Unsupported curves, dashes, mixed groups or direction stay UNKNOWN.'])
 return dict(schema='offline-basic-attack-motion-audit-20261102-v1',read_only=True,live_access_performed=False,
  retained_first_stages=list(FIRST),first_stage_common=dict(direction=2,direction_offset=0,group=0,
   event_type=3,one_path_endpoint=True,phase='DEFAULT attacker usage1 strike0 case0'),
  missing_later_stages=[dict(skill=s,behavior=b,status='UNKNOWN_NOT_ZERO')for s,b in MISSING],
  retained_motion_search=dict(scanned_jsonl=scanned,later_event_payload_hits=hits,
   limitation='Only retained event/defaultCases payloads count; planned reader targets and skill metadata do not.'),
  native_reason='49e4c40 creates one group0 for consecutive type3;3714df0 requires path[index+1+group]. Missing endpoint skips positive authored motion while type80 adjustment can remain.',
  integration=dict(module='native_basic_attack_motion.py',prepare='After phase ownership and fresh sample; before target/damage event appends; actual child DEFAULT only.',
   committed='After successful phase settlement; same controller generation/scope and unchanged movement prediction only.',
   store_writes=False,physical_arrival_claim=False,later_stage_distance_inheritance=False),
  minimum_followup_reader_plan=plan,sources=bindings,
  limits=['Retained source and codec evidence; not live visual acceptance.',
   'This audit does not prove every other career basic attack has or lacks native movement.',
   'No global motion multiplier or invented second/third-stage distance.'])

if __name__=='__main__':
 result=build();OUT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps(dict(output=str(OUT),first_stages=len(FIRST),unknown_later_stages=len(MISSING),
   later_retained_event_hits=len(result['retained_motion_search']['later_event_payload_hits'])),ensure_ascii=False))

"""Exact five-input/third-charge source,without guessing native Mul/timing."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from native_entry_skills import resources,duration,COMBO_WINDOW,FALLBACK_HOLD

IDS=(20001001,20001101,20001301,20001401,20001501,20001601)
def ref(path):return dict(path=path,sha256=hashlib.sha256((ROOT/path).read_bytes()).hexdigest())
def cell(c):return dict(name=c['operation_name'],values=[a['value']for a in c['arguments']],flags=[a['flag']for a in c['arguments']],word8=c.get('word8'),word12=c.get('word12'),raw=c['raw'])
def build():
 data=resources();rows=data['rows'];definitions=[];refs=[]
 enhancement=json.loads((ROOT/'static/combat/career_enhancement_resources.json').read_bytes())
 for i in range(1,7):
  p=f'static/combat/65b19ffb1e734b85860f414ad20e25c2_entry_conditions_batch{i}.json'
  if any(r['id']in IDS for r in json.loads((ROOT/p).read_bytes())['conditions']['rows']):refs.append(ref(p))
 for sid in IDS:
  r=rows[sid];definitions.append(dict(id=sid,definition=r['definition'],cdLength=r['cdLength'],costMP=r['costMP'],behavior=r['behaviorID'],words21_29=r['words'][21:29],
   ordered_declared_subskills=r.get('subSkills',{}).get('values',[]),m_bAutoCast_byte40=r['words'][16]&255,gcdGroups=r.get('gcdGroups'),gcdLengths=r.get('gcdLengths'),gcdFactors=r.get('gcdFactors'),
   original_full_group=enhancement['definitions'][str(sid)]['group'],
   current_offline_duration=duration(r),row_sha256=hashlib.sha256(json.dumps(r,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()))
 r=rows[20001501];frames=[dict(index=f['index'],conditions=[cell(c)for c in f['conditions']],operations=[cell(c)for c in f['operations']])for f in r['functions']['PreCastFunc']['frames']]
 buff=json.loads((ROOT/'static/combat/shared_buff_resources.json').read_bytes())['definitions']['20003032']
 producers=[]
 for sid,r in rows.items():
  for fn,f in r.get('functions',{}).items():
   for fr in f.get('frames',[]):
    for op in fr.get('operations',[]):
     if '20003032'in[a['value']for a in op['arguments']]:producers.append(dict(skill=sid,callback=fn,frame=fr['index'],cell=cell(op)))
 desc=next(r for r in json.loads((ROOT/'static/skills/description_lua_audit.json').read_bytes())['rows']if r['id']==20001001)
 return dict(schema='yihua-wuyun-five-input-third-charge-source-v1',client_started=False,production_modified=False,
  original_text={k:desc[k]for k in('id','detailed','tips')if k in desc},sources=refs+[ref(v)for v in('static/skills/description_lua_audit.json','static/combat/shared_buff_resources.json','static/combat/career_enhancement_resources.json','native_entry_skills.py','native_skill_buff_layers.py','native_skill_event_modifiers.py')],
  original_group_proof=dict(root_type='CGT_MULTI_ENTRY=6',child_type='CGT_MULTI=7',captured_sequence_numbers=[1,2,3,4,5],order_proved=True,
   group_parameters=[1050,1500,1300,1500,2000],parameter_unit_recovered=False,not_charge_duration_or_ms_claim=True),
  original_roots_and_stages=definitions,exact_fourth_precast=frames,
  exact_literals=[f['operations'][0]['values'][2]for f in frames],literal_change_policy='Preserve original literals,including tier7=0.4 after tier6=0.45.The human-authorized LOCAL output applies1+prefix maximum;this does not rewrite native literals or claim native Mul.',
  original_buff=dict(id=buff['id'],maxStack=buff['maxStack'],raw_sha256=buff['raw_sha256'],categories=buff['categories'],flags=buff['flags'],
   callbacks=[dict(name=fn,index=fr['index'],conditions=[cell(c)for c in fr['conditions']],operations=[cell(c)for c in fr['operations']])for fn,f in buff['functions'].items()for fr in f.get('frames',[])]),
  producer_search=dict(owned_full_callback_rows_scanned=len(rows),operations_targeting_20003032=producers,
   original_binary='D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin',ascii_20003032_occurrences=0,
   boundary='ASCII absence is not full binary semantic absence;no original Buff tick/producer/rate/consume path recovered in this bounded search.'),
  arithmetic_boundary=dict(operator='ModifyEventSkill',values=['TotalDamage','Mul','literal','None','0'],flags=[1,1,0,0,0],
   known_owner='native_skill_event_modifiers implements only exact Wudu19003200 TotalDamage/Mul/1 as LOCAL1+value backed by its double-damage tip.It does not prove generic native Mul or Yihua base-row arithmetic.',
   raw_parameters_cannot_be_assumed=['global multiplicative factor','global additive percentage','replace value','tier baseline adjustment'],
   client_cpu=ref('static/skill_semantics/yihua_modifyeventskill_cpu_evidence.json')),
  proposal=dict(status='IMPLEMENTED_EXPLICIT_LOCAL_SOURCECAP_SEE_SEPARATE_PRODUCTION_EXECUTION',real_endpoints='Third original input accepted Cast Store timestamp to fourth actual C2S input timestamp,each authenticated by finite manual Source owner and actual phase receipt.',
   observed_held_input=False,policy='LOCAL accepted-input interval proxy,not native held-key/charge observation.No input-count-as-time substitution.',
   combo_window_seconds=COMBO_WINDOW,combo_window_source='Existing EntrySkills.COMBO_WINDOW offline fallback,not recovered charge speed.',
   duration_floor_seconds=FALLBACK_HOLD,formula_candidate='min(11,1+floor(clamp(actual_owned_elapsed_ms,0,3000)*11/3000))',
   runtime_endpoint_budget='Real tests observe first/second/third800ms hold and actualDEFAULTStore;fourth earliest~800ms tier3,1.5s tier6,1.8s tier7,2.999s tier11.Tiers1/2 are mathematical kernel cases,not claimed normal input reachable.',
   arithmetic='Explicit LOCAL1+max(original literal prefix);raw tier7.4 retained/effective.45,not original server arithmetic.',
   native_buff_emitted=False,logical_mingyu_10_is_not_charge_11=True,
   required_bindings=['actor/map/scene/instance/profile/nonce','third sealed Source index2/stage20001401','third positive-or-authored-logic DEFAULT committed receipt','fourth real root20001001 C2S/flow/fullgeneration','exact fourth stage20001501 quote only','original Store success activates once;IO installs nothing']),
  remaining=['Original charge producer/tick/step duration/consumption path','Yihua-specific original server ModifyEventSkill Mul arithmetic interpretation','Native held-key/charge input observation;current reconstruction intentionally uses actual accepted-input elapsed proxy'])
if __name__=='__main__':
 p=ROOT/'static/skill_semantics/yihua_wuyun_charge_source_audit.json';p.write_text(json.dumps(build(),ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(hashlib.sha256(p.read_bytes()).hexdigest())

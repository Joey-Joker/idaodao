"""Read retained resource bytes + pure Knack fixtures. No saves/process/game."""
import copy,hashlib,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;BASE=HERE.parents[1];STATIC=HERE.parent
sys.path.insert(0,str(BASE))
from knack_state import active_deco_ids,catalog as knack_catalog
from native_knack_effects import expand_groups,resources

def main():
 d=resources();definition=d['definitions']['19005100'];copies=[]
 for src in definition['sources']:
  p=STATIC/'shenbing'/src['slice'];data=p.read_bytes()[src['slice_offset']:src['slice_offset']+src['row_length']]
  assert hashlib.sha256(data).hexdigest()==src['row_sha256']
  text='武曲：金蝉护体移除时回复35%蜃气'.encode()
  assert text in data
  copies.append(dict(source=src,row_hex=data.hex(),encoded_None_count=data.count(b'\xc4None'),description_offset_in_row=data.index(text),numeric_execution_formula_recovered=False))
 cat=knack_catalog();slot=next(s for s in cat.slots(5)if s['iKnackPointPos']==4);fixtures=[]
 for label,level,selection,active in [('below_current_unlock',60,51002,0),('current_unlock',61,51002,0),('wuqu_active',130,51002,0),('qisha_active',130,51003,0),('pojun_active',130,51004,0),('unselected',130,0,0),('wuqu_in_inactive_page',130,51002,1)]:
  p={'active':active,'pages':[{'name':'audit_wuqu','is_default':0,'knack_ids':[0,0,0,0,selection,0]},{'name':'audit_empty','is_default':0,'knack_ids':[0]*6}]}
  before=copy.deepcopy(p);groups=active_deco_ids(p,5,level);ids=expand_groups(groups);assert p==before
  fixtures.append(dict(label=label,level=level,selected=selection,active_page=active,groups=groups,physical_ids=ids,wuqu_enabled=19005100 in groups))
 assert [r['wuqu_enabled']for r in fixtures]==[False,True,True,False,False,False,False]
 report=dict(schema='read-only-wudu-bianfu-wuqu-source-audit',version=1,current_slot=slot,decorator_definition=definition,decorator_copies=copies,knack_fixture_results=fixtures,independent_buff_name=dict(file=str(STATIC/'dungeons/event_chain/common_logic/Common_22743684.lua'),line=94,buff_id=171090,name='金蝉护体'),conditions_confirmed=['career5','Current active Knack page slot4 selects51002','Current KnackCfg unlock61; historical Acupoint71 is not the active-system gate','Original description says active second use removes existing golden-cicada shield and restores35% shenqi','Decorator19005100 targets hidden stage17103101; display-tip group17103001'],unresolved=['17103101 complete native definition and compiled post-cast/logic execution','Authoritative source that creates/owns Buff171090 and its exact lifetime','Distinguish proactive removal vs natural expiry vs enemy shield break','Exact35% pool basis, rounding, cap and original compiled restore operation','Duplicate/repeated activation semantics','No evidence connecting this35% to passive Shihun17131101'],integration_recommendation='Check authoritative active profile._knack_deco_groups (19005100), not general meridian unlock or saved inactive pages. Do not auto-select Knack or grant Buff171090. Do not credit on ordinary17103001 first use, expired/broken shield, or Shihun explosion. No production recovery formula implemented by this audit.',source_hashes={str(p.relative_to(BASE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in [STATIC/'knack/KnackCfgTable.xml',STATIC/'knack/deco_groups.json',BASE/'knack_state.py',BASE/'native_growth_profile.py',BASE/'native_knack_effects.py']})
 followup=STATIC/'cultivation/runtime_20261101_002231/events.jsonl'
 captured=json.loads(followup.read_text(encoding='utf8'))['payload']
 assert captured['kind']=='wudu_regeneration_resources' and captured['read_only']
 snap=captured['snapshot'];assert not snap['definitions']['missing'] and not snap['buff_missing']
 skills={r['id']:r for r in snap['definitions']['rows']};statements={r['id']:r for r in snap['statements']};buffs={r['id']:r for r in snap['buffs']}
 assert len(skills)==6 and len(buffs)==16 and skills[17103101]['behaviorID']==0
 assert len(statements[17103101]['functions'])==8 and all(f['pointer']=='0x0'for f in statements[17103101]['functions'].values())
 assert len(buffs[171090]['functions'])==9 and all(f['pointer']=='0x0'for f in buffs[171090]['functions'].values())
 assert buffs[171090]['actual_id']==171090 and buffs[171090]['group']==171090 and buffs[171090]['maxStack']==1
 assert '持续期间蜃气不会随时间回复' in buffs[171090]['description']
 assert '0.7' in buffs[171090]['description']
 report['followup']={'source':str(followup),'sha256':hashlib.sha256(followup.read_bytes()).hexdigest(),
  'definition_count':len(skills),'buff_count':len(buffs),'missing_definitions':snap['definitions']['missing'],'missing_buffs':snap['buff_missing'],
  'bianfu':skills[17103001],'cancel_stage':skills[17103101],'bianfu_functions':statements[17103001]['functions'],
  'cancel_stage_functions':statements[17103101]['functions'],'shield':buffs[171090],'behavior_missing':snap['behavior_missing'],
  'conclusion':'Base17103101 has no QS actions in all8 sampled fields. Shield171090 has no QS actions in all9 sampled callbacks. Current source still does not expose authoritative create/remove/restore35 implementation. This is not proof against server-side or decorated/native special handlers.',
  'natural_regeneration_limit':'Shield description explicitly suppresses time regeneration while present. No base_restore0 or empty-client-function observation proves that natural/passive regeneration outside the shield is absent. Passive Buff/attribute effects and server handlers remain independent unresolved sources.'}
 report['unresolved']=[s for s in report['unresolved']if not s.startswith('17103101 complete')]
 report['unresolved'].insert(0,'17103101 definition recovered, but base8 QS functions allnull; original create/remove/recovery executor remains unknown, possibly outside client templates')
 out=HERE/'bianfu_wuqu_source_audit.json';out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps(dict(row_copies=len(copies),fixture_count=len(fixtures),skill_definitions=len(skills),buff_definitions=len(buffs),all_passed=True,formula_recovered=False),ensure_ascii=False))
if __name__=='__main__':main()

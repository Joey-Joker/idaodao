"""万象已提交撤退动作的原时间段，不把动画时长当到达证明。"""
from native_career_mechanic_state import profile_fingerprint
import copy

def project_row(e,root,row,context,mechanic):
 if(e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=13 or root!=11160301 or row['id']!=root
  or mechanic is None or not any(a['kind']=='set_cooldown'and a.get('skill')==root and a.get('total_ms')==10000 for a in mechanic.actions)):return row
 from native_entry_skills import args
 out=copy.deepcopy(row);fn=out['functions']['NeedsStatusFunc'];removed=[]
 for f in fn['frames']:
  cond=f['conditions'];ops=f['operations']
  if(len(cond)==1 and cond[0]['operation_name']=='IsHaveBuff'
   and args(cond[0])==['EventSource','ID','150011','Stack','1','Source','All','>=','0','True']
   and[(o['operation_name'],args(o))for o in ops]==[('BlockEvent',['All']),('ErrorMsg',['25184'])]):removed.append(f)
 if len(removed)!=1:raise ValueError('纵飞白原治疗姿态阻断必须精确对应150011/25184')
 fn['frames']=[f for f in fn['frames']if f not in removed]
 out['_current_wanxiang_healing_zong_gate']=dict(original=removed,policy='门派当前原文治疗姿态纵飞白10秒/无文墨消耗；保留高度等其他原限制')
 return out

def record_phase(commit):
 if commit is None:return
 p=commit.phase
 if p.controller.profile['id']==13 and p.issued['root']==11160801 and commit.motion is not None:p.controller._wanxiang_retreat_motion=commit

def incoming(owner,e,c):
 if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=13:return c
 out=dict(c,wanxiang_retreat_motion_active=False);commit=getattr(e,'_wanxiang_retreat_motion',None)
 if commit is None:return out
 p=commit.phase;m=commit.motion;job=m.proposal.job
 from native_career_motion_owner import _payload,_job_hash,_catalog
 if(p.owner is not owner or p.controller is not e or e.scope!=p.scope or e.generation!=p.generation
  or profile_fingerprint(e.profile)!=p.profile_sha256 or m.proposal.payload_sha256!=_payload(m.proposal)
  or job.signature!=_job_hash(job)or m.bridge.service.installed.get(m.proposal.token)is not True
  or commit.action.token not in getattr(e,'_career_action_installed',{})):return out
 spans=[(v['leftTime'],v['leftTime']+v['duration'])for v in _catalog()['rows'][11160801]['events']if v['length']!=0]
 elapsed=c['now']-p.facts['now'];out['wanxiang_retreat_motion_active']=min(a for a,b in spans)<=elapsed<max(b for a,b in spans)
 out['fact_origins']=dict(c['fact_origins'],wanxiang_retreat_motion_active='LOCAL committed original Dunfeng motion timeline0..3.66667s;native arrival unverified')
 return out

"""Classify single native DEFAULT movement groups; produce proposals, not core changes."""
import argparse,json,math
from pathlib import Path
HERE=Path(__file__).resolve().parent
KNOWN={16103001:'Taibai path and direction user-verified',16105001:'Taibai first slot signed path user-verified',17100101:'Wudu key1 native signed segments user-verified',17105001:'Wudu key2 planar movement supported; animation phase QA separate'}

def native_group_member(event):
 # 49e5036..5061 filters only Move(group0)/Curve(group1): abs(length)<0.001.
 # Threshold is double at582e7e8; signed resource lengths are float32.
 # Equality remains a member. Never filter Dash or suppress invalid NaNs here.
 return not (event['type'] in (3,5) and abs(event['length'])<0.001)
def near(a,b):return math.isclose(a,b,rel_tol=1e-5,abs_tol=1e-4)
def audit(r):
 out={k:r.get(k) for k in ('career','skill','behavior','direction','directionOffset','selection','nonDefaultMovement')}
 why=[];cases=r.get('defaultCases',[]);events=r.get('events',[])
 all_motion=[e for e in events if e['type'] in (3,5,6)]
 motion=[e for e in all_motion if native_group_member(e)]
 adjust=[e for e in events if e['type']==80]
 out.update(events=all_motion,adjust=adjust,defaultCases=cases,
            native_omitted_events=[e for e in all_motion if not native_group_member(e)])
 if not motion:return dict(out,status='no_default_motion',reasons=[])
 if r.get('error'):why.append('snapshot_error')
 if r.get('direction') not in (1,2) or r.get('directionOffset')!=0:why.append('direction_not_plain_SELF_or_CAMERA')
 if len(cases)!=1:why.append('not_exactly_one_default_case')
 groups=cases[0].get('groups',[]) if len(cases)==1 else []
 if len(groups)!=1:why.append('not_exactly_one_native_movement_group')
 if any(e.get('enabled')!=1 for e in motion):why.append('disabled_or_conditional_motion')
 if any(not math.isfinite(e.get('duration',float('nan'))) or not 0<e['duration']<=10 or not 0<=e.get('leftTime',-1)<=10 for e in motion):why.append('time_outside_audited_bounds')
 types={e['type'] for e in motion};distance=None;kind=None
 if types=={3}:
  kind='signed_segment_group';distance=sum(e['length'] for e in motion)
  if len(groups)==1 and groups[0]['type']!=0:why.append('native_group_not_Move')
 elif types=={5} and len(motion)==1:
  kind='static_planar_curve';e=motion[0];distance=e['length']
  if len(groups)==1 and groups[0]['type']!=1:why.append('native_group_not_Curve')
  if e.get('height')!=0:why.append('vertical_curve')
  if e.get('dynamicCurve')!=0 or e.get('lastCurveInDynamic')!=0:why.append('dynamic_curve')
  if e.get('scaleRatio')!=0:why.append('scaled_curve')
  if e.get('weakenScale')!=-1:why.append('curve_weaken_differs_from_Wudu_reference')
 elif types=={6} and len(motion)==1:
  kind='native_rush';e=motion[0];distance=e['distance']
  if e.get('dashType')!=5:why.append('dash_not_DT_RUSH')
  if e.get('target')!=1:why.append('dash_not_verified_self_target')
  if e.get('rotateAngle')!=0:why.append('dash_rotated_direction')
  if e.get('verticalApproach')!=0 or e.get('verticalToTarget')!=0:why.append('dash_vertical')
  if e.get('refPosType')!=0:why.append('dash_alternate_reference_position')
  if e.get('ignoreBlock')!=0:why.append('dash_nonstandard_collision_flag')
 else:why.append('mixed_or_multiple_nonsegment_motions')
 if distance is not None:
  if not math.isfinite(distance) or not 1e-4<abs(distance)<=10000:why.append('distance_outside_bounds')
  if len(groups)==1:
   if not near(distance,groups[0]['length']):why.append('native_group_distance_disagrees')
   if set(groups[0]['members'])!={e['pointer'] for e in motion}:why.append('native_group_members_disagree')
 out.update(status='candidate_requires_runtime_QA' if not why else 'excluded',reasons=why,kind=kind,distance=distance,backstep=distance is not None and distance<0,reference=KNOWN.get(r['skill']))
 return out

def main():
 ap=argparse.ArgumentParser();ap.add_argument('snapshot',type=Path);args=ap.parse_args()
 rr=[];done=[]
 for line in args.snapshot.read_text(encoding='utf-8-sig').splitlines():
  p=json.loads(line).get('payload',{})
  if p.get('kind')=='career_motion_behavior':rr.append(p)
  if p.get('kind')=='career_motion_scan_done':done.append(p)
 if not done or done[-1].get('error') or done[-1].get('missing') or done[-1].get('total')!=len(rr):raise ValueError('incomplete snapshot')
 rows=[audit(r) for r in rr]
 output={'source':str(args.snapshot.resolve()),'policy':'Resource candidate plan only. Preserve native signed distance and phases; do not change core or globally enable. Require one exact native default movement group and plain SELF/CAMERA direction. Collision, terrain, per-phase animation and runtime acceptance require independent QA.','candidates':[r for r in rows if r['status']=='candidate_requires_runtime_QA'],'rows':rows}
 (HERE/'all_motion_candidate_plan.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
 print('candidates',[(r['career'],r['skill'],r['kind'],r['distance']) for r in output['candidates']])
 print('excluded',[(r['skill'],r['reasons']) for r in rows if r['status']=='excluded'])
if __name__=='__main__':main()

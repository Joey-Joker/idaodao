"""Inspect retained server evidence only; no game input/process/Store access."""
from pathlib import Path
import argparse,json,re
CORE=Path(__file__).resolve().parents[2]
ROOT=17120001
LEAVES={17120201,17120301,17120401,17120501,17120601,17120801}
def inspect(session):
    if not re.fullmatch('[0-9a-f]{32}',session):raise ValueError('Exact session token required')
    rows=[]
    for line in (CORE/'offline_sessions'/(session+'.server.jsonl')).open(encoding='utf8'):
        try:rows.append(json.loads(line))
        except json.JSONDecodeError:continue # a concurrently appended partial line is not evidence
    accepted=[r for r in rows if r.get('kind')=='career_entry_accepted'and r.get('spell')==ROOT and r.get('accepted')is True]
    result=dict(schema='wudu-xp-public-live-evidence-v1',session=session,read_only_logs=True,
        no_process_access=True,no_game_input=True,physical_keyboard_validation=False,
        status='awaiting_accepted_cast',passed=False)
    if not accepted:return result
    entry=accepted[-1];flow=entry['flow'];at=entry['time']
    requests=[r for r in rows if r.get('kind')=='skill_cast_request'and r.get('spell_id')==ROOT
        and r.get('request_flow')==flow and r.get('time',0)<=at]
    request=requests[-1]if requests else{}
    start=request.get('time',at)
    # One concrete accepted flow; a later different cast closes its phase span.
    newer=[r['time']for r in rows if r.get('kind')=='career_entry_accepted'and r.get('time',0)>at]
    end=min(newer)if newer else at+20
    costs=[r for r in rows if r.get('kind')=='career_world_entry_cost_committed'and r.get('spell')==ROOT
        and r.get('flow')==flow and start<=r.get('time',0)<end]
    phases=[r for r in rows if r.get('kind')=='career_world_entry_phase_committed'and r.get('root')==ROOT
        and r.get('flow')==flow and at<=r.get('time',0)<end]
    hits=[r for r in rows if r.get('kind')=='world_mob_hit'and r.get('spell')==ROOT
        and r.get('resolved')in LEAVES and at<=r.get('time',0)<end]
    result.update(flow=flow,accepted_at=at,request=request,costs=costs,phases=phases,hits=hits,
        unique_targets=sorted({r['actor']for r in hits}),total_applied_damage=sum(r.get('damage',0)for r in hits))
    unselected=request.get('selected_target_id')==0 and request.get('target_type')==3
    damage=any(type(r.get('damage'))is int and r['damage']>0 and len(r.get('hp',()))==2
        and 0<=r['hp'][0]<r['hp'][1] for r in hits)
    complete={r.get('skill')for r in phases}==set(range(17120101,17120901,100))
    good_cost=len(costs)==1 and '4'in costs[0].get('changes',{})
    passed=bool(unselected and damage and good_cost and complete and all(r.get('reason')is None for r in phases))
    result.update(passed=passed,status='verified_unselected_public_damage'if passed else'accepted_cast_evidence_incomplete',
        unselected=unselected,all_eight_phases_observed=complete,one_xp_cost_commit=good_cost)
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--session',required=True);p.add_argument('--output',action='store_true');a=p.parse_args()
    result=inspect(a.session)
    if a.output:
        path=CORE/'static/combat'/(a.session+'_wudu_xp_public_live.json')
        path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in result.items()if k not in('request','costs','phases','hits')},ensure_ascii=False))

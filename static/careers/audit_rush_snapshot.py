"""Conservative audit of actual RUSH+negative-correction resources.

Does not alter gameplay or extrapolate missing behaviors. Requires a collected
read_career_rush.js snapshot. Targets, phases and movement kinds stay explicit.
"""
from pathlib import Path
import argparse,json,math,struct
HERE=Path(__file__).resolve().parent
def same(a,b):return math.isclose(a,b,rel_tol=1e-5,abs_tol=1e-5)
def audit(row):
    events=[e for e in row.get('events',[]) if e.get('group')=='attacker' and e.get('usage')==1 and e.get('strikeType')==0 and e.get('caseType')==0 and e.get('enabled')==1]
    dash=[e for e in events if e['type']==6]
    neg=[e for e in events if e['type']==80]
    why=[]
    if row.get('error'):why.append('snapshot_error')
    if len(dash)!=1:why.append('requires_exactly_one_default_dash')
    # Fresh, uncast 16103001 has no correction (152256), whereas its same native
    # behavior after use has -1700 (145709). Absence is not a missing-Dash error.
    # Do not assume a compiler-derived correction must already be materialized.
    if len(neg)>1:why.append('multiple_default_adjusts')
    if any(e['type'] in (3,5) for e in events):why.append('additional_default_movement')
    if row.get('direction') not in (1,2) or row.get('directionOffset')!=0:why.append('target_or_offset_direction_needs_separate_audit')
    if len(dash)==1:
        d=dash[0]
        words=d.get('words',[])
        if len(words)>4:
            d['distanceMax']=struct.unpack('<f',struct.pack('<I',words[3]))[0]
            d['rotateAngle']=struct.unpack('<f',struct.pack('<I',words[4]))[0]
        if d.get('rotateAngle')!=0:why.append('dash_rotate_angle_requires_separate_audit')
        if d['dashType']!=5:why.append('not_DT_RUSH')
        if d['target']!=1:why.append('target_differs_from_verified_TB')
        if not math.isfinite(d['distance']) or not 0<d['distance']<=10000:why.append('distance_bound')
        if not math.isfinite(d['duration']) or not 0<d['duration']<=10:why.append('duration_bound')
        if len(neg)==1:
            n=neg[0]
            if not same(d['distance'],-n['adjustLength']):why.append('noncancelling_adjust')
            if not same(d['leftTime'],n['leftTime']) or not same(d['duration'],n['duration']):why.append('unpaired_timing')
    result={k:row.get(k) for k in ('career','skill','behavior','direction','directionOffset','selection')}
    result.update(eligible=not why,reasons=why,dash=dash,adjust=neg,
                  correction_status='present' if neg else 'absent_in_snapshot')
    if not why:result.update(distance=dash[0]['distance'],duration=dash[0]['duration'],start_delay=dash[0]['leftTime'])
    return result
def main():
    ap=argparse.ArgumentParser();ap.add_argument('snapshot',type=Path);args=ap.parse_args()
    rows=[];done=[]
    for line in args.snapshot.read_text(encoding='utf-8').splitlines():
        try:p=json.loads(line).get('payload',{})
        except json.JSONDecodeError:continue
        if p.get('kind')=='career_rush_behavior':rows.append(audit(p))
        if p.get('kind')=='career_rush_scan_done':done.append(p)
    if not done or done[-1].get('error') or done[-1].get('missing'):raise ValueError('requires complete non-error bounded snapshot')
    if len(rows)!=done[-1]['total']:raise ValueError('snapshot count mismatch')
    out={'source':str(args.snapshot.resolve()),'policy':'Only one default attacker DT_RUSH, no other movement, SELF/CAMERA zero-offset direction, zero Dash m_fRotateAngle, target=1 matching verified Taibai. AdjustMove may be absent before first use; if present it must match the verified cancellation pattern. Resource audit only; server collision and runtime cast acceptance remain separate.','eligible':[r for r in rows if r['eligible']],'rows':rows}
    (HERE/'audited_rush_profiles.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print('eligible',[(r['career'],r['skill'],r['distance']) for r in out['eligible']]);print('rows',len(rows))
if __name__=='__main__':main()

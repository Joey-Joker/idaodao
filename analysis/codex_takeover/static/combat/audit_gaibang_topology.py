"""Retained-source facts versus inference. No native execution or live reads."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]

def main():
    paths=['static/careers/career_runtime_profiles.json','static/careers/all_motion_candidate_plan.json',
        'static/careers/staged_cast_candidates.json','static/dungeons/event_chain/common_logic/Common_88894565.lua']
    sources=[];data=[]
    for path in paths:
        raw=(CORE/path).read_bytes();sources.append(dict(path=path,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
        data.append(json.loads(raw)if path.endswith('.json')else raw.decode('utf8'))
    rows={r['id']:r for r in data[0]['profiles']['3']['resources']['rows']};root=rows[13400001]
    ids=root['subSkills']['values'];children=[]
    for i,sid in enumerate(ids):
        r=rows[sid]
        children.append(dict(order=i,id=sid,behavior_id=r['behaviorID'],
            gcd_groups=r['gcdGroups']['values'],gcd_lengths_ms=r['gcdLengths']['values'],
            gcd_factors=r['gcdFactors']['values'],declared_children=r['subSkills']['values'],
            logic_pointer=r['logicFunction'],precast_pointer=r['preCastFunction'],
            primitive_damage_words=r['words'][24:29],selection=r['selection']))
    xp=[dict(line=i+1,text=line)for i,line in enumerate(data[3].splitlines())if '13400001'in line]
    wanted=set(ids);motion=[r for r in data[1]['rows']if r.get('skill')in wanted]
    phase=[r for r in data[2]['all_rows']if r.get('skill')in wanted]
    out=dict(schema='original-gaibang13400001-topology-evidence',read_only=True,sources=sources,
        facts=dict(root=13400001,ordered_declared_children=ids,root_behavior=root['behaviorID'],children=children,
            xp_skill_mapping=xp,motion_capture_scope_count=len(data[1]['rows']),
            phase_capture_scope_count=len(data[2]['all_rows']),matching_saved_motion_rows=motion,
            matching_saved_phase_rows=phase,
            saved_behavior_evidence='Exact behavior IDs only in these skill rows; no134001/2/4/5/6/7 animation/event objects recovered by the scoped saved captures above.'),
        inference=dict(status='unknown_native_execution_topology',
            compatible_hypothesis='The XP identity, ordered six-behavior pattern including five repetitions of134005 and staggered GCD lengths are compatible with a multi-stage XP attack.',
            not_proved=['Mutual exclusion among the ten children.','All ten children executing on every single accepted root cast.',
                'GCD lengths being authored animation durations or precise server phase delays.',
                'Which conditions, interruption, phase selection or dispatcher selects each child.']),
        correction=dict(withdrawn_claim='These are variants,not an execution list.',
            replacement='The original vector proves membership/order, while the execution topology remains unknown.',
            local_error='variant_children_require_resolved_spell',local_aggregate_bound=8,
            cap_is_original_topology_evidence=False),
        next_evidence='Read all eight original gate functions for exact root+10children, then original behavior event/animation metadata if needed; do not infer a first-child or full-ten scheduler from names or local limits.')
    (HERE/'gaibang_topology_audit.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('children',len(ids),'behavior objects captured',len(motion),len(phase),'topology unknown')

if __name__=='__main__':main()

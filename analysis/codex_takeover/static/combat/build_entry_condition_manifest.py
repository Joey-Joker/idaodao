"""Freeze source-proven79 roots/declared closure and fixed bounded batches.

Input is the preserved pre-Gaibang normal-route baseline,not moving production.
This generator does not sample a process or add skill IDs/permissions.
"""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
SOURCES=('static/combat/entry_roots_normal_baseline.json','static/combat/entry_roots_requests_baseline.json',
    'static/careers/career_runtime_profiles.json','static/careers/career_skill_profiles.json',
    'static/careers/all_motion_candidate_plan.json','static/careers/staged_cast_candidates.json',
    'static/advanced_skills/tracking_runtime_audit.json','static/combat/65b19ffb1e734b85860f414ad20e25c2_gaibang_phases.json',
    'static/combat/e11e4f34c4b747218a5c93e241d0f82b_gaibang_conditions.json')

def load(path):return json.loads((CORE/path).read_text(encoding='utf-8-sig'))
def stamp(path):
    raw=(CORE/path).read_bytes();return dict(path=path,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())

def build():
    baseline=load(SOURCES[0]);previous=load(SOURCES[1]);profiles=load(SOURCES[2])['profiles']
    roots=baseline['summary']['unsupported_roots']
    if len(roots)!=79 or len({(r['career'],r['spell'])for r in roots})!=79:raise ValueError('Preserved79-root baseline required')
    nonxp={r['entry']for r in previous['requests']}
    if len(nonxp)!=66 or not nonxp<={r['spell']for r in roots}:raise ValueError('Exact66 previous non-XP request join required')
    definitions={};career_ids={};root_rows=[]
    for career in range(14):
        p=profiles[str(career)];defs={r['id']:r for r in p['resources']['rows']}
        ids=set();career_roots=[r['spell']for r in roots if r['career']==career]
        for sid in career_roots:
            if sid not in p['skills']:raise ValueError('Baseline root is not original profile learned entry')
            todo=[sid];seen=set()
            while todo:
                cur=todo.pop(0)
                if cur in seen:continue
                if cur not in defs:raise ValueError('Unproved declared closure ID')
                seen.add(cur);d=defs[cur]
                node=dict(id=cur,group_at8=d['group_at8'],rank_byte=d['byte_at28'],behavior_id=d['behaviorID'],
                    declared_children=d['subSkills']['values'],source_careers=[career])
                if str(cur)in definitions:
                    old=definitions[str(cur)]
                    if any(old[k]!=node[k]for k in ('id','group_at8','rank_byte','behavior_id','declared_children')):raise ValueError('Conflicting original definitions across profiles')
                    old['source_careers']=sorted(set(old['source_careers']+[career]))
                else:definitions[str(cur)]=node
                todo.extend(d['subSkills']['values'])
            ids.update(seen)
            root_rows.append(dict(career=career,root=sid,kind='nonxp'if sid in nonxp else 'xp',
                name=p['skill_names'].get(str(sid)),closure_ids=sorted(seen),
                original_declared_order=list(defs[sid]['subSkills']['values'])))
        career_ids[career]=sorted(ids)
    # Six immutable career-grouped bins:largest bin58 rows,small read windows.
    bins=[dict(name='batch'+str(i+1),careers=[],skill_ids=[])for i in range(6)]
    for career,ids in sorted(career_ids.items(),key=lambda x:(-len(x[1]),x[0])):
        bucket=min(bins,key=lambda b:(len(b['skill_ids']),b['name']))
        bucket['careers'].append(career);bucket['skill_ids']=sorted(set(bucket['skill_ids'])|set(ids))
    for b in bins:
        b['careers'].sort();b['roots']=[r['root']for r in root_rows if r['career']in b['careers']]
        b['record_count']=len(b['skill_ids']);b['estimated_bytes_from_observed11']=round(len(b['skill_ids'])*17438/11)
        b['estimated_rpm_seconds_from_observed11']=round(len(b['skill_ids'])*.1558404/11,3)
        b['max_wrapper_read_bytes']=1048576;b['max_seconds']=10
    allids={sid for b in bins for sid in b['skill_ids']}
    if len(allids)!=325 or sum(len(b['skill_ids'])for b in bins)!=325:raise ValueError('Exact325 disjoint records required')
    manifest=dict(schema='fixed-original79-entry-condition-manifest-v1',version=1,read_only_plan=True,
        sources=[stamp(p)for p in SOURCES],baseline_role='Preserved normal_skill_route_audit before Gaibang production route;not a current unsupported claim.',
        roots=sorted(root_rows,key=lambda r:(r['career'],r['root'])),definitions=definitions,batches=bins,
        allowed_profile_ids=sorted({r['id']for p in profiles.values()for r in p['resources']['rows']}),
        summary=dict(roots=79,nonxp_roots=66,xp_roots=13,unique_records=325,batches=6,
            largest_batch=max(b['record_count']for b in bins),
            estimated_all_bytes_from_observed11=round(325*17438/11)),
        budget_policy='Per fixed batch<=1MiB actual RPM/10s;reader960KiB leaves64KiB wrapper guards.Unknown expression complexity may exhaust a batch and must fail visibly,never become null.',
        estimate_caveat='Observed e11e11-row sample extrapolation only,not a guarantee;6fixed bins conservatively reduce unknown full-QS cost.',
        forbidden=['Arbitrary CLI skill/address/output/source IDs','Inferred ID arithmetic','Executing QS/Lua','Implicit child dispatch or skill permission edits'])
    # Coverage differentiatespartial animations/motion from full compact records.
    coverage={}
    def mark(bid,kind,source):coverage.setdefault(int(bid),[]).append(dict(kind=kind,source=source))
    for row in load(SOURCES[4])['rows']:
        if row.get('behavior'):mark(row['behavior'],'default_motion_subset',SOURCES[4])
    for row in load(SOURCES[5])['all_rows']:
        if row.get('behavior'):mark(row['behavior'],'attacker_animation_phase_subset',SOURCES[5])
    for row in load(SOURCES[6])['behaviors']:mark(row['id'],'selected_event_summary',SOURCES[6])
    for row in load(SOURCES[7])['phase_resources']['behaviors']['rows']:mark(row['id'],'full_compact_structure_type0_timing_other_types_vtable_only',SOURCES[7])
    root_coverage=[];needed=set();full_needed=set()
    for root in manifest['roots']:
        bids=sorted({definitions[str(sid)]['behavior_id']for sid in root['closure_ids']if definitions[str(sid)]['behavior_id']})
        missing=[bid for bid in bids if bid not in coverage]
        missing_full=[bid for bid in bids if not any(c['kind'].startswith('full_compact_structure')for c in coverage.get(bid,[]))]
        needed.update(missing);full_needed.update(missing_full)
        root_coverage.append(dict(career=root['career'],root=root['root'],behavior_ids=bids,
            coverage={str(bid):coverage.get(bid,[])for bid in bids},missing_any_evidence=missing,missing_full_compact_structure=missing_full))
    behavior_doc=dict(schema='fixed79-entry-behavior-coverage-v1',read_only_plan=True,sources=[stamp(p)for p in SOURCES[2:8]],
        roots=root_coverage,missing_behavior_ids=sorted(needed),missing_full_compact_behavior_ids=sorted(full_needed),
        all_behavior_ids=sorted({bid for r in root_coverage for bid in r['behavior_ids']}),
        boundaries=['A partial motion/Animation summary is not complete behavior or original server timing.',
            'Full compact source still leaves unknown event layouts;vtable-only objects are not full decoded effects.'])
    return manifest,behavior_doc

if __name__=='__main__':
    manifest,behavior=build()
    for name,data in [('entry_condition_manifest.json',manifest),('entry_behavior_coverage.json',behavior)]:
        (HERE/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(manifest['summary']);print([(b['name'],b['careers'],b['record_count'],b['estimated_bytes_from_observed11'])for b in manifest['batches']])
    print('behaviors',len(behavior['all_behavior_ids']),'missing_any',len(behavior['missing_behavior_ids']),'missing_full',len(behavior['missing_full_compact_behavior_ids']))

"""Independent read-only source/resource audit; outputs only this folder."""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--capture', type=Path)
    args = ap.parse_args()
    catalog = read(ROOT/'static/careers/career_skill_profiles.json')['careers'][5]
    profile = read(ROOT/'static/careers/career_runtime_profiles.json')['profiles']['5']
    skills = {s['skill_id']:s for s in catalog['principal_skills']}
    old_hash = read(ROOT/'static/feature_resources/runtime_20261029_082307/skills.json')
    observed = [r for r in old_hash['rows'] if (17104000<=r['id']<17105000 or 17111000<=r['id']<17112000)]
    motion = read(ROOT/'static/careers/all_motion_candidate_plan.json')
    phases = read(ROOT/'static/careers/staged_cast_candidates.json')
    rows = []
    for sid in (17104001,17111001,17131101):
        row = skills[sid]
        definition = row['definition']
        passive = bool((definition['words'][15]>>16)&255)
        branch = profile['branches'].get(str(sid))
        rows.append(dict(id=sid,name=row['name'],career=5,symbol=row['symbol'],
            passive=passive,learned=sid in profile['skills'],branch=branch,
            current_route_restriction='unsupported_career_branch' if passive or (not definition.get('behaviorID') and not branch) else None,
            original_definition=definition,acquisition=row['acquisition_text'],
            native_motion=[r for r in motion['rows'] if r['skill']==sid],
            native_phase=[r for r in phases.get('all_rows',[]) if r.get('skill')==sid]))
    output = dict(career=5,rows=rows,observed_related_hash_entries=observed,
        source_provenance=['static/careers/career_skill_profiles.json',
            'static/careers/career_runtime_profiles.json',
            'static/feature_resources/runtime_20261029_082307/skills.json',
            'static/careers/all_motion_candidate_plan.json','static/careers/staged_cast_candidates.json'],
        limits=['Observed adjacent IDs are resource-discovery candidates, not inferred child routing.',
                'No effect, resource threshold, duration or target rule is guessed from names.',
                '17131101 is original passive and must not be converted into an active attack.'])
    if args.capture:
        packets = [json.loads(line).get('payload',{}) for line in args.capture.read_text(encoding='utf-8-sig').splitlines()]
        output['capture_source'] = str(args.capture.resolve())
        output['captures'] = [p for p in packets if p.get('kind','').startswith('advanced_skill')]
    (HERE/'advanced_skill_audit.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print([(r['id'],r['name'],r['current_route_restriction']) for r in rows])


if __name__ == '__main__':
    main()

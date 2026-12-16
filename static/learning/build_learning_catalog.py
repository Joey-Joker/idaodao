"""Reproducible learning UI/accessibility audit; not a playable cast claim."""
from pathlib import Path
from collections import Counter
import hashlib,json,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path.insert(0,str(CORE))
from native_offline_learning import catalog,decorate_profile,source
from career_profiles import load_profiles
from static.learning.resource_reader import FIXED_IDS


def build():
    data=catalog();profiles=load_profiles(130);scope=[]
    for career,profile in profiles.items():
        out=decorate_profile(profile);meta=out['_offline_learning']
        scope.append(dict(career_id=career,name=profile['name'],level=130,skills_before=profile['skills'],skills_after=out['skills'],
            added_ids=meta['added_ids'],intrinsic_ids=meta['intrinsic_ids'],mainquest_compensation_ids=meta['mainquest_compensation_ids'],blocked=meta['blocked']))
    requests=[]
    for sid in FIXED_IDS:
        item=data['rows'].get(sid);row=data['resources'].get(sid)
        requests.append(dict(skill_id=sid,catalog_present=item is not None,resource_present=row is not None,
            group_id=row.get('group_at8')if row else None,rank=row.get('byte_at28')if row else None,
            behavior_id=row.get('behaviorID')if row else None,
            classification=item['family']if item else'original_starter_rank2_not_independent_learning',
            rank_one_non_intrinsic_definition=bool(item and item['rank_one_root']and not item['intrinsic']and not item['passive'])))
    rows=sorted(data['rows'].values(),key=lambda r:r['skill_id'])
    return dict(schema='offline-learning-accessibility-audit-v1',no_live_operations=True,policy=data['policy'],
        sources=[*data['sources'],source('native_offline_learning.py'),source('static/learning/build_learning_catalog.py')],
        summary=dict(total=len(rows),families=dict(Counter(r['family']for r in rows)),careers=14,
            principal_with_explicit_character_level=sum(r['family']=='career'and r['original_min_level']is not None for r in rows),
            fixed_resource_requests=len(requests),missing_requested_definitions=[r['skill_id']for r in requests if not r['resource_present']]),
        rows=rows,resource_requests=requests,level130_profiles=scope,differences=data['differences'],
        limits=['Original UI metadata and FullSkill definitions are acquisition/routing evidence,not proof of complete server skill effects.',
                'Wenxin fusion state,selection,persistence and normal cast routes are delegated to the separate original-mapping fusion adapter.',
                'No original character quest completion or unidentified book/identity unlock is manufactured.',
                'CPU187/15F and temp-shortcut tests do not validate live icon rendering,input or native terrain movement.'])


if __name__=='__main__':
    out=build();(HERE/'learning_catalog.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    # This independent domain belongs to original career/fusion sources.
    # Common-skill learning policy/cache revisions must not invalidate the
    # unrelated fusion producer's static source lease.
    supplementary_sources=[source(p)for p in('static/careers/career_skill_profiles.json','static/careers/career_runtime.json',
        'static/feature_resources/SkillExplainCfgClientTable_0_rows.json','static/learning/WenxinSpellMergeTable_rows.json',
        'static/learning/WenxinSpellMergeTable.xml','static/learning/WenxinCommTable.xml')]
    (HERE/'supplementary_catalog.json').write_text(json.dumps(dict(schema='original-supplementary-learning-catalog-v1',
        sources=supplementary_sources,rows=[r for r in out['rows']if r['family']in('career_fusion','career_idle')]),ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(out['summary'],ensure_ascii=False,indent=2))

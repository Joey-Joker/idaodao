"""Validate observed CD bindings against all14 career slot/learned/branch IDs."""
from pathlib import Path
import argparse,copy,hashlib,json,math
HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]


def build(source):
    source=Path(source).resolve();raw=source.read_bytes()
    captured=json.loads(raw.decode('utf8'));meta=captured['snapshot_meta']
    if captured.get('read_only') is not True or captured.get('method')!='ReadProcessMemory':
        raise ValueError('original read-only capture required')
    if meta.get('truncated') or meta.get('missing'):raise ValueError('incomplete CD binding capture')
    rows={}
    for row in captured['rows']:
        for key,lo,hi in (('id',1,2**31-1),('cd_id',1,2**31-1),('native_cd_ms',0,2**31-1)):
            if type(row.get(key)) is not int or not lo<=row[key]<=hi:
                raise ValueError('invalid original CD field '+key)
        if row['id'] in rows:raise ValueError('duplicate original CD record')
        rows[row['id']]=row
    if set(meta['requested'])!=rows.keys():raise ValueError('capture request/result differs')
    profile_path=BASE/'static/careers/career_runtime_profiles.json'
    profile_raw=profile_path.read_bytes();profiles=json.loads(profile_raw.decode('utf8'))['profiles']
    if set(map(int,profiles))!=set(range(14)):raise ValueError('14career source changed')
    coverage=[];mismatches=[];resource_ids=set()
    for cid,profile in profiles.items():
        needed=set(profile['skills'])|set(profile['main_slots'])|set(map(int,profile['branches']))|set(profile['branches'].values())
        absent=sorted(needed-rows.keys())
        if absent:raise ValueError('career '+cid+' missing '+str(absent))
        originals={r['id']:r for r in profile['resources']['rows']}
        resource_ids|=originals.keys()
        for skill in needed:
            original=originals.get(skill)
            if original is not None and 'cdLength' in original:
                value=original['cdLength']
                if type(value) not in (int,float) or not math.isfinite(value):
                    raise ValueError('invalid original FullSkill CD length')
                if int(value)!=rows[skill]['native_cd_ms']:
                    mismatches.append({'career':int(cid),'skill_id':skill,'FullSkill_cdLength':value,
                        'captured_native_cd_ms':rows[skill]['native_cd_ms']})
        coverage.append({'career':int(cid),'name':profile.get('name'),'required':len(needed),
            'missing':[],'main_slots':[{'slot':i+1,'skill_id':s,'cd_id':rows[s]['cd_id'],
                'native_cd_ms':rows[s]['native_cd_ms']} for i,s in enumerate(profile['main_slots'])],
            'branches':[{'entrance':int(k),'resolved':v,'entrance_cd_id':rows[int(k)]['cd_id'],
                'resolved_cd_id':rows[v]['cd_id']} for k,v in profile['branches'].items()]})
    return {'schema':'original-skill-cd-bindings','version':1,
        'source':{'path':str(source.relative_to(BASE)),'length':len(raw),
            'sha256':hashlib.sha256(raw).hexdigest(),'session':captured['session'],
            'game':captured['game'],'method':captured['method']},
        'career_source':{'path':str(profile_path.relative_to(BASE)),
            'sha256':hashlib.sha256(profile_raw).hexdigest()},
        'rows':[copy.deepcopy(rows[k]) for k in sorted(rows)],'coverage':coverage,
        'missing_required':[],'FullSkill_duration_mismatches':mismatches,
        'additional_resource_ids_not_captured':sorted(resource_ids-rows.keys()),
        'policy':'Type1 uses captured cd_id. For shortcut display resolve the original entrance/UI spell, not automatically the accepted visual child. total_ms remains the authoritative committed original-metadata duration. GCD groups are evidence only and not automatically applied.'}


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('source');args=ap.parse_args()
    result=build(args.source);dest=HERE/'skill_cd_bindings.json'
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({'path':str(dest),'rows':len(result['rows']),'careers':len(result['coverage']),
        'missing_required':result['missing_required'],'duration_mismatches':result['FullSkill_duration_mismatches'],
        'unrequested_resource_ids':len(result['additional_resource_ids_not_captured'])},ensure_ascii=False))

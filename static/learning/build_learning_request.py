"""Exact original learning candidates; a request manifest is not a grant."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]


def build():
    root=CORE/'static/feature_resources';sources=[];ids=set()
    for index in(1,2):
        path=root/f'SkillExplainCfgClientTable_{index}_rows.json';raw=path.read_bytes()
        sources.append(dict(path=str(path.relative_to(CORE)).replace('\\','/'),sha256=hashlib.sha256(raw).hexdigest()))
        for row in json.loads(raw):
            symbol=row.get('SkillGroupStringID','')
            if symbol.startswith('SKILLL_QG_')or symbol in('SKILLL_JH_anqi_Lv1','SKILLL_JH_DaZuo_Lv1','SKILLL_JH_ZhuanZhu'):
                ids.add(int(row['SkillGroupID']))
    path=CORE/'static/careers/equipment_profiles.json';raw=path.read_bytes()
    sources.append(dict(path=str(path.relative_to(CORE)).replace('\\','/'),sha256=hashlib.sha256(raw).hexdigest()))
    # Only category/audit acquisition sources are requested. Child/rank2 is
    # read for classification, never automatically made an independent skill.
    starter={1101000,1101010,1105001,1107002,1107005,1107006,1107007,1107008,2102001,2105001,2106001,2107001,2120001}
    actual={sid for p in json.loads(raw)['profiles'].values()for sid in p['newbie_skills']}
    if not starter<=actual:raise ValueError('Original starter learning IDs changed')
    ids.update(starter)
    return dict(schema='offline-learning-exact-resource-requests-v1',read_only=True,skill_ids=sorted(ids),sources=sources,
        scope='Exact QG explanation roots,three JH mainquest roots,and source-listed starter actions. No ID arithmetic or learned grant.')


if __name__=='__main__':
    data=build();path=HERE/'resource_request.json';path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(path=str(path),requested=len(data['skill_ids']),ids=data['skill_ids']),ensure_ascii=False))

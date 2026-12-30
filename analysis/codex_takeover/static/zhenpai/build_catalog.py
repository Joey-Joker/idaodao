"""从保留原表与只读采集生成镇派规则，校验所有部位属性。"""
from pathlib import Path
import hashlib,json,re,sys,xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE))
from additional_attributes import normalize


def main():
    source=HERE/'a352e2b7a20141829ac91cfd3a3407e3_resources.json'
    captured=json.loads(source.read_bytes())['conditions']
    if not captured['capture_complete']:raise ValueError('镇派采集不完整')
    def rows(name):
        raw=(HERE.parent/'equipment'/(name+'.xml')).read_bytes()
        return [r.attrib for r in ET.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw)).iter()if r.get('nId')]
    careers={r['enum']:r['career_id']for r in json.loads((HERE.parent/'careers/career_skill_profiles.json').read_bytes())['careers']};careers['AC_NONE']=-1
    bases={}
    for r in rows('ZhenPaiBaseTable'):
        group=int(r['nGroup']);level=int(r['nLevel']);aid=int(r['nShuXingId'])
        if normalize(aid)['unresolved_nonzero']:raise ValueError('镇派属性未解析')
        bases.setdefault(str(careers[r['nCareer']]),{}).setdefault(r['nEquipPos'],{})[str(level)]=dict(position=int(r['nEquipPos']),career=careers[r['nCareer']],group=group,level=level,
            attr_id=aid,materials=[dict(template_id=int(t),count=int(n))for t,n in zip(r['nNeedItemId'].split(';'),r['nNeedItemNum'].split(';'),strict=True)],
            money=int(r['nNeedMoney']),fashion=int(r.get('nFashionId',0)),can_awaken=r['nEnableCuixing']=='TRUE',
            awaken_item=int(r.get('nCuixingNeedItem',0)),awaken_count=int(r.get('nCuixingNeedItemNum',0)),awaken_money=int(r.get('nCuixingMoney',0)),
            awaken_fashion=int(r.get('nCuixingFashionId',0)),decorator=int(r.get('nCuixingSkillDeco',0)))
    groups=[]
    for r in rows('ZhenPaiGroupTable'):
        groups.append(dict(groups=list(map(int,r['nZhenPaiGroup'].split(';'))),counts=list(map(int,r['nZhenPaiGroupNum'].split(';'))),
            skills=list(map(int,r['nSkillGroups'].split(';'))),thresholds=list(map(int,r.get('nSkillLevelThreshold','').split(';')))if r.get('nSkillLevelThreshold')else[],
            career=careers.get(r.get('nCareer'),-1)))
    legacy={r['nEquipId']:dict(group=int(r['nCuilianGroup']),level=int(r['nCuilianLevel']),cuixing=r['nIsCuixing']=='TRUE',
        grants=[int(r['nEqiupIdPVE']),int(r['nEqiupIdPVP'])])for r in rows('ZhenPaiFenliTable')}
    files=[source,*[HERE.parent/'equipment'/(n+'.xml')for n in ('ZhenPaiBaseTable','ZhenPaiGroupTable','ZhenPaiFenliTable')]]
    result=dict(version=1,sources=[dict(path=str(p.relative_to(CORE)),sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in files],
        bases=bases,groups=groups,legacy=legacy,rows={str(r['id']):r for r in captured['skills']['rows']},
        ranks={g:{str(r['byte_at28']):r['id']for r in captured['skills']['rows']if r['id']in ids}for g,ids in captured['groups'].items()})
    (HERE/'catalog.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(dict(careers=len(bases)-1,levels=sum(len(v)for c in bases.values()for v in c.values()),skills=len(result['rows']),legacy=len(legacy)))


if __name__=='__main__':main()

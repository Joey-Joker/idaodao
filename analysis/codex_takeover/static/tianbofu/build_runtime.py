"""从已保留的原表构建天波府挑战所需的最小目录。"""
import hashlib,json,mmap,re,sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
sys.path.insert(0,str(BASE/'static/dungeons'))
from extract_single_longshoushan import xml

def main():
    source=HERE/'resources.json'
    extracted=json.loads(source.read_text('utf8'))
    definitions={}
    with (BASE.parents[1]/'analysis/server_build/out/tablebin_decomp.bin').open('rb')as h,mmap.mmap(h.fileno(),0,access=mmap.ACCESS_READ)as data:
        for row in extracted['npcs']:
            tid=int(row['attributes']['dwNpcID'])
            if not(2600001<=tid<=2600500 or 2640001<=tid<=2640500 or 2680001<=tid<=2680095):continue
            at=row['offset'];end=data.find(b'</mNpcProperty>',at,at+30000)
            root=xml(bytes(data[at:end+len(b'</mNpcProperty>')]))
            definitions[str(tid)]=dict(attributes=row['attributes'],
                skills=[int(e.get('v'))for e in root.iter('astFightSpellArray')if e.get('v')])
    tables=json.loads((BASE/'static/dungeons/all_tower_resources.json').read_text('utf8'))
    levels=[]
    for cls in ('TowerNormalTable','TowerEliteTable'):
        variants=[t['rows']for t in tables if t['table_class']==cls]
        # 两份将领表仅开放日期不同，均已开放；核对实际使用的关卡字段。
        used=('nTowerID','nOpenLevelMin','nPlaneID','nRewardID','nDamageDecoID')
        if any([[r[k]for k in used]for r in v]!=[[r[k]for k in used]for r in variants[0]]for v in variants):
            raise ValueError('天波府关卡原表存在冲突')
        levels.append(variants[0])
    variants=[t['rows']for t in tables if t['table_class']=='TowerExpeditionTable']
    used=('nTowerID','nOpenLevelMin','nPlaneID','nRewardID','nDamageDecoID')
    if any([[r[k]for k in used]+[r.get('bIsBossLevel','FALSE')]for r in variant]
        !=[[r[k]for k in used]+[r.get('bIsBossLevel','FALSE')]for r in variants[0]]for variant in variants[1:]):
        raise ValueError('天波府远征关卡原表存在冲突')
    expedition_levels=variants[0]
    rewards_source=BASE/'static/mall/medal_resources/common_reward_ptt_decoded_20261112.json'
    wanted={int(r['nRewardID'])for mode in levels for r in mode}
    rewards={}
    for r in json.loads(rewards_source.read_bytes()):
        if r['m_nId']not in wanted:continue
        extra=('m_nFriendlyValue','m_iFriendlyValueOpId','m_nXiuwei',
            'm_nTitleIdArray','m_nAchvIdArray','m_nForceIdArray','m_nForcePointArray','m_nTongXinExp',
            'm_nMentorPointForAllMaster','m_nScoreTypeArray','m_nScoreNumArray')
        if any(r[k]for k in extra):raise ValueError('天波府奖励含未接入的非实物奖励 '+str(r['m_nId']))
        if r['m_nMoneyTypeArray']not in([], [1]):raise ValueError('天波府奖励币种未接入')
        rewards[str(r['m_nId'])]=dict(items=[dict(template=tid,count=count,bound=bool(bound))for tid,count,bound in
            zip(r['m_nItemIdArray'],r['m_nItemNumArray'],r['m_nItemBindArray'],strict=True)],
            bound_silver=sum(r['m_nMoneyNumArray']))
    if len(rewards)!=len(wanted):raise ValueError('天波府奖励原表不完整')
    points=[]
    for name in ('otherbin_designer_216368816.bin','otherbin_designer_51519094.bin'):
        raw=(BASE/'static/npc'/name).read_bytes()
        points.append([dict(e.attrib)for e in xml(raw).iter('DesignerItem')
            if e.get('NPCID')in('2600001','2640001','2680001')])
    result=dict(levels=levels,expedition_levels=expedition_levels,definitions=definitions,placements=points,rewards=rewards,
        sources=[dict(path=p.relative_to(BASE).as_posix(),sha256=hashlib.sha256(p.read_bytes()).hexdigest())
            for p in(source,BASE/'static/dungeons/all_tower_resources.json',rewards_source)])
    path=HERE/'runtime.json';path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print('levels',list(map(len,levels)),'npcs',len(definitions),'placements',list(map(len,points)),'rewards',len(rewards))

if __name__=='__main__':main()

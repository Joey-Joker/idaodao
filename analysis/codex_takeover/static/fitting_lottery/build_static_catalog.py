"""保留原始字段及数组，汇总神池配置；不补造缺失的权重和活动表。"""
from pathlib import Path
import hashlib,json,re,xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent

def rows(path):
    text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',path.read_text(encoding='utf8-sig'))
    root=ET.fromstring(text.replace('[NewObj]','NewObj'))
    result={}
    for entry in root.iter():
        if entry.get('nId') is None:continue
        row=dict(entry.attrib)
        arrays={child.tag:[dict(value.attrib) for value in child] for child in entry}
        if arrays:row['arrays']=arrays
        result[entry.get('nId')]=row
    return result

def main():
    cfg_source=HERE/'SSRCfgTable_1875179895.xml'
    group_source=HERE/'SSRGroupTable_595520403.xml'
    cfgs={key:row for key,row in rows(cfg_source).items() if 'ShenChi' in row['nIdName'] or 'ShenChibangding' in row['nIdName']}
    all_groups=rows(group_source)
    referenced={str(value['v']) for row in cfgs.values() for key,values in row['arrays'].items()
                if key in ('nOutputGroupArray','nFirstDrawGroupArray','nInitDrawGroupArray','nCountGroupArray') for value in values}
    referenced.update(row['iExtraGroupId'] for row in cfgs.values() if 'iExtraGroupId' in row)
    groups={key:all_groups[key] for key in sorted(referenced,key=int)}
    doc=dict(schema='tianya-fitting-lottery-static-catalog-v1',
        sources=[dict(file=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in (cfg_source,group_source)],
        configs=cfgs,groups=groups,
        unresolved=['LuckyDrawTable 活动数据未恢复','ConditionRewardTable 奖励数据未恢复',
                    '神池组缺少 nWeight 字段；不能把展示优先级或缺失值当作原概率'],
        missing_weight_groups=[int(key) for key,row in groups.items() if 'nWeight' not in row])
    (HERE/'static_catalog.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print('configs',len(cfgs),'groups',len(groups),'missing_weights',len(doc['missing_weight_groups']))

if __name__=='__main__':main()

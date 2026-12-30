"""从已保存原SkillLogical_Fashion解密载体提取六个天地世相技能说明。"""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
sys.path.insert(0,str(CORE/'static/mall/fashion_resources'))
import parse_skill_logical_source as original
IDS=(20201707,20201834,20201910,20201963,20201970,20202064)
FIELDS={'name':'m_kSkillName','tips':'m_kTipsFunction','decorative':'m_kTipsDecorative','icon':'m_kIconName','jianghu_desc':'m_sJiangHuDesc'}


def main():
    raw=original.SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=original.SOURCE_SHA:raise ValueError('Original SkillLogical Fashion source changed')
    parsed=original.parse(raw)
    rows=[r for r in parsed['rows']if r['fields']['m_nSkillID']in IDS]
    if tuple(r['fields']['m_nSkillID']for r in rows)!=IDS:raise ValueError('Six original weather skill descriptions required')
    output=[]
    for row in rows:
        entry=dict(id=row['fields']['m_nSkillID'],**{key:row['fields'][field]for key,field in FIELDS.items()})
        entry['source_record']=dict(offset=row['offset'],length=row['length'],sha256=row['sha256'])
        entry['source_fields']={key:dict(field=field,offset=row['spans'][field][0],length=row['spans'][field][1]-row['spans'][field][0])for key,field in FIELDS.items()}
        output.append(entry)
    paths=[original.SOURCE,original.SCHEMA,Path(original.__file__),Path(__file__)]
    document=dict(schema='original-tiankonghe-skill-descriptions-v1',sources=[dict(path=str(p.relative_to(CORE)).replace('\\','/'),sha256=hashlib.sha256(p.read_bytes()).hexdigest())for p in paths],
        provenance=dict(method='Original SkillLogical Fashion binary field-order parser; all 1587 records and complete footer verified',rows_parsed=len(parsed['rows']),bytes_parsed=parsed['bytes'],footer=parsed['footer']),rows=output)
    destination=HERE/'skill_descriptions.json'
    with destination.open('x',encoding='utf8')as stream:json.dump(document,stream,ensure_ascii=False,indent=2)
    print(json.dumps(output,ensure_ascii=False,indent=2))


if __name__=='__main__':main()

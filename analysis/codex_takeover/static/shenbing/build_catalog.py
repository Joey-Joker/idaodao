"""Canonical original Shenbing resources; never invent costs or unlock rules."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent
TABLES=('ShenbingPttTable','ShenbingLevelPttTable','ZhiliaoPttTable','ZhiliaoLevelPttTable','ShenbingExtraDescTable','ZhiliaoExtraDescTable')
KEYS=dict(zip(TABLES,('m_nShenbingId','m_nShenbingLevelId','m_nZhiliaoId','m_nZhiliaoLevelId','m_nShenbingId','m_nZhiliaoId')))
def build(path):
    path=Path(path);raw=path.read_bytes();tables={name:[] for name in TABLES};declared={};done={};errors=[]
    for line in raw.splitlines():
        event=json.loads(line);event=event.get('payload',event)
        name=event.get('name')
        if name not in tables:continue
        kind=event.get('kind')
        if kind=='shenbing_resource_table':declared[name]=event
        elif kind=='shenbing_resource_rows':tables[name].extend(event['rows'])
        elif kind=='shenbing_resource_done':done[name]=event['count']
        elif kind=='shenbing_resource_error':errors.append(event)
    if errors:raise ValueError('Incomplete original resources: '+str(errors))
    for name,rows in tables.items():
        if name not in done or declared[name]['count']!=len(rows) or done[name]!=len(rows):raise ValueError('Resource count mismatch '+name)
        if not rows:raise ValueError('Original resource table not loaded '+name)
        ids=[r[KEYS[name]] for r in rows]
        if len(ids)!=len(set(ids)):raise ValueError('Duplicate resource IDs '+name)
    catalog=json.loads((HERE.parent/'mall/item_catalog.json').read_text(encoding='utf-8'))['items']
    by_table={name:{str(row[KEYS[name]]):row for row in rows} for name,rows in tables.items()}
    xml_path=HERE/'catalog_xml.json'
    comparison={}
    if xml_path.exists():
        xml=json.loads(xml_path.read_text(encoding='utf-8'))
        important=('m_nMinActorLevel','m_nMoney2Cost','m_nMoney14Cost','dwCostItemIdArray','m_nCostItemNumArray','m_nZhiliaoNum','m_nZhiliaoLevel','m_nSkillIdArray','m_nSkillDecoIdArray','m_nBuffBehaviorId')
        for name,rows in by_table.items():
            old=xml['tables'][name];diff=[];omitted={}
            for key,row in rows.items():
                previous=old.get(key)
                if previous is None:continue
                for field in important:
                    if field not in row:continue
                    if field in previous and previous[field]!=row[field]:diff.append(dict(row_id=int(key),field=field,xml=previous[field],native=row[field]))
                    if field in ('m_nMoney2Cost','m_nMoney14Cost') and field not in previous:omitted.setdefault(field,{}).setdefault(str(row[field]),0);omitted[field][str(row[field])]+=1
            comparison[name]=dict(native_count=len(rows),xml_count=len(old),native_only=sorted(set(rows)-set(old)),xml_only=sorted(set(old)-set(rows)),explicit_field_differences=diff,xml_omitted_money_native_values=omitted)
        (HERE/'native_xml_comparison.json').write_text(json.dumps(comparison,ensure_ascii=False,indent=2),encoding='utf-8')
    cost_rows={};unresolved=[]
    for name in ('ShenbingLevelPttTable','ZhiliaoLevelPttTable'):
        cost_rows[name]={}
        for row in tables[name]:
            key=str(row[KEYS[name]]);ids=row['dwCostItemIdArray'];counts=row['m_nCostItemNumArray']
            valid=len(ids)==len(counts) and all(type(v) is int and v>=0 for v in counts+[row['m_nMoney2Cost'],row['m_nMoney14Cost']])
            if not valid:unresolved.append(dict(table=name,row_id=int(key),reason='Invalid parallel cost arrays or negative cost'))
            items=[dict(template_id=i,quantity=n,name=catalog.get(str(i),{}).get('name')) for i,n in zip(ids,counts)] if len(ids)==len(counts) else None
            cost_rows[name][key]=dict(valid=valid,money={'2':row['m_nMoney2Cost'],'14':row['m_nMoney14Cost']},items=items,
               minimum_actor_level=row['m_nMinActorLevel'],achievement_ids=row['dwAchvIdArray'],quest_ids=row['dwQuestIdArray'],
               plot_ids=row['m_nPlotIdArray'],event_ids=row['m_nEventIdArray'],skill_ids=row['m_nSkillIdArray'],skill_deco_ids=row['m_nSkillDecoIdArray'],
               source=dict(table=name,row_id=int(key)))
    linked={}
    for key,row in by_table['ShenbingPttTable'].items():
        levels=[r for r in tables['ShenbingLevelPttTable'] if r['m_nShenbingId']==int(key)]
        levels.sort(key=lambda r:r['m_nShenbingLevel'])
        linked[key]=dict(original=row,level_row_ids=[r['m_nShenbingLevelId'] for r in levels],
            zhiliao=[dict(original=by_table['ZhiliaoPttTable'].get(str(i)),level_row_ids=[r['m_nZhiliaoLevelId'] for r in tables['ZhiliaoLevelPttTable'] if r['m_nZhiliaoId']==i],
                          extra_description=by_table['ZhiliaoExtraDescTable'].get(str(i))) for i in row['m_nZhiliaoIdArray']],
            extra_description=by_table['ShenbingExtraDescTable'].get(key))
    skill_path=HERE.parent/'feature_resources/SkillExplainCfgClientTable_1_rows.json'
    skill_rows=json.loads(skill_path.read_text(encoding='utf-8'))
    skill_rows=[r for r in skill_rows if 'OpenShenBingJiaZiPanel' in r.get('ContentStr','')]
    xml_tables=json.loads((HERE/'resource_tables.json').read_text(encoding='utf-8'))
    abilities=[r for table in xml_tables if table['source']['name']=='Data.Table.Qiaoxue.QiaoxueShenBingAbilityTable' for r in table['rows'] if 'nID' in r['attributes']]
    result=dict(schema='original-shenbing-resources',version=1,source=dict(path=str(path.resolve()),sha256=hashlib.sha256(raw).hexdigest(),tables=declared),
                enums=dict(ShenBingGrade={'0':'SHEN_BING_GRADE_LOW','1':'SHEN_BING_GRADE_MIDDLE','2':'SHEN_BING_GRADE_HIGH'},
                           ShenBingQuality={**{str(i):f'SHEN_BING_QUALITY_{i+1}' for i in range(6)},'6':'SHEN_BING_QUALITY_INVALID'}),
                semantics=dict(costs='Exact resource fields. Activation uses Shenbing level0; upgrades look up(shenbingId,targetLevel). Current prerequisite arrays have no nonzero entries; unproved future gates must fail closed.',
                               money2='Original field labels碎银, but native gate accepts银两+碎银 total. Deduction order belongs to explicit local transaction policy.',
                               money14='神魄, original currency14, current wallet slot13 in6CD.',
                               descriptions='Original resource strings; no inferred stat application.',
                               ownership='Shenbing level0 is activated; Zhiliao becomes activated at level1. Zhiliao timestamp is absolute ready-at; all2256 current cooldown fields are0.'),
                tables=by_table,shenbing=linked,cost_rows=cost_rows,skill_explain=skill_rows,qiaoxue_ability_resources=abilities,xml_comparison=comparison,unresolved=unresolved)
    (HERE/'catalog.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(tables={n:len(r) for n,r in tables.items()},shenbing=len(linked),unresolved=unresolved),ensure_ascii=False))
if __name__=='__main__':build(sys.argv[1])

"""Pure normalized Xinfa attribute sources, with auditable slot weights.

Additional IDs refer to EquipAdditionalTable, never SkillData.
Old completed-stage AddAttrIDs replace history-node contributions; only the
current topology's active nodes remain separate. Collection is applied once.
"""
import json
from pathlib import Path
from functools import lru_cache
from decimal import Decimal
import xinfa_catalog as catalog
from xinfa_nodes import attributes_for_row
from jingmai_catalog import node_tables

ROOT=Path(__file__).resolve().parent/'static'
@lru_cache(None)
def globals_row():
    tables=json.loads((ROOT/'jingmai/resource_tables.json').read_text('utf-8'))
    table=next(t for t in tables if t['source']['name'].endswith('AcupointGlobalTable'))
    return next(e['attributes'] for e in table['rows'] if 'm_fMajorAttrRate' in e['attributes'])
@lru_cache(None)
def additional_rows():
    rows=json.loads((ROOT/'xinfa/additional_attribute_rows.json').read_text('utf-8'))
    result={r['id']:r for r in rows}
    if len(result)!=len(rows):raise ValueError('重复原始额外属性ID')
    return result
def slot_weights(jingmai_progress,xinfa_progress=None):
    # Native3021E60: GlobalTable[0..4] + each current meridian node's
    # float Assis1..4 terms at parsed Normal row+F0/F4/F8/FC.
    source=globals_row()
    rates=[Decimal(source['m_fMajorAttrRate'])]+[Decimal(source[f'm_fAssis{i}AttrRate']) for i in range(1,5)]
    levels,topology=node_tables()
    for node in jingmai_progress.get('nodes',[]):
        place=topology.get((node['channel'],node['position']))
        if place is None:raise ValueError('未知经脉倍率节点')
        value=levels.get((int(place['m_nAcupointGroup']),node['level']))
        if value is None:raise ValueError('未知经脉倍率等级')
        for slot in range(1,5):rates[slot]+=Decimal(value.get(f'm_fAssis{slot}AttrRate','0'))
    if xinfa_progress and xinfa_progress.get('slot_growth'):
        from xinfa_slot_growth import MAX_EFFICIENCY,slot_growths
        for slot,g in enumerate(slot_growths(xinfa_progress)):
            if g>0:
                rates[slot]=min(Decimal(MAX_EFFICIENCY[slot])/Decimal(100),rates[slot]+Decimal(g)/Decimal(100))
    return [str(rate) for rate in rates]
def sources(progress,jingmai_progress):
    effects=catalog.effect_ids(progress);weights=slot_weights(jingmai_progress,progress)
    result=[]
    for aid in effects['collection']:result.append({'source':'collection','attr_id':aid,'weight':'1'})
    page=str(progress.get('page',0))
    for slot,ids in effects['equipped'].items():
        for aid in ids:result.append({'source':'equipped','slot':int(slot),'attr_id':aid,'weight':weights[int(slot)]})
    for slot,pos in progress.get('pages',{}).get(page,{}).items():
        row=progress.get('bag',{}).get(str(pos))
        if not row:continue
        node_values=attributes_for_row(row)
        if node_values:result.append({'source':'current_nodes','slot':int(slot),'raw_attributes':node_values,'weight':weights[int(slot)]})
        from xinfa_potential import common_attributes,primary_attributes
        primary=primary_attributes(row)
        if any(primary):result.append({'source':'cultivated_primary','slot':int(slot),'primary':list(primary),'weight':weights[int(slot)]})
        # 522/523/525/526 潜修给的是多属性分组里的通用属性，不是五维数组。
        common=[(name,value) for name,value in common_attributes(row) if value]
        if common:result.append({'source':'cultivated_common','slot':int(slot),'common':common,'weight':weights[int(slot)]})
    return {'slot_weights':weights,'sources':result}
def attributes(progress,jingmai_progress):
    """Primary-only normalized values for parent common composition.

    Other additional-row fields must use the common original reflection map.
    This function is intentionally not a substitute for secondary derivation.
    """
    plan=sources(progress,jingmai_progress);total=[Decimal(0)]*8;raw={}
    names=('Lidao','Gengu','Qijin','Shenfa','Dongcha','Renjin','Gongli','Jianxin')
    for source in plan['sources']:
        weight=Decimal(source['weight'])
        if 'attr_id' in source:
            row=additional_rows().get(source['attr_id'])
            if row is None:raise ValueError('原额外属性ID缺失')
            for i,name in enumerate(names):total[i]+=Decimal(row['primary'].get(name,0))*weight
        elif 'primary' in source:
            for i,value in enumerate(source['primary']):total[i]+=Decimal(value)*weight
        elif 'raw_attributes' in source:
            for key,value in source['raw_attributes'].items():raw[key]=raw.get(key,Decimal(0))+Decimal(value)*weight
        # cultivated_common 是通用属性(169 槽)，不属于本函数的主属性汇总。
    for i,name in enumerate(names):total[i]+=raw.pop('m_n'+name,Decimal(0))
    return {'primary':[str(v) for v in total],'raw_attributes':{k:str(v) for k,v in raw.items()},'source_plan':plan}

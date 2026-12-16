"""Strict native ordinary-book -> potential exchange, with selected GUID costs.

127 original XinFaExchange rows contain exact item/count/value/Xinfa identity.
Special papers and auxiliary material lists remain unsupported and unchanged.
"""
import copy
from xinfa_catalog import rows,integer
from xinfa_protocol import bag_update,exchange_response

def quote(role,progress,request,wall_now):
    if request['sheet_id'] or request['sheets'] or request['materials']:raise ValueError('特殊残篇/辅助材料兑换尚待核验')
    position=request['position'];state=copy.deepcopy(progress);row=state.get('bag',{}).get(str(position))
    if row is None:raise ValueError('请先收藏该心法')
    definitions=[r for r in rows('XinFaExchangeTable') if integer(r,'m_nItemID')==request['item_id'] and integer(r,'m_nXinFaID')==row['id']]
    if len(definitions)!=1:raise ValueError('该物品不能为此心法兑换潜修值')
    source=definitions[0]
    if source.get('m_bTupoLimitType')!='E_ITEM_USE_TUPO_LIMIT_TYPE_BOTH':raise ValueError('该书的突破前后消耗限制尚未核验')
    unit=integer(source,'m_nItemNum');value=integer(source,'m_nValue')
    if unit<=0 or value<=0:raise ValueError('原兑换成本无效')
    if not request['items'] or len({r['position'] for r in request['items']})!=len(request['items']):raise ValueError('兑换物品槽位为空或重复')
    inventory=role.get('inventory')
    if type(inventory) is not list:raise ValueError('缺少原背包快照')
    consumes=[];total=0
    for selected in request['items']:
        # Native Xinfa table chooser enumerates ordinary inventory0..763.
        slot=selected['position'];count=selected['count']
        if type(slot) is not int or not 0<=slot<764 or type(count) is not int or not 1<=count<=65535:raise ValueError('兑换数量/位置无效')
        found=[item for item in inventory if item.get('container')==2 and item.get('position')==slot]
        if len(found)!=1:raise ValueError('指定的心法材料不在普通背包')
        item=found[0]
        if item['template_id']!=request['item_id'] or item.get('subtype')!=0 or item.get('count',0)<count:raise ValueError('指定的心法材料不匹配或不足')
        consumes.append({'guid':item['guid'],'count':count});total+=count
    if total%unit:raise ValueError('心法材料数量未达到原兑换倍数')
    added=total//unit*value;old=row.get('peiyang_value',0)
    if type(old) is not int or not 0<=old<=2**31-1 or old+added>2**31-1:raise ValueError('潜修值超出原生范围')
    row['peiyang_value']=old+added
    return dict(progress=state,costs={},materials=[],consumes=consumes,grants=[],skills=[],
        notifications=[bag_update(position,row,0)],response=exchange_response(position,added),source={'template_id':request['item_id'],'items':total,'value':added})

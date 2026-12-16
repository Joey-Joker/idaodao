"""普通词缀卡洗练与确认，完整计划由既有角色事务提交。"""
from dataclasses import replace
import copy, random
import affix_protocol as p
from affix_catalog import resources as cards
from affix_refine_catalog import resources, candidates, choose
from native_items import NormalItem, EquipmentItem
from native_purchase_store import PurchaseError


def pending_notification(role,progress):
    return [p.refine_result(i['affix_card']['reward_tid'],i['guid'],progress.get('luck',{}))
            for i in role['inventory']if i.get('subtype')==15 and i['affix_card']['reward_tid']]


def repeated_source(role,progress):
    batch=progress.get('repeated')
    if batch is None:return None
    return next((i for i in role['inventory'] if i['guid']==batch['guid'] and i['container']==2
                and i['template_id']==batch['template_id'] and 'count'in i and not i['subtype']),None)


def result_rows(tids):
    rows=cards()['items']
    return [dict(template_id=tid,attribute_id=rows[str(tid)]['iAffixAttrId'])for tid in tids]


def repeated_snapshot(role,progress):
    source=repeated_source(role,progress)
    if source is None:return p.empty_repeated_result()
    return p.repeated_saved_result(result_rows(progress['repeated']['candidates']),
                                   source['guid'],source['container'],source['position'])


def draw(row,stage,current,level,rng):
    full=current==stage['luck_limit']
    can_gain=level>=stage['player_level']
    if stage['level']>9 and not full:
        if not can_gain:raise PurchaseError('角色等级不足，无法获得幸运值')
        return 0,min(stage['luck_limit'],current+1)
    pool=candidates(row,level)
    if full:
        grade=stage['level']+1
        if grade not in pool:raise PurchaseError('角色等级不满足下一品级的原词缀门槛')
    else:
        outcomes=[o for o in stage['outcomes']if o['weight']and o['level']in pool]
        if not outcomes:raise PurchaseError('当前等级没有可洗出的原词缀候选')
        grade=choose(outcomes,rng.randrange)['level']
    prefix=choose(pool[grade],rng.randrange,fractional=True)
    target=choose(prefix['choices'],rng.randrange)['template_id']
    if grade>stage['level']:return target,0
    if can_gain:
        addition=next(o['luck']for o in stage['outcomes']if o['level']==grade)
        current=min(stage['luck_limit'],current+addition)
    return target,current


def isolate_card(bag,source,next_guid,slots):
    bag.remove(source)
    if source.count==1:return replace(source,flags=source.flags|1),next_guid
    bag.append(replace(source,count=source.count-1))
    used={i.position for i in bag}
    slot=next((s for s in range(slots)if s not in used),None)
    if slot is None:raise PurchaseError('背包没有位置独立保存本次洗练卡片')
    return replace(source,guid=next_guid,count=1,position=slot,flags=source.flags|1),next_guid+1


def quote(role,progress,command):
    action=command['action']
    if command['bag']!=2:raise PurchaseError('词缀洗练必须选择普通背包内的卡片')
    bag=[(NormalItem if 'count'in row else EquipmentItem)(**row)for row in role['inventory']]
    source=next((i for i in bag if i.container==2 and i.position==command['position']),None)
    if type(source)is not NormalItem:raise PurchaseError('待洗练词缀卡不存在')
    repeated=action in('repeated_refine','confirm_repeated')
    if repeated and source.guid!=command['guid']:raise PurchaseError('词缀卡位置或编号已变化')
    saved_source=repeated_source(role,progress)
    updated=copy.deepcopy(progress);updated.setdefault('slots',{});updated.setdefault('luck',{})
    next_guid=role['next_guid']
    cost=[]
    if action=='confirm_refine':
        if source.subtype!=15 or not source.affix_card['reward_tid']or source.count!=1:
            raise PurchaseError('此词缀卡没有待确认的洗练候选')
        tid=source.affix_card['reward_tid']if command['replace']else source.template_id
        bag[bag.index(source)]=replace(source,template_id=tid,subtype=0,affix_card=None)
        reply=p.confirm_result(command['replace'])
    elif action=='confirm_repeated':
        if saved_source is None or saved_source['guid']!=source.guid:
            raise PurchaseError('此词缀卡没有待确认的批量洗练候选')
        batch=updated.pop('repeated');tids=batch['candidates']
        index=command['index']
        if not command['replace']:
            if index!=0:raise PurchaseError('批量洗练清空请求的序号无效')
            return dict(progress=updated,response=p.repeated_operation_result([],source.guid,2,source.position,False))
        if not 0<=index<len(tids):raise PurchaseError('批量洗练候选序号无效')
        selected=tids.pop(index)
        active,next_guid=isolate_card(bag,source,next_guid,role['bag_slots'])
        bag.append(replace(active,template_id=selected))
        if tids:updated['repeated']=dict(guid=active.guid,template_id=selected,candidates=tids)
        attr=cards()['items'][str(selected)]['iAffixAttrId']
        reply=p.repeated_operation_result(result_rows(tids),active.guid,2,active.position,True,attr,selected)
    else:
        if any(type(i)is NormalItem and i.subtype==15 and i.affix_card['reward_tid']for i in bag):
            raise PurchaseError('请先替换或维持待确认的词缀候选')
        if not repeated and saved_source and saved_source['guid']==source.guid:
            raise PurchaseError('请先选择或清空此卡片的批量洗练候选')
        row=cards()['items'].get(str(source.template_id))
        if row is None or row['iType']!=0 or row['isMaterialAffix']or row['AllowPosArray']!=[0]or source.subtype or source.use_count or source.fish_weight:
            raise PurchaseError('只有原一号位12品以下的普通词缀卡可以洗练')
        if role['level']<cards()['item_rows'][str(source.template_id)]['level_min']:raise PurchaseError('词缀卡使用等级不足')
        stage=resources()['stages'][row['QualityLv']];key=f'{stage["priority"]}:{stage["level"]}'
        if stage['luck_limit']<=0:raise PurchaseError('该词缀已达到原洗练上限')
        count=command['count']if repeated else 1
        material=stage['material_id'];remaining=stage['material_count']*count
        cost=[dict(template_id=material,count=remaining)]
        for item in sorted(bag,key=lambda i:i.position):
            if type(item)is not NormalItem or item.template_id!=material or item.subtype or item.use_count or item.fish_weight:continue
            amount=min(item.count,remaining);bag.remove(item)
            if item.count>amount:bag.append(replace(item,count=item.count-amount))
            remaining-=amount
            if not remaining:break
        if remaining:raise PurchaseError('词缀洗练所需的原铸神令不足')
        current=updated['luck'].get(key,0);rng=random.Random(role['affix_seed'])
        tids=[]
        for _ in range(count):
            target,current=draw(row,stage,current,role['level'],rng)
            if target:tids.append(target)
        updated['luck'][key]=current
        active,next_guid=isolate_card(bag,source,next_guid,role['bag_slots'])
        if repeated:
            updated.pop('repeated',None)
            if tids:updated['repeated']=dict(guid=active.guid,template_id=source.template_id,candidates=tids)
            reply=p.repeated_refine_result(result_rows(tids),active.guid,2,active.position,updated['luck'])
        else:
            # 本地事务记录实际支付的原材料模板；不把未恢复的服务端字段生成函数当作已复刻。
            if target:active=replace(active,subtype=15,affix_card=dict(reward_tid=target,cost_tid=material))
            reply=p.refine_result(target,active.guid,updated['luck'])
        bag.append(active)
    return dict(progress=updated,response=reply,affix_change=dict(expected_inventory=role['inventory'],
                items=sorted(bag,key=lambda i:i.position),next_guid=next_guid),affix_material_cost=cost)

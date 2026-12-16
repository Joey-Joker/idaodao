"""词缀装配及定向升级：原品质/费用、绑定、统一事务和属性来源。"""
from types import SimpleNamespace
import copy
import affix_protocol as p
from affix_catalog import resources


def validate_saved(progress):
    if progress=={}:return
    if type(progress)is not dict or 'slots'not in progress or set(progress)-{'slots','luck','repeated'} or type(progress['slots'])is not dict:
        raise ValueError('Invalid affix assembly state')
    data=resources()
    for key,tid in progress['slots'].items():
        if type(key)is not str or type(tid)is not int:raise ValueError('Invalid saved affix slot')
        row=data['items'].get(str(tid))
        allowed=[]if row is None else [f'{part}:{slot}'for part in row['AllowEquipPosArray']for slot in row['AllowPosArray']]
        if key not in allowed or row['isMaterialAffix']:raise ValueError('Invalid saved affix item or target')
    if 'luck'in progress:
        from affix_refine_catalog import resources as refine_resources
        if type(progress['luck'])is not dict:raise ValueError('Invalid saved affix luck map')
        for key,amount in progress['luck'].items():
            if type(key)is not str or len(key.split(':'))!=2:raise ValueError('Invalid saved affix luck key')
            priority,level=map(int,key.split(':'));stage=refine_resources()['stages'].get(level)
            if (key!=f'{priority}:{level}'or stage is None or priority!=stage['priority']or not stage['luck_limit']
                or type(amount)is not int or not 0<=amount<=stage['luck_limit']):raise ValueError('Invalid saved affix luck value')
    if 'repeated'in progress:
        batch=progress['repeated']
        if type(batch)is not dict or set(batch)!={'guid','template_id','candidates'}:
            raise ValueError('Invalid saved batch refine state')
        if type(batch['guid'])is not int or not 0<batch['guid']<2**64:
            raise ValueError('Invalid saved batch refine GUID')
        tids=batch['candidates']
        if type(tids)is not list or not 1<=len(tids)<=10:
            raise ValueError('Invalid saved batch refine count')
        for tid in [batch['template_id'],*tids]:
            row=data['items'].get(str(tid))
            if type(tid)is not int or row is None or row['isMaterialAffix'] or row['AllowPosArray']!=[0]:
                raise ValueError('Invalid saved batch refine template')


def initial(actor,progress):
    validate_saved(progress);slots=progress.get('slots',{})
    return [p.info([(r['equip_position'],[slots.get(f'{r["equip_position"]}:{i}',0)for i in range(len(r['slot_names']))])for r in resources()['equipment']]),
            p.luck_result(progress.get('luck',{}))]


def quote(role,progress,command,now):
    from native_purchase_store import PurchaseError
    validate_saved(progress);data=resources();action=command['action']
    if action=='query':return dict(progress=copy.deepcopy(progress),response=initial(role['actor_id'],progress))
    if action=='query_luck':return dict(progress=copy.deepcopy(progress),response=p.luck_result(progress.get('luck',{})))
    if action=='query_repeated':
        from native_affix_refine import repeated_snapshot
        return dict(progress=copy.deepcopy(progress),response=repeated_snapshot(role,progress))
    if role['level']<data['open_level']:raise PurchaseError('打磨页面尚未达到原解锁等级')
    if action=='upgrade':return upgrade_quote(role,progress,command,data)
    if action in('refine','confirm_refine','repeated_refine','confirm_repeated'):
        from native_affix_refine import quote as refine_quote
        return refine_quote(role,progress,command)
    part=data['parts'].get(command['equip']);slot=command['slot']
    if part is None or not 0<=slot<len(part['slot_names']):raise PurchaseError('词缀目标部位或槽位不存在')
    current=copy.deepcopy(progress.get('slots',{}));key=f'{command["equip"]}:{slot}';old=current.get(key)
    grants=[];consumes=[]
    if action=='load':
        if command['bag']!=2:raise PurchaseError('词缀来源必须是普通背包')
        source=next((i for i in role['inventory']if i['container']==2 and i['position']==command['position']),None)
        if source is None or 'count'not in source or source['subtype']or source['use_count']:
            raise PurchaseError('词缀来源物品不存在或带有未恢复实例效果')
        tid=source['template_id'];row=data['items'].get(str(tid))
        if row is None or row['isMaterialAffix']:raise PurchaseError('该物品是材料或尚未恢复的词缀卡')
        if command['equip']not in row['AllowEquipPosArray']or slot not in row['AllowPosArray']:
            raise PurchaseError('词缀卡不适用于此部位或槽位')
        if role['level']<data['item_rows'][str(tid)]['level_min']:raise PurchaseError('词缀卡等级不足')
        if old==tid:raise PurchaseError('该槽位已装配相同词缀')
        consumes=[dict(guid=source['guid'],count=1)];current[key]=tid
    elif action=='unload':
        if old is None:raise PurchaseError('该槽位未装配词缀')
        del current[key]
    else:raise PurchaseError('Unsupported affix action')
    if old is not None:grants=[dict(template_id=old,count=1,flags=1)]
    return dict(progress=dict(progress,slots=current),consumes=consumes,grants=grants,response=p.result(action))


def upgrade_quote(role,progress,command,data):
    from native_purchase_store import PurchaseError
    if command['bag']!=2:raise PurchaseError('词缀升级来源必须是普通背包')
    inventory={i['position']:i for i in role['inventory']if i['container']==2}
    source=inventory.get(command['position'])
    if source is None or 'count'not in source or source['subtype']or source['use_count']:
        raise PurchaseError('待升级词缀卡不存在或带有未恢复实例效果')
    tid=source['template_id'];row=data['items'].get(str(tid))
    if row is None or row['isMaterialAffix']or not row['OutputItem']:raise PurchaseError('此词缀没有原定向升级规则')
    if role['level']<data['item_rows'][str(tid)]['level_min']:raise PurchaseError('词缀卡等级不足')
    donors=command['donors'];count=sum(r['count']for r in donors)
    if not donors or len(donors)>row['upgradeCostItemSlotMaxCnt']or count>min(row['iCondMaxItemNum'],row['upgradeCostItemMaxCnt']):
        raise PurchaseError('词缀升级材料数量超过原上限')
    consumes=[dict(guid=source['guid'],count=1)];quality=0
    for donor in donors:
        item=inventory.get(donor['position'])
        if item is None or item['guid']==source['guid']or 'count'not in item or item['subtype']or item['use_count']or item['count']<donor['count']:
            raise PurchaseError('词缀升级材料不存在、数量不足或重复使用来源')
        score=data['quality_scores'].get(item['template_id'])
        if score is None:raise PurchaseError('词缀升级材料品质尚未恢复')
        quality+=score*donor['count'];consumes.append(dict(guid=item['guid'],count=donor['count']))
    if quality<row['iCondQuality']:raise PurchaseError('词缀升级材料品质总和不足')
    return dict(progress=copy.deepcopy(progress),consumes=consumes,
        costs=dict(silver_total=row['iCostMoney']),grants=[dict(template_id=row['OutputItem'],count=1,flags=1)],
        response=p.upgrade_result(command['bag'],command['position']))


def attribute_sources(progress):
    validate_saved(progress)
    from additional_attributes import normalize
    result=[]
    for key,tid in sorted(progress.get('slots',{}).items()):
        row=resources()['items'][str(tid)]
        source=normalize(row['iAffixAttrId'],source_kind=f'affix:{key}:{tid}')
        if source['unresolved_nonzero']or any(source['effects'].values()):raise ValueError('Unrecovered affix attribute effect')
        result.append(source)
    return result


def adapter(role):
    def decode(inner,actor):
        result=p.decode_request(inner,actor)
        if result is None:raise ValueError('Unsupported affix request')
        return result
    def failure(command,error):
        if command['action']=='refine':return p.refine_result(0,0,{},error=-120008)
        if command['action']=='confirm_refine':return p.confirm_result(command['replace'],-120008)
        if command['action']=='repeated_refine':
            return p.repeated_refine_result([],command['guid'],command['bag'],command['position'],{},error=-120008)
        if command['action']=='confirm_repeated':
            return p.repeated_operation_result([],command['guid'],command['bag'],command['position'],command['replace'],error=-120008)
        if command['action']=='upgrade':return p.upgrade_result(command['bag'],command['position'],-120008)
        return p.info([],error=-120008)if command['action']=='query'else p.result(command['action'],-120008)
    return SimpleNamespace(REQUESTS=p.REQUESTS,initial=initial,decode_request=decode,quote=quote,failure=failure)

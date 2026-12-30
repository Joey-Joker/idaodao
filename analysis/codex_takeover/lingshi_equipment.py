"""Pure native Lingshi container52 equipment transfers.

Static sender290D0F0 uses3E80 action1 -> container0x34, slot=eSlotType0..11;
290D200 reverses it into an empty ordinary bag slot. The owning executor must
commit the returned inventory/equipped lists atomically and compose attributes.
"""
import copy
from native_lingshi_catalog import tables,enum_slot,validate_template_item
from native_items import EquipmentItem,build_update,build_result,build_equip_notification

CONTAINER=52

def _int(value,lo,hi):
    if type(value) is not int or not lo<=value<=hi:raise ValueError('灵势穿戴位置无效')
    return value

def _equipment(row):
    if type(row) is not dict or row.get('lingshi') is None or 'count' in row:raise ValueError('该物品不是灵势装备')
    validate_template_item(row['template_id'],row['lingshi'])
    if row['lingshi']['identified']!=1 or row['lingshi']['refining']:raise ValueError('灵势未鉴定或正在淬灵')
    if row.get('flags')!=1:raise ValueError('当前只支持已绑定灵势，避免未核验的穿戴绑定转换')
    return EquipmentItem(**row)

def quote_equip(role,progress,request,wall_now):
    from original_bag_layout import ordinary_capacity
    capacity=ordinary_capacity(role.get('bag_slots',32))
    if role['level']<120:raise ValueError('灵势需要角色120级')
    if request.get('action')!=1 or type(request.get('count')) is not int or request['count'] not in (0,1):raise ValueError('灵势装备不支持此移动数量')
    source=request['source'];destination=request['destination']
    if (source,destination) not in ((2,CONTAINER),(CONTAINER,2)):raise ValueError('此灵势容器移动尚未核验')
    source_slot=_int(request['source_slot'],0,capacity-1 if source==2 else 11)
    destination_slot=_int(request['destination_slot'],0,11 if destination==CONTAINER else capacity-1)
    bag=copy.deepcopy(role.get('inventory',[]));equipped=copy.deepcopy(role.get('equipped',[]))
    all_items=bag+equipped
    guids=[i['guid'] for i in all_items];positions=[(i['container'],i['position']) for i in all_items]
    if len(guids)!=len(set(guids)) or len(positions)!=len(set(positions)):raise ValueError('灵势物品实例或位置重复')
    collection=bag if source==2 else equipped
    matches=[i for i in collection if i['container']==source and i['position']==source_slot]
    if len(matches)!=1:raise ValueError('源位置没有灵势装备')
    row=matches[0];_equipment(row)
    definition=next(r for r in tables()['LingshiTable'] if int(r['iItemId'])==row['template_id'])
    slot=enum_slot(definition['eSlotType'])
    feature=next(r for r in tables()['LingshiFeatureTable'] if r['eSlotType']==definition['eSlotType'])
    if feature['bSlotIsOpen'].upper()!='TRUE' or role['level']<int(feature['iSlotOpenLevel']):raise ValueError('此灵势槽位尚未开放')
    if (destination_slot if destination==CONTAINER else source_slot)!=slot:raise ValueError('灵势装备与目标槽位不匹配')
    updates=[];clear=[];load=0;unload=0
    collection.remove(row)
    if destination==CONTAINER:
        previous=[i for i in equipped if i['container']==CONTAINER and i['position']==slot]
        if len(previous)>1:raise ValueError('灵势目标槽位重复')
        if previous:
            old=previous[0];_equipment(old);equipped.remove(old)
            old.update(container=2,position=source_slot);bag.append(old);updates.append(_equipment(old));unload=old['guid']
            clear.extend([(2,source_slot),(CONTAINER,slot)])
        else:clear.append((2,source_slot))
        row.update(container=CONTAINER,position=slot);equipped.append(row);load=row['guid'];updates.append(_equipment(row))
    else:
        if any(i['container']==2 and i['position']==destination_slot for i in bag):raise ValueError('卸下目标背包位置已占用')
        row.update(container=2,position=destination_slot);bag.append(row);unload=row['guid'];updates.append(_equipment(row));clear.append((CONTAINER,source_slot))
    notifications=[]
    if clear:notifications.append(build_update([],clear))
    if updates:notifications.append(build_update(updates))
    notifications.append(build_equip_notification(load,unload))
    return {'progress':copy.deepcopy(progress),'costs':{},'materials':[],'consumes':[],'grants':[],'skills':[],
       'equipment_transfer':{'inventory':bag,'equipped':equipped},
       'response':build_result(1,0,row['template_id'],request.get('callback',0)),
       'notifications':notifications,
       'source':{'guid':row['guid'],'container':source,'slot':source_slot,'destination':destination,'destination_slot':destination_slot}}



def attribute_sources(equipped):
    """Audited ext5 main/sub AddAttr references, preserving each contribution.

    A source's scale is1+refine/1000 (native2908E84..98 and2908F26..35).
    The root composer evaluates these AddAttr IDs in their own resource domain.
    Feature/echo effects have separate conditions and are not implied here.
    """
    entries={int(r['iEntryId']):r for r in tables()['LingshiEntryTable']}
    result=[]
    for row in equipped:
        if row.get('container')!=CONTAINER:continue
        _equipment(row);ext=row['lingshi']
        parts=[(ext['main_attr'],ext['refine'])]
        parts.extend((int(entries[part['id']]['iAttrId']),part['refine']) for part in ext['entries'])
        for attr,refine in parts:
            result.append({'attribute_id':attr,'scale_numerator':1000+refine,'scale_denominator':1000,
                'guid':row['guid'],'slot':row['position']})
    return result

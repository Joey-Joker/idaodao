"""Ordinary wear plans. The shared store executor owns the atomic commit."""
import copy
from equipment_protocol import equipment_quantity,REQUESTS,decode_request as decode_native,page_info,switch_page,failure as page_failure
from native_equipment_catalog import catalog,EquipmentError,physical_slots
from native_items import build_equip_notification,build_result

from equipment_state import active_container,select
def initial(actor,progress):return [page_info(active_container(progress))]
def decode_request(inner,actor):return decode_native(int.from_bytes(inner[4:8],'big'),inner,actor)
def failure(request,error):return page_failure(request,-120008)

def quote(role,progress,command,now):
    active_container(progress)
    from original_bag_layout import ordinary_capacity
    bag_slots=ordinary_capacity(role.get('bag_slots',32))
    if command['action']=='switch':
        return dict(progress=select(progress,command['selected']),response=[switch_page(command['selected'])])
    src=(command['source'],command['source_slot']);dst=(command['destination'],command['destination_slot'])
    if src[0] not in (1,2,8) or dst[0] not in (1,2,8):raise EquipmentError('不支持此装备转移方向',-117007)
    for container,slot in (src,dst):
        if not(0<=slot<bag_slots if container==2 else slot in physical_slots()):raise EquipmentError('装备或背包位置无效',-117003)
    try:equipment_quantity(command['count'])
    except ValueError:raise EquipmentError('装备必须整件转移',-117006)
    rows=[*role['inventory'],*role['equipped']]
    source=next((i for i in rows if (i['container'],i['position'])==src),None)
    dest=next((i for i in rows if (i['container'],i['position'])==dst),None)
    if source is None:raise EquipmentError('原位置没有装备',-117004)
    if 'durability' not in source or source.get('lingshi') is not None:raise EquipmentError('此物品不是普通装备',-117008)
    if dest is not None and ('durability' not in dest or dest.get('lingshi') is not None):raise EquipmentError('目标物品不能交换到装备栏',-117008)
    original=catalog();flags={}
    gender=None
    if role.get('model'):
        gender={0:1,1:2,2:3}.get(int.from_bytes(bytes.fromhex(role['model'])[:4],'big'))
    def wear(item,container,slot):
        original.require_eligible(item['template_id'],slot,level=role['level'],career=role['career'],sex=gender,container=container)
        flags[str(item['guid'])]=original.flags_after_equip(item['template_id'],item['flags'])
    # Validate only incoming wear. Unequipping remains possible after a level change.
    if dst[0] in (1,8):wear(source,*dst)
    if dest is not None and src[0] in (1,8):wear(dest,*src)
    if src==dst:return dict(progress=copy.deepcopy(progress),response=[build_result(1,0,source['template_id'],command['callback'])])
    load=source['guid'] if dst[0] in (1,8) else dest['guid'] if dest is not None and src[0] in (1,8) else 0
    unload=source['guid'] if src[0] in (1,8) else dest['guid'] if dest is not None and dst[0] in (1,8) else 0
    return dict(progress=copy.deepcopy(progress),equipment_move=dict(command,guid=source['guid'],flags=flags),
        response=[build_equip_notification(load,unload),build_result(1,0,source['template_id'],command['callback'])])

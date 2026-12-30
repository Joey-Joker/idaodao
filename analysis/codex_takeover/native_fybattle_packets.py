"""馥郁专用物品的原生41/42/43容器同步与原说明离场清理。"""
from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

from native_fybattle_inventory import validate_slots, container_names_valid
from native_fybattle_identify import resources as identify_resources, validate_row as validate_identified_row
from native_inventory_init import build_bag_init
from native_items import EquipmentItem, NormalItem, build_update
from native_purchase_store import PurchaseError

SOURCE = Path(__file__).resolve().parent / 'static/gifts/fybattle_scope50_20261207/native_runtime_contracts.json'
SOURCE_SHA256 = '7494a625ec0243c456d23b2947dd4951bc47d691901e67b21837328532bf6d69'


@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('馥郁原生容器原始契约改变')
    data = json.loads(raw)
    data['containers']['equipment'] = dict(data['equipment'], capacity=data['equipment']['reserved'])
    data['items'].update({key: value['native'] for key, value in identify_resources()['targets'].items()})
    from native_fybattle_bounties import resources as bounty_resources
    data['items'].update({key: value['native'] for key, value in bounty_resources()['special_items'].items()})
    from native_fybattle_crafting import resources as craft_resources
    data['items'].update({key:value['native'] for key,value in craft_resources()['items'].items()})
    return data


def inventory(containers):
    data = resources()
    if not container_names_valid(containers):
        raise PurchaseError('馥郁专用容器集合无效')
    result = {}
    guids = set()
    for name, rows in containers.items():
        layout = data['containers'][name]
        validate_slots(rows, layout['capacity'])
        if name == 'equipment':
            from native_fybattle_equipment import validate_equipped
            validate_equipped(rows)
        for row in rows:
            validate_identified_row(row)
            tid = row['template_id']
            if type(tid) is not int or str(tid) not in data['items']:
                raise PurchaseError('馥郁原生物品未冻结')
            policy = data['items'][str(tid)]
            if (row['kind'] != policy['kind'] or type(row['count']) is not int
                    or not 0 < row['count'] <= policy['stack_limit']
                    or type(row['bound']) is not bool or type(row['guid']) is not int
                    or not 0 < row['guid'] < 2**64 or row['guid'] in guids
                    or type(row['expire_time']) is not int or not 0 <= row['expire_time'] < 2**32):
                raise PurchaseError('馥郁原生物品状态无效')
            guids.add(row['guid'])
            common = dict(template_id=tid, guid=row['guid'], position=row['slot'],
                          container=layout['wire_id'], flags=int(row['bound']),
                          expire_time=row['expire_time'])
            # 资源ext kind30不等于normal线包subtype30；普通物品按基础normal结构投射。
            # 装备沿原ext kind0；鉴定叶保留原词缀ID及其附加属性。
            affix = row['affix'] if 'affix' in row else dict(ids=[], additions=[])
            item = (NormalItem(count=row['count'], **common) if policy['kind'] == 'normal'
                    else EquipmentItem(durability=policy['durability'], affixes=tuple(affix['ids']),
                                       affix_additions=tuple(affix['additions']), **common))
            result[item.container, item.position] = item
    return result


def initial(containers):
    items = inventory(containers)
    return [build_bag_init(items[key] for key in sorted(items))]


def changes(before, after):
    previous, current = inventory(before), inventory(after)
    changed = [current[key] for key in sorted(current) if previous.get(key) != current[key]]
    cleared = sorted(previous.keys() - current.keys())
    return [build_update(changed, clear=cleared)] if changed or cleared else []


def discard_on_exit(containers):
    """只移除原标记或原说明明确离场销毁的15种；保险箱同样执行。"""
    inventory(containers)
    proposed = deepcopy(containers)
    removed = []
    for name, rows in proposed.items():
        kept = []
        for row in rows:
            if resources()['items'][str(row['template_id'])]['discard_on_exit']:
                removed.append(dict(container_name=name, **row))
            else:
                kept.append(row)
        proposed[name] = kept
    return proposed, removed


def require_context(travel, state, nonce):
    """原生使用入口必须读取同一Store的真实旅行实例及当前会话。"""
    context = travel['instance']
    if (context is None or travel['pending'] is not None or context['phase'] != 'active'
            or context['session'] != nonce
            or (context['plane_id'], context['map_id']) not in ((501418, 260009), (501419, 260010))
            or context['id'] != state['instance_id'] or context['map_id'] != state['map_id']
            or context['plane_id'] != state['plane_id'] or state['phase'] == 'ended'):
        raise PurchaseError('当前会话不在已加载的馥郁实例')
    return context

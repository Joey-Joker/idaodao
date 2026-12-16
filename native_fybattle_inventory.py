"""馥郁专用容器的稳定槽位；槽位全局编号不作为线包容器编号。"""
from copy import deepcopy

from native_purchase_store import PurchaseError

# 原季节基础容量；全局保留区较大，不等于已经解锁。
CAPACITIES = {'warehouse': 100, 'bag': 40, 'safe': 10, 'equipment': 15}
GLOBAL_BEGIN = {'bag': 1652, 'safe': 1702, 'equipment': 1722, 'warehouse': 1737}


def container_names_valid(containers):
    # 旧291存档的三容器只读兼容；首次穿戴才添加原44装备栏。
    return type(containers) is dict and set(containers) in (
        set(CAPACITIES), set(CAPACITIES) - {'equipment'})


def validate_slots(rows, capacity):
    if type(rows) is not list or len(rows) > capacity:
        raise PurchaseError('馥郁容器容量无效')
    occupied = set()
    for row in rows:
        if type(row) is not dict or 'slot' not in row:
            raise PurchaseError('馥郁物品缺少稳定槽位')
        slot = row['slot']
        if type(slot) is not int or not 0 <= slot < capacity or slot in occupied:
            raise PurchaseError('馥郁容器槽位无效或重复')
        occupied.add(slot)


def global_position(container, slot):
    if container not in CAPACITIES or type(slot) is not int or not 0 <= slot < CAPACITIES[container]:
        raise PurchaseError('馥郁槽位未解锁')
    return GLOBAL_BEGIN[container] + slot


def first_free(rows, capacity):
    occupied = {row['slot'] for row in rows}
    return next((slot for slot in range(capacity) if slot not in occupied), None)


def pack(rows, grants, capacity, allocate, policies):
    """只修改调用方事务副本；新堆占空槽，移除其他堆不会移动它。"""
    for grant in grants:
        if 'currency' in grant:
            continue
        policy = policies[str(grant['template_id'])]
        limit = policy['stack_limit'] if policy['kind'] == 'normal' else 1
        remaining = grant['count']
        for row in sorted(rows, key=lambda item: item['slot']):
            if all(row[key] == grant[key] for key in ('template_id', 'bound', 'expire_time', 'kind')):
                amount = min(remaining, limit - row['count'])
                row['count'] += amount
                remaining -= amount
                if not remaining:
                    break
        while remaining:
            slot = first_free(rows, capacity)
            if slot is None:
                raise PurchaseError('行囊空间不足')
            amount = min(remaining, limit)
            rows.append(dict(deepcopy(grant), guid=allocate(), count=amount, slot=slot))
            remaining -= amount


def move(rows, target, guid, capacity):
    """整堆移动保留GUID、绝对期限及原字段，只重新分配目标容器槽。"""
    source = next((row for row in rows if row['guid'] == guid), None)
    if source is None:
        raise PurchaseError('馥郁源容器中没有该物品')
    slot = first_free(target, capacity)
    if slot is None:
        raise PurchaseError('馥郁目标容器已满')
    rows.remove(source)
    source['slot'] = slot
    target.append(source)

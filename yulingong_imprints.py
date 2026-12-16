"""羽林宫本地印记规则；仅修改传入草稿，提交与请求回执由调用方负责。

GET 花费 100 飞羽币，固定提供生命/内外攻/内外防三选一，品质按累计
roll 循环 1/2/3；RESET 消耗一个 19211，退还包括待选在内的全部花费。
RESET 保留 roll。selected 保存最近一次 SELECT 的零基候选下标。

combat_bonuses 的三个倍率供本地战斗结算使用：同类百分比相加，生命与
输出乘以 1 + 加成，承伤除以 1 + 防御加成；这项换算是本地规则。仅在
对应路线、零基营地的羽林宫实例中使用，并从基础值重算以免重连叠加。
"""
from dataclasses import replace

from native_items import NormalItem
from yulingong_catalog import route_level
from yulingong_protocol import IMPRINT_GET, IMPRINT_RESET, IMPRINT_SELECT
import yulingong_state


CURRENCY = 'native_money_27'
GET_COST = 100
RESET_ITEM_TID = 19211
MAX_IMPRINTS = 9
MAX_MONEY = 2**63 - 1
MAX_ROLL = 2**31 - 1

# tmp/yulingong_tables.json: YulingongMapImprintTable 的 Id 与 desc_gray。
# 每品质的 (生命、内外攻、内外防) 万分比；iEquipAttrId 不是 buff ID。
IMPRINT_EFFECTS = {1: (100, 0, 0), 14: (0, 200, 0), 6: (0, 0, 150)}
_CAMP_FIELDS = {'imprints', 'candidates', 'selected', 'spent', 'roll'}


def _scope_key(route, camp):
    if type(route) is not int or route_level(route) is None:
        raise ValueError('羽林宫印记路线不存在')
    if type(camp) is not int or not 0 <= camp <= 5:
        raise ValueError('羽林宫印记 camp_pos 必须为零基 0..5')
    return f'{route}:{camp}'


def _candidates(roll):
    quality = (roll - 1) % 3 + 1
    return [[imprint_id, quality] for imprint_id in IMPRINT_EFFECTS]


def validate_camps(camps):
    """校验版本 256 local.camps 的本地持久化契约，不修改输入。"""
    if type(camps) is not dict:
        raise ValueError('羽林宫印记 camps 必须为字典')
    for key, value in camps.items():
        parts = key.split(':') if type(key) is str else []
        if (len(parts) != 2
                or any(not part.isascii() or not part.isdecimal() for part in parts)):
            raise ValueError('羽林宫印记营地键错误')
        if key != _scope_key(int(parts[0]), int(parts[1])):
            raise ValueError('羽林宫印记营地键必须为规范 route:zeroCamp')
        if type(value) is not dict or value.keys() != _CAMP_FIELDS:
            raise ValueError('羽林宫印记营地字段错误')
        for field, limit in (('imprints', MAX_IMPRINTS), ('candidates', 3)):
            pairs = value[field]
            if type(pairs) is not list or len(pairs) > limit:
                raise ValueError('羽林宫印记列表长度错误')
            for pair in pairs:
                if (type(pair) is not list or len(pair) != 2
                        or type(pair[0]) is not int or pair[0] not in IMPRINT_EFFECTS
                        or type(pair[1]) is not int or not 1 <= pair[1] <= 3):
                    raise ValueError('羽林宫本地印记必须为合法 [iId, iQuality]')
        chosen, pending = value['imprints'], value['candidates']
        if len(pending) not in (0, 3) or pending and len(chosen) == MAX_IMPRINTS:
            raise ValueError('羽林宫待选印记状态错误')
        selected, spent, roll = value['selected'], value['spent'], value['roll']
        count = len(chosen) + bool(pending)
        if type(selected) is not int or not 0 <= selected <= 2:
            raise ValueError('羽林宫印记 selected 必须为零基 0..2')
        if (not chosen or pending) and selected != 0:
            raise ValueError('羽林宫未选择候选时 selected 必须为零')
        if type(spent) is not int or spent != GET_COST * count:
            raise ValueError('羽林宫印记 spent 与已选及待选费用不符')
        if type(roll) is not int or not count <= roll <= MAX_ROLL:
            raise ValueError('羽林宫印记 roll 超出本地范围')
        if pending and pending != _candidates(roll):
            raise ValueError('羽林宫印记候选与本地轮次不符')


def _camps(travel):
    progress = travel.get('yulingong')
    if progress is None or 'local' not in progress:
        return {}
    return progress['local']['camps']


def _put_camp(travel, key, value):
    yulingong_state.ensure_local(travel)['camps'][key] = value


def apply(proposed, mid, req):
    """处理 GET/SELECT/RESET；业务拒绝抛 ValueError，拒绝前不改草稿。

    返回值分别含 candidates、pair、refunded，并附 message 本地规则提示。
    SELECT 的 index、camp_pos 均为协议零基；本地 RESET 仅消耗普通背包
    中 expire_time == 0 的永久材料，限时材料不参与。
    """
    if type(mid) is not int or mid not in (IMPRINT_GET, IMPRINT_SELECT, IMPRINT_RESET):
        raise ValueError('未知羽林宫印记请求')
    fields = {'level', 'camp_pos'} | ({'index'} if mid == IMPRINT_SELECT else set())
    if type(req) is not dict or req.keys() != fields:
        raise ValueError('羽林宫印记请求字段错误')
    key = _scope_key(req['level'], req['camp_pos'])
    if mid == IMPRINT_SELECT and (type(req['index']) is not int or not 0 <= req['index'] <= 2):
        raise ValueError('羽林宫印记 index 必须为零基 0..2')
    camp = _camps(proposed.travel).get(key)
    if camp is None:
        camp = dict(imprints=[], candidates=[], selected=0, spent=0, roll=0)

    if mid == IMPRINT_GET:
        if len(camp['imprints']) >= MAX_IMPRINTS:
            raise ValueError('该营地印记已满九个')
        if camp['candidates']:
            return dict(candidates=[pair[:] for pair in camp['candidates']],
                        message='本地规则：待选印记保持不变，本次未扣费。')
        balance = proposed.wallets.get(CURRENCY, 0)
        if balance < GET_COST:
            raise ValueError('飞羽币不足，获取候选需要 100 飞羽币')
        if camp['roll'] >= MAX_ROLL:
            raise ValueError('羽林宫印记轮次已达本地上限')
        pending = _candidates(camp['roll'] + 1)
        updated = dict(camp, candidates=pending, selected=0,
                       spent=camp['spent'] + GET_COST, roll=camp['roll'] + 1)
        proposed.wallets[CURRENCY] = balance - GET_COST
        _put_camp(proposed.travel, key, updated)
        return dict(candidates=[pair[:] for pair in pending],
                    message='本地规则：已花费 100 飞羽币，请三选一；仅已选印记参与战斗。')

    if mid == IMPRINT_SELECT:
        if not camp['candidates']:
            raise ValueError('该营地没有待选印记')
        if len(camp['imprints']) >= MAX_IMPRINTS:
            raise ValueError('该营地印记已满九个')
        pair = camp['candidates'][req['index']][:]
        updated = dict(camp, imprints=camp['imprints'] + [pair], candidates=[],
                       selected=req['index'])
        _put_camp(proposed.travel, key, updated)
        return dict(pair=pair[:], message='本地规则：已保存印记，供对应营地的羽林宫战斗结算使用。')

    if not camp['imprints'] and not camp['candidates']:
        raise ValueError('该营地没有可重置的印记')
    balance = proposed.wallets.get(CURRENCY, 0)
    refund = camp['spent']
    if balance + refund > MAX_MONEY:
        raise ValueError('退还飞羽币将超出余额上限')
    materials = [(index, item) for index, item in enumerate(proposed.items)
                 if type(item) is NormalItem and item.template_id == RESET_ITEM_TID
                 and item.container == 2 and item.subtype == 0 and item.expire_time == 0]
    if not materials:
        raise ValueError('重置印记需要一个普通背包内的永久材料 19211')
    index, material = min(materials, key=lambda row: (not bool(row[1].flags & 1), row[1].position))
    items = proposed.items[:]
    if material.count == 1:
        del items[index]
    else:
        items[index] = replace(material, count=material.count - 1)
    updated = dict(imprints=[], candidates=[], selected=0, spent=0, roll=camp['roll'])
    proposed.items = items
    proposed.wallets[CURRENCY] = balance + refund
    _put_camp(proposed.travel, key, updated)
    return dict(refunded=refund, message=f'本地规则：已消耗一个 19211，退还 {refund} 飞羽币并清除印记加成。')


def combat_bonuses(travel, route, camp):
    """返回 max_hp/outgoing_damage/incoming_damage_multiplier；camp 为零基。

    仅统计指定营地的已选印记，待选不生效；不修改 travel。调用方负责
    在实例开始、重连和印记变更后接入实际结算，离开羽林宫即停止使用。
    """
    key = _scope_key(route, camp)
    value = _camps(travel).get(key)
    hp = damage = defense = 0
    for imprint_id, quality in (() if value is None else value['imprints']):
        hp_per_quality, damage_per_quality, defense_per_quality = IMPRINT_EFFECTS[imprint_id]
        hp += hp_per_quality * quality
        damage += damage_per_quality * quality
        defense += defense_per_quality * quality
    return dict(max_hp_multiplier=1 + hp / 10000,
                outgoing_damage_multiplier=1 + damage / 10000,
                incoming_damage_multiplier=1 / (1 + defense / 10000))

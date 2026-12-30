"""羽林宫装备本地规则。只规划并修改 State 草稿，不提交、不发包、不写回执。

257 可选 local.gear = {items: {十进制GUID: 战牌记录}, roll: int}。
apply(state, operation, req, *, occupied_guids, protected_guids=(),
      golden_upgrade=False, extra_output_pct=0) -> JSON 可序列化结果。
occupied_guids 必须由宿主 PurchaseStore.inventory_guids(state) 提供，涵盖邮件、
住房等所有库存；protected_guids 为宿主禁止销毁的方案引用。请求 GUID 用字符串。

open/initialize/polish/quench/decompose: {item_guid: str, bag_pos: int}；
polish 另需 material_count: int。fuse: {items: [上述定位对象，共四个]}。
exchange: {kind: card|active|exclusive|common|19000|19699, count: int}。
装备兑换一次一件；材料一次 1..9999 件。开启免费；兑换价格见 catalog。
golden_upgrade 和 extra_output_pct 是宿主已验证的天赋值，不能直接转发网页输入。

sources(state, card_guids=(), yufu_guids=()) 只处理宿主明确选择的真实物品，返回
{sources, multipliers, details, local_rules}。sources 交 apply_sources 一次，随后
apply_multipliers 一次；再由宿主叠加已选牌 forge.items（此模块从不读取其属性，
只保留 GUID 防复用），不能重复自动选牌。孔位解锁/场景限制/方案提交由宿主负责。
羽符是有实际属性的本地常驻被动，非原主动技能。只读查询不初始化或写存档。
panel_snapshot(state, *, protected_guids=()) 返回实际普通背包物品及操作资格、
永久可用材料、飞羽币、兑换目录与功能说明；GM 应传与 apply 相同的方案保护集。
actions 的 enabled/reason 是本地库存预览；宿主仍在执行事务里验证完整 GUID 和场景。
"""
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
import hashlib
import json
from pathlib import Path

from native_items import EquipmentItem, NormalItem
from original_bag_layout import ordinary_capacity
import yulingong_state


CURRENCY = 'native_money_27'
SAVE_VERSION = 257
MAX_GUID = 2**64 - 1
MAX_ROLL = 2**63 - 1
MAX_COUNT = 2**31 - 1
_RECORD_FIELDS = {'template_id', 'level', 'exp', 'prime_attr', 'base_attributes',
                  'quench', 'spent_materials'}
_TARGET_FIELDS = {'item_guid', 'bag_pos'}


@lru_cache(maxsize=1)
def catalog():
    return json.loads((Path(__file__).resolve().parent /
                       'static/yulingong/gear_catalog.json').read_text(encoding='utf-8'))


def initial():
    return {'items': {}, 'roll': 0}


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{label} 必须为 {low}..{high} 的整数')
    return value


def _guid(value):
    if (type(value) is not str or not value.isascii() or not value.isdecimal()
            or not 1 <= int(value) <= MAX_GUID or str(int(value)) != value):
        raise ValueError('装备 GUID 必须为规范十进制 uint64 字符串')
    return int(value)


def _ids(values):
    return {_guid(str(v)) if type(v) is int else _guid(v) for v in values}


def _draw(seed, label, total):
    return int.from_bytes(hashlib.sha256(f'{seed}:{label}'.encode()).digest(), 'big') % total


def _weighted(seed, label, choices):
    total = sum(weight for _, weight in choices)
    if total <= 0:
        raise ValueError('本地装备候选池为空')
    draw = _draw(seed, label, total)
    for value, weight in choices:
        if draw < weight:
            return value
        draw -= weight
    raise ValueError('本地装备权重不一致')


def _new_record(tid, guid):
    row = catalog()['cards'][str(tid)]
    seed = f'card:{tid}:{guid}'
    prime = _weighted(seed, 'prime', row['prime'])
    count = _weighted(seed, 'count', row['base_count'])
    choices = [pair for pair in row['base'] if pair[0] != prime]
    if len(choices) < count:
        raise ValueError('战牌可执行基础词条不足')
    base = {}
    for i in range(count):
        aid = _weighted(seed, f'base:{i}', choices)
        base[str(aid)] = 1
        choices = [pair for pair in choices if pair[0] != aid]
    if row['rare']:
        base[str(_weighted(seed, 'rare', row['rare']))] = 1
    return dict(template_id=tid, level=1, exp=0, prime_attr=prime,
                base_attributes=base, quench=0, spent_materials={})


def _cap(quality):
    return min(catalog()['local_rules']['quench_global_cap'],
               catalog()['quench'][f'{quality}:1']['limit'])


def validate_gear(value):
    """校验可选 257 gear 字段；缺字段由调用方使用 initial，不修改输入。"""
    if type(value) is not dict or value.keys() != {'items', 'roll'}:
        raise ValueError('羽林宫 gear 字段错误')
    _integer(value['roll'], 0, MAX_ROLL, 'gear.roll')
    if type(value['items']) is not dict:
        raise ValueError('gear.items 必须为 GUID 字典')
    cat = catalog()
    for key, record in value['items'].items():
        guid = _guid(key)
        if type(record) is not dict or record.keys() != _RECORD_FIELDS:
            raise ValueError('战牌成长记录字段错误')
        tid = _integer(record['template_id'], 1, 2**32 - 1, '战牌模板')
        if str(tid) not in cat['cards']:
            raise ValueError('非已解码战牌模板')
        quality = cat['cards'][str(tid)]['quality']
        level = _integer(record['level'], 1, 6, '战牌等级')
        exp = _integer(record['exp'], 0, MAX_COUNT, '战牌经验')
        if level == 6 and exp != 0 or level < 6 and exp >= cat['upgrade_exp'][f'{quality}:{level}']:
            raise ValueError('战牌经验与等级不符')
        expected = _new_record(tid, guid)
        if (type(record['prime_attr']) is not int
                or record['prime_attr'] != expected['prime_attr']
                or type(record['base_attributes']) is not dict
                or any(type(v) is not int for v in record['base_attributes'].values())
                or record['base_attributes'] != expected['base_attributes']):
            raise ValueError('战牌基础词条与本地确定性规则不符')
        quench = _integer(record['quench'], 0, _cap(quality), '战牌淬炼等级')
        if quench and level != 6:
            raise ValueError('非满级战牌不能独立淬炼')
        spent = record['spent_materials']
        if type(spent) is not dict or spent.keys() - {'19000', '19699'}:
            raise ValueError('战牌耗材记录错误')
        for count in spent.values():
            _integer(count, 1, MAX_COUNT, '已花材料')
        earned = spent.get('19000', 0) * cat['local_rules']['material_exp']
        required = sum(cat['upgrade_exp'][f'{quality}:{i}'] for i in range(1, level)) + exp
        if (level < 6 and earned != required
                or level == 6 and not required <= earned < required + cat['local_rules']['material_exp']):
            raise ValueError('战牌等级经验与实际打磨耗材不符')
        minimum = sum(cat['quench'][f'{quality}:{i}']['cost'] for i in range(1, quench + 1))
        if spent.get('19699', 0) < minimum or spent.get('19699', 0) and level != 6:
            raise ValueError('战牌淬炼与实际耗材不符')


def _local(travel):
    return travel.get('yulingong', {}).get('local', {})


def _gear(state):
    return _local(state.travel).get('gear', initial())


def _plain(item):
    return (type(item) is NormalItem and not item.expire_time and not item.expire_duration
            and item.subtype == 0 and item.use_count == 0 and item.fish_weight == 0
            and item.pet_pro is None and item.xinfa_fragment is None
            and item.affix_card is None and item.house_deed is None)


def _permanent_equipment(item):
    return (type(item) is EquipmentItem and not item.expire_time and not item.expire_duration
            and item.lingshi is None and item.wenxin is None and item.use_count == 0)


def highest_card_level(state):
    records = _gear(state)['items']
    if not records:
        return 0
    levels = (record['level'] for item in (*state.items, *state.equipped)
              if _permanent_equipment(item) and (record := records.get(str(item.guid))) is not None
              and record['template_id'] == item.template_id)
    return max(levels, default=0)


class _Plan:
    """仅持有待发布的库存/钱包/成长副本；所有拒绝均发生在发布之前。"""
    def __init__(self, state, occupied_guids, protected_guids):
        self.state = state
        self.items = list(state.items)
        self.gear = deepcopy(_gear(state))
        validate_gear(self.gear)
        self.wallets = dict(state.wallets)
        self.capacity = ordinary_capacity(state.bag_slots)
        self.next_guid = state.next_guid
        self.used = _ids(occupied_guids) | {i.guid for i in (*state.items, *state.equipped)}
        forge = _local(state.travel).get('forge', {})
        self.used.update(_ids(forge.get('items', {})))
        self.used.update(_ids(self.gear['items']))
        pending = forge.get('pending')
        self.pending_guid = None if pending is None else int(pending['guid'])
        self.protected = _ids(protected_guids) | {i.guid for i in state.equipped}
        self.created = []
        self.removed = []

    def target(self, req, *, destructive=False):
        guid = _guid(req['item_guid'])
        pos = _integer(req['bag_pos'], 0, self.capacity - 1, '普通背包位置')
        matches = [i for i in self.items if i.guid == guid and i.container == 2 and i.position == pos]
        if len(matches) != 1:
            raise ValueError('真实 GUID 或普通背包位置已变化')
        if guid == self.pending_guid:
            raise ValueError('该物品有未处理的冶炼候选')
        if destructive and guid in self.protected:
            raise ValueError('该物品已装配或被方案保护')
        return matches[0]

    def card(self, req, *, destructive=False):
        item = self.target(req, destructive=destructive)
        if not _permanent_equipment(item) or str(item.template_id) not in catalog()['cards']:
            raise ValueError('需要普通背包中的永久真实战牌')
        key = str(item.guid)
        if key not in self.gear['items']:
            self.gear['items'][key] = _new_record(item.template_id, item.guid)
        record = self.gear['items'][key]
        if record['template_id'] != item.template_id:
            raise ValueError('成长 GUID 的战牌模板不匹配')
        return item, record

    def guid(self):
        _integer(self.next_guid, 1, MAX_GUID, '下一个 GUID')
        while self.next_guid in self.used:
            self.next_guid += 1
        guid = _integer(self.next_guid, 1, MAX_GUID - 1, '新物品 GUID')
        self.next_guid += 1
        self.used.add(guid)
        self.created.append(str(guid))
        return guid

    def slot(self):
        used = {i.position for i in self.items if i.container == 2}
        for pos in range(self.capacity):
            if pos not in used:
                return pos
        raise ValueError('普通背包空间不足，整笔操作未执行')

    def remove(self, item):
        self.items.remove(item)
        self.removed.append(str(item.guid))

    def take(self, item, count):
        if not _plain(item) or not 1 <= count <= item.count:
            raise ValueError('需要足量的永久普通材料或凭证')
        if item.count == count:
            self.remove(item)
        else:
            self.items[self.items.index(item)] = replace(item, count=item.count - count)

    def consume(self, tid, count):
        candidates = sorted((i for i in self.items if _plain(i) and i.template_id == tid
                             and i.container == 2 and 0 <= i.position < self.capacity),
                            key=lambda i: (i.position, i.guid))
        if sum(i.count for i in candidates) < count:
            raise ValueError(f'永久普通背包材料 {tid} 不足')
        for item in candidates:
            used = min(count, item.count)
            self.take(item, used)
            count -= used
            if count == 0:
                return

    def money(self, amount):
        balance = _integer(self.wallets.get(CURRENCY, 0), 0, 2**63 - 1, '飞羽币余额')
        if balance < amount:
            raise ValueError('飞羽币不足')
        self.wallets[CURRENCY] = balance - amount

    def normal(self, tid, count, flags=1):
        limit = catalog()['materials'][str(tid)]['stack_limit']
        for item in list(self.items):
            if (_plain(item) and item.template_id == tid and item.flags == flags
                    and item.container == 2 and 0 <= item.position < self.capacity):
                amount = min(count, limit - item.count)
                if amount > 0:
                    self.items[self.items.index(item)] = replace(item, count=item.count + amount)
                    count -= amount
                if count == 0:
                    return
        while count:
            amount = min(count, limit)
            position = self.slot()
            self.items.append(NormalItem(tid, self.guid(), amount, position, flags=flags))
            count -= amount

    def equipment(self, tid, flags):
        cat = catalog()
        row = cat['cards'].get(str(tid)) or cat['yufu'][str(tid)]
        position = self.slot()
        item = EquipmentItem(tid, self.guid(), position, row['durability'], flags=flags)
        self.items.append(item)
        if str(tid) in cat['cards']:
            self.gear['items'][str(item.guid)] = _new_record(tid, item.guid)
        return item

    def roll(self):
        self.gear['roll'] = _integer(self.gear['roll'] + 1, 1, MAX_ROLL, '本地装备轮次')
        return self.gear['roll']

    def publish(self, result):
        validate_gear(self.gear)
        travel = deepcopy(self.state.travel)
        yulingong_state.ensure_local(travel)['gear'] = self.gear
        result.update(local_rules=True, created_guids=self.created, removed_guids=self.removed)
        self.state.items = self.items
        self.state.wallets = self.wallets
        self.state.next_guid = self.next_guid
        self.state.travel = travel
        return result


def _request(req, fields):
    if type(req) is not dict or req.keys() != fields:
        raise ValueError('本地装备请求字段错误')


def _pick_template(seed, pool):
    yufu = catalog()['yufu']
    return _weighted(seed, 'template', [(tid, yufu[str(tid)]['weight']
                                       if str(tid) in yufu else 1) for tid in pool])


def _decompose_refunds(record, quality):
    rules = catalog()['local_rules']
    ratio = rules['refund_percent'][quality - 1]
    refunds = {19000: rules['decompose_base'][quality - 1]}
    for tid, count in record['spent_materials'].items():
        refunds[int(tid)] = refunds.get(int(tid), 0) + count * ratio // 100
    return {tid: count for tid, count in refunds.items() if count}


def apply(proposed, operation, req, *, occupied_guids, protected_guids=(),
          golden_upgrade=False, extra_output_pct=0):
    """整笔规划成功后才发布草稿；业务错误 ValueError，文件 OSError 原样传播。"""
    fields = {'open': _TARGET_FIELDS, 'initialize': _TARGET_FIELDS,
              'polish': _TARGET_FIELDS | {'material_count'}, 'quench': _TARGET_FIELDS,
              'decompose': _TARGET_FIELDS, 'fuse': {'items'}, 'exchange': {'kind', 'count'}}
    if type(operation) is not str or operation not in fields:
        raise ValueError('未知本地装备操作')
    _request(req, fields[operation])
    if type(golden_upgrade) is not bool:
        raise ValueError('升橙天赋必须为布尔值')
    _integer(extra_output_pct, 0, 100, '额外合成百分比')
    plan = _Plan(proposed, occupied_guids, protected_guids)
    cat = catalog()
    result = {'operation': operation}
    if operation == 'open':
        voucher = plan.target(req, destructive=True)
        if not _plain(voucher) or str(voucher.template_id) not in cat['vouchers']:
            raise ValueError('需要已列入本地开启目录的永久奖励凭证')
        row = cat['vouchers'][str(voucher.template_id)]
        seed = f'open:{plan.roll()}:{voucher.guid}'
        tid = _pick_template(seed, row['pool'])
        plan.take(voucher, 1)
        item = plan.equipment(tid, voucher.flags & 1)
        result.update(item_guid=str(item.guid), template_id=tid, bag_pos=item.position,
                      voucher_id=voucher.template_id, cost=0)
    elif operation == 'exchange':
        kind = req['kind']
        if type(kind) is not str or kind not in cat['acquisition']['exchange']:
            raise ValueError('未知本地兑换品类')
        count = _integer(req['count'], 1, 9999 if kind in ('19000', '19699') else 1, '兑换数量')
        row = cat['acquisition']['exchange'][kind]
        cost = row['price'] * count
        plan.money(cost)
        if 'pool' in row:
            tid = _pick_template(f'exchange:{plan.roll()}:{plan.next_guid}', row['pool'])
            item = plan.equipment(tid, 1)
            result.update(item_guid=str(item.guid), template_id=tid, bag_pos=item.position)
        else:
            plan.normal(row['template_id'], count)
        result.update(cost=cost, count=count, kind=kind)
    elif operation == 'fuse':
        inputs = req['items']
        if type(inputs) is not list or len(inputs) != 4:
            raise ValueError('羽符熔炼必须选择四个不同真实羽符')
        for entry in inputs:
            _request(entry, _TARGET_FIELDS)
        items = [plan.target(entry, destructive=True) for entry in inputs]
        if len({i.guid for i in items}) != 4:
            raise ValueError('羽符 GUID 不能重复')
        if any(not _permanent_equipment(i) or str(i.template_id) not in cat['yufu'] for i in items):
            raise ValueError('熔炼只接受永久真实羽符')
        rows = [cat['yufu'][str(i.template_id)] for i in items]
        seed = f'fuse:{plan.roll()}:' + ':'.join(str(i.guid) for i in sorted(items, key=lambda i: i.guid))
        kind = _weighted(seed, 'type', sorted(Counter(r['kind'] for r in rows).items()))
        minimum = min(r['quality'] for r in rows)
        percent = (cat['local_rules']['fusion_upgrade_percent'] if minimum < 5 else
                   cat['local_rules']['golden_upgrade_percent'] if minimum == 5 and golden_upgrade else 0)
        quality = minimum + int(_draw(seed, 'quality', 100) < percent)
        pool = [int(tid) for tid, r in cat['yufu'].items()
                if r['quality'] == quality and r['kind'] == kind and r['weight'] > 0]
        clamped = not pool
        if clamped:
            quality = minimum
            pool = [int(tid) for tid, r in cat['yufu'].items()
                    if r['quality'] == quality and r['kind'] == kind and r['weight'] > 0]
        copies = 1 + int(_draw(seed, 'extra', 100) < extra_output_pct)
        for item in items:
            plan.remove(item)
        outputs = [plan.equipment(_pick_template(f'{seed}:{i}', pool),
                                  int(any(item.flags & 1 for item in items))) for i in range(copies)]
        result.update(outputs=[dict(item_guid=str(i.guid), template_id=i.template_id,
                                    bag_pos=i.position) for i in outputs], quality=quality,
                      kind=kind, quality_clamped=clamped,
                      message='本地四符合成；缺少更高品质同类型模板时保持原品质' if clamped else '本地四符合成')
    else:
        item, record = plan.card(req, destructive=operation == 'decompose')
        quality = cat['cards'][str(item.template_id)]['quality']
        if operation == 'polish':
            count = _integer(req['material_count'], 1, 9999, '打磨材料数量')
            if record['level'] == 6:
                raise ValueError('战牌已满六级')
            needed = sum(cat['upgrade_exp'][f'{quality}:{i}'] for i in range(record['level'], 6)) - record['exp']
            unit = cat['local_rules']['material_exp']
            if count > (needed + unit - 1) // unit:
                raise ValueError('打磨材料超过满级所需数量')
            plan.consume(19000, count)
            record['exp'] += count * unit
            record['spent_materials']['19000'] = record['spent_materials'].get('19000', 0) + count
            while record['level'] < 6 and record['exp'] >= cat['upgrade_exp'][f'{quality}:{record["level"]}']:
                record['exp'] -= cat['upgrade_exp'][f'{quality}:{record["level"]}']
                record['level'] += 1
            if record['level'] == 6:
                record['exp'] = 0
            result['consumed'] = {'19000': count}
        elif operation == 'quench':
            if record['level'] != 6 or record['quench'] >= _cap(quality):
                raise ValueError('独立淬炼需六级且未达品质淬炼上限')
            row = cat['quench'][f'{quality}:{record["quench"] + 1}']
            count = row['cost']
            plan.consume(19699, count)
            record['spent_materials']['19699'] = record['spent_materials'].get('19699', 0) + count
            success = _draw(f'quench:{plan.roll()}:{item.guid}', 'success', 100) < row['probability']
            record['quench'] += int(success)
            result.update(success=success, probability=row['probability'], consumed={'19699': count})
        elif operation == 'decompose':
            refunds = _decompose_refunds(record, quality)
            plan.remove(item)
            del plan.gear['items'][str(item.guid)]
            for tid, count in refunds.items():
                if count:
                    plan.normal(tid, count)  # 退款绑定，不能把已消耗绑定材料洗成非绑定。
            result['refunded'] = {str(tid): count for tid, count in refunds.items() if count}
        result.update(item_guid=str(item.guid), record=None if operation == 'decompose' else deepcopy(record))
    return plan.publish(result)


def _selected(state, guids, category, limit):
    if not isinstance(guids, (list, tuple)) or len(guids) > limit:
        raise ValueError('已选装备数量错误')
    ids = [_guid(key) for key in guids]
    if len(set(ids)) != len(ids):
        raise ValueError('同一真实 GUID 不能重复装配')
    inventory = {i.guid: i for i in (*state.items, *state.equipped)}
    selected = []
    for guid in ids:
        item = inventory.get(guid)
        if (not _permanent_equipment(item)
                or str(item.template_id) not in catalog()[category]):
            raise ValueError('方案引用的永久真实装备不存在或类型不符')
        selected.append(item)
    return selected


def active_card_sets(template_ids):
    cards = catalog()['cards']
    counts = Counter(cards[str(template_id)]['set_id'] for template_id in template_ids)
    return [(set_id, threshold) for set_id, count in sorted(counts.items()) if set_id
            for threshold in (2, 4) if count >= threshold]


def sources(state, card_guids=(), yufu_guids=()):
    """返回可交 native_growth_profile.apply_sources 的真实属性，绝不写草稿。"""
    from additional_attributes import normalize, normalize_node_attributes

    cat = catalog()
    gear = _gear(state)
    cards = _selected(state, card_guids, 'cards', 6)
    if len({cat['cards'][str(i.template_id)]['slot'] for i in cards}) != len(cards):
        raise ValueError('战牌槽位重复')
    yufu = _selected(state, yufu_guids, 'yufu', 7)
    yrows = [cat['yufu'][str(i.template_id)] for i in yufu]
    kinds = Counter(r['kind'] for r in yrows)
    if kinds['active'] > 1 or kinds['exclusive'] > 3 or kinds['common'] > 3:
        raise ValueError('羽符最多主动1、专属3、通用3')
    active = next((r for r in yrows if r['kind'] == 'active'), None)
    for row in yrows:
        if row['kind'] != 'active' and (active is None or row['compatible_groups']
                and active['active_group'] not in row['compatible_groups']):
            raise ValueError('辅助羽符与当前主动羽符不兼容')
    result = dict(sources=[], multipliers={'max_hp_bp': 0, 'attack_bp': 0},
                  details=[], local_rules=True)
    for item in cards:
        record = gear['items'].get(str(item.guid)) or _new_record(item.template_id, item.guid)
        if record['template_id'] != item.template_id:
            raise ValueError('成长记录与真实战牌模板不符')
        attrs = [(record['prime_attr'], record['level']),
                 *((int(aid), tier) for aid, tier in record['base_attributes'].items())]
        for aid, tier in attrs:
            source = normalize(cat['attribute_groups'][str(aid)][tier - 1],
                               scale=1 + record['quench'] / 100,
                               source_kind=f'yulingong_local_card:{item.guid}')
            result['sources'].append(source)
        result['details'].append(dict(guid=str(item.guid), template_id=item.template_id,
                                      kind='card_base', record=deepcopy(record)))
    for item, row in zip(yufu, yrows):
        attrs = {key: value * row['quality']
                 for key, value in cat['local_rules']['passive'][row['kind']].items()}
        source = normalize_node_attributes(attrs, source_key=f'yulingong_local_yufu:{item.guid}')
        source['label'] = '【本地被动】' + row['name']
        result['sources'].append(source)
        result['details'].append(dict(guid=str(item.guid), template_id=item.template_id,
                                      kind=row['kind'], attributes=attrs, label=source['label']))
    for set_id, threshold in active_card_sets(item.template_id for item in cards):
        row = cat['sets'][str(set_id)][str(threshold)]
        if row['flat']:
            result['sources'].append(normalize(row['additional_id'],
                source_kind=f'yulingong_local_set:{set_id}:{threshold}'))
        else:
            for key, value in cat['local_rules']['set_fallback'][str(threshold)].items():
                result['multipliers'][key] += value
        result['details'].append(dict(kind='set', set_id=set_id, threshold=threshold,
                                      flat=row['flat'], label='【本地套装规则】'))
    return result


def apply_multipliers(profile, multipliers):
    """平面属性合成之后调用一次；每套门槛的本地倍率相加后统一应用。"""
    from additional_attributes import definitions

    if type(multipliers) is not dict or multipliers.keys() != {'max_hp_bp', 'attack_bp'}:
        raise ValueError('本地套装倍率字段错误')
    result = deepcopy(profile)
    defs = definitions()
    for key, enums in (('max_hp_bp', ('MAX_HP',)),
                       ('attack_bp', ('WAIGONG_ATK_MIN', 'WAIGONG_ATK_MAX',
                                      'NEIGONG_ATK_MIN', 'NEIGONG_ATK_MAX'))):
        bp = _integer(multipliers[key], 0, 1500, '套装本地加成基点')
        for suffix in enums:
            index = int(defs['E_RES_ATTR_' + suffix]['Id']) - 1
            value = result['fight'][index] * (10000 + bp) // 10000
            result['fight'][index] = _integer(value, 0, 2**31 - 1, '本地套装最终属性')
    hp_index = int(defs['E_RES_ATTR_MAX_HP']['Id']) - 1
    result['powers'][0] = result['fight'][hp_index]
    return result


def snapshot(state):
    """轻量只读清单；GUID 全部为字符串，不初始化 gear 或改变物品。"""
    cat = catalog()
    gear = _gear(state)
    rows = []
    for item in state.items:
        tid = str(item.template_id)
        group = ('cards' if type(item) is EquipmentItem and tid in cat['cards'] else
                 'yufu' if type(item) is EquipmentItem and tid in cat['yufu'] else
                 'vouchers' if type(item) is NormalItem and tid in cat['vouchers'] else
                 'materials' if type(item) is NormalItem and tid in cat['materials'] else None)
        if group is None:
            continue
        row = cat[group][tid]
        entry = dict(item_guid=str(item.guid), template_id=item.template_id, name=row['name'],
                     bag_type=item.container, bag_pos=item.position, kind=group,
                     permanent=not item.expire_time and not item.expire_duration)
        if type(item) is NormalItem:
            entry['count'] = item.count
        if group == 'cards':
            entry['record'] = deepcopy(gear['items'].get(str(item.guid)) or _new_record(item.template_id, item.guid))
        if group == 'yufu':
            entry.update(yufu_kind=row['kind'], quality=row['quality'],
                         local_passive={k: v * row['quality']
                                        for k, v in cat['local_rules']['passive'][row['kind']].items()})
        rows.append(entry)
    return dict(local_rules=True, currency=state.wallets.get(CURRENCY, 0),
                roll=gear['roll'], items=rows,
                exchange=deepcopy(cat['acquisition']['exchange']))


def panel_snapshot(state, *, protected_guids=()):
    """只读 GM 契约；items 仅实际 container2 普通格，含禁用原因。

    items: 原 snapshot 行 + actions[operation] = {enabled, reason, ...}；
    战牌保留 record，羽符保留 local_passive，所有物品 GUID 都是字符串。
    materials[tid]: {count: 可消费永久数量, total_count: 包内总量, items: 定位清单}。
    exchange[kind]: {name, price, currency, min_count, max_count,
                     available_count, enabled, reason, pool 或 template_id}。
    available_count 同时考虑当前余额和普通格/同绑定永久堆叠空间。
    方案保护由宿主传入；实际装备和冶炼候选保护直接从 state 读取。
    不读全库存 GUID、不执行操作、不抽签、不写迁移，也不改已有 snapshot 契约。
    """
    cat = catalog()
    result = snapshot(state)
    capacity = ordinary_capacity(state.bag_slots)
    bag = [i for i in state.items if i.container == 2 and 0 <= i.position < capacity]
    inventory = {str(i.guid): i for i in bag}
    result['items'] = [row for row in result['items'] if row['item_guid'] in inventory]
    free = capacity - len({i.position for i in bag})
    protected = _ids(protected_guids) | {i.guid for i in state.equipped}
    pending = _local(state.travel).get('forge', {}).get('pending')
    pending_guid = None if pending is None else int(pending['guid'])
    materials = {}
    stack_space = {}
    for key, row in cat['materials'].items():
        items = [i for i in bag if type(i) is NormalItem and i.template_id == int(key)]
        materials[key] = dict(template_id=int(key), name=row['name'],
                             count=sum(i.count for i in items if _plain(i)),
                             total_count=sum(i.count for i in items),
                             items=[dict(item_guid=str(i.guid), bag_pos=i.position,
                                         count=i.count, consumable=_plain(i)) for i in items])
        stack_space[int(key)] = sum(row['stack_limit'] - i.count for i in items
                                   if _plain(i) and i.flags == 1)

    def action(reason='', **fields):
        return dict(enabled=not reason, reason=reason, **fields)

    def blocked(item, destructive=False):
        if item.guid == pending_guid:
            return '请先保存或放弃该物品的冶炼候选'
        if destructive and item.guid in protected:
            return '该物品已装配或被方案保护'
        return ''

    roll_reason = '' if result['roll'] < MAX_ROLL else '本地装备轮次已达上限'
    fusion_count = sum(_permanent_equipment(i) and str(i.template_id) in cat['yufu']
                       and not blocked(i, True) for i in bag)
    unit = cat['local_rules']['material_exp']
    for entry in result['items']:
        item = inventory[entry['item_guid']]
        tid = str(item.template_id)
        entry['protected'] = item.guid in protected
        entry['pending'] = item.guid == pending_guid
        entry['actions'] = {}
        if entry['kind'] == 'vouchers':
            row = cat['vouchers'][tid]
            reason = (blocked(item, True) or ('仅可开启永久且无扩展的奖励凭证' if not _plain(item) else '')
                      or ('开启堆叠凭证需要一个空闲普通格' if item.count > 1 and free == 0 else '')
                      or roll_reason)
            entry['actions']['open'] = action(reason, cost=0, consume_count=1,
                                               output_kind=row['kind'], quality=row['quality'])
        elif entry['kind'] == 'cards':
            row = cat['cards'][tid]
            quality = row['quality']
            record = entry['record']
            reason = blocked(item) or ('' if _permanent_equipment(item) else '仅可操作永久且无扩展的战牌')
            entry.update(quality=quality, slot=row['slot'], set_id=row['set_id'])
            needed = sum(cat['upgrade_exp'][f'{quality}:{level}']
                         for level in range(record['level'], 6)) - record['exp']
            to_max = (needed + unit - 1) // unit
            count = min(9999, to_max, materials['19000']['count'])
            exp_to_next = 0 if record['level'] == 6 else cat['upgrade_exp'][f'{quality}:{record["level"]}'] - record['exp']
            entry['actions']['polish'] = action(
                reason or ('战牌已满六级' if record['level'] == 6 else '')
                or ('永久打磨材料19000不足' if count == 0 else ''),
                material_id=19000, exp_per_material=unit, material_count_max=count,
                materials_to_max=to_max, exp_to_next=exp_to_next,
                suggested_count=min(count, (exp_to_next + unit - 1) // unit))
            cap = _cap(quality)
            qrow = cat['quench'][f'{quality}:{record["quench"] + 1}'] if record['quench'] < cap else None
            entry['actions']['quench'] = action(
                reason or ('独立淬炼需先打磨至六级' if record['level'] != 6 else '')
                or ('已达当前品质淬炼上限' if qrow is None else '')
                or ('永久淬炼材料19699不足' if qrow and materials['19699']['count'] < qrow['cost'] else '')
                or roll_reason, material_id=19699, material_count=0 if qrow is None else qrow['cost'],
                probability=None if qrow is None else qrow['probability'], limit=cap)
            refunds = _decompose_refunds(record, quality)
            slots = sum((max(0, count - stack_space[tid]) + cat['materials'][str(tid)]['stack_limit'] - 1)
                        // cat['materials'][str(tid)]['stack_limit'] for tid, count in refunds.items())
            entry['actions']['decompose'] = action(
                reason or blocked(item, True) or ('普通背包空间不足以容纳全部退款' if slots > free + 1 else ''),
                refunded={str(tid): count for tid, count in refunds.items()},
                required_new_slots=slots)
        elif entry['kind'] == 'yufu':
            entry['actions']['fuse'] = action(
                blocked(item, True) or ('' if _permanent_equipment(item) else '仅可熔炼永久且无扩展的羽符')
                or ('需要四个不同且未受保护的真实羽符' if fusion_count < 4 else '') or roll_reason,
                input_count=4)

    labels = {'card': '随机白品质战牌', 'active': '随机白品质主动羽符',
              'exclusive': '随机白品质专属辅助羽符', 'common': '随机白品质通用辅助羽符',
              **{key: row['name'] for key, row in cat['materials'].items()}}
    for kind, row in result['exchange'].items():
        limit = 9999 if 'template_id' in row else 1
        room = (stack_space[row['template_id']] + free * cat['materials'][str(row['template_id'])]['stack_limit']
                if 'template_id' in row else free)
        available = min(limit, result['currency'] // row['price'], room)
        reason = ('飞羽币不足' if result['currency'] < row['price'] else '') or ('普通背包空间不足' if room == 0 else '')
        if 'pool' in row and roll_reason:
            available = 0
            reason = reason or roll_reason
        row.update(name='【本地兑换】' + labels[kind], currency=CURRENCY,
                   min_count=1, max_count=limit, available_count=available,
                   enabled=available > 0, reason=reason)
    result.update(currency_key=CURRENCY, materials=materials,
                  bag=dict(bag_type=2, capacity=capacity, used=capacity-free, free=free),
                  pending_guid=None if pending_guid is None else str(pending_guid),
                  features={
                      'open': '【本地开启】消耗1张真实奖励凭证，生成对应品质和类型的真实装备，不收飞羽币。',
                      'polish': '【本地打磨】每份19000增加100经验，最高6级；每次升级提升主词条档位，不改冶炼属性。',
                      'quench': '【本地独立淬炼】六级战牌消耗19699，费用和成功率见物品；失败消耗材料不降级，成功每级仅放大基础属性1%。',
                      'decompose': '【本地分解】退还品质基础残片及实际已花材料的品质比例，退款绑定；不退冶炼飞羽币，不改冶炼旁表。',
                      'fuse': '【本地四符合成】四件不同真实羽符换一件；最低输入品质75%保持、25%升级，金升橙需天赋且概率10%；缺高阶同类型模板保持品质，额外产出由天赋决定。',
                      'passive': '【本地羽符被动】选定主动每品质外攻上下限+100，兼容专属内攻上下限+50，通用气血+500；未装配不生效。',
                      'exchange': '【本地兑换】白战牌/白羽符500飞羽币；19000每份20币，19699每份10币，产物绑定。'})
    return result

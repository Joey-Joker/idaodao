"""伙伴离线养成规则；调用方负责单次存档事务和原生回包。"""
from decimal import Decimal
from secrets import randbelow

import native_partner_catalog as catalog
import native_partner_growth as growth
import partner_protocol as protocol
from native_purchase_store import Offer, PurchaseError

POSITIONS = ('PEP_WEAPON', 'PEP_DEFENCE', 'PEP_ACCESSORY', 'PEP_BOX')
QUALITIES = ('PEQ_LAN', 'PEQ_ZI', 'PEQ_CHENG')
MUTATIONS = (protocol.BREAK_REQ, protocol.GIFT_REQ, protocol.ADVANCED_REQ,
             protocol.WEAR_REQ, protocol.FORGE_REQ, protocol.RESOLVE_EQUIP_REQ,
             protocol.RESOLVE_FRAG_REQ, protocol.EXTRACT_REQ,
             protocol.DISPATCH_REQ, protocol.DISPATCH_REWARD_REQ)


def dispatch_rows(state):
    return [(row['partner_ids'][0], int(key), row['ready_at'], row['claimed'])
            for key, row in sorted(state['dispatches'].items())]


def module_remaining(state, now):
    # 原次数按UTC+8自然日计算；历史计数由操作回执保留，不因领取覆盖而丢失。
    day = (now + 28800) // 86400
    result = [0] * 7
    for row in catalog.tables()['dispatch']:
        module = int(row['nFirstModule'])
        result[module - 1] = int(row['nFirstModuleLimit'])
    for receipt in state['operations'].values():
        data = receipt['result']
        if receipt['action'] == 'dispatch' and (data['started_at'] + 28800) // 86400 == day:
            result[data['module'] - 1] -= data['count']
    return [max(0, value) for value in result]


def busy(state, partner_id):
    return any(partner_id in row['partner_ids'] and not row['claimed'] for row in state['dispatches'].values())


def _give(store, proposed, template_id, count, source):
    if template_id not in store.policies:
        raise PurchaseError('奖励物品配置缺失：' + str(template_id))
    offer = Offer(source, template_id, count, 'points', 0, 1)
    store._offer(offer)
    store._deliver(proposed, offer, 1)


def equipment_id(state):
    previous = [item['id'] for item in state['equipment']]
    for receipt in state['operations'].values():
        if receipt['action'] in ('forge', 'equipment_import'):
            previous.extend(receipt['result']['equipment_ids'])
        elif receipt['action'] in ('resolve_equipment', 'extract_equipment'):
            previous.extend(receipt['result']['ids'])
    return max(previous, default=0)


def _weighted(rows, weight):
    total = sum(weight(row) for row in rows)
    if total <= 0:
        raise PurchaseError('原表中没有可用的锻造结果。')
    choice = randbelow(total)
    for row in rows:
        choice -= weight(row)
        if choice < 0:
            return row
    raise AssertionError('伙伴锻造权重错误')


def dispatch_rewards(rule):
    did = int(rule['nId'])
    if did == 3001:
        return [(int(rule['nDisplayExtraRewardId']), 1)], [('bound_silver', 12000)]
    if did == 5001:
        return [(int(rule['nPopRewardItemID']), int(rule['nPopRewardCount'])), (1001305, 1),
                (int(rule['nDisplayExtraRewardId']), 1)], []
    ids = [int(name.rsplit('_', 1)[-1]) for name in rule['nDisplayRewardItemIDs'].split(';')]
    return [(tid, 1) for tid in [*ids, int(rule['nDisplayExtraRewardId'])]], []


def apply(store, proposed, mid, command, now, role_level):
    state = proposed.partners
    partner_id = command.get('partner_id', 0)
    progression = state['owned'].get(str(partner_id))
    if mid not in (protocol.FORGE_REQ, protocol.RESOLVE_EQUIP_REQ, protocol.RESOLVE_FRAG_REQ, protocol.EXTRACT_REQ):
        if progression is None:
            raise PurchaseError('伙伴尚未解锁。')
        base = (catalog.advanced_partners() if progression['advanced'] else catalog.partners())[partner_id]
    if mid == protocol.RESOLVE_FRAG_REQ:
        fragments = command['fragments']
        rules = {int(row['frag_id']): row for name in ('partners', 'advanced_partners') for row in catalog.tables()[name]}
        if len({tid for tid, _ in fragments}) != len(fragments):
            raise PurchaseError('分解碎片重复。')
        for tid, count in fragments:
            if tid not in rules or not 1 <= count <= 9999:
                raise PurchaseError('伙伴碎片或数量无效。')
            store._consume_exchange_items(proposed, tid, count)
        for tid, count in fragments:
            rule = rules[tid]
            _give(store, proposed, int(rule['resolve_tid']), int(rule['resolve_tid_num']) * count, 'partner.fragment')
        return 'resolve_fragments', dict(count=sum(count for _, count in fragments), ids=[tid for tid, _ in fragments])
    if mid == protocol.BREAK_REQ:
        if command['common'] not in (0, 1):
            raise PurchaseError('突破材料选项无效。')
        cfg = int(base['levelupcfg'])
        current = (cfg, progression['adv_level'], progression['adv_progress'])
        next_stage = next((key for key in sorted(catalog.advancement_rows()) if key[0] == cfg and key > current), None)
        if next_stage is None:
            raise PurchaseError('伙伴突破已满。')
        cost = int(catalog.advancement_rows()[current]['frag_cost'])
        store._consume_exchange_items(proposed, int(base['common_frag_id'] if command['common'] else base['frag_id']), cost)
        progression['adv_level'], progression['adv_progress'] = next_stage[1:]
        return 'breakthrough', {}
    if mid == protocol.GIFT_REQ:
        gifts = command['gifts']
        if base['allow_favor_item'] != 'TRUE' or len({tid for tid, _ in gifts}) != len(gifts):
            raise PurchaseError('伙伴礼物选项无效。')
        allowed = {int(tid) for tid in base['favor_items'].split(';') if tid}
        gain = 0
        cap = max(int(row['stage_down']) for (group, _), row in catalog.favor_stages().items()
                  if group == int(base['favor_set_id']))
        if progression['friendly'] >= cap:
            raise PurchaseError('伙伴好感已满。')
        remaining = cap - progression['friendly']
        for tid, count in gifts:
            if tid not in allowed or tid not in catalog.favor_items() or not 1 <= count <= 9999:
                raise PurchaseError('礼物或赠送数量无效。')
            gift = catalog.favor_items()[tid]
            preferred = gift.get('nPartnerId', '').split(';')
            ratio = Decimal(1)
            if str(partner_id) in preferred:
                i = preferred.index(str(partner_id))
                ratio = (Decimal(gift['nWeightDown'].split(';')[i]) + Decimal(gift['nWeightUp'].split(';')[i])) / 200
            per_item = max(1, int(Decimal(gift['nFriendly']) * ratio))
            used = min(count, (remaining + per_item - 1) // per_item) if remaining else 0
            if used:
                store._consume_exchange_items(proposed, tid, used)
                gain += per_item * used
                remaining = max(0, remaining - per_item * used)
        progression['friendly'] = min(cap, progression['friendly'] + gain)
        return 'gift', {}
    if mid == protocol.ADVANCED_REQ:
        rule = next((r for r in catalog.tables()['promote'] if int(r['nPartnerId']) == partner_id), None)
        if rule is None or progression['advanced']:
            raise PurchaseError('该伙伴不可再次晋升。')
        threshold = max(int(r['stage_down']) for (group, _), r in catalog.favor_stages().items()
                        if group == int(base['favor_set_id']))
        if role_level < 107:
            raise PurchaseError('角色等级达到107级后可晋升。')
        if progression['level'] < 107:
            raise PurchaseError('伙伴等级达到107级后可晋升。')
        if progression['friendly'] < threshold:
            raise PurchaseError('伙伴好感达到偕心·三后可晋升。')
        store._consume_exchange_items(proposed, int(rule['nCostItemId']), int(rule['nCostItemNum']))
        progression.update(advanced=1, adv_level=int(base['advanced_level']), adv_progress=int(base['advanced_acup']))
        from companion_rewards import deliver, deliver_promotion_quest_rewards
        quest_state = state['promotion_quests'].get(str(partner_id))
        rewarded_mask = 0 if quest_state is None else quest_state['reward_mask']
        deliver_promotion_quest_rewards(store, proposed, rule, rewarded_mask)
        if quest_state is not None:
            quest_state['reward_mask'] = 7
        deliver(store, proposed, int(rule['nCompleteRewardId']))
        return 'advanced', {}
    if mid == protocol.WEAR_REQ:
        slot, selected = command['slot'], command['equipment_id']
        if not 0 <= slot < 4:
            raise PurchaseError('伙伴装备位置无效。')
        item = next((row for row in state['equipment'] if row['id'] == selected), None)
        if selected and (item is None or item['slot'] != slot or item['partner_id'] not in (0, partner_id)):
            raise PurchaseError('装备不存在、位置不符或已由其他伙伴穿戴。')
        old = next((row for row in state['equipment'] if row['partner_id'] == partner_id and row['slot'] == slot), None)
        if old is item:
            return 'wear', dict(sub_id=0)
        if old is not None:
            old['partner_id'] = 0
        if item is not None:
            item['partner_id'] = partner_id
        return 'wear', dict(sub_id=0 if old is None else old['id'])
    if mid == protocol.FORGE_REQ:
        from achievement_events import record
        if command['kind'] not in (0, 1) or command['unbound'] not in (0, 1) or not 1 <= command['times'] <= 20:
            raise PurchaseError('锻造选项或数量无效。')
        times = command['times']
        if len(state['equipment']) + times > 100:
            raise PurchaseError('伙伴装备背包已满。')
        if command['kind'] == 0:
            rule = catalog.equipment_forge().get(command['recipe'])
            if rule is None:
                raise PurchaseError('伙伴锻造配方不存在。')
            costs = [(int(rule['nMaterialItemId']), int(rule['nMaterialItemNum']))]
            choices = [r for r in catalog.tables()['equipment'] if r['ePos'] == rule['ePos']
                       and r['nLevel'] == rule['nEquipLevel'] and r.get('nSeason', '1') == rule['nSeason']]
        else:
            rule = catalog.equipment().get(command['recipe'])
            if rule is None or not rule.get('nForgePaperItemId'):
                raise PurchaseError('该装备没有定向锻造配方。')
            costs = [(int(rule['nForgePaperItemId']), int(rule['nForgePaperItemNum'])),
                     (int(rule['nForgeMaterialItemId']), int(rule['nForgeMaterialItemNum']))]
            choices = [rule]
        for tid, count in costs:
            store._consume_exchange_items(proposed, tid, count * times, unbound_only=bool(command['unbound']))
        created = []
        equipment_templates = []
        next_id = equipment_id(state) + 1
        guarantee = None
        if command['kind'] == 0 and int(rule.get('nBaoDiGroup', '0')):
            group = rule['nBaoDiGroup']
            guarantee = catalog.equipment_guarantees()[int(group)]
            counts = state.setdefault('forge_guarantees', {}).setdefault(group, [0, 0])
            limits = [int(guarantee[key]) for key in ('nBaoDiNumZi', 'nBaoDiNumJin')]
        for i in range(times):
            if command['kind'] == 0:
                weights = list(map(int, rule['nWeight'].split(';')))
                if guarantee is not None:
                    # 同保底组跨部位累计；金优先，紫保底保留正常出金概率。
                    if limits[1] and counts[1] + 1 >= limits[1]:
                        weights = [0, 0, 1]
                    elif limits[0] and counts[0] + 1 >= limits[0]:
                        weights[1] += weights[0]
                        weights[0] = 0
                quality = _weighted(list(zip(QUALITIES, weights)), lambda pair: pair[1])[0]
                template = _weighted([r for r in choices if r['eQuality'] == quality], lambda r: int(r['nWeight']))
                if guarantee is not None:
                    for tier, limit in enumerate(limits):
                        counts[tier] = 0 if not limit or QUALITIES.index(quality) >= tier + 1 else counts[tier] + 1
            else:
                template = choices[0]
            item = dict(id=next_id + i, template_id=int(template['nId']), partner_id=0,
                        slot=POSITIONS.index(template['ePos']), quality=QUALITIES.index(template['eQuality']) + 1)
            state['equipment'].append(item)
            created.append(item['id'])
            equipment_templates.append(item['template_id'])
            # 原成就参数为紫1、金2；装备存档的品质为蓝1、紫2、金3。
            if template['eQuality'] in ('PEQ_ZI', 'PEQ_CHENG'):
                record(proposed, 362, (item['quality'] - 1,))
        return 'forge', dict(equipment_ids=created, equipment_templates=equipment_templates)
    if mid in (protocol.RESOLVE_EQUIP_REQ, protocol.EXTRACT_REQ):
        ids = command['ids']
        if len(ids) != len(set(ids)):
            raise PurchaseError('分解装备重复。')
        selected = [row for row in state['equipment'] if row['id'] in ids]
        if len(selected) != len(ids) or any(row['partner_id'] for row in selected):
            raise PurchaseError('只能分解背包中未穿戴的伙伴装备。')
        for item in selected:
            rule = catalog.equipment()[item['template_id']]
            if mid == protocol.EXTRACT_REQ:
                if not int(rule.get('nItemId', '0')):
                    raise PurchaseError('该伙伴装备没有对应的背包道具。')
                tid, count = int(rule['nItemId']), 1
            else:
                tid = int(rule.get('nResolveMaterialItemId', '3332036'))
                count = int(rule.get('nResolveMaterialItemNum', str(item['quality'])))
            _give(store, proposed, tid, count, 'partner.resolve')
        state['equipment'] = [row for row in state['equipment'] if row['id'] not in ids]
        return ('extract_equipment' if mid == protocol.EXTRACT_REQ else 'resolve_equipment'), dict(ids=ids)
    dispatch_id = command['dispatch_id']
    rule = catalog.dispatches().get(dispatch_id)
    if rule is None:
        raise PurchaseError('伙伴派遣任务不存在。')
    if mid == protocol.DISPATCH_REQ:
        if role_level < int(rule.get('nLevelLimit', '101')):
            raise PurchaseError('角色等级不足以进行此行侠。')
        if progression['level'] < int(base['dispatch_level']):
            raise PurchaseError('伙伴达到' + base['dispatch_level'] + '级后可派遣。')
        if busy(state, partner_id) or partner_id == state['infight']:
            raise PurchaseError('伙伴正在出战或行侠，请先结束当前行动。')
        old = state['dispatches'].get(str(dispatch_id))
        if old is not None and not old['claimed']:
            raise PurchaseError('请先领取该派遣任务奖励。')
        module = int(rule['nFirstModule'])
        count = int(rule['nDispatchCount'])
        if module_remaining(state, now)[module - 1] < count:
            raise PurchaseError('该类行侠今日次数已用完。')
        grants, _ = dispatch_rewards(rule)
        if any(tid not in store.policies for tid, _ in grants):
            raise PurchaseError('行侠奖励物品配置缺失。')
        if command['points'] not in (0, 1):
            raise PurchaseError('派遣费用选项无效。')
        if command['points']:
            cost = int(rule['nCostItemCount']) * int(rule['nReplaceRatio'])
            if proposed.wallets['bound_points'] < cost:
                raise PurchaseError('派遣所需绑点不足。')
            proposed.wallets['bound_points'] -= cost
        else:
            store._consume_exchange_items(proposed, int(rule['nCostItemId']), int(rule['nCostItemCount']))
        end_time = now + int(rule['nDispatchTime']) * 60
        state['dispatches'][str(dispatch_id)] = dict(partner_ids=[partner_id], started_at=now, ready_at=end_time, claimed=0)
        progression['last_dispatch'] = now
        return 'dispatch', dict(started_at=now, end_time=end_time, module=module, count=count)
    row = state['dispatches'].get(str(dispatch_id))
    if row is None or row['partner_ids'] != [partner_id]:
        raise PurchaseError('该伙伴没有此行侠记录。')
    if row['claimed']:
        raise PurchaseError('此行侠奖励已领取。')
    if now < row['ready_at']:
        raise PurchaseError('伙伴行侠尚未完成。')
    # 离线结算：原界面展示的基础奖励各一件，额外奖励一件，全部绑定。
    grants, wallets = dispatch_rewards(rule)
    for tid, count in grants:
        _give(store, proposed, tid, count, 'partner.dispatch.' + str(dispatch_id))
    for currency, count in wallets:
        proposed.wallets[currency] = proposed.wallets.get(currency, 0) + count
    row['claimed'] = 1
    return 'dispatch_reward', {}


def guarantee_records(state):
    counts = state.get('forge_guarantees', {})
    return [(group, *counts.get(str(group), (0, 0))) for group in sorted(catalog.equipment_guarantees())]


def reply(mid, command, result, state, detail, record):
    partner_id = command.get('partner_id', 0)
    if mid == protocol.RESOLVE_FRAG_REQ:
        return protocol.build_resolve_fragments(result, detail.get('count', 0), detail.get('ids', ()))
    if mid == protocol.EXTRACT_REQ:
        return protocol.build_extract(result, detail.get('ids', ()))
    if mid == protocol.BREAK_REQ:
        return protocol.build_break(result, [record] if record else [])
    if mid == protocol.GIFT_REQ:
        return protocol.build_gift(result, record)
    if mid == protocol.ADVANCED_REQ:
        return protocol.build_advanced(result, partner_id)
    if mid == protocol.WEAR_REQ:
        return protocol.build_wear(result, record, detail.get('sub_id', 0))
    if mid == protocol.FORGE_REQ:
        equipment_ids = detail.get('equipment_ids', ())
        if 'equipment_templates' in detail:
            created = [growth.equipment_record(dict(id=equipment_id, template_id=template_id, partner_id=0))
                       for equipment_id, template_id in zip(equipment_ids, detail['equipment_templates'], strict=True)]
        else:
            created = [growth.equipment_record(row) for row in state['equipment'] if row['id'] in equipment_ids]
        return protocol.build_forge(result, created, guarantee_records(state))
    if mid == protocol.RESOLVE_EQUIP_REQ:
        return protocol.build_resolve_equipment(result, detail.get('ids', ()))
    if mid == protocol.DISPATCH_REQ:
        return protocol.build_dispatch(result, partner_id, command['dispatch_id'], detail.get('end_time', 0), detail.get('started_at', 0))
    return protocol.build_dispatch_reward(result, partner_id)

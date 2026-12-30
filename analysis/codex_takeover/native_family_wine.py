"""本帮驻地的丹樨葡萄酿饮用及原奖励事务。"""
import copy
import hashlib
import secrets
from dataclasses import asdict, replace

import family_dkp
import weekly_calendar_events
from calendar_statistic_protocol import FAMILY_WINE_COUNTERS
from family_drunk_protocol import score_packet
from family_wine_rewards import CELLAR_WINE, HELP_GIFT, LEGACY_WINE, SOUL_FIVE_ITEM, SOUL_ITEM, WINE, XIUWEI, resources
from gift_cached_random_rules import draw_cached
from gift_cooldowns import limits as cooldown_limits
import identity_vitality_items as counts
from identity_fishing_regions import contains_row
from jingmai_protocol import build_xiuwei_sync
from native_family import active_home
from native_identity_cook_boxes import resources as counter_resources, shared_counter_packet
from native_items import NormalItem, build_result, build_used, decode_use
from native_purchase_store import MAX_RECEIPTS, Offer, PurchaseError, transaction_lock
from native_social import SocialError
from native_system_chat import build_system_chat

LEGACY_XIUWEI = 30000
HANDLED = frozenset((WINE, LEGACY_WINE, HELP_GIFT, CELLAR_WINE))


class FamilyWine:
    def __init__(self, coordinator, mall, role, nonce, emit, *, randbelow=secrets.randbelow):
        self.c, self.mall, self.role, self.nonce, self.emit = coordinator, mall, role, nonce, emit
        self.randbelow = randbelow

    def score_notice(self):
        family = active_home(self.c)
        if family is None:
            return []
        scores = self.c.social.wine_scores(family)
        personal = scores.get(self.mall.actor, 0)
        message = f'邹霆：你的醉侠积分为 {personal} 点，本帮累计 {sum(scores.values())} 点。'
        return [score_packet(scores), build_system_chat(message, server_time=int(self.mall.store.wall_clock()))]

    def _packets(self, request, template=WINE, bound=1):
        store = self.mall.store
        if template != WINE:
            packets = self.mall.snapshot_packets()
            if template == LEGACY_WINE:
                packets.append(build_xiuwei_sync(store.state.wallets['xiuwei']))
            return [*packets, build_used(template, 1, bound), build_result(3, 0, template, request['callback'])]
        return [*self.mall.snapshot_packets(), self.mall.money(), build_xiuwei_sync(store.state.wallets['xiuwei']),
                shared_counter_packet(store.state.identity, int(store.wall_clock())),
                *self.c.calendar.weekly.packets(store.state.weekly_calendar),
                build_used(WINE, 1, 1), build_result(3, 0, WINE, request['callback'])]

    def _use(self, source, token, now, mono):
        store = self.mall.store
        family = active_home(self.c)
        if family is None:
            raise PurchaseError('请在本帮帮派驻地饮用丹樨葡萄酿。')
        proposed = copy.deepcopy(store.state)
        new_xiuwei = proposed.wallets.get('xiuwei', 0) + XIUWEI
        if new_xiuwei > self.c.calendar.daily.catalog['growth'][str(self.role['level'])]['ullMaxXiuwei']:
            raise PurchaseError('空余修为槽不足380000。')
        limit = counter_resources()['limits']['29']
        periods = counts.period_keys(int(now), limit)
        usage = counts.validate_state(proposed.identity['activities'].get('vitality_items', {}))
        now_ms = int(now * 1000)
        if now_ms < usage['last_ms']:
            raise PurchaseError('物品使用时间早于上次结算。')
        entry = usage['counts'].setdefault('29', dict(day_key='', week_key='', day_count=0, week_count=0))
        for label in ('day', 'week'):
            if entry[label + '_key'] != periods[label]:
                entry[label + '_key'], entry[label + '_count'] = periods[label], 0
            entry[label + '_count'] += 1
        if entry['week_count'] > limit['week_limit']:
            raise PurchaseError('本周已饮用20瓶丹樨葡萄酿。')
        usage['last_ms'] = now_ms
        proposed.identity['activities']['vitality_items'] = usage

        _, pool, soul_cap, _ = resources()
        drawn, _ = draw_cached(dict(grants=[], cached_pools=[pool]), self.randbelow)
        rewards = {SOUL_ITEM: 14}
        for grant, quantity in drawn:
            template = grant['template_id']
            rewards[template] = rewards.get(template, 0) + grant['count'] * quantity
        weapon = proposed.shenbing['rows'].get(5)
        materials = weapon['zhiliao'] if weapon else {}
        for _ in range(3):
            group = self.randbelow(100) // 20
            if group >= 3:
                continue
            material = materials.get(501 + group)
            if material is not None and material['level'] == 16:
                balance = proposed.wallets.get('shenbing_soul', 0) + 5
                if balance > soul_cap:
                    raise PurchaseError('神魄余额已达上限。')
                proposed.wallets['shenbing_soul'] = balance
            else:
                rewards[SOUL_FIVE_ITEM] = rewards.get(SOUL_FIVE_ITEM, 0) + 1
        proposed.items.remove(source)
        if source.count > 1:
            proposed.items.append(replace(source, count=source.count - 1))
        entries = []
        for template, amount in rewards.items():
            offer = Offer(f'family.wine.{template}', template, amount, 'points', 0, 1)
            store._offer(offer)
            store._deliver(proposed, offer, 1)
            entries.append(dict(asdict(offer), quantity=1))
        proposed.wallets['xiuwei'] = new_xiuwei
        proposed.receipts[token] = {'lines': entries}
        proposed.gift_ready_at[WINE] = mono + cooldown_limits()[WINE]
        for statistic in FAMILY_WINE_COUNTERS:
            weekly_calendar_events.record(proposed, statistic, 1, self.role['level'], now)
        family_dkp.record(proposed.social, family, family_dkp.WINE, 1, now,
                          family=self.c.social.family_for(self.mall.actor))
        self.mall.snapshot_packets(proposed)
        store._commit(proposed)

    def _use_score_item(self, source, token, mono):
        store = self.mall.store
        template = source.template_id
        data = resources()[3]
        rule = data['items'][template]
        if self.role['level'] < rule['min_level']:
            raise PurchaseError(f"达到{rule['min_level']}级后才能使用{rule['name']}。")

        if template == HELP_GIFT:
            family = None
            draw_pool = data['box_pool']
        else:
            family = active_home(self.c)
            if family is None:
                raise PurchaseError('请在本帮帮派驻地饮用。')
            draw_pool = data['legacy_pool'] if template == LEGACY_WINE else None
        if template == CELLAR_WINE:
            region = data['cellar_region']
            npcs = self.c.npcs
            sample = npcs.terrain.player_sample(npcs.scene, self.mall.actor, region['map_id']) if npcs.terrain else None
            if (sample is None or sample['position'][3] != region['layer']
                    or not contains_row(region, sample['physical_position'])):
                raise PurchaseError('请到本帮驻地的太白醉侠附近饮用私窖美酒。')

        proposed = copy.deepcopy(store.state)
        proposed.items.remove(source)
        if source.count > 1:
            proposed.items.append(replace(source, count=source.count - 1))
        source_bound = int(bool(source.flags & 1))
        marker = Offer(f'use.{template}.{source_bound}.0', template, 1, 'points', 0, source_bound)
        entries = [dict(asdict(marker), quantity=1)]

        rewards = []
        if template == LEGACY_WINE:
            xiuwei = proposed.wallets.get('xiuwei', 0) + LEGACY_XIUWEI
            if xiuwei > self.c.calendar.daily.catalog['growth'][str(self.role['level'])]['ullMaxXiuwei']:
                raise PurchaseError('空余修为槽不足30000。')
            proposed.wallets['xiuwei'] = xiuwei
            rewards.append((dict(template_id=SOUL_ITEM, count=4, bound=True, binding=2), 1))
        if draw_pool is not None:
            drawn, _ = draw_cached(dict(grants=[], cached_pools=[draw_pool]), self.randbelow)
            rewards.extend(drawn)
        for index, (grant, quantity) in enumerate(rewards, 1):
            bound = int(grant['bound'] or grant['binding'] == 2)
            offer = Offer(f'use.{template}.{source_bound}.{index}', grant['template_id'], grant['count'], 'points', 0, bound)
            store._offer(offer)
            store._deliver(proposed, offer, quantity)
            entries.append(dict(asdict(offer), quantity=quantity))

        if family is None:
            message = '打开帮派嘉奖礼盒，获得私窖美酒 1 份。'
        else:
            amount = 10 if template == LEGACY_WINE else 1
            key = f'{family:016x}'
            scores = proposed.social['wine_scores']
            scores[key] = scores.get(key, 0) + amount
            total = sum(self.c.social.wine_scores(family, current_social=proposed.social).values())
            if total > 2**31 - 1:
                raise PurchaseError('帮派醉侠积分已达上限。')
            message = f'个人与帮派醉侠积分各增加 {amount} 点。个人 {scores[key]} 点，帮派共 {total} 点。'
            if template == LEGACY_WINE:
                message += '获得修为30000点。'
        proposed.receipts[token] = {'lines': entries}
        proposed.gift_ready_at[template] = mono + cooldown_limits()[template]
        self.mall.snapshot_packets(proposed)
        store._commit(proposed)
        return message

    def handle_request(self, mid, inner):
        if mid != 0x3e80 or len(inner) < 29 or inner[28] not in (3, 7, 8):
            return None
        if int.from_bytes(inner[16:24], 'big') != self.mall.actor:
            return []
        request = decode_use(inner)
        store = self.mall.store
        token = 'family.wine.' + self.nonce + '.' + hashlib.sha256(inner).hexdigest()
        with self.c.social.lock, transaction_lock(store):
            receipt = store.state.receipts.get(token)
            if receipt is not None:
                first = store._receipt_lines(receipt)[0]
                if first['product_id'].startswith('use.'):
                    return self._packets(request, first['template_id'], first['flags'])
                return self._packets(request)
            source = next((item for item in store.state.items
                           if (item.container, item.position) == (request['container'], request['position'])), None)
            if type(source) is not NormalItem or source.template_id not in HANDLED:
                return None
            template = source.template_id
            try:
                self.c.social._current_save()
                if (request['action'] != 3 or request['container'] != 2 or request['batch'] not in (0, 1)
                        or request['target_type'] or any(request['target']) or request['reward'] or request['slots'] or request['amounts']):
                    raise PurchaseError('请在普通背包内单次使用该物品。')
                now, mono = store.wall_clock(), store.mono_clock()
                if not source.expire_time or source.expire_time <= now:
                    raise PurchaseError('物品已过期或缺少到期时间。')
                if mono < store.state.gift_ready_at.get(template, 0):
                    raise PurchaseError('物品尚在冷却中。')
                if len(store.state.receipts) >= MAX_RECEIPTS:
                    raise PurchaseError('物品使用记录已满。')
                if template == WINE:
                    self._use(source, token, now, mono)
                    message = '获得修为380000点。'
                else:
                    message = self._use_score_item(source, token, mono)
            except (PurchaseError, SocialError, OSError) as error:
                self.emit('family_wine_rejected', actor=self.mall.actor, template=template, reason=str(error))
                detail = '保存失败，物品未消耗。' if isinstance(error, OSError) else str(error)
                return [build_result(request['action'], -120008, template, request['callback']),
                        build_system_chat(detail, server_time=int(store.wall_clock()))]
            self.mall._restore()
            xiuwei = XIUWEI if template == WINE else LEGACY_XIUWEI if template == LEGACY_WINE else 0
            self.emit('family_wine_used', actor=self.mall.actor, template=template, xiuwei=xiuwei)
            return [*self._packets(request, template, int(bool(source.flags & 1))),
                    build_system_chat(message, server_time=int(store.wall_clock()))]

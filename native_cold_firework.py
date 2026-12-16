"""Use original targeted cold fireworks and heart flowers between online roles."""

from copy import deepcopy
from dataclasses import asdict, replace
from functools import cache
from hashlib import sha256
import json
import re

from native_flower_gifts import SOURCE, _add_score, record_delivery
from native_items import NormalItem, build_result, build_used, decode_use
from native_purchase_store import (FamilySavePending, MAX_RECEIPTS, Offer, PurchaseError,
                                   commit_family_saves, purchase_save_guard, transaction_lock)
from native_raid_team import MAX_OUTBOX, RaidTeam, TeamRejected
from native_system_chat import build_system_chat
from skill_protocol import build_cast_visual_probe


@cache
def rules():
    source = json.loads(SOURCE.read_bytes())
    flowers = {row['iId']: row for row in source['rows']}
    return {item['template_id']: (item, flowers[item['flower_type']],
                                  frozenset(int(mid) for mid in re.findall(r'ActorIsInRegion\((\d+),0\)',
                                                                             item['condition'])))
            for item in source['items']}


def use_owned(coordinator, inner):
    if len(inner) < 29 or inner[28] not in (3, 7, 8):
        return None
    mall = coordinator.active[2]
    store = mall.store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return None
    request = decode_use(inner)
    token = f'cold_firework.{mall.nonce}.{sha256(inner).hexdigest()}'
    with coordinator.social.lock, transaction_lock(store):
        receipt = store.state.receipts.get(token)
        if receipt is not None:
            line, = store._receipt_lines(receipt)
            tid = line['template_id']
            return [*mall.snapshot_packets(), build_result(request['action'], 0, tid, request['callback'])]
        source = mall.items.bag.items.get((request['container'], request['position']))
        if type(source) is not NormalItem or source.template_id not in rules():
            return None
        now = int(store.wall_clock())
        try:
            target = int.from_bytes(request['target'], 'big')
            if (request['action'] != 3 or request['container'] != 2 or request['target_type'] != 1
                    or request['batch'] not in (0, 1) or request['reward'] or request['slots']
                    or not target or target == store.actor):
                raise PurchaseError('请选择同场景的其他角色后单个使用烟花。')
            if source.expire_time and source.expire_time <= now:
                raise PurchaseError('烟花已过期，道具未消耗。')
            team = coordinator.team
            if type(team) is not RaidTeam or not coordinator.scene_ready:
                raise PurchaseError('请在场景加载完成后选择在线角色。')
            return _send(coordinator, team, store, source, target, token, request['callback'], now)
        except (PurchaseError, TeamRejected) as error:
            message = {'Bag is full': '双方背包均需有空间接收烟花余烬。'}.get(str(error), str(error))
        except OSError as error:
            mall.emit('cold_firework_save_failed', actor=store.actor, reason=str(error))
            message = '烟花暂时无法保存。'
        return [build_system_chat(message, server_time=now),
                build_result(request['action'], -120008, source.template_id, request['callback'])]


def _send(coordinator, team, store, source, target, token, callback, now):
    team.refresh_effects()
    registry = team.registry
    with registry.lock, purchase_save_guard:
        store.assert_current_save()
        item, flower, maps = rules()[source.template_id]
        caster = registry._peer(team.lease, owner=True)
        peer = registry.social_peer(target)
        scene_fields = ('map_id', 'layer', 'instance', 'instance_opened_at')
        if (peer is None or peer.social_store.path.parent != store.path.parent
                or tuple(caster.member[key] for key in scene_fields)
                != tuple(peer.member[key] for key in scene_fields)):
            raise PurchaseError('请选择同场景的在线角色。')
        if (caster.member['level'] < max(item['item_min_level'], flower['iSenderLevelMin'])
                or peer.member['level'] < flower['iReceiverLevelMin']):
            raise PurchaseError('角色等级不足，无法使用该烟花。')
        if maps and caster.member['map_id'] not in maps:
            raise PurchaseError('在当前地图无法使用冷烟花·漫天心语。')
        if source not in store.state.items:
            raise PurchaseError('烟花所在格子已发生变化，请重新选择。')
        mono = store.mono_clock()
        if mono < store.state.gift_ready_at.get(source.template_id, 0):
            raise PurchaseError('烟花尚在冷却中。')
        if len(store.state.receipts) >= MAX_RECEIPTS:
            raise PurchaseError('烟花使用回执已满。')
        recipient = peer.social_store
        recipient.assert_current_save()
        draft, destination = deepcopy(store.state), deepcopy(recipient.state)
        draft.items.remove(source)
        if source.count > 1:
            draft.items.append(replace(source, count=source.count - 1))
        bound = int(bool(source.flags & 1))
        use_marker = Offer(f'cold_firework.{source.template_id}', source.template_id, 1, 'points', 0, bound)
        draft.receipts[token] = {'lines': [dict(asdict(use_marker), quantity=1)]}
        draft.gift_ready_at[source.template_id] = mono + item['cooldown_ms'] / 1000
        now = int(store.wall_clock())
        if source.expire_time and source.expire_time <= now:
            raise PurchaseError('烟花已过期，道具未消耗。')
        coordinator.advance_ranking(now=now)
        record_delivery(draft, destination, store.actor, target, now,
                        gift_counts={source.template_id: 1}, popularity=flower['iValue'],
                        affinity=item['friendship'], tongxin_exp=flower['iTongXinExp'])
        reward = item['bound_reward_each']
        offer = Offer(f'cold_firework.reward.{reward}', reward, 1, 'points', 0, 1)
        store._deliver(draft, offer, 1)
        recipient._deliver(destination, offer, 1)
        destination.social['flowers']['rewards'] = _add_score(destination.social['flowers']['rewards'], 1)
        if flower['iBuffId']:
            destination.firework_ashes[flower['iBuffId']] = now + flower['iBuffSec']
        visual = build_cast_visual_probe(item['skill_id'], store.actor, 0, routine=0x101, target=target)
        if len(peer.outbox) >= MAX_OUTBOX:
            raise PurchaseError('对方暂时无法接收烟花效果，请稍后重试。')
        mall = coordinator.active[2]
        inventory = mall.snapshot_packets(draft)
        try:
            commit_family_saves(store.path.parent, [(store, draft), (recipient, destination)])
        except FamilySavePending:
            mall.emit('cold_firework_save_recovery_pending', actor=store.actor, target=target)
        registry._deliver([(peer.lease, [visual])])
        mall._restore()
        return [*inventory, build_used(source.template_id, 1, bound), visual,
                build_result(3, 0, source.template_id, callback)]

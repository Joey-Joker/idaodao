# Production before SHA256: b355d955424e46c49fffe395e3ea31188e2c870dce60de7337f6af8a99a78c5b
"""HP and Neixi medicines use the original item descriptions and cooldowns."""

from copy import deepcopy
from dataclasses import asdict, replace
from hashlib import sha256

from native_buff_protocol import build_buff_add, build_buff_remove
from native_item_cooldowns import ITEM_CD, build_item_cooldown, shared_item_ids
from native_item_effects import build_power_sync
from native_items import NormalItem, build_result, build_used, decode_use
from native_system_chat import build_system_chat


SAVE_VERSION = 239
TICK_MS = 15_000
MEDICINES = {9554005: (0, 99005543), 9554006: (1, 99005544)}
IMMEDIATE = {
    2002018: (1, 200, 1),
    9002043: (1, 600, 71),
    2002017: (0, 1500, 1),
    9002038: (0, 3000, 41),
    9002039: (0, 5000, 61),
    9002040: (0, 12000, 71),
    9002041: (1, 300, 41),
    9002042: (1, 400, 61),
}
RESTRICTED_BUFFS = (30001, 30002, 3401)
REJECTED = -120008


def validate(pending):
    if type(pending) is not dict or any(type(tid) is not int or tid not in MEDICINES
            or type(due) is not int or not 0 < due < 2**42 for tid, due in pending.items()):
        raise ValueError('持续回复药品的存档时限无效')


def _restricted(coordinator, buffs=RESTRICTED_BUFFS):
    from native_career_action_read import now as action_now
    owner = coordinator.player_combat
    if owner is not None and owner.lease.token in owner.manager.relations.members:
        return True
    entry = coordinator.active[0].entry_skills
    return (entry is not None and entry.state is not None and
            any(entry._buff(entry.state, coordinator.role['actor_id'], buff, action_now(entry))
                for buff in buffs))


def _restore(draft, power, handler, amount=None):
    current, maximum = draft.powers[power]
    if amount is None:
        amount = maximum // 2
    if power == 0:
        amount = handler.received_heal(amount)
    draft.powers[power] = (min(maximum, current + amount), maximum)


def _buff(mall, tid, remaining):
    _, buff = MEDICINES[tid]
    # One simultaneous status per actor and medicine category.
    return build_buff_add(mall.actor, buff, mall.actor, buff, remaining)


def scene_buffs(mall):
    store = mall.store
    now = round(store.wall_clock() * 1000)
    return [_buff(mall, tid, min(TICK_MS, due-now))
            for tid, due in store.state.medicine_recoveries.items() if due > now]


def handle(coordinator, inner):
    from native_purchase_store import MAX_RECEIPTS, Offer, purchase_save_guard, transaction_lock
    from native_career_action_read import active
    from native_recovery_medicine_action import times, prepare, complete

    if len(inner) < 29 or inner[28] not in (3, 7, 8):
        return None
    mall = coordinator.active[2]
    store = mall.store
    if int.from_bytes(inner[16:24], 'big') != store.actor:
        return None
    request = decode_use(inner)
    action, callback = request['action'], request['callback']
    reading = active(coordinator.active[0].entry_skills)
    token = f'recovery.{mall.nonce}.{sha256(inner).hexdigest()}'
    with transaction_lock(store), purchase_save_guard:
        prior = store.state.receipts.get(token)
        if prior is not None:
            line, = store._receipt_lines(prior)
            tid = line['template_id']
        else:
            source = mall.items.bag.items.get((request['container'], request['position']))
            if type(source) is not NormalItem or source.template_id not in MEDICINES.keys() | IMMEDIATE.keys():
                return None
            tid = source.template_id
        immediate = tid in IMMEDIATE
        power = IMMEDIATE[tid][0] if immediate else MEDICINES[tid][0]
        mono, wall = times(store, reading)
        try:
            if prior is not None:
                store.assert_current_save()
                remaining = round((store.state.ready_at.get(tid, 0)-mono)*1000)
                cooldown = build_item_cooldown(tid, remaining) if remaining > 0 else []
                return [*mall.snapshot_packets(), build_power_sync(store.actor, {power: store.state.powers[power]}),
                        *cooldown, build_result(action, 0, tid, callback)]
            if (action != 3 or request['container'] != 2 or request['target_type'] or any(request['target'])
                    or request['batch'] not in (0, 1) or request['reward'] or request['slots']):
                raise ValueError('回复药品须在背包内对自身单个使用。')
            if not coordinator.scene_ready or store.state.travel['pending'] or store.state.powers[0][0] <= 0:
                raise ValueError('请在场景加载完成且角色存活时使用回复药品。')
            if immediate and mall.role['level'] < IMMEDIATE[tid][2]:
                raise ValueError('角色等级不足，不能使用该回复药品。')
            if _restricted(coordinator, (30001, 30002) if immediate else RESTRICTED_BUFFS):
                raise ValueError('不能在论剑、极限挑战或决斗中使用回复药品。')
            store.assert_current_save()
            if any(mono < store.state.ready_at.get(peer, 0) for peer in shared_item_ids(tid)) or tid in store.state.medicine_recoveries:
                raise ValueError('回复药品尚在冷却中。')
            if len(store.state.receipts) >= MAX_RECEIPTS:
                raise ValueError('道具使用回执已满，药品未消耗。')
            if source not in store.state.items:
                raise ValueError('背包格子已变动，请重新选择药品。')
            if source.expire_time and source.expire_time <= times(store, reading)[1]:
                raise ValueError('回复药品已到期。')
            draft = deepcopy(store.state)
            draft.items.remove(source)
            if source.count > 1:
                draft.items.append(replace(source, count=source.count-1))
            marker = Offer(f'recovery.{tid}', tid, 1, 'points', 0, source.flags)
            draft.receipts[token] = {'lines': [dict(asdict(marker), quantity=1)]}
            draft.ready_at[tid] = mono + ITEM_CD[tid]['individual_ms']/1000
            if not immediate:
                draft.medicine_recoveries[tid] = round(wall*1000) + TICK_MS
            _restore(draft, power, mall.items.bag.effect_handler, IMMEDIATE[tid][1] if immediate else None)
            packets = [*mall.snapshot_packets(draft), build_power_sync(store.actor,{power:draft.powers[power]}),
                       *([] if immediate else [_buff(mall,tid,TICK_MS)]), *build_item_cooldown(tid), build_used(tid,1,source.flags),
                       build_result(action,0,tid,callback)]
            prepared = prepare(coordinator, reading, draft, request=inner)
            store._commit(draft)
            mall._restore()
            if prepared is not None:
                reading.record_recovery_medicine(complete(prepared, packets))
            return packets
        except ValueError as error:
            message = str(error)
        except OSError as error:
            if reading is not None:
                raise
            mall.emit('recovery_medicine_save_failed', actor=store.actor, reason=str(error))
            message = ('回复药品回执暂时无法核对，请稍后重试。' if prior is not None else
                       '回复药品暂时无法保存，药品已保留。')
        return [build_system_chat(message, server_time=int(wall)),
                build_result(action, REJECTED, tid, callback)]


def poll(coordinator):
    from native_career_action_read import active
    reading = active(coordinator.active[0].entry_skills)
    packets, receipt = _poll(coordinator, reading)
    if receipt is not None:
        reading.record_recovery_medicine(receipt)
    return packets


def _poll(coordinator, reading):
    from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock
    from native_recovery_medicine_action import times, prepare, complete

    mall = coordinator.active[2]
    store = mall.store
    if not store.state.medicine_recoveries:
        return [], None
    with transaction_lock(store), purchase_save_guard:
        now = round(times(store, reading)[1]*1000)
        cancel = store.state.powers[0][0] <= 0 or _restricted(coordinator)
        due = [tid for tid, deadline in store.state.medicine_recoveries.items() if cancel or deadline <= now]
        if not due:
            return [], None
        draft = deepcopy(store.state)
        packets = []
        changed = {}
        for tid in due:
            power, buff = MEDICINES[tid]
            del draft.medicine_recoveries[tid]
            if not cancel:
                _restore(draft, power, mall.items.bag.effect_handler)
                changed[power] = draft.powers[power]
            packets.append(build_buff_remove(store.actor, buff, buff))
        if changed:
            packets.append(build_power_sync(store.actor, changed))
        try:
            store.assert_current_save()
            prepared = prepare(coordinator, reading, draft)
            store._commit(draft)
        except (OSError, PurchaseError) as error:
            if reading is not None and isinstance(error, OSError):
                raise
            mall.emit('recovery_medicine_settle_failed', actor=store.actor, reason=str(error))
            return [], None
        mall._restore()
        receipt = complete(prepared, packets) if prepared is not None else None
        return packets, receipt

"""伙伴晋升任务的原生快照与离线阶段提交。"""
import copy

import companion_rewards
import native_partner_catalog as catalog
import quest_protocol
from native_purchase_store import PurchaseError, transaction_lock
from native_system_chat import build_system_chat
from partner_state import PROMOTION_EVENTS


PROMOTIONS = {
    1: (467, (10897, 10898, 10899), 0),
    2: (471, (3846, 3847, 3848), 1),
    4: (468, (10894, 10895, 10896), 1),
    5: (469, (3849, 3844, 3845), 0),
    7: (465, (10937, 10938, 10939), 1),
    8: (466, (10900, 10901, 10902), 1),
}
QUESTS = {quest_id: (partner_id, stage)
          for partner_id, (_, quest_ids, _) in PROMOTIONS.items()
          for stage, quest_id in enumerate(quest_ids)}
PROMOTE_ROWS = {int(row['nPartnerId']): row for row in catalog.tables()['promote']}


def _favor_limit(partner_id):
    resource = catalog.partners()[partner_id]
    group = int(resource['favor_set_id'])
    return max(int(row['stage_down']) for (stage_group, _), row in catalog.favor_stages().items()
               if stage_group == group)


def mark_offline_event(state, event_id, map_id, *, role_level):
    """在调用方事务内登记明确的离线完成操作，不发奖。"""
    partner_id = next((pid for pid, target in PROMOTION_EVENTS.items()
                       if target == (event_id, map_id)), None)
    if type(event_id) is not int or type(map_id) is not int or partner_id is None:
        raise PurchaseError('伙伴晋升剧情事件或地图不符。')
    progression = state.partners['owned'].get(str(partner_id))
    quest_state = state.partners['promotion_quests'].get(str(partner_id))
    if (role_level < 107 or progression is None or quest_state is None
            or not quest_state['video_watched'] or (quest_state['reward_mask'] & 3) != 3):
        raise PurchaseError('请先完成该伙伴的好感任务及回忆视频点击登记。')
    if quest_state.get('completed_event_id') == event_id:
        return False
    if progression['advanced'] or quest_state['reward_mask'] & 4:
        raise PurchaseError('该伙伴的晋升任务已结算，不能补记剧情完成。')
    quest_state['completed_event_id'] = event_id
    return True


def complete_offline_event(store, event_id, map_id, *, role_level):
    with transaction_lock(store):
        store.assert_current_save()
        proposed = copy.deepcopy(store.state)
        changed = mark_offline_event(proposed, event_id, map_id, role_level=role_level)
        if changed:
            store._commit(proposed)
        return changed


def snapshot_rows(store, proposed, role_level, now):
    accepted = []
    committed = set()
    if role_level < 107:
        return accepted, committed

    for partner_id, (group_id, quest_ids, level_index) in PROMOTIONS.items():
        key = str(partner_id)
        progression = proposed.partners['owned'].get(key)
        quest_state = proposed.partners['promotion_quests'].get(key)
        if progression is not None and progression['advanced'] and quest_state is None:
            continue
        if quest_state is None:
            quest_state = dict(accepted_at=now, video_watched=0, reward_mask=0)
        accepted_at = quest_state['accepted_at']
        reward_mask = quest_state['reward_mask']

        counters = [0] * 8
        if progression is not None:
            counters[level_index] = min(progression['level'], 107)
            counters[1 - level_index] = min(progression['friendly'], _favor_limit(partner_id))
        if not reward_mask & 1:
            accepted.append(quest_protocol.AcceptedQuest(
                quest_ids[0], group_id, accepted_at, accepted_at, 0, 1,
                tuple(counters), role_level, 0, 0))
            continue

        committed.add(quest_ids[0])
        if not quest_state['video_watched']:
            accepted.append(quest_protocol.AcceptedQuest(
                quest_ids[1], group_id, accepted_at, accepted_at, 0, 1,
                (0,) * 8, role_level, 0, 0))
            continue

        committed.add(quest_ids[1])
        if reward_mask & 4:
            committed.add(quest_ids[2])
        else:
            count = int(quest_state.get('completed_event_id') == PROMOTION_EVENTS[partner_id][0])
            accepted.append(quest_protocol.AcceptedQuest(
                quest_ids[2], group_id, accepted_at, accepted_at, 0, 1,
                (count, 0, 0, 0, 0, 0, 0, 0), role_level, 0, 0))
    return accepted, committed


def handle_request(session, mid, inner):
    if mid not in quest_protocol.REQUEST_IDS or len(inner) < 32:
        return None
    quest_id = int.from_bytes(inner[28:32], 'big')
    task = QUESTS.get(quest_id)
    if task is None:
        return None
    response_id = {quest_protocol.ACCEPT_REQ: quest_protocol.ACCEPT_RSP,
                   quest_protocol.COMMIT_REQ: quest_protocol.COMMIT_RSP,
                   quest_protocol.CANCEL_REQ: quest_protocol.CANCEL_RSP}[mid]
    store = session.active[2].store
    mall = session.active[2]
    quick = session.calendar.force_quick
    try:
        _, decoded_id, entry, mask = quest_protocol.decode_request(inner, session.role['actor_id'])
    except ValueError as error:
        return [quest_protocol.build_result(response_id, quest_id, -1),
                build_system_chat(str(error), server_time=int(store.wall_clock()))]
    if decoded_id != quest_id:
        return [quest_protocol.build_result(response_id, quest_id, -1)]

    with transaction_lock(store):
        try:
            store.assert_current_save()
            proposed = copy.deepcopy(store.state)
            partner_id, stage = task
            now = int(store.wall_clock())
            progression = proposed.partners['owned'].get(str(partner_id))
            quest_state = proposed.partners['promotion_quests'].get(str(partner_id))
            accepted, committed = snapshot_rows(store, proposed, session.role['level'], now)
            accepted_ids = {row.quest_id for row in accepted}
            result = -1
            journal = ()
            if mid == quest_protocol.ACCEPT_REQ:
                result = 0 if quest_id in accepted_ids else -1
                if result == 0 and progression is not None:
                    if quest_state is None and stage == 0:
                        quest_state = dict(accepted_at=now, video_watched=0, reward_mask=0)
                        proposed.partners['promotion_quests'][str(partner_id)] = quest_state
                    elif quest_state is not None and quest_state['accepted_at'] == 0:
                        quest_state['accepted_at'] = now
            elif mid == quest_protocol.CANCEL_REQ:
                result = -1
            elif entry == (0, ()) and mask == 0:
                ready = False
                if quest_id in accepted_ids and progression is not None:
                    if stage == 0:
                        ready = (session.role['level'] >= 107 and progression['level'] >= 107
                                 and progression['friendly'] >= _favor_limit(partner_id))
                    elif stage == 1 and quest_state is not None:
                        ready = bool(quest_state['reward_mask'] & 1) and not quest_state['video_watched']
                    elif stage == 2 and quest_state is not None:
                        ready = (quest_state['video_watched'] and (quest_state['reward_mask'] & 3) == 3
                                 and quest_state.get('completed_event_id') == PROMOTION_EVENTS[partner_id][0])
                if ready:
                    if quest_state is None:
                        quest_state = dict(accepted_at=now, video_watched=0, reward_mask=0)
                        proposed.partners['promotion_quests'][str(partner_id)] = quest_state
                    elif quest_state['accepted_at'] == 0:
                        quest_state['accepted_at'] = now
                    if stage == 1:
                        quest_state['video_watched'] = 1
                    if not quest_state['reward_mask'] & (1 << stage):
                        rule = PROMOTE_ROWS[partner_id]
                        reward_ids = [int(value) for value in rule['nRewardIds'].split(';') if value]
                        companion_rewards.deliver(store, proposed, reward_ids[stage])
                    quest_state['reward_mask'] |= 1 << stage
                    result = 0
                    journal = ((28, (quest_id,)),)
            if mid == quest_protocol.ACCEPT_REQ and result == -1 and proposed == store.state:
                return [quest_protocol.build_result(response_id, quest_id, result)]
            if proposed != store.state:
                store._commit(proposed)
                mall._restore()
                packets = [*mall.snapshot_packets(), mall.money()]
            else:
                packets = []
            snapshot = quick.snapshot(proposed if proposed == store.state else store.state)
            packets.append(quest_protocol.build_result(response_id, quest_id, result, journal=journal))
            packets.append(snapshot)
            return packets
        except (OSError, PurchaseError) as error:
            return [quest_protocol.build_result(response_id, quest_id, -1),
                    build_system_chat(str(error), server_time=int(store.wall_clock())),
                    quick.snapshot(store.state)]

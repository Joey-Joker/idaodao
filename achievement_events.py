"""把真实游戏事务记录为原生成就条件，同次提交。"""
from copy import deepcopy
from collections import Counter
from contextlib import contextmanager
import math
import re
from threading import local

from achievement_catalog import conditional_event_requirements, event_requirements, historical_count_requirements, referenced_requirement_ids
from achievement_state import ensure

_context = local()
_TONGXIN_DISTANCE = {9: 99999999, 116: 999, 124: 99999999, 414: 99999999}
_TONGXIN_CONDITION = {
    999: 'if LuaActorIsInTeamWithTongXin() and LuaTongXinActorDistance(999) then return true else return false end',
    99999999: 'if LuaActorIsInTeamWithTongXin() and LuaTongXinActorDistance(99999999) then return true else return false end',
}
_FRIEND_TEAM_CONDITION = 'if LuaHasFriendInTeam() or LuaHasMentorOrStudentInTeam() then return true else return false end'
# The original type-10 rows 258 and 260 swap their event IDs relative to the achievement descriptions.
_EVENT_TIME_ID_OVERRIDES = {258: 13001, 260: 11001}


def learned_identities(state):
    return {row['identity_id'] for row in state.identity['core'].get('identities',())
            if row['identity_state'] == 2}


@contextmanager
def observe_request(store, mid, inner):
    """只有成功事务实际消耗的使用来源，才计入使用次数。"""
    from native_items import decode_use
    previous = getattr(_context, 'use', None)
    if mid == 0x3e80 and int.from_bytes(inner[16:24], 'big') == store.actor:
        try:
            request = decode_use(inner)
        except ValueError:
            request = None
        if request is not None and request['action'] == 3:
            slots = {(request['container'], request['position']),
                     *((request['container'], pos) for pos in request['slots'])}
            _context.use = (store, {item.guid for item in store.state.items if (item.container,item.position) in slots})
    try:
        yield
    finally:
        _context.use = previous


def record(state, kind, parameters=(), amount=1, *, requirement_ids=None):
    referenced = referenced_requirement_ids()
    matches = [row for row in event_requirements().get(kind, ())
               if row['dwAchvReqId'] in referenced
               and ((kind == 318 and parameters
                     and row['iAchvReqParam1'] <= parameters[0] <= row['iAchvReqParam2'])
                    or (kind != 318 and all(
                        row[f'iAchvReqParam{i + 1}'] == (parameters[i] if i < len(parameters) else 0)
                        for i in range(6))))]
    if requirement_ids is not None:
        matches.extend(row for row in conditional_event_requirements().get(kind, ())
                       if row['dwAchvReqId'] in referenced and row['dwAchvReqId'] in requirement_ids)
        matches = [row for row in matches if row['dwAchvReqId'] in requirement_ids]
    if not matches:
        return
    state.achievements = deepcopy(state.achievements)
    counters = ensure(state)['counters']
    for row in matches:
        key = str(row['dwAchvReqId'])
        value = counters.get(key, 0) + amount
        if not 0 <= value < 2**64:
            raise ValueError('成就条件计数溢出')
        counters[key] = value


def record_player_duel_result(state, won, elapsed_seconds=None):
    result_kind, streak_kind, reset_kind = (33, 35, 36) if won else (34, 36, 35)
    record(state, result_kind)
    record(state, streak_kind)
    reset_ids = [row['dwAchvReqId'] for row in event_requirements().get(reset_kind, ())
                 if row['dwAchvReqId'] in referenced_requirement_ids()]
    if reset_ids:
        state.achievements = deepcopy(state.achievements)
        counters = ensure(state)['counters']
        for requirement_id in reset_ids:
            counters[str(requirement_id)] = 0
    if elapsed_seconds is not None:
        # 原条件用正整数秒；向上取整避免超出30秒仍达标，瞬时结束保留为1秒。
        elapsed = max(1, math.ceil(elapsed_seconds))
        counters = ensure(state)['counters']
        for row in event_requirements().get(39, ()):
            if (row['dwAchvReqId'] in referenced_requirement_ids()
                and all(row[f'iAchvReqParam{i}'] == 0 for i in range(1, 7))):
                key = str(row['dwAchvReqId'])
                previous = counters.get(key, 0)
                if not previous or elapsed < previous:
                    counters[key] = elapsed


def record_best_event_time(state, event, elapsed_seconds):
    if elapsed_seconds <= 0:
        return
    elapsed_minutes = (elapsed_seconds + 59) // 60
    referenced = referenced_requirement_ids()
    matches = [row for row in event_requirements().get(10, ())
               if row['dwAchvReqId'] in referenced
               and _EVENT_TIME_ID_OVERRIDES.get(row['dwAchvReqId'],row['iAchvReqParam1']) == event
               and all(row[f'iAchvReqParam{i + 1}'] == 0 for i in range(1,6))]
    if not matches:
        return
    state.achievements = deepcopy(state.achievements)
    counters = ensure(state)['counters']
    for row in matches:
        key = str(row['dwAchvReqId'])
        previous = counters.get(key, 0)
        if not previous or elapsed_minutes < previous:
            counters[key] = elapsed_minutes


def record_tongxin_event(state, kind, parameters, distance):
    maximum = _TONGXIN_DISTANCE[kind]
    if distance is None or distance > maximum:
        return
    condition = _TONGXIN_CONDITION[maximum]
    requirement_ids = {
        row['dwAchvReqId'] for row in conditional_event_requirements().get(kind, ())
        if row['achvReqCondition'] == condition
        and all(row[f'iAchvReqParam{i + 1}'] == (parameters[i] if i < len(parameters) else 0)
                for i in range(6))
    }
    record(state, kind, parameters, requirement_ids=requirement_ids)


def record_friend_team_event(state, kind, parameters, present):
    if not present:
        return
    requirement_ids = {
        row['dwAchvReqId'] for row in conditional_event_requirements().get(kind, ())
        if row['achvReqCondition'] == _FRIEND_TEAM_CONDITION
        and all(row[f'iAchvReqParam{i + 1}'] == (parameters[i] if i < len(parameters) else 0)
                for i in range(6))
    }
    record(state, kind, parameters, requirement_ids=requirement_ids)


def record_tongxin_gift(state, item, quantity):
    minimums = {6638: 9, 6647: 99}
    requirements = {row['dwAchvReqId'] for row in event_requirements().get(413, ())
                    if row['iAchvReqParam1'] == item
                    and quantity >= minimums.get(row['dwAchvReqId'], 1)}
    record(state, 413, (item,), requirement_ids=requirements)


def gift_uses(receipts, keys):
    for key in keys:
        receipt = receipts[key]
        lines = receipt['lines'] if 'lines' in receipt else [receipt]
        if not key.startswith('gift.') or not lines:
            continue
        match = re.match(r'use[.]([0-9]+)[.]', lines[0]['product_id'])
        if match:
            yield int(match[1]), lines[0]['quantity']


def gift_use_counts(receipts):
    counts = Counter()
    for tid, count in gift_uses(receipts, receipts):
        counts[tid] += count
    return counts


def record_child_skill(state, skill, previous=None):
    from achievement_catalog import child_skill_groups
    from child_skill_progression import rules
    group = rules()[0][skill][1]
    definition = child_skill_groups()[group]
    combined = definition['type'] == 'ESMST_COMBINE'
    quality = {'ESMQ_BLUE':2, 'ESMQ_PURPLE':3, 'ESMQ_GODLEN':4}[definition['quality']]
    if previous is None:
        record(state, 275 if combined else 274, () if combined else (quality,))
        return
    old_level, level = previous - group + 1, skill - group + 1
    kind = 277 if combined else 276
    for row in event_requirements()[kind]:
        threshold = row['iAchvReqParam1'] if combined else row['iAchvReqParam2']
        if old_level < threshold <= level and (combined or row['iAchvReqParam1'] == quality):
            record(state, kind, (threshold,) if combined else (quality,threshold))


def shop_purchases(receipts, keys):
    for key in keys:
        receipt = receipts[key]
        lines = receipt['lines'] if 'lines' in receipt else [receipt]
        for line in lines:
            match = re.match(r'(?:npc|fitting|encore)[.]shelf[.]([0-9]+)(?:[.]|$)', line['product_id'])
            if match:
                yield int(match[1]), line['quantity']


def shop_purchase_counts(receipts):
    counts = Counter()
    for shelf, count in shop_purchases(receipts, receipts):
        counts[shelf] += count
    return counts


def record_equipment_production(state, template_ids):
    from native_equipment_catalog import catalog as equipment_catalog

    equipment = equipment_catalog()
    if any(equipment.quality(template_id) == 5 for template_id in template_ids):
        record(state, 128)


def record_identity(before, proposed, operation, command, *, tongxin_distance=None, hunting_mounted=False):
    if operation == 'treasure_single':
        record(proposed, 49, amount=command['count'])
    elif operation.startswith('capture_') and operation.endswith('_settle'):
        old = before.identity['activities'].get('capture', {}).get('captures', {})
        new = proposed.identity['activities'].get('capture', {}).get('captures', {})
        for key in new.keys() - old.keys():
            record(proposed, 61, (new[key]['animal_id'],))
    elif operation == 'craft_manufacture':
        from native_items import EquipmentItem
        previous_guids = {item.guid for item in before.items}
        products = [item.template_id for item in proposed.items
                    if type(item) is EquipmentItem and item.guid not in previous_guids]
        if products:
            record(proposed, 154)
            record_equipment_production(proposed, products)
    elif operation == 'arrest_finish':
        record(proposed, 124)
        record_tongxin_event(proposed, 124, (), tongxin_distance)
    elif operation == 'assassination_success':
        record(proposed, 80, requirement_ids={273})
        record(proposed, 114)
    elif operation == 'pet_propagate':
        record(proposed, 105)
        previous_tickets = before.identity['activities']['pet_propagation']['tickets']
        for key, ticket in proposed.identity['activities']['pet_propagation']['tickets'].items():
            if (previous_tickets[key]['status'] == 'pending' and ticket['status'] == 'complete'
                    and len(ticket['outputs']) == 2):
                record(proposed, 106)
        record_tongxin_event(proposed, 414, (), tongxin_distance)
    elif operation == 'pet_learn_skill':
        record(proposed, 108, (1,))
    elif operation.startswith('hunt_'):
        before_animals = before.identity['activities'].get('hunting', {}).get('animals', {})
        after_animals = proposed.identity['activities']['hunting']['animals']
        deaths = sum(1 for key, animal in after_animals.items()
                     if animal['dead'] and not before_animals.get(key, {}).get('dead', False))
        if deaths:
            requirement_ids={21042}
            if hunting_mounted:requirement_ids.add(790)
            record(proposed, 110, amount=deaths, requirement_ids=requirement_ids)
    elif operation == 'escort_finish':
        old = before.identity['activities']['contracts']['escort']
        after = proposed.identity['activities']['contracts']['escort']
        if old['active'] and old['active']['id'] == command['id'] and command['id'] in after['completed']:
            from identity_escort_catalog import catalog as escort_catalog
            route = escort_catalog().route(old['active']['route_key'])
            # SAFE1是仁义镖；原成就116的参数1与2分别对应仁义、威武。
            escort_type = 1 if route['original'].get('mSafeRaidDart') == '1' else 2
            record(proposed, 116, (escort_type,))
            record_tongxin_event(proposed, 116, (escort_type,), tongxin_distance)

    old_fishing = before.identity['activities'].get('fishing')
    fishing = proposed.identity['activities'].get('fishing')
    if old_fishing and fishing and fishing['completed'] > old_fishing['completed']:
        session = fishing['session']
        if session['phase'] == 'completed':
            record(proposed, 169, (session['caught_fish_id'],), fishing['completed'] - old_fishing['completed'])
            record(proposed, 171, amount=fishing['total_weight'] - old_fishing['total_weight'])


def restore_family_events(state, social):
    from achievement_progress import family_event_minimum
    for kind in (77, 157):
        minimum = family_event_minimum(social, kind)
        for req in event_requirements()[kind]:
            key = str(req['dwAchvReqId'])
            if (req['dwAchvReqId'] in referenced_requirement_ids()
                    and minimum > state.achievements.get('counters', {}).get(key, 0)):
                state.achievements = deepcopy(state.achievements)
                ensure(state)['counters'][key] = minimum


def record_pet_life_stages(state, stages):
    for req in event_requirements()[107]:
        key = str(req['dwAchvReqId'])
        if (req['dwAchvReqId'] in referenced_requirement_ids() and req['iAchvReqParam1'] in stages
                and not state.achievements.get('counters', {}).get(key, 0)):
            state.achievements = deepcopy(state.achievements)
            ensure(state)['counters'][key] = 1


def restore_historical_counts(state, kind, counts):
    if not counts:
        return
    by_template = historical_count_requirements(kind)
    current = state.achievements.get('counters', {})
    updates = [(index, key, minimum) for template, minimum in counts.items()
               for index, key in by_template.get(template, ()) if minimum > current.get(key, 0)]
    if updates:
        state.achievements = deepcopy(state.achievements)
        counters = ensure(state)['counters']
        for _, key, minimum in sorted(updates):
            counters[key] = minimum


def fybattle_equipment_counts(state, *, include_purchases=False):
    activity = state.identity['activities'].get('fybattle')
    if activity is None:
        return Counter()
    equipment = {item['guid']: item['template_id'] for rows in activity['containers'].values()
                 for item in rows if item['kind'] == 'equipment'}
    if include_purchases:
        for receipt in activity['receipts'].values():
            if receipt['command']['operation'] == 'fy_buy':
                equipment.update((item['guid'], item['template_id']) for item in receipt['response']['outputs']
                                 if item['kind'] == 'equipment')
    return Counter(equipment.values())


def record_changes(previous, proposed, store):
    from achievement_progress import (YULINGONG_EQUIPMENT_REQUIREMENTS, assassination_streak,
                                      child_skill_counts, child_tour_counts,
                                      cultivation_achievement_counts,
                                      pet_life_stages, quest_completion_counts, settled_manor_raids,
                                      story_jianwen_counts, yulingong_equipment_achievements)
    from dungeon_journal import clear_counts
    from native_items import NormalItem

    restore_historical_counts(proposed, 9, clear_counts(proposed.travel))
    # 转场会替换旧实例，离开前保留已见到的胜利快照所证明的成就。
    last_instance = previous.travel['instance']
    if last_instance and 'yulingong' in last_instance:
        from native_yulingong import victory_achievement_events

        restore_historical_counts(proposed, 212,
                                  {event: 1 for event in victory_achievement_events(previous.travel)})
    for social in (previous.social, proposed.social):
        restore_family_events(proposed, social)
    # 入场会淘汰旧场次，同一次结算在前后档中只取一次。
    settled_raids = settled_manor_raids(previous.social) | settled_manor_raids(proposed.social)
    if settled_raids:
        restore_historical_counts(proposed, 218, {1: len(settled_raids)})
    counters = proposed.achievements.get('counters', {})
    wanted = {rid for rid in YULINGONG_EQUIPMENT_REQUIREMENTS if not counters.get(str(rid))}
    if wanted:
        reached = yulingong_equipment_achievements(previous, wanted)
        reached.update(yulingong_equipment_achievements(proposed, wanted - reached))
        for rid in sorted(reached):
            kind, params = YULINGONG_EQUIPMENT_REQUIREMENTS[rid]
            record(proposed, kind, params, requirement_ids=(rid,))
    if ((previous.villa_furniture or proposed.villa_furniture)
            and not proposed.achievements.get('counters', {}).get('1683', 0)):
        from housing_villa_placement import has_placed_wall_hanging
        # 保留旧布局证明的进度，回收或替换布局时也随角色存档提交。
        if (has_placed_wall_hanging(previous.villa_furniture)
                or has_placed_wall_hanging(proposed.villa_furniture)):
            restore_historical_counts(proposed, 226, {12: 1})
    for history in (previous.cultivation_history, proposed.cultivation_history):
        for key, minimum in cultivation_achievement_counts(history).items():
            if minimum > proposed.achievements.get('counters', {}).get(key, 0):
                proposed.achievements = deepcopy(proposed.achievements)
                ensure(proposed)['counters'][key] = minimum
    old_assassination = previous.identity['activities'].get('assassination')
    assassination = proposed.identity['activities'].get('assassination')
    if assassination is not None:
        old_completed = {} if old_assassination is None else old_assassination['completed']
        added = [receipt for key, receipt in assassination['completed'].items() if key not in old_completed]
        if added:
            streak = assassination_streak(previous)
            for receipt in added:
                streak = streak + 1 if receipt['outcome'] == 'success' else 0
            proposed.achievements = deepcopy(proposed.achievements)
            ensure(proposed)['counters']['274'] = streak
    # 已交付任务与见闻完成检查点恢复下限，重复保存不累计同一段剧情。
    for state in (previous, proposed):
        counts = story_jianwen_counts(state.story_opening, state.quick_events)
        counts.update(quest_completion_counts(state))
        for key, minimum in counts.items():
            if minimum > proposed.achievements.get('counters', {}).get(key, 0):
                proposed.achievements = deepcopy(proposed.achievements)
                ensure(proposed)['counters'][key] = minimum
    stages = pet_life_stages(previous.identity) | pet_life_stages(proposed.identity)
    record_pet_life_stages(proposed, stages)
    from child_fashion import definitions
    previous_fashions = sum(previous.fashion_owned.get(fid) == 0 for fid in definitions())
    if previous_fashions > proposed.achievements.get('counters', {}).get('2652', 0):
        proposed.achievements = deepcopy(proposed.achievements)
        ensure(proposed)['counters']['2652'] = previous_fashions
    if proposed.fashion_owned != previous.fashion_owned:
        collected = sum(expiry == 0 and previous.fashion_owned.get(fid) != 0
                        for fid, expiry in proposed.fashion_owned.items() if fid in definitions())
        if collected:
            record(proposed, 270, amount=collected)
    # 完成记录证明的旧游历进度也要在解散师妹、删除其剧情记录前保留。
    for children in (previous.children, proposed.children):
        for key, minimum in child_tour_counts(children).items():
            if minimum > proposed.achievements.get('counters', {}).get(key, 0):
                proposed.achievements = deepcopy(proposed.achievements)
                ensure(proposed)['counters'][key] = minimum
    # 已有技能库证明的历史进度与成功事件共用累计值，重复保存不相加。
    for key, minimum in child_skill_counts(proposed.children).items():
        if minimum > proposed.achievements.get('counters', {}).get(key, 0):
            proposed.achievements = deepcopy(proposed.achievements)
            counters = ensure(proposed)['counters']
            counters[key] = minimum
    restore_historical_counts(proposed, 5, gift_use_counts(previous.receipts))
    restore_historical_counts(proposed, 338, shop_purchase_counts(previous.receipts))
    for shelf, count in shop_purchases(proposed.receipts, proposed.receipts.keys() - previous.receipts.keys()):
        record(proposed, 338, (shelf,), count)
    from fitting_lottery_shop import ACHIEVEMENTS
    for aid, pool_id in ACHIEVEMENTS.items():
        pool = proposed.fitting_lottery['pools'].get(str(pool_id))
        if pool is not None and pool['count'] >= 9800 and str(aid) not in proposed.achievements.get('completed', {}):
            proposed.achievements = deepcopy(proposed.achievements)
            ensure(proposed)['completed'][str(aid)] = int(store.wall_clock())
    context = getattr(_context, 'use', None)
    if context is not None and context[0] is store:
        remaining = {item.guid:item.count for item in proposed.items if type(item) is NormalItem}
        for item in previous.items:
            if type(item) is NormalItem and item.guid in context[1]:
                used=item.count-remaining.get(item.guid,0)
                if used>0:
                    record(proposed,5,(item.template_id,),used)
                    record(proposed,318,(item.template_id,),used)
                    record(proposed,319,(item.template_id,),used)
    else:
        for tid, count in gift_uses(proposed.receipts, proposed.receipts.keys() - previous.receipts.keys()):
            record(proposed, 5, (tid,), count)
    before_items = Counter()
    after_items = Counter()
    for state, counts in ((previous, before_items), (proposed, after_items)):
        # 换门派只换原装备的模板，不能算新获得，也不能在下次保存时补成历史获得。
        dual = state.dual_career
        journal = dual if dual and dual['active'] != dual['main'] else state.career_transfer
        if state is proposed and journal.get('pending') and journal['returning']:
            # 转回提案已清空来源，按上次转职记录核对还原的实例。
            converted = {guid: old for guid, old, _ in previous.career_transfer['equipment']}
        else:
            converted = {guid: new for guid, _, new in journal.get('equipment', ())}
        for item in (*state.items, *state.equipped):
            if converted.get(item.guid) == item.template_id:
                continue
            counts[item.template_id] += item.count if type(item) is NormalItem else 1
    # 购买回执作为历史下限，新获得按实物差分计数。
    restore_historical_counts(proposed, 4, before_items + fybattle_equipment_counts(previous, include_purchases=True))
    before_items.update(fybattle_equipment_counts(previous))
    after_items.update(fybattle_equipment_counts(proposed))
    for tid, count in (after_items - before_items).items():
        record(proposed, 4, (tid,), count)
    from achievement_progress import MONEY
    for money, currency in MONEY.items():
        delta = proposed.wallets.get(currency, 0) - previous.wallets.get(currency, 0)
        if delta > 0:
            record(proposed, 3, (money,), delta)
        elif delta < 0:
            record(proposed, 2, (money,), -delta)
    if previous.fashion_palettes:
        previous_boards = set(previous.fashion_palettes.values())
        for row in event_requirements().get(460, ()):
            requirement_id = row['dwAchvReqId']
            key = str(requirement_id)
            if (requirement_id in referenced_requirement_ids()
                    and row['iAchvReqParam1'] in previous_boards
                    and not proposed.achievements.get('counters', {}).get(key, 0)):
                record(proposed, 460, (row['iAchvReqParam1'],), requirement_ids={requirement_id})
    for rid in proposed.fashion_palettes.keys() - previous.fashion_palettes.keys():
        record(proposed,460,(proposed.fashion_palettes[rid],))
    before = previous.travel['location']
    after = proposed.travel['location']
    if after and proposed.travel['pending'] is None and (before is None or before['map_id'] != after['map_id']):
        record(proposed, 18, (after['map_id'],))

"""原生成就条件、积分和奖励投影；完成记录只有一个合并视图。"""
from functools import cache, lru_cache
from re import fullmatch

from achievement_catalog import catalog, referenced_requirement_ids

MONEY = {0: 'silver', 1: 'bound_silver', 2: 'bound_points', 3: 'score',
         5: 'dangjian', 6: 'native_money_6', 8: 'native_money_8', 9: 'tiankui', 11: 'native_money_11',
         13: 'shenbing_soul', 15: 'qingmei_tokens', 17: 'martial_tokens',
         19: 'langwen_smelt_points', 20: 'family_points', 21: 'villa_shells', 23: 'partner_tokens'}

YULINGONG_EQUIPMENT_REQUIREMENTS = {
    19104: (392, (-1, -1, -1, -1)),
    19105: (393, (-1, -1, -1)),
    19114: (397, (-1, 6)),
    19115: (393, (-1, -1, 2)),
    19125: (396, (-1, 2)),
    19126: (393, (-1, 2, 3)),  # 完成条件为紫色通用，原成就标题写金色通用。
    19137: (396, (-1, 4)),
    19138: (393, (-1, 1, 4)),
}


def completed(state, other=None):
    return {**(other or {}), **state.wardrobe_achievements, **state.gongli_achievements,
            **state.sailing_achievements,
            **{int(key): stamp for key, stamp in state.achievements.get('completed', {}).items()}}


def totals(state, other=None):
    definitions = catalog()['definitions']
    rows = [definitions[str(aid)] for aid in completed(state, other)]
    return (sum(row['dwAchvPoint'] for row in rows),
            sum(row['iAchvScore'] for row in rows))


def time_window_contains(game_hour, start, end):
    from identity_ui_compat_clock import f32
    if start < end:
        epsilon = f32(0.016)
        return f32(f32(start) + epsilon) < game_hour < f32(f32(end) - epsilon)
    if start > end:
        return game_hour >= start or game_hour <= end
    return start <= game_hour <= end


@cache
def level_table():
    return {line: sorted((r for r in catalog()['levels'] if r['enLine'] == line), key=lambda r: r['iLv'])
            for line in range(4)}


def levels(state, other=None):
    scores = [0] * 4
    definitions = catalog()['definitions']
    for aid in completed(state, other):
        row = definitions[str(aid)]
        scores[row['eAchvLineType']] += row['dwAchvPoint']
    claimed = state.achievements.get('claimed_levels', {})
    return tuple((max(r['iLv'] for r in level_table()[line] if r['iNeedScore'] <= score),
                  claimed.get(str(line), 0), score) for line, score in enumerate(scores))


def charm(state):
    definitions = catalog()['definitions']
    return sum(a for key in state.achievements.get('completed', {})
               for kind, a, b in definitions[key]['rewards'] if kind == 10)


def attribute_sources(state):
    from additional_attributes import normalize
    return [normalize(a, source_kind='achievement')
            for aid in completed(state) for kind, a, b in catalog()['definitions'][str(aid)]['rewards'] if kind == 7]


def child_skill_counts(children):
    from achievement_catalog import child_skill_groups, event_requirements
    from child_skill_progression import rules
    counts = {}
    for skill, experience, unlocked in children['skills']['entries']:
        ranks = rules()[0]
        if skill not in ranks:
            continue  # 旧技能库允许保留原等级表之外的ID，不能据此推定成就。
        group = ranks[skill][1]
        definition = child_skill_groups()[group]
        combined = definition['type'] == 'ESMST_COMBINE'
        quality = {'ESMQ_BLUE':2, 'ESMQ_PURPLE':3, 'ESMQ_GODLEN':4}[definition['quality']]
        level = skill - group + 1
        for kind in ((275,277) if combined else (274,276)):
            for req in event_requirements()[kind]:
                if not combined and req['iAchvReqParam1'] != quality:
                    continue
                threshold = req['iAchvReqParam1' if combined else 'iAchvReqParam2']
                if kind in (274,275) or level >= threshold:
                    key = str(req['dwAchvReqId'])
                    counts[key] = counts.get(key,0) + 1
    return counts


def child_tour_counts(children):
    from achievement_catalog import event_requirements
    journeys = children.get('tour_progress', {}).values()
    return {str(req['dwAchvReqId']): sum(req['iAchvReqParam1'] in journey['completed'] for journey in journeys)
            for req in event_requirements()[282]}


def quest_completion_counts(state):
    if not (state.story_opening or state.sailing_quests or state.story_quick):
        return {}
    from achievement_catalog import event_requirements

    committed = set()
    if state.story_opening:
        from story_opening import rows

        committed.update(rows(state.story_opening, 0, 0)[1])
    if state.sailing_quests:
        from native_sailing_quests import completed_quests

        committed.update(completed_quests(state.sailing_quests))
    if state.story_quick:
        from native_story_quick import completed_ids

        committed.update(completed_ids(state.story_quick))
    return {str(req['dwAchvReqId']): 1 for req in event_requirements()[6]
            if req['dwAchvReqId'] in referenced_requirement_ids()
            and req['iAchvReqParam1'] in committed}


def cultivation_achievement_counts(history):
    counts = {}
    for receipt in history.values():
        system, command = receipt['system'], receipt['command']
        if system == 'jingmai' and command['action'] == 'upgrade' and command['type'] == 0:
            key = '21088'
        elif system == 'longzhu' and command['action'] == 'jinggong':
            key = '21085'
        elif system == 'xinfa' and command.get('mid') in (0x45a1, 0x4574):
            key = '21087'
        elif system == 'lingshi' and command['action'] == 'forge':
            from native_lingshi_catalog import enum_quality, tables
            forge = next(row for row in tables()['LingshiForgeTable']
                         if int(row['iId']) == command['forge_id'])
            if enum_quality(forge['eQualityType']) != catalog()['requirements']['27301']['iAchvReqParam1']:
                continue
            key = '27301'
        else:
            continue
        counts[key] = counts.get(key, 0) + 1
    return counts


def story_jianwen_counts(progress, quick_progress=None):
    if not progress and not quick_progress:
        return {}
    from achievement_catalog import event_requirements, single_jianwen_event_maps, story_jianwen_quests

    events = {}
    if quick_progress:
        from native_quick_events import completed_events

        worlds = single_jianwen_event_maps()
        events.update((event, worlds[event]) for event in completed_events(quick_progress) if event in worlds)
    if progress:
        from story_opening import EVENT_END, story_path

        quests = story_jianwen_quests()
        qid = progress['quest']
        path = story_path(qid, progress.get('route'), late_pool=progress.get('late_pool', False))
        finished = set(path[:path.index(qid)])
        if qid in quests and progress['bits'] == EVENT_END[qid]:
            finished.add(qid)
        events.update((row['event'], row['world_map']) for quest, row in quests.items() if quest in finished)
    return {str(req['dwAchvReqId']): sum(world == req['iAchvReqParam1'] for world in events.values())
            for req in event_requirements()[70]}


def family_event_minimum(social, kind):
    if kind == 77:
        return int(bool(social['salary_day'] or social['salary_contributions']))
    commission = social['commission']
    days = {}
    for jobs in commission['work'].values():
        for _, day, count in jobs.values():
            days[day] = days.get(day, 0) + count
    day = commission['day']
    days[day] = max(days.get(day, 0), commission['count'])
    return sum(days.values())


def settled_manor_raids(social):
    return {key for key, row in social['manor_combat'].items()
            if row.get('raid') and row.get('rewarded')}


def highest_yufu_fusion_saved(history):
    for receipt in history.values():
        command = receipt['command']
        if (command.get('action'), command.get('operation')) != ('yulingong_gear', 'fuse'):
            continue
        outcome = receipt['result'].get('outcome')
        if (type(outcome) is not dict or outcome.get('operation') != 'fuse'
                or outcome.get('quality') != 6):
            continue
        created, outputs = outcome.get('created_guids'), outcome.get('outputs')
        if type(created) is not list or type(outputs) is not list:
            continue
        from yulingong_gear import catalog as gear_catalog

        yufu = gear_catalog()['yufu']
        if any(type(row) is dict and row.get('item_guid') in created
               and yufu.get(str(row.get('template_id')), {}).get('quality') == 6 for row in outputs):
            return True
    return False


def yulingong_equipment_achievements(state, wanted):
    reached = set()
    set_requirements = wanted & {19125, 19137}
    yufu_requirements = wanted & {19115, 19126, 19138}
    if wanted & {19104, 19105} or set_requirements or yufu_requirements:
        from yulingong_plans import active_equipment

        equipment = active_equipment(state)
        cards = [row['template_id'] for slot, row in equipment.items() if slot.startswith('card:')]
        if 19104 in wanted and cards:
            reached.add(19104)
        if 19105 in wanted and 'active:1' in equipment:
            reached.add(19105)
        if yufu_requirements and 'active:1' in equipment:
            from yulingong_gear import catalog as gear_catalog

            yufu = gear_catalog()['yufu']
            equipped_yufu = [yufu[str(row['template_id'])] for slot, row in equipment.items()
                             if not slot.startswith('card:')]
            kind_by_code = {1: 'exclusive', 2: 'common'}
            for rid in yufu_requirements:
                _, (_, kind, quality) = YULINGONG_EQUIPMENT_REQUIREMENTS[rid]
                # 羽林装备表的品质从 1 开始，原成就条件从 0 开始。
                if any(row['quality'] == quality + 1
                       and (kind == -1 or row['kind'] == kind_by_code[kind])
                       for row in equipped_yufu):
                    reached.add(rid)
        if cards and set_requirements:
            from yulingong_gear import active_card_sets

            thresholds = {threshold for _, threshold in active_card_sets(cards)}
            for rid in set_requirements:
                _, (_, threshold) = YULINGONG_EQUIPMENT_REQUIREMENTS[rid]
                if threshold in thresholds:
                    reached.add(rid)
    if 19114 in wanted:
        from yulingong_gear import highest_card_level

        _, (_, level) = YULINGONG_EQUIPMENT_REQUIREMENTS[19114]
        if highest_card_level(state) >= level:
            reached.add(19114)
    return reached


def pet_life_stages(identity):
    from identity_hunting_pet_catalog import row
    from identity_pet_propagation_catalog import life_fraction, _f32
    pets = identity['activities'].get('pets')
    stages = set()
    if pets is None:
        return stages
    for pet in pets['owned'].values():
        if not pet['status_mask'] & 32 and pet['frozen_time']:
            at = pet['frozen_time']
        elif pets['following'] and pets['following']['rid'] == pet['rid']:
            at = pets['following']['last_update']
        else:
            continue  # 旧0锚点由宠物初始化结算；不以当前墙钟推算未提交的离线成长。
        resource = row(pet['type_id'])['original']
        percent = _f32(life_fraction(pet, at) * 100.0)
        # 长寿命宠物最后几秒的比例会舍入到100，死亡仍须到达实际寿命。
        stage = (3 if at >= pet['birth_time'] + int(resource['iLifeTime']) else
                 2 if percent >= int(resource['iAdultPercent']) else
                 1 if percent >= int(resource['iChildPercent']) else 0)
        stages.add(stage)
    return stages


def assassination_streak(state):
    saved = state.achievements.get('counters', {}).get('274', 0)
    activity = state.identity['activities'].get('assassination')
    if activity is None or not activity['completed']:
        return saved
    streak = 0
    # 回执插入顺序随存档保留；serial是每日悬赏哈希，不能排序。
    for receipt in reversed(activity['completed'].values()):
        if receipt['outcome'] != 'success':
            return streak
        streak += 1
    return max(saved, streak)


@lru_cache(maxsize=1)
def _equipment_recipe_ids(recipes):
    return frozenset(
        recipe_id for recipe_id in recipes.supported_recipe_ids()
        if all(recipes.data['item_refs'][str(product['template_id'])]['kind'] == 'equipment'
               for product in recipes.products(recipe_id))
    )


class Conditions:
    def __init__(self, state, role, *, gongli=None, zhanli=None, attributes=None, family_level=None,
                 family_union_status=None, other=None, game_hour=None):
        self.state, self.role = state, role
        self.gongli, self.zhanli = gongli, zhanli
        self.attributes = attributes
        self.family_level = family_level
        self.family_union_status = family_union_status
        self.game_hour = game_hour
        self.completed = completed(state, other)
        self.counters = state.achievements.get('counters', {})
        self._learned = None
        self._atlas_maps = None
        self._dyes = None
        self._equipment_quality = None
        self._fybattle_equipment = None
        self._child_skills = None
        self._child_tours = None
        self._pet_stages = None
        self._hunting_deaths = None
        self._fishing_catches = None
        self._arrest_finishes = None
        self._treasure_digs = None
        self._equipment_manufactures = None
        self._assassination_successes = None
        self._pet_actions = None
        self._story_jianwen = None
        self._quest_completions = None
        self._dungeon_clears = None
        self._yulingong_equipment = None
        self._cultivation_events = None
        self._treasure_streak = None
        self._cooking_critical_counts = None
        self._shop_counts = None
        self._use_counts = None

    def value(self, req):
        if req['eTimeType']:
            return None
        if req['eAchvReqType'] == 226 and req['iAchvReqParam1'] in (15, 20):
            from housing_sumeru_placement import _decode_layout, bonsai_count, dresser_count
            placed = _decode_layout(self.state.sumeru_furniture)
            count = (int(bonsai_count(placed.values()) > 0) if req['iAchvReqParam1'] == 15
                     else dresser_count(placed.values()))
            return max(self.counters.get(str(req['dwAchvReqId']), 0), count)
        if req['achvReqCondition']:
            return self.counters.get(str(req['dwAchvReqId']))
        state = self.state
        kind, param = req['eAchvReqType'], req['iAchvReqParam1']
        if kind == 226 and req['dwAchvReqId'] == 1683:
            from housing_villa_placement import has_placed_wall_hanging
            return max(self.counters.get('1683', 0), int(has_placed_wall_hanging(state.villa_furniture)))
        if kind == 355:
            from native_island_effigy import unlock_count
            saved = self.counters.get(str(req['dwAchvReqId']))
            count = unlock_count(state, param, req['iAchvReqParam2'])
            return max(saved or 0, count) if count else saved
        if kind == 356:
            from native_island_effigy import collection_count
            return collection_count(state, param, req['iAchvReqParam2'])
        rid = req['dwAchvReqId']
        if kind == 212:
            from yulingong_catalog import COMMANDER_ACHIEVEMENT_NODES

            yulingong = state.travel.get('yulingong', {})
            saved = self.counters.get(str(rid))
            if param in (42001101, 42001102):
                from yulingong_history import outpost_achievement_counts

                reached = outpost_achievement_counts(state.travel)[param]
                if reached:
                    return max(saved or 0, reached)
                if param == 42001101:
                    return saved
            commander_node = COMMANDER_ACHIEVEMENT_NODES.get(param)
            if commander_node is not None:
                reached = commander_node in yulingong.get('cleared_nodes', ())
                return max(saved or 0, 1) if reached else saved
            if param in (42001102, 42001103, 42001109):
                if saved:
                    return saved
                from native_yulingong import victory_achievement_events

                return 1 if param in victory_achievement_events(state.travel) else saved
        if kind in (394, 399):
            from yulingong_state import progress

            growth = progress(state.travel).get('local', {}).get('growth')
            if growth is not None:
                if kind == 399:
                    return int(growth['level'] >= param)
                rank = growth['talents'].get(str(param))
                if rank is not None:
                    if rid == 19151:
                        from yulingong_growth import talent_ranks

                        return int(rank == len(talent_ranks(param)))
                    return 1
        if rid in YULINGONG_EQUIPMENT_REQUIREMENTS and not self.counters.get(str(rid)):
            if self._yulingong_equipment is None:
                wanted = {key for key in YULINGONG_EQUIPMENT_REQUIREMENTS if not self.counters.get(str(key))}
                self._yulingong_equipment = yulingong_equipment_achievements(state, wanted)
            if rid in self._yulingong_equipment:
                return 1
        if kind == 4:
            from achievement_events import fybattle_equipment_counts
            from native_items import NormalItem

            if self._fybattle_equipment is None:
                self._fybattle_equipment = fybattle_equipment_counts(state, include_purchases=True)
            owned = sum(item.count if type(item) is NormalItem else 1
                        for item in (*state.items, *state.equipped)
                        if item.template_id == param)
            owned += self._fybattle_equipment[param]
            return max(self.counters.get(str(req['dwAchvReqId']), 0), owned)
        if kind == 270:
            from child_fashion import definitions
            collected = sum(state.fashion_owned.get(fid) == 0 for fid in definitions())
            return max(self.counters.get(str(req['dwAchvReqId']), 0), collected)
        if kind == 273:
            from child_state import postcard_count
            collected = postcard_count(state.children['cards'])
            return max(self.counters.get(str(req['dwAchvReqId']), 0), collected)
        if kind == 218 and req['dwAchvReqId'] == 1722:
            return max(self.counters.get('1722', 0), len(settled_manor_raids(state.social)))
        if kind == 460:
            return max(self.counters.get(str(req['dwAchvReqId']), 0),
                       int(param in state.fashion_palettes.values()))
        if kind == 338:
            if self._shop_counts is None:
                from achievement_events import shop_purchase_counts
                self._shop_counts = shop_purchase_counts(state.receipts)
            return max(self.counters.get(str(req['dwAchvReqId']), 0), self._shop_counts[param])
        if kind == 5:
            if self._use_counts is None:
                from achievement_events import gift_use_counts
                self._use_counts = gift_use_counts(state.receipts)
            return max(self.counters.get(str(req['dwAchvReqId']), 0), self._use_counts[param])
        if kind == 6:
            if self._quest_completions is None:
                self._quest_completions = quest_completion_counts(state)
            key = str(req['dwAchvReqId'])
            return max(self.counters.get(key, 0), self._quest_completions.get(key, 0))
        if kind == 9 and req['dwAchvReqId'] in referenced_requirement_ids():
            if self._dungeon_clears is None:
                from dungeon_journal import clear_counts
                self._dungeon_clears = clear_counts(state.travel)
            return max(self.counters.get(str(req['dwAchvReqId']), 0), self._dungeon_clears[param])
        if kind in (65, 155, 158, 433):
            if self._cultivation_events is None:
                self._cultivation_events = cultivation_achievement_counts(state.cultivation_history)
            key = str(req['dwAchvReqId'])
            return max(self.counters.get(key, 0), self._cultivation_events.get(key, 0))
        if req['dwAchvReqId'] == 396:
            receipts = state.social['flowers'].get('receipts', ())
            return max(self.counters.get('396', 0), len(receipts))
        if req['dwAchvReqId'] == 364:
            received = state.social['flowers'].get('received_gifts', 0)
            return max(self.counters.get('364', 0), received)
        if kind == 51 and req['dwAchvReqId'] in referenced_requirement_ids():
            if self._treasure_streak is None:
                treasure = state.identity['activities'].get('treasure')
                records = () if treasure is None else treasure['completed'].values()
                outcomes = sorted((outcome for record in records for outcome in record['outcomes']),
                                  key=lambda outcome: outcome['ordinal'])
                previous_ordinal = None
                previous_branch = None
                streak = 0
                for outcome in outcomes:
                    branch = outcome['selected_branch']
                    current_branch = (branch['type'], branch['id'])
                    ordinal = outcome['ordinal']
                    if current_branch == previous_branch and ordinal == previous_ordinal + 1:
                        streak += 1
                    else:
                        streak = 1
                    previous_branch, previous_ordinal = current_branch, ordinal
                self._treasure_streak = streak if outcomes else None
            if self._treasure_streak is not None:
                return self._treasure_streak
            return self.counters.get(str(req['dwAchvReqId']), 0)
        if kind == 290 and req['dwAchvReqId'] in referenced_requirement_ids():
            if self._cooking_critical_counts is None:
                from achievement_catalog import event_requirements
                from identity_cooking_protocol import COOK_RSP, parse_cook_response

                requirements = [row for row in event_requirements()[290]
                                if row['dwAchvReqId'] in referenced_requirement_ids()]
                counts = {row['dwAchvReqId']: 0 for row in requirements}
                for receipt in state.identity['history'].values():
                    if receipt['operation'] != 'cook':
                        continue
                    for raw in receipt['response']:
                        packet = bytes.fromhex(raw)
                        if int.from_bytes(packet[4:8], 'big') != COOK_RSP:
                            continue
                        result = parse_cook_response(packet[12:])
                        if result['ret'] == 0 and result['critical'] == 1:
                            for row in requirements:
                                if row['iAchvReqParam1'] in (0, result['recipe_id']):
                                    counts[row['dwAchvReqId']] += 1
                        break
                self._cooking_critical_counts = counts
            key = req['dwAchvReqId']
            return max(self.counters.get(str(key), 0), self._cooking_critical_counts[key])
        if req['dwAchvReqId'] in (780, 781, 786):
            if self._pet_actions is None:
                history = state.identity['history']
                activity = state.identity['activities'].get('pet_propagation')
                tickets = () if activity is None else activity['tickets'].values()
                twins = sum(
                    ticket['status'] == 'complete'
                    and len(ticket['outputs']) == 2
                    and history[ticket['completion_receipt']]['operation'] == 'pet_propagate'
                    for ticket in tickets)
                self._pet_actions = {
                    780: sum(receipt['operation'] == 'pet_propagate'
                             for receipt in history.values()),
                    781: twins,
                    786: sum(receipt['operation'] == 'pet_learn_skill'
                             for receipt in history.values()),
                }
            key = str(req['dwAchvReqId'])
            return max(self.counters.get(key, 0), self._pet_actions[req['dwAchvReqId']])
        if kind == 57:
            if self.game_hour is None:
                return None
            return int(time_window_contains(self.game_hour, param, req['iAchvReqParam2']))
        if kind == 0:
            return self.role['level']
        if kind == 1:
            return state.wallets.get('silver', 0)
        if kind == 13:
            return totals(state, self.completed)[0]
        if kind == 135:
            return sum(expiry == 0 for expiry in state.fashion_owned.values())
        if kind == 389:
            pool = state.fitting_lottery['pools'].get(str(param))
            return 0 if pool is None else pool['count']
        if kind in (187, 288):
            return int(state.fashion_owned.get(param) == 0)
        if kind == 425:
            if self._learned is None:
                from literal_skill_books import unlocked
                self._learned = set(unlocked(state.skill_books))
            return int(param in self._learned)
        if kind in (168, 186):
            power = self.gongli if kind == 168 else self.zhanli
            return None if power is None else power if param == 0 else int(power >= param)
        if kind == 291:
            return None if self.attributes is None else self.attributes[param]
        if kind == 66:
            return self.family_level
        if kind in (77, 157):
            return max(self.counters.get(str(req['dwAchvReqId']), 0), family_event_minimum(state.social, kind))
        if kind == 70:
            if self._story_jianwen is None:
                self._story_jianwen = story_jianwen_counts(state.story_opening, state.quick_events)
            key = str(req['dwAchvReqId'])
            return max(self.counters.get(key, 0), self._story_jianwen.get(key, 0))
        if kind == 107:
            if self._pet_stages is None:
                self._pet_stages = pet_life_stages(state.identity)
            return max(self.counters.get(str(req['dwAchvReqId']), 0), int(param in self._pet_stages))
        if kind == 110 and req['dwAchvReqId'] == 21042:
            if self._hunting_deaths is None:
                self._hunting_deaths = len({
                    receipt['operation'] for receipt in state.identity['history'].values()
                    if fullmatch(r'hunt_[0-9a-f]{32}_shoot_release', receipt['operation'])
                    and any(int.from_bytes(bytes.fromhex(raw)[4:8], 'big') == 0x533
                            for raw in receipt['response'])})
            return max(self.counters.get('21042', 0), self._hunting_deaths)
        if kind == 124 and req['dwAchvReqId'] in referenced_requirement_ids():
            if self._arrest_finishes is None:
                from identity_contract_protocol import arrest_scalar

                contracts = state.identity['activities'].get('contracts')
                completed = contracts['arrest']['completed'] if contracts else {}
                success = arrest_scalar(0x516c, 0).hex()
                self._arrest_finishes = set()
                for receipt in state.identity['history'].values():
                    if receipt['operation'] == 'arrest_finish' and success in receipt['response']:
                        contract_id = receipt['command']['id']
                        if contract_id in completed:
                            self._arrest_finishes.add(contract_id)
            return max(self.counters.get(str(req['dwAchvReqId']), 0), len(self._arrest_finishes))
        if kind == 49 and req['dwAchvReqId'] in referenced_requirement_ids():
            if self._treasure_digs is None:
                self._treasure_digs = sum(
                    receipt['command']['count'] for receipt in state.identity['history'].values()
                    if receipt['operation'] == 'treasure_single')
            return max(self.counters.get(str(req['dwAchvReqId']), 0), self._treasure_digs)
        if kind == 127:
            saved = self.counters.get(str(rid))
            affix_types = state.identity['craft'].get('affix_types', ())
            return max(saved or 0, len(affix_types)) if affix_types else saved
        if kind == 128:
            saved = self.counters.get(str(rid))
            return saved or (1 if highest_yufu_fusion_saved(state.gm_history) else saved)
        if kind == 154 and req['dwAchvReqId'] in referenced_requirement_ids():
            if self._equipment_manufactures is None:
                from identity_craft_catalog import catalog as craft_catalog

                manufactured = [receipt['command']['recipe_id']
                                for receipt in state.identity['history'].values()
                                if receipt['operation'] == 'craft_manufacture']
                if manufactured:
                    equipment_recipes = _equipment_recipe_ids(craft_catalog())
                    self._equipment_manufactures = sum(recipe_id in equipment_recipes for recipe_id in manufactured)
                else:
                    self._equipment_manufactures = 0
            return max(self.counters.get(str(req['dwAchvReqId']), 0), self._equipment_manufactures)
        if (kind in (80, 114) and req['dwAchvReqId'] in referenced_requirement_ids()
                and ((kind == 80 and req['dwAchvReqId'] == 273)
                     or (kind == 114 and req['dwAchvReqId'] in (805, 21036)))):
            if self._assassination_successes is None:
                self._assassination_successes = sum(
                    receipt['operation'] == 'assassination_success'
                    for receipt in state.identity['history'].values())
            return max(self.counters.get(str(req['dwAchvReqId']), 0), self._assassination_successes)
        if kind == 81 and req['dwAchvReqId'] == 274:
            return assassination_streak(state)
        if kind == 169:
            if self._fishing_catches is None:
                self._fishing_catches = {}
                for receipt in state.identity['history'].values():
                    if (not receipt['operation'].startswith('fish_')
                            or not receipt['operation'].endswith('_25603')):
                        continue
                    for response in receipt['response']:
                        packet = bytes.fromhex(response)
                        if int.from_bytes(packet[4:8], 'big') != 0x640d:
                            continue
                        fish_id = int.from_bytes(packet[16:20], 'big', signed=True)
                        self._fishing_catches[fish_id] = self._fishing_catches.get(fish_id, 0) + 1
            return max(self.counters.get(str(req['dwAchvReqId']), 0),
                       self._fishing_catches.get(param, 0))
        if kind == 171:
            fishing = state.identity['activities'].get('fishing', {})
            return max(self.counters.get(str(req['dwAchvReqId']), 0), fishing.get('total_weight', 0))
        if kind in (208, 209):
            from family_farm import CARE_ACTION, HELP_CARE_ACTION, HARVEST_ACTION, HELP_HARVEST_ACTION
            actions = ((CARE_ACTION, HELP_CARE_ACTION) if kind == 208 else
                       (HARVEST_ACTION, HELP_HARVEST_ACTION))
            receipts = sum(row['action'] in actions for row in state.social['operations'].values())
            return max(self.counters.get(str(req['dwAchvReqId']), 0), receipts)
        if kind == 207:
            from housing_sumeru_placement import _decode_layout, fengshui_count
            placed = _decode_layout(state.sumeru_furniture)
            recovered = fengshui_count(placed.values(), param)
            return max(self.counters.get(str(req['dwAchvReqId']), 0), recovered)
        if kind in (237, 238):
            from native_sailing_investment import totals_by_island
            amounts = totals_by_island(state.sailing_investment).values()
            return sum(amount >= param for amount in amounts) if kind == 237 else sum(amounts)
        if kind == 248:
            return state.island_profit.get('total', 0)
        if kind in (242, 243):
            from native_sailing_atlas import chart_status, discovered
            from native_sailing_quests import completed_quests
            points, bits = chart_status((*completed_quests(state.sailing_quests),
                                         *discovered(state.sailing_discoveries)))
            if kind == 242:
                return points
            from achievement_catalog import sea_collect_types
            return sum(bool(bits[cid // 8] & (1 << (cid % 8)))
                       for cid, category in sea_collect_types().items() if category == param)
        if kind == 235:
            from force_reputation import level
            return level(param,state.wallets.get(f'native_force_{param}',0))
        if kind == 88 and not param:
            return state.achievements.get('login_days', 0)
        if kind == 263 and not param:
            return state.welfare['total']
        if kind == 406:
            return int(param in state.fashion_tie_patterns)
        if kind in (193, 194):
            if self._dyes is None:
                from achievement_dyes import DyeConditions
                self._dyes = DyeConditions(state)
            return self._dyes.value(kind, param, req['iAchvReqParam2'])
        if kind == 461:
            slot = state.cultivation['zhenpai'].get('slots', {}).get(str(param))
            if slot is None:
                return 0
            return int(slot['level'] > 0 if req['iAchvReqParam2'] == 1 else slot['cuixing'])
        if kind in (281, 286, 287):
            children = state.children['children']
            if kind == 281:
                return max((row['powers'][param][0] for row in children), default=0)
            return max((sum(row['prime'][:5]) if kind == 286 else
                        sum(power[0] for power in row['powers'][:5]) for row in children), default=0)
        if kind == 282:
            if self._child_tours is None:
                self._child_tours = child_tour_counts(state.children)
            key = str(req['dwAchvReqId'])
            return max(self.counters.get(key, 0), self._child_tours.get(key, 0))
        if kind in (274,275,276,277):
            if self._child_skills is None:
                self._child_skills = child_skill_counts(state.children)
            key = str(req['dwAchvReqId'])
            return max(self._child_skills.get(key,0),self.counters.get(key,0))
        if kind == 335:
            from jingmai_catalog import node_tables
            progress = state.cultivation['jingmai']
            page = progress.get('page', 0)
            selections = progress.get('selections', [[] for _ in progress.get('pages', ['经脉一'])])
            slots = {position for (channel, position), row in node_tables()[1].items()
                     if channel == param and row['m_eTopologyType'] == 'AcupointTopology_Gem'}
            selected = {row['position'] for row in selections[page] if row['channel'] == param} & slots
            required = req['iAchvReqParam2']
            return int(len(selected) >= required if required > 0 else slots <= selected)
        if kind in (120, 121, 122):
            collections = state.identity['activities'].get('atlas', {}).get('collections', {})
            if kind == 120:
                return len(collections)
            if kind == 122:
                return int(str(param) in collections)
            if self._atlas_maps is None:
                from identity_performance_atlas import catalog as atlas_catalog
                self._atlas_maps = {key: row['map_id'] for key, row in atlas_catalog()['rows'].items()}
            return sum(self._atlas_maps[int(key)] == param for key in collections)
        if kind == 150:
            return sum(row['operation'].startswith('atlas_finish_') and row['command']['action'] == 'atlas_finish'
                       for row in state.identity['history'].values())
        if kind in (407, 408):
            from tianbofu_state import progress
            return int(progress(state.travel)['modes'][int(kind == 407)]['cleared'] >= param)
        if kind == 362 and req['dwAchvReqId'] in (27001, 27002):
            from native_partner_catalog import equipment
            templates = equipment()
            quality = ('PEQ_ZI', 'PEQ_CHENG')[param - 1]
            forged = sum(templates[tid]['eQuality'] == quality
                         for row in state.partners['operations'].values() if row['action'] == 'forge'
                         for tid in row['result'].get('equipment_templates', ()))
            return max(self.counters.get(str(req['dwAchvReqId']), 0), forged)
        if kind == 365:
            from native_partner_catalog import partners, advanced_partners
            quality = ('QC_ZI', 'QC_JIN')[param]
            base, advanced = partners(), advanced_partners()
            # 晋升不抹去原品质解锁记录，并使伙伴计入进阶后的品质档。
            return sum(base[int(pid)]['quality'] == quality or
                       (partner['advanced'] and advanced[int(pid)]['quality'] == quality)
                       for pid, partner in state.partners['owned'].items())
        if kind == 364:
            from native_partner_catalog import partners, advanced_partners
            partner = state.partners['owned'].get(str(param))
            if partner is None:
                return 0
            base = (advanced_partners() if partner['advanced'] else partners())[param]
            # 原条件区分紫/金品质；原生金色伙伴没有晋升标记。
            if base['quality'] != ('QC_ZI', 'QC_JIN')[req['iAchvReqParam2']]:
                return 0
            return partner['friendly']
        if kind == 366:
            target = (param, req['iAchvReqParam2'])
            return sum((row['adv_level'], row['adv_progress']) >= target
                       for row in state.partners['owned'].values())
        if kind == 367:
            progression = state.partners['owned'].get(str(param))
            if progression is None:
                return 0
            # iZhanli is copied from the server record; the offline estimate is not authoritative.
            return None
        if kind == 363:
            dispatch_receipts = sum(row['action'] == 'dispatch_reward'
                                    for row in state.partners['operations'].values())
            return max(self.counters.get(str(req['dwAchvReqId']), 0), dispatch_receipts)
        if kind == 368:
            return int(str(param) in state.partners['owned'])
        if kind in (369, 370):
            partner = state.partners['owned'].get(str(param))
            if partner is None:
                return 0
            return (int(partner['level'] >= req['iAchvReqParam2']) if kind == 369 else
                    int((partner['adv_level'], partner['adv_progress']) >=
                        (req['iAchvReqParam2'], req['iAchvReqParam3'])))
        if kind == 289:
            from identity_cooking import is_unlocked
            return int(is_unlocked(state.identity['cooking'],param))
        if kind == 303:
            from identity_cooking import is_unlocked
            return sum(is_unlocked(state.identity['cooking'],int(rid))
                       for rid in state.identity['cooking'].get('recipes', {}))
        if kind == 47:
            from identity_state import _catalog
            entry = next((row for row in state.identity['core'].get('identities', ())
                          if row['identity_state'] == 2 and row['identity_id'] == param), None)
            return 0 if entry is None else _catalog().level_for_talents(param,
                {row['talent_id']: row['talent_level'] for row in entry['talents']})
        if kind == 21 and not param:
            return len(state.social['personal_friends'])
        if kind == 22:
            return sum(score >= param for score in state.social['personal_friends'].values())
        if kind == 92:
            alliance = state.social['alliance_id']
            return int(bool(alliance) and (not param or alliance == param))
        if kind in (162, 163) and self.family_union_status is not None:
            return int(self.family_union_status[kind - 162])
        if kind in (58, 59):
            from renown_state import UNSYNCED
            value = state.renown['dwFame_cur_value' if kind == 58 else 'dwFame_level']
            return None if value == UNSYNCED else value
        if kind == 109:
            pets = state.identity['activities'].get('pets', {}).get('owned', {})
            return int(any(len(pet['common_skills']) + len(pet['special_skills']) >= param
                           for pet in pets.values()))
        if kind == 14:
            return None  # 此条件以成就行的目标字段表示依赖编号。
        if kind == 62:
            return None  # 品质目标来自成就行，同一条件可检查不同颜色。
        if kind == 424:
            return int(param in self.completed)
        if kind in (2, 3, 4, 5, 6, 9, 18, 19, 25):
            return self.counters.get(str(req['dwAchvReqId']), 0)
        return self.counters.get(str(req['dwAchvReqId']))

    def term(self, rid, target):
        req = catalog()['requirements'][str(rid)]
        if req['eAchvReqType'] == 52 and not req['achvReqCondition'] and not req['eTimeType']:
            return bool(self.counters.get(str(rid), 0))
        if req['eAchvReqType'] == 62 and not req['achvReqCondition'] and not req['eTimeType']:
            if self._equipment_quality is None:
                from native_equipment_catalog import catalog as equipment_catalog
                self._equipment_quality = [(item.position, equipment_catalog().quality(item.template_id))
                                           for item in self.state.equipped if item.container in (1, 8)]
            part = req['iAchvReqParam1']
            positions = (*range(13), 29)
            slots = positions if part == 14 else (positions[part],)
            return any(position in slots and quality == target for position, quality in self._equipment_quality)
        if req['eAchvReqType'] == 45 and not req['achvReqCondition'] and not req['eTimeType']:
            return any(row['identity_state'] == 2 and (not target or row['identity_id'] == target)
                       for row in self.state.identity['core'].get('identities', ()))
        if req['eAchvReqType'] == 14 and not req['achvReqCondition'] and not req['eTimeType']:
            return target in self.completed
        value = self.value(req)
        if value is None:
            return False
        return 0 < value <= target if req['eCountType'] == 1 else value >= target

    def eligible(self, row, now):
        from wardrobe_achievements import rules, eligible
        legacy = rules().get(row['dwAchvId'])
        if legacy is not None:
            return eligible(legacy, self.state, self.role['career'], completed=self.completed, now=now)
        if row['eCareerType'] not in (-1, self.role['career']) or row['visible_career'] not in (None, self.role['career']):
            return False
        if row['eIdentityType']:
            identities = self.state.identity.get('core', {}).get('identities', ())
            if not any(entry['identity_state'] == 2 and entry['identity_id'] == row['eIdentityType'] for entry in identities):
                return False
        if not row['terms']:
            return False
        terms = (self.term(rid, target) for rid, target in row['terms'])
        return (all if row['eAchvCondType'] == 0 else any)(terms)

    def values(self):
        return {int(key): value for key, req in catalog()['requirements'].items()
                if (value := self.value(req)) is not None and value}

    def ready(self, now):
        return {rid for key, row in catalog()['definitions'].items()
                if int(key) not in self.completed and self.eligible(row, now) for rid, target in row['terms']}

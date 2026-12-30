"""The original introduction, chart and first East Sea atlas quests."""

from copy import deepcopy
from dataclasses import asdict, replace
from functools import cache
from hashlib import sha256
import json
from pathlib import Path

import force_reputation
import native_sailing_atlas as atlas
import native_sailing_investment as investment
import quest_protocol as quest
from entity_protocol import build_leave
from native_system_chat import build_system_chat
from skill_protocol import request_body


SAVE_VERSION = 241
CHART_SAVE_VERSION = 242
ATLAS_SAVE_VERSION = 243
QUANZHOU_SAVE_VERSION = 244
INVESTMENT_SAVE_VERSION = 245
(INVITATION, DEPARTURE, OFFICIALS, PREPARATION, CHART, VOYAGE, CAPTAIN, REFERRAL,
 MERCHANT, SCHOLAR, ATLAS, TEA, PORCELAIN, RANK, TRADE, TRADE_ROUTE, TRADE_PREPARATION, INVESTMENT,
 PROVISIONS, SALT_VOYAGE) = CHAIN = (
    43141, 43142, 43143, 43030, 43031, 43032, 43033, 43034, 43035, 43036, 43037, 43038, 43039, 43040,
    43041, 43042, 43043, 43044, 43045, 43046)
# Bits 0/1 record the original actions. Bits 2/3 record the two child commits.
ATLAS_STAGE_BITS = (0, 1, 5, 7, 15)
PORT_CHART = 40103183
SALT_CHART = 40103184
CHART_NOTICE = '你阅读了大宋·出海港海图，对应的迷雾被解开了'
SOURCE = Path(__file__).with_name('static') / 'mall/east_sea_sail_ability_prerequisites_original_20261121.json'
SOURCE_SHA256 = 'e19589f2f7fec87ae85d2e106cc553222d27e754a0008618d29d0416a10e45b8'
# AreaCfg in Hangzhou and Qiantang Port respectively. The port has its own
# loaded map while the original quest uses its parent East Sea map (10052).
AREAS = {
    INVITATION: (0, 10010, 125271, 76566, 1000, 0),
    DEPARTURE: (1, 10064, 123087, 40847, 1000, 0),
    VOYAGE: (0, 10056, 138036, 84203, 500, 0),
}
TALKS = {
    DEPARTURE: {0: (10010, 14327, 31101806)},
    OFFICIALS: {0: (10064, 1090519091, 60002), 1: (10064, 1090519092, 60003),
                2: (10064, 1090519096, 60004)},
    PREPARATION: {0: (10064, 1090519096, 60004)},
    CAPTAIN: {0: (10056, 1107296297, 60009)},
    REFERRAL: {0: (10056, 1107296305, 60007), 1: (10056, 1107296304, 60006)},
    MERCHANT: {0: (10056, 1107296302, 60008)},
    SCHOLAR: {0: (10057, 1124073504, 60012)},
    TEA: {1: (10057, 1124073507, 60013)},
    PORCELAIN: {1: (10057, 1124073506, 60014)},
    TRADE: {0: (10056, 1107296302, 60008)},
    TRADE_ROUTE: {0: (10056, 1107296302, 60008)},
    TRADE_PREPARATION: {0: (10056, 1107296302, 60008)},
    INVESTMENT: {1: (10056, 1107296302, 60008)},
    PROVISIONS: {0: (10056, 1107296297, 60009)},
}
INTRO_NPCS = (
    (10010, 14327, 31101806, 124792, 76584, '百里研阳', 90000412),
    (10064, 1090519091, 60002, 123015, 65477, '勤务使 谢刚', 90002377),
    (10064, 1090519092, 60003, 125004, 52647, '军备使 周亮', 90002367),
    (10056, 1107296305, 60007, 126838, 79102, '邹婷', 90002837),
    (10056, 1107296304, 60006, 124419, 83793, '赵仁秀', 90001777),
    (10056, 1107296302, 60008, 131432, 77317, '胡老板', 90002155),
    (10057, 1124073504, 60012, 105212, 92714, '轩辕十四', 90002333),
    (10057, 1124073507, 60013, 118104, 84650, '沐摇光', 90002499),
    (10057, 1124073506, 60014, 129768, 91790, '皇甫星', 90002507),
)


@cache
def definitions():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('航海任务原始配置发生变化')
    data = json.loads(raw)['ancestor_quests']
    return {qid: data[str(qid)] for qid in CHAIN}


@cache
def child_routes():
    return {child: (qid, index) for qid, children in stage_children().items()
            for index, child in enumerate(children)}


@cache
def stage_children():
    children = {qid: tuple(row['id'] for row in record['children'])
                for qid, record in atlas.source()['quests'].items() if record['children']}
    children[SALT_VOYAGE] = tuple(investment.source()['salt_chart']['qiaoduan'])
    return children


@cache
def investment_island():
    return int(definitions()[INVESTMENT]['goals'][0]['dwGoalParam1'])


@cache
def investment_target():
    goal = definitions()[INVESTMENT]['goals'][0]
    return int(goal['nGoalParam2'])


def completed_quests(progress):
    return CHAIN[:CHAIN.index(progress['quest'])] if progress else ()


def _validate_row(progress, quests):
    if (type(progress) is not dict or progress.keys() != {'quest', 'since', 'bits'}
            or type(progress['quest']) is not int or progress['quest'] not in quests
            or type(progress['since']) is not int or not 0 < progress['since'] < 2**31
            or type(progress['bits']) is not int):
        raise ValueError('航海任务存档字段无效')


def validate(progress, discoveries, achievements, deposits):
    investment.validate(deposits)
    if progress != {}:
        _validate_row(progress, CHAIN)
        qid, bits = progress['quest'], progress['bits']
        if qid in (TEA, PORCELAIN):
            valid = bits in ATLAS_STAGE_BITS
        elif qid == SALT_VOYAGE:
            valid = bits in ATLAS_STAGE_BITS[:3]
        else:
            valid = 0 <= bits < (1 << len(definitions()[qid]['goals']))
        if not valid:
            raise ValueError('航海任务目标记录无效')
    if type(discoveries) is not dict or type(achievements) is not dict:
        raise ValueError('航海图鉴或成就记录格式无效')
    if not (discoveries or achievements or progress):
        return
    side = atlas.quanzhou()
    completed = completed_quests(progress)
    invested = INVESTMENT in completed or (progress.get('quest') == INVESTMENT and progress['bits'] & 1)
    if invested and investment.totals_by_island(deposits).get(investment_island(), 0) < investment_target():
        raise ValueError('已完成的港口贸易任务缺少对应投资记录')
    for key, row in discoveries.items():
        _validate_row(row, side['quests'])
        if key != str(row['quest']) or row['bits'] not in (0, 1, 2):
            raise ValueError('航海图鉴目标记录无效')
    unlocked = {side['quests'][qid]['collect']['id'] for qid in atlas.discovered(discoveries)}
    if discoveries and (side['unlock_quest'] not in completed or any(
            not set(side['quests'][row['quest']]['prerequisite_collects']) <= unlocked
            for row in discoveries.values())):
        raise ValueError('航海图鉴记录缺少原任务前置')
    points, _ = atlas.chart_status((*completed, *atlas.discovered(discoveries)))
    rules = atlas.achievement_rules()
    for aid, stamp in achievements.items():
        if type(aid) is not int or aid not in rules or type(stamp) is not int or not 0 < stamp < 2**32:
            raise ValueError('航海成就记录格式无效')
        rule = rules[aid]
        if ('quest' in rule and rule['quest'] not in completed
                or 'quest' not in rule and points < rule['requirement']['target']):
            raise ValueError('航海成就记录缺少原任务前置')


def chart_ports(progress):
    if not progress or CHAIN.index(progress['quest']) < CHAIN.index(CHART):
        return None
    if progress['quest'] == CHART and not progress['bits']:
        return ()
    if progress['quest'] == SALT_VOYAGE and progress['bits'] & 1:
        return (1, 2, 3, 4)
    return (1, 2, 3)


def snapshot_rows(progress, level):
    if not progress:
        return (), ()
    qid, since, bits = progress['quest'], progress['since'], progress['bits']
    group = int(definitions()[qid]['fields']['dwGroupID'])

    def accepted(identity, group_id, counts):
        return quest.AcceptedQuest(identity, group_id, since, since, 0, 1,
                                   (*counts, *(0,) * (8 - len(counts))), level, 0, 0)

    completed = completed_quests(progress)
    finished = [*completed, *(child for child, (parent, _) in child_routes().items() if parent in completed)]
    if qid not in stage_children():
        return (accepted(qid, group, tuple(bits >> index & 1 for index in range(8))),), tuple(finished)
    counters = (bits >> 2 & 1, bits >> 3 & 1)
    rows = [accepted(qid, group, counters)]
    for child, (parent, index) in child_routes().items():
        if parent != qid:
            continue
        if counters[index]:
            finished.append(child)
        elif index == 0 or counters[index - 1]:
            rows.append(accepted(child, 900000 + group, (bits >> index & 1,)))
    return tuple(rows), tuple(finished)


def discovery_rows(progress, level):
    if not progress:
        return (), ()
    accepted = []
    for row in progress.values():
        if row['bits'] != 2:
            qid, since = row['quest'], row['since']
            group = atlas.quanzhou()['quests'][qid]['group']
            accepted.append(quest.AcceptedQuest(qid, group, since, since, 0, 1,
                                                (row['bits'], 0, 0, 0, 0, 0, 0, 0), level, 0, 0))
    return tuple(accepted), atlas.discovered(progress)


def apply_atlas_reward(draft, money, reputation):
    from native_purchase_store import MAX_MONEY, PurchaseError

    balance = draft.wallets.get('native_money_11', 0) + money
    if balance > MAX_MONEY:
        raise PurchaseError('宋钱已达上限，航海任务保留待提交。')
    draft.wallets['native_money_11'] = balance
    for identity, amount in reputation:
        if draft.wallets.get(f'native_force_{identity}', 0) + amount > force_reputation.MAX_POINT:
            raise PurchaseError('势力声望已达上限，航海任务保留待提交。')
        force_reputation.credit(draft, identity, amount)


class SailingQuests:
    def __init__(self, quick):
        self.quick = quick
        self.c = quick.c
        self.mall = quick.mall
        self.collectors = {}

    def _record_achievements(self, state):
        added = atlas.ready_achievements(state, completed_quests(state.sailing_quests), int(self.quick.clock()))
        state.sailing_achievements.update(added)
        return added

    def _main_completion_reply(self, state, qid, achievement_stamps, *, accepted=(), updates=()):
        from native_purchase_store import PurchaseError

        packets = [quest.build_result(quest.COMMIT_RSP, qid, 0), *accepted]
        try:
            self.mall._restore()
            packets.extend(self.mall.snapshot_packets())
        except (OSError, PurchaseError) as error:
            self.quick.emit('sailing_quest_inventory_sync_failed', actor=self.mall.actor, quest=qid, reason=str(error))
        return [*packets, self.mall.money(), self.quick.snapshot(state),
                self.c.calendar.force.reputation_packet(state.force_calendar, updated=True),
                *updates, *atlas.completion_packets(state, achievement_stamps)]

    def prepare(self, state):
        if row := self.start(state):
            state.sailing_quests = row
        if state.sailing_quests:
            self._record_achievements(state)

    def start(self, state):
        if state.sailing_quests or not state.story_opening:
            return
        from story_opening import rows

        definition = definitions()[INVITATION]
        level = self.quick.role['level']
        if level < int(definition['fields']['nMinLevel']):
            return
        now = int(self.quick.clock())
        _, finished = rows(state.story_opening, level, now)
        if all(qid in finished for qid in definition['prerequisites']['all_completed']):
            return dict(quest=INVITATION, since=now, bits=0)

    def _public(self, state):
        return (self.c.scene_ready and not state.travel['instance'] and not state.travel['pending']
                and self.c.npcs.map_id == self.c.travel.location['map_id'] and state.powers[0][0] > 0)

    def _automatic_goal(self, row, state):
        qid = row['quest']
        if qid in AREAS:
            index, mid, x, y, radius, layer = AREAS[qid]
            if row['bits'] & (1 << index) or self.c.npcs.map_id != mid:
                return None
            point = self.c.travel.current_location()
            if point['layer'] == layer and (point['x'] - x)**2 + (point['y'] - y)**2 <= radius**2:
                return index
        if qid == PREPARATION and row['bits'] & 2 == 0:
            wait = int(definitions()[qid]['goals'][1]['dwGoalParam1'])
            if self.quick.clock() >= row['since'] + wait:
                return 1
        if qid == RANK and not row['bits']:
            from achievement_progress import levels
            minimum = int(definitions()[RANK]['goals'][0]['nGoalParam2'])
            if levels(state)[3][0] >= minimum:
                return 0
        if (qid == INVESTMENT and not row['bits'] & 1
                and investment.totals_by_island(state.sailing_investment).get(investment_island(), 0)
                >= investment_target()):
            return 0
        return None

    def poll(self):
        from native_purchase_store import PurchaseError, transaction_lock

        store = self.mall.store
        if not self._public(store.state):
            return []
        with transaction_lock(store):
            row = store.state.sailing_quests
            first = not row
            row = row or self.start(store.state)
            if not row:
                return []
            index = self._automatic_goal(row, store.state)
            completed_areas = []
            side = atlas.quanzhou()
            if self.c.npcs.map_id == side['map_id']:
                point = self.c.travel.current_location()
                for record in store.state.sailing_discoveries.values():
                    qid = record['quest']
                    area = side['quests'][qid].get('area')
                    if (area and record['bits'] == 0 and point['layer'] == area['AlignedLayer']
                            and (point['x'] - area['PosX'])**2 + (point['y'] - area['PosY'])**2 <= area['LRange']**2):
                        completed_areas.append(qid)
            if not first and index is None and not completed_areas:
                return []
            draft = deepcopy(store.state)
            if first:
                draft.sailing_quests = row
            qid = row['quest']
            if index is not None:
                draft.sailing_quests['bits'] |= 1 << index
            for area_quest in completed_areas:
                draft.sailing_discoveries[str(area_quest)]['bits'] = 1
            try:
                store.assert_current_save()
                store._commit(draft)
            except (OSError, PurchaseError) as error:
                self.quick.emit('sailing_quest_progress_save_failed', actor=store.actor, quest=qid, reason=str(error))
                return []
            packets = [quest.build_result(quest.ACCEPT_RSP, qid, 0), self.quick.snapshot(draft)] if first else []
            events = [(1, (identity, 0, 1, None)) for identity in completed_areas]
            if index is not None:
                events.append((1, (qid, index, 1, None)))
            if events:
                packets.append(quest.build_events(events))
            return packets

    def poll_atlas(self):
        from native_purchase_store import PurchaseError, transaction_lock

        store = self.mall.store
        world = self.c.npcs
        data = atlas.source()
        wanted = {}
        if world.map_id == data['map_id'] and self._public(store.state):
            qid = store.state.sailing_quests.get('quest')
            if qid in data['quests']:
                wanted[qid] = (data['quests'][qid], False)
            for row in store.state.sailing_discoveries.values():
                spec = atlas.quanzhou()['quests'][row['quest']]
                if 'entity' in spec and row['bits'] != 2:
                    wanted[row['quest']] = (spec, True)
        packets = []
        for qid, collector in tuple(self.collectors.items()):
            if qid not in wanted or collector.scene != world.scene:
                packets.extend(self._remove_collector(qid))
        for qid, (spec, side) in wanted.items():
            if qid not in self.collectors:
                self.collectors[qid] = atlas.AtlasGathering(self.quick, qid, spec, side=side)
            collector = self.collectors[qid]
            try:
                with transaction_lock(store):
                    if collector.collecting and collector.collecting[1] <= self.quick.clock():
                        store.assert_current_save()
                    packets.extend(collector.poll())
            except (OSError, PurchaseError) as error:
                self.quick.emit('sailing_atlas_collection_save_failed', actor=store.actor, quest=qid, reason=str(error))
                packets.extend(collector.cancel())
                packets.append(build_system_chat('采集暂时无法保存，请重新采集。', server_time=int(store.wall_clock())))
        return packets

    def _remove_collector(self, qid):
        collector = self.collectors.pop(qid, None)
        if collector is None or collector.scene != self.c.npcs.scene:
            return []
        return [*collector.cancel(), *(build_leave(entity) for entity in sorted(collector.visible))]

    def use_chart(self, inner):
        from native_items import NormalItem, build_result, build_used, decode_use
        from native_map_exploration import sea_sync
        from native_purchase_store import MAX_RECEIPTS, Offer, PurchaseError, transaction_lock

        if len(inner) < 32 or inner[28] not in (3, 7, 8):
            return None
        store = self.mall.store
        if int.from_bytes(inner[16:24], 'big') != store.actor:
            return None
        container, position = inner[29], int.from_bytes(inner[30:32], 'big')
        token = f'sailing.chart.{self.quick.nonce}.{sha256(inner).hexdigest()}'
        with transaction_lock(store):
            state = store.state
            # 减负令原请求可能重传到已复用的海图槽位，应交回对应回执消费者。
            calendar_token = token.removeprefix('sailing.chart.')
            if (calendar_token in state.daily_calendar['history']
                    or calendar_token in state.force_completion['history']):
                return None
            replay = token in state.receipts
            item = next((row for row in state.items if (row.container, row.position) == (container, position)), None)
            if replay:
                template = state.receipts[token]['lines'][0]['template_id']
            elif type(item) is NormalItem and item.template_id in (PORT_CHART, SALT_CHART):
                template = item.template_id
            else:
                return None
            try:
                req = decode_use(inner)
            except ValueError:
                return []
            callback, action = req['callback'], req['action']
            target = req['target_type'], int.from_bytes(req['target'], 'big')
            ports = chart_ports(state.sailing_quests)
            result = build_result(action, 0, template, callback)
            try:
                if replay:
                    store.assert_current_save()
                    return [*self.mall.snapshot_packets(), sea_sync(ports, update=True), result]
                chart_quest = CHART if template == PORT_CHART else SALT_VOYAGE
                row = state.sailing_quests
                if (chart_quest not in (*completed_quests(row), row.get('quest'))
                        or self.quick.role['level'] < 10
                        or not self._public(state) or container != 2 or action != 3
                        or req['batch'] not in (0, 1) or req['slots'] or req['reward']
                        or target not in ((0, 0), (1, store.actor))):
                    title = definitions()[chart_quest]['fields']['szStepName']
                    raise PurchaseError(f'请接取或完成「{title}」，在背包中单独阅读这张海图。')
                if len(state.receipts) >= MAX_RECEIPTS:
                    raise PurchaseError('道具回执已满，海图仍在背包。')
                store.assert_current_save()
                draft = deepcopy(state)
                draft.items.remove(item)
                if item.count > 1:
                    draft.items.append(replace(item, count=item.count - 1))
                events = []
                row = draft.sailing_quests
                if row['quest'] == chart_quest and not row['bits'] & 1:
                    row['bits'] |= 1
                    event_quest = stage_children()[SALT_VOYAGE][0] if template == SALT_CHART else CHART
                    events.append(quest.build_events([(1, (event_quest, 0, 1, None))]))
                marker = Offer(f'sailing.chart.{chart_quest}', template, 1, 'points', 0, item.flags)
                draft.receipts[token] = {'lines': [dict(asdict(marker), quantity=1)]}
                update = sea_sync(chart_ports(row), update=True)
                store._commit(draft)
                self.mall._restore()
                chart_notice = CHART_NOTICE if template == PORT_CHART else '你阅读了大宋·天涯盐场海图，对应的迷雾被解开了'
                return [*self.mall.snapshot_packets(), build_used(template, 1, item.flags), update, *events,
                        build_system_chat(chart_notice, server_time=int(store.wall_clock())), result]
            except (OSError, PurchaseError) as error:
                self.quick.emit('sailing_chart_rejected', actor=store.actor, reason=str(error))
                notice = ('已完成的读图事务暂时无法同步，请稍后重试。' if replay else '海图暂时无法保存，仍在背包。') if isinstance(error, OSError) else str(error)
                return [build_system_chat(notice, server_time=int(store.wall_clock())),
                        build_result(action, -120008, template, callback)]

    def _handle_discovery(self, mid, qid, entry, mask):
        from native_purchase_store import PurchaseError

        store = self.mall.store
        state = store.state
        config = atlas.quanzhou()
        spec = config['quests'][qid]
        completed = completed_quests(state.sailing_quests)
        if config['unlock_quest'] not in completed:
            raise PurchaseError('请完成「绝智三圣」，开启航海图鉴。')
        key = str(qid)
        row = state.sailing_discoveries.get(key)
        draft = deepcopy(state)
        discoveries = draft.sailing_discoveries
        if mid == quest.ACCEPT_REQ and entry == (0, ()):
            unlocked = {config['quests'][identity]['collect']['id'] for identity in atlas.discovered(discoveries)}
            if not set(spec['prerequisite_collects']) <= unlocked:
                raise PurchaseError('请先解锁这项图鉴的前置条目。')
            if row:
                if row['bits'] == 2:
                    raise PurchaseError('这项航海图鉴已经解锁。')
                return [quest.build_result(quest.ACCEPT_RSP, qid, 0), self.quick.snapshot(state)]
            discoveries[key] = dict(quest=qid, since=int(self.quick.clock()), bits=0)
            reply = quest.ACCEPT_RSP
        elif mid == quest.CANCEL_REQ and row and row['bits'] != 2:
            del discoveries[key]
            reply = quest.CANCEL_RSP
        elif mid == quest.COMMIT_REQ and entry == (0, ()) and mask == 0 and row and row['bits'] == 1:
            discoveries[key]['bits'] = 2
            from achievement_events import record
            record(draft,6,(qid,))
            reward = spec['reward']
            apply_atlas_reward(draft, reward['money'], [(reward['force'], reward['reputation'])])
            added = self._record_achievements(draft)
            event = atlas.unlock_packet((*completed, *atlas.discovered(discoveries)), spec['collect']['id'])
            rank_events = []
            active = draft.sailing_quests
            if active['quest'] == RANK and self._automatic_goal(active, draft) == 0:
                active['bits'] = 1
                rank_events.append(quest.build_events([(1, (RANK, 0, 1, None))]))
            store.assert_current_save()
            store._commit(draft)
            return [quest.build_result(quest.COMMIT_RSP, qid, 0), self.mall.money(), self.quick.snapshot(draft),
                    self.c.calendar.force.reputation_packet(draft.force_calendar, updated=True),
                    event, *atlas.completion_packets(draft, added), *rank_events]
        else:
            raise PurchaseError('请先完成对应的航海图鉴目标。')
        journal = ((30, (qid,)),) if reply == quest.CANCEL_RSP else ()
        response = quest.build_result(reply, qid, 0, journal=journal)
        store.assert_current_save()
        store._commit(draft)
        removed = self._remove_collector(qid) if reply == quest.CANCEL_RSP else []
        return [response, *removed, self.quick.snapshot(draft)]

    def handle(self, mid, inner):
        from native_purchase_store import Offer, PurchaseError, transaction_lock

        store = self.mall.store
        if mid in investment.REQUESTS:
            return investment.handle(self, mid, inner)
        if mid == atlas.QUERY:
            try:
                body = request_body(mid, inner)
            except ValueError:
                return []
            if int.from_bytes(inner[16:24], 'big') != store.actor or body != b'\0':
                return []
            return [atlas.status_packet((*completed_quests(store.state.sailing_quests),
                                         *atlas.discovered(store.state.sailing_discoveries)))]
        if mid not in (*quest.REQUEST_IDS, quest.NPC_TALK_REQ):
            return None
        qid = int.from_bytes(inner[28:32], 'big')
        parent, child_index = child_routes().get(qid, (qid, None))
        side = qid in atlas.quanzhou()['quests']
        if parent not in CHAIN and not side:
            return None
        try:
            if mid == quest.NPC_TALK_REQ:
                _, npc, index = quest.decode_talk(inner, store.actor)
            else:
                _, _, entry, mask = quest.decode_request(inner, store.actor)
        except ValueError:
            return []
        reply_id = {quest.ACCEPT_REQ: quest.ACCEPT_RSP, quest.COMMIT_REQ: quest.COMMIT_RSP,
                    quest.CANCEL_REQ: quest.CANCEL_RSP}.get(mid)
        with transaction_lock(store):
            try:
                state = store.state
                row = state.sailing_quests
                if side and mid != quest.NPC_TALK_REQ and self._public(state):
                    return self._handle_discovery(mid, qid, entry, mask)
                if not row or not self._public(state):
                    raise PurchaseError('请先完成当前航海任务。')
                if (child_index is None and mid == quest.COMMIT_REQ and entry == (0, ()) and mask == 0
                        and qid in completed_quests(row)):
                    store.assert_current_save()
                    stamps = {aid: stamp for aid, stamp in state.sailing_achievements.items()
                              if atlas.achievement_rules()[aid].get('quest') == qid}
                    return self._main_completion_reply(state, qid, stamps)
                if row['quest'] != parent:
                    raise PurchaseError('请先完成当前航海任务。')
                discoveries = atlas.source()['quests']
                children = stage_children().get(parent, ())
                if mid == quest.NPC_TALK_REQ:
                    world = self.c.npcs
                    point = world.interaction_point(npc)
                    if children and (child_index != index or not row['bits'] & 4):
                        raise PurchaseError('请先完成上一段图鉴任务。')
                    if (not point or npc != world.talking or TALKS.get(parent, {}).get(index)
                            != (world.map_id, point['instance_id'], point['template_id'])):
                        raise PurchaseError('请与当前航海任务指定的人物交谈。')
                    event = quest.build_events([(1, (qid, index if child_index is None else 0, 1, None))])
                    if row['bits'] & (1 << index):
                        return [event]
                    draft = deepcopy(store.state)
                    draft.sailing_quests['bits'] |= 1 << index
                    store.assert_current_save()
                    store._commit(draft)
                    return [event]
                if mid != quest.COMMIT_REQ or entry != (0, ()) or mask != 0:
                    raise PurchaseError('该航海任务由原剧情自动接取，完成目标后可提交。')
                if child_index is not None:
                    if row['bits'] != ATLAS_STAGE_BITS[2 * child_index + 1]:
                        raise PurchaseError('请先完成该图鉴桥段的目标。')
                    draft = deepcopy(store.state)
                    draft.sailing_quests['bits'] = ATLAS_STAGE_BITS[2 * child_index + 2]
                    store.assert_current_save()
                    store._commit(draft)
                    packets = [quest.build_result(quest.COMMIT_RSP, qid, 0),
                               quest.build_events([(1, (parent, child_index, 1, None))])]
                    if child_index + 1 < len(children):
                        packets.append(quest.build_result(quest.ACCEPT_RSP, children[child_index+1], 0))
                    return [*packets, self.quick.snapshot(draft)]
                definition = definitions()[qid]
                expected = ATLAS_STAGE_BITS[-1] if children else (1 << len(definition['goals'])) - 1
                if row['bits'] != expected:
                    raise PurchaseError('请先完成全部航海任务目标。')
                draft = deepcopy(store.state)
                fields = definition['fields']
                money = int(fields['nSeaMoneyReward'])
                force_rewards = [(int(fields['nForceIdReward']), int(fields['nForceNumReward']))]
                discovery = discoveries.get(qid)
                if discovery:
                    reward = atlas.source()['common_reward']
                    money += reward['money']
                    force_rewards.append((reward['reputation_force'], reward['reputation']))
                apply_atlas_reward(draft, money, force_rewards)
                for item in definition['items']:
                    offer = Offer(f'sailing.quest.{qid}', item['item'], item['count'], 'points', 0, int(item['bound']))
                    store._deliver(draft, offer, 1)
                next_quest = CHAIN[CHAIN.index(qid) + 1]
                draft.sailing_quests = dict(quest=next_quest, since=int(self.quick.clock()), bits=0)
                from achievement_events import record
                record(draft,6,(qid,))
                added = self._record_achievements(draft)
                store.assert_current_save()
                store._commit(draft)
                packets = []
                if next_quest == CHART:
                    from native_map_exploration import sea_sync
                    packets.append(sea_sync(chart_ports(draft.sailing_quests), update=True))
                if discovery:
                    packets.append(atlas.unlock_packet((*completed_quests(draft.sailing_quests),
                                                        *atlas.discovered(draft.sailing_discoveries)),
                                                       discovery['collect']['id']))
                accepted = [quest.build_result(quest.ACCEPT_RSP, next_quest, 0)]
                next_children = stage_children().get(next_quest, ())
                if next_children:
                    accepted.append(quest.build_result(quest.ACCEPT_RSP, next_children[0], 0))
                return self._main_completion_reply(draft, qid, added, accepted=accepted, updates=packets)
            except (OSError, PurchaseError) as error:
                self.quick.emit('sailing_quest_rejected', actor=store.actor, quest=qid, reason=str(error))
                message = '航海任务暂时无法保存。' if isinstance(error, OSError) else str(error)
                return [*([quest.build_result(reply_id, qid, -1)] if reply_id is not None else []),
                        build_system_chat(message, server_time=int(store.wall_clock()))]

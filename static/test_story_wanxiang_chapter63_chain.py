"""第63回原表契约、同角色整章及公共真武续接至金光云海入场。"""
import copy
import gc
import hashlib
import json
from math import ceil
from pathlib import Path
import struct
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
SEQUENCE = (17255, 17256, 17257, 17258, 17259, 9901)
CONTINUATION = (*range(64001, 64008), 41601)
READ_TEXT = {17255: 1060029, 17257: 1060030}


class Chapter63ChainSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = json.loads((ROOT/'static/story_terminal_source_audit.json').read_text('utf8'))
        cls.rows = {}
        with Path(cls.audit['source']['path']).open('rb') as source:
            for qid in (9205, 9901, 41601):
                evidence = cls.audit['source_evidence']['quests'][str(qid)]
                source.seek(evidence['offset'])
                raw = source.read(evidence['end_offset']-evidence['offset'])
                if hashlib.sha256(raw).hexdigest() != evidence['sha256']:
                    raise AssertionError(f'原表任务{qid}与保留证据SHA256不一致')
                cls.rows[qid] = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))

    def test_original_predecessors_and_both_successors(self):
        for qid, previous in ((9901, 9205), (41601, 9901)):
            with self.subTest(quest=qid):
                row = self.rows[qid]
                self.assertEqual([int(n.get('v')) for n in row.findall(
                    './dwForwardQuestsIdArray/dwForwardQuestsIdArray')], [previous])
                self.assertEqual(row.get('enCareer'), 'ANY_MARTIALART')
                self.assertEqual((row.get('bAutoAccept'), row.get('bAutoCommit')), ('true', 'true'))
        self.assertEqual(self.rows[9901].get('dwGroupID'), '990')
        self.assertEqual(self.rows[41601].get('dwGroupID'), '416')

    def test_original_five_bridges_request_indices_events_and_read_text(self):
        row = self.rows[9901]
        children = [n for n in row.iter('vecQiaoduan') if 'nID' in n.attrib]
        self.assertEqual([int(n.get('nID')) for n in children], list(SEQUENCE[:-1]))
        goals = row.findall('./request/request')
        self.assertEqual([(int(g.get('requestIndex')), g.get('enumGoal'), int(g.get('dwGoalParam1')))
                          for g in goals],
                         [(0, 'QRT_WAIT', 10), (1, 'QRT_COMPLETE_EVENT', 18771),
                          (2, 'QRT_WAIT', 10), (3, 'QRT_COMPLETE_EVENT', 18772),
                          (4, 'QRT_COMPLETE_EVENT', 18773)])
        for index, child in enumerate(children):
            qid = int(child.get('nID'))
            self.assertEqual([int(n.get('v')) for n in child.findall('./vecRequestIndex/vecRequestIndex')], [index])
            self.assertEqual(child.get('acceptEvent'),
                             f'ShowReadText({READ_TEXT[qid]})' if qid in READ_TEXT else '')
            self.assertEqual(child.get('q_acceptEvent'), '')
        self.assertEqual([goals[i].get('szTraceText') for i in (1, 3, 4)],
                         ['前往[PathArea,摩崖居,10097,300046]',
                          '与[PathNpc,沈孤鸿,10012,5762]会面',
                          '前往[PathArea,东君台,10097,300047]'])

    def test_original_rewards_include_every_item_slot_and_money_reward_list(self):
        for qid in (9901, 41601):
            row = self.rows[qid]
            with self.subTest(quest=qid):
                scalar = {key: int(value) for key, value in row.attrib.items()
                          if 'Reward' in key and value.lstrip('-').isdigit() and key != 'nRewardLevel'}
                self.assertTrue({'nMoneyReward', 'nMoneyNoBoundReward', 'nXiuweiReward', 'nExpReward'} <= scalar.keys())
                self.assertEqual(set(scalar.values()), {0})
                for tag, count in (('carryItems', 3), ('regularItemReward', 30),
                                   ('selectItemReward', 10), ('giveItems', 4),
                                   ('giveQuestItems', 4), ('takeItems', 4)):
                    slots = [n for n in row.iter(tag) if 'dwItemReward' in n.attrib]
                    self.assertEqual(len(slots), count, (qid, tag))
                    self.assertEqual({(n.get('dwItemReward'), n.get('nItemRewardCount'),
                                       n.get('enumItemType')) for n in slots},
                                     {('0', '0', 'QUEST_REWARD_ITEM_NONE')}, (qid, tag))
                money = [int(n.get('iRewardMoneyId')) for n in row.iter('rewardMoneyList')
                         if 'iRewardMoneyId' in n.attrib]
                self.assertEqual(money, [-1]*10)
                self.assertEqual({(n.get('m_nBuffID'), n.get('m_nDuration')) for n in row.iter('BuffReward')
                                  if 'm_nBuffID' in n.attrib}, {('0', '0')})

    def test_original_41601_bridge_order_and_wait_durations(self):
        row = self.rows[41601]
        children = [n for n in row.iter('vecQiaoduan') if 'nID' in n.attrib]
        self.assertEqual([int(n.get('nID')) for n in children], list(CONTINUATION[:-1]))
        for index, child in enumerate(children):
            self.assertEqual([int(n.get('v')) for n in child.findall('./vecRequestIndex/vecRequestIndex')], [index])
        goals = row.findall('./request/request')
        self.assertEqual([(i, int(g.get('dwGoalParam1'))) for i, g in enumerate(goals)
                          if g.get('enumGoal') == 'QRT_WAIT'], [(0, 13), (4, 10), (6, 12)])
        self.assertEqual(children[0].get('acceptEvent'), 'ShowReadText(1060031)')
        self.assertEqual(children[4].get('acceptEvent'), 'ShowReadText(1060032)')


class Chapter63ChainContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Chapter63ChainSourceTests.setUpClass.__func__(cls)

    def test_modern_entry_prepare_preserves_chapter63_careers(self):
        from types import SimpleNamespace
        import story_modern_entry as modern
        import story_opening as primary

        self.assertEqual(modern.DATA['entry']['prerequisite'], 2053)
        entry = modern.ModernEntry(SimpleNamespace(clock=lambda: 1))
        for career in (6, 10, 12):
            path = primary.story_path(17959, career)
            self.assertEqual(path, primary.SCHOOL_PATHS[career])
            self.assertNotIn(2053, path)
            for quest, bits in ((9205, 2), (17255, 0)):
                with self.subTest(career=career, wanxiang_quest=quest):
                    state = SimpleNamespace(story_opening=dict(
                        quest=17959, route=career, since=1, bits=0,
                        receipt=[f"{'a'*32}.{qid:064x}" for qid in path[:path.index(17959)]
                                 if qid in primary.PAID],
                        wanxiang=dict(quest=quest, since=1, bits=bits)))
                    primary.validate(state.story_opening)
                    before = copy.deepcopy(state.story_opening)
                    self.assertIs(entry.prepare(state), False)
                    self.assertNotIn(modern.FIELD, state.story_opening)
                    self.assertEqual(state.story_opening, before)

    def test_integrated_path_parent_and_child_groups_preserve_original_contract(self):
        import story_wanxiang_main as main

        start = main.PATH.index(17255)
        self.assertEqual(main.PATH[start:start+len(SEQUENCE)+len(CONTINUATION)], SEQUENCE+CONTINUATION)
        for parent in (9901, 41601):
            source = self.rows[parent]
            definition = main.TASKS[parent]
            children = [n for n in source.iter('vecQiaoduan') if 'nID' in n.attrib]
            self.assertEqual(definition['chapter'], int(source.get('dwGroupID')))
            self.assertEqual(definition['children'], [int(n.get('nID')) for n in children])
            reward = definition.get('reward', {})
            self.assertEqual((reward.get('silver', 0), reward.get('xiuwei', 0), reward.get('goods', [])), (0, 0, []))
            for node in children:
                qid = int(node.get('nID'))
                child = main.TASKS[qid]
                self.assertEqual(child['chapter'], 900000+int(source.get('dwGroupID')))
                self.assertEqual(main.PARENTS[qid], parent)
                self.assertFalse(child.get('reward'))
                index = int(node.find('./vecRequestIndex/vecRequestIndex').get('v'))
                goal = source.findall('./request/request')[index]
                self.assertEqual([(t['index'], t['kind'], t['target']) for t in child['targets']],
                                 [(index, goal.get('enumGoal'), int(goal.get('dwGoalParam1')))])

    def test_41601_original_public_npcs_area_and_retained_resource_digests(self):
        from compression import zstd
        import story_wanxiang_main as main

        evidence = json.loads((ROOT/'static/wanxiang_63/parent_sources.json').read_text('utf8'))
        with Path(evidence['source']).open('rb') as source:
            for record in [*evidence['quests'], *evidence['npcs'].values()]:
                source.seek(record['offset'])
                raw = source.read(record['length'])
                self.assertEqual(hashlib.sha256(raw).hexdigest(), record['sha256'])
                self.assertEqual(raw.decode('utf8'), record['xml'])
        for record in evidence['assets'].values():
            with Path(record['archive']).open('rb') as source:
                source.seek(record['offset'])
                size, = struct.unpack('<I', source.read(4))
                raw = zstd.decompress(source.read(size))
            self.assertEqual(len(raw), record['length'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), record['sha256'])
        points = {int(row['InstanceID']): row for row in evidence['assets']['MonsterPointConfig.xml']['rows']}
        for qid, slot, template in ((64002, 2454, 10150113), (64004, 2458, 10150115),
                                    (64006, 2458, 10150115)):
            target, = main.TASKS[qid]['targets']
            point = points[slot]
            self.assertEqual((target['instance'], target['target'], main.TASKS[qid]['map_id']),
                             (slot, template, 10007))
            self.assertEqual(tuple(target[k] for k in ('x', 'y', 'z', 'layer')),
                             tuple(int(point[k]) for k in ('PosX', 'PosY', 'PosZ', 'AlignedLayer')))
        area, = [r for r in evidence['assets']['AreaCfg.xml']['rows'] if r['InstanceID'] == '300747']
        target, = main.TASKS[64003]['targets']
        self.assertEqual((target['target'], target['second']), (10007, 80234))
        self.assertEqual(tuple(target['region'][k] for k in ('x', 'y', 'z', 'layer')),
                         tuple(int(area[k]) for k in ('PosX', 'PosY', 'PosZ', 'AlignedLayer')))

    def test_three_scene_modules_belong_to_9901_and_original_child_group(self):
        import story_wanxiang_main as main
        import story_wanxiang_strategy as strategy
        import story_wanxiang_debate as debate
        import story_wanxiang_union as union

        for scene, quest, event, map_id in ((strategy, 17256, 18771, 521742),
                                           (debate, 17258, 18772, 521743),
                                           (union, 17259, 18773, 521744)):
            with self.subTest(quest=quest):
                self.assertEqual((scene.QUEST, scene.EVENT, scene.MAP), (quest, event, map_id))
                self.assertEqual(scene.DATA['parent'], 9901)
                self.assertEqual(scene.STAGE['chapter'], 900990)
                self.assertEqual(scene.STAGE['scene_done'], scene.DONE)
                self.assertEqual(main.TASKS[quest]['scene_map'], scene.MAP)
                self.assertEqual(main.completion_bits(main.TASKS[quest]), scene.DONE)


class Chapter63ReplayBase(unittest.TestCase):
    def make_game(self, career, *, legacy=False, travel_budget=False):
        from static import test_story_opening as opening
        import story_wanxiang_main as main

        self.assertTrue(set(SEQUENCE+CONTINUATION) <= main.TASKS.keys(), '第63回及41601尚未集成')
        self.game = opening.OpeningTests()
        self.game.setUp()
        self.addCleanup(self.game.doCleanups)
        self.world, self.dungeon, self.terrain, self.clock = self.game.late_story_fixture(17959, career, 1152)
        self.game.late_story_load(10097)
        self.addCleanup(self.game.session.close, release_connection=False)
        self.clock.now = ceil(self.game.session.calendar.force_quick.clock())
        self.game.session.calendar.force_quick.clock = self.clock
        self.career = career
        state = copy.deepcopy(self.game.store.state)
        state.story_opening['wanxiang'] = dict(quest=9205 if legacy else 17255,
                                              since=ceil(self.clock.now), bits=2 if legacy else 0)
        if travel_budget:
            from story_opening import REWARDS, reward_tokens

            # 仅章节夹具预算：重建已有任务3原65碎银的资金投影，非完整历史资产或fresh奖励。
            self.assertIn(3, {int(token.rsplit('.', 1)[1], 16)
                              for token in reward_tokens(state.story_opening)})
            self.assertEqual(REWARDS[3]['silver'], 65)
            state.wallets['bound_silver'] = state.wallets.get('bound_silver', 0)+REWARDS[3]['silver']
        self.game.store._commit(state)
        self.primary = {k: v for k, v in state.story_opening.items() if k != 'wanxiang'}
        self.wallets, self.items = copy.deepcopy(state.wallets), copy.deepcopy(state.items)
        self.assertTrue(Path(self.game.store.path).is_relative_to(self.game.fixture.root))
        self.actor = self.game.role['actor_id']
        self.store_path = self.game.store.path

    @property
    def story(self):
        return self.game.session.calendar.force_quick.story

    @property
    def event(self):
        return self.dungeon.school_event

    def saved(self):
        from native_power4 import inventory_powers
        from native_purchase_store import PurchaseStore
        import story_opening as primary

        state = PurchaseStore(self.game.store.path, self.game.store.actor, self.game.store.policies).state
        self.assertEqual(state, self.game.store.state)
        self.assertEqual(inventory_powers(self.game.session.active[1].bag.effect_handler.powers), state.powers)
        self.assertEqual({k: v for k, v in state.story_opening.items() if k != 'wanxiang'}, self.primary)
        self.assertEqual(state.wallets, self.wallets)
        self.assertEqual(state.items, self.items)
        self.assertEqual(state.story_opening['route'], self.career)
        self.assertEqual(self.game.role['actor_id'], self.actor)
        self.assertEqual(self.game.store.path, self.store_path)
        primary.validate(state.story_opening)
        return state

    def relog(self, quest, bits, *, migration=False):
        from build_scene_probe import decode_scene
        from static.test_career_session_integration import op

        before = copy.deepcopy(self.saved())
        game = self.game
        identity = tuple(game.role[key] for key in ('actor_id', 'career', 'level'))
        old_session, old_store = game.session, game.store
        old_session.close(release_connection=False)
        game.session = game.fixture.session = game.fixture.fresh()
        self.addCleanup(game.session.close, release_connection=False)
        game.fixture.login(game.session)
        packets = game.fixture.select(game.session, game.role)
        scene = decode_scene(next(p for p in packets if op(p) == 0x3fd))
        self.assertEqual(scene['career'], self.career)
        game.store = game.session.active[2].store
        game.role = game.session.role
        self.assertIsNot(game.session, old_session)
        self.assertIsNot(game.store, old_store)
        self.world, self.dungeon = game.session.npcs, game.session.dungeon
        self.world.terrain = self.dungeon.terrain = self.terrain
        self.terrain.pos = tuple(scene[key] for key in ('x', 'y', 'z', 'layer'))
        self.dungeon.clock = self.clock
        skills = game.session.active[0]
        skills.clock = skills.entry_skills.clock = self.clock
        game.session.calendar.force_quick.clock = self.clock
        game.late_story_load(scene['map_id'])
        after = self.saved()
        if migration:
            self.assertEqual(before.story_opening['wanxiang']['quest'], 9205)
            self.assertEqual(before.story_opening['wanxiang']['bits'], 2)
        else:
            self.assertEqual(after.story_opening, before.story_opening)
        self.assertEqual((after.story_opening['wanxiang']['quest'], after.story_opening['wanxiang']['bits']),
                         (quest, bits))
        self.assertEqual(after.wallets, before.wallets)
        self.assertEqual(after.items, before.items)
        self.assertEqual(after.equipped, before.equipped)
        self.assertEqual(after.actor_experience, before.actor_experience)
        self.assertEqual(after.skill_books, before.skill_books)
        self.assertEqual(after.powers, before.powers)
        self.assertEqual(tuple(game.role[key] for key in ('actor_id', 'career', 'level')), identity)
        gc.collect()
        return packets

    def assert_progress(self, quest, bits=0):
        import story_wanxiang_main as main

        state = self.saved()
        row = state.story_opening['wanxiang']
        self.assertEqual((row['quest'], row['bits']), (quest, bits))
        held, done = main.snapshot(row, self.game.role['level'])
        completed = set(main.PATH[:main.PATH.index(quest)])
        self.assertTrue(completed <= done)
        if bits != main.TASKS[quest].get('terminal_done', -1):
            self.assertNotIn(quest, done)
            self.assertIn(quest, {r.quest_id for r in held})
        parent = main.PARENTS.get(quest)
        if parent:
            parent_row, = [r for r in held if r.quest_id == parent]
            children = main.TASKS[parent]['children']
            self.assertEqual(parent_row.group_id, main.TASKS[parent]['chapter'])
            self.assertEqual(tuple(parent_row.counters[:len(children)]),
                             tuple(int(qid in completed) for qid in children))
            child_row, = [r for r in held if r.quest_id == quest]
            self.assertEqual(child_row.group_id, main.TASKS[quest]['chapter'])
            self.assertEqual(child_row.counters[0], int(bits == main.completion_bits(main.TASKS[quest])))
        return state

    def no_duplicate_delivery(self, quest):
        before = copy.deepcopy(self.saved())
        self.game.submit(quest, -1)
        after = self.saved()
        self.assertEqual(after.story_opening, before.story_opening)

    def wait_letter(self, quest, following, seconds=10):
        import quest_protocol as q

        row = self.assert_progress(quest).story_opening['wanxiang']
        start = row['since']
        self.game.submit(quest, -1)
        self.game.submit(9901, -1)
        self.clock.now = start+seconds/2
        self.assertNotIn(q.EVENT_NOTIFY, [int.from_bytes(p[4:8], 'big') for p in self.story.wanxiang.poll()])
        self.assert_progress(quest)
        self.relog(quest, 0)
        self.clock.now = start+seconds-.001
        self.assertEqual(self.story.wanxiang.poll(), [])
        self.assert_progress(quest)
        self.game.submit(quest, -1)
        self.clock.now = start+seconds
        packets = self.story.wanxiang.poll()
        self.assertIn(q.build_events([(1, (quest, 0, 1, None))]), packets)
        self.assert_progress(quest, 1)
        self.relog(quest, 1)
        self.assertEqual(self.story.wanxiang.poll(), [])
        packets = self.game.submit(quest)
        self.assertIn(q.build_result(q.ACCEPT_RSP, following, 0), packets)
        self.assert_progress(following)
        self.no_duplicate_delivery(quest)
        self.relog(following, 0)


class Chapter63LegacyResumeTests(Chapter63ReplayBase):
    def replay_legacy(self, career):
        import quest_protocol as q

        self.make_game(career, legacy=True)
        self.relog(17255, 0, migration=True)
        self.assert_progress(17255)
        state = copy.deepcopy(self.saved())
        self.assertFalse(self.story.wanxiang.prepare(state))
        self.assertEqual(state.story_opening, self.saved().story_opening)
        self.no_duplicate_delivery(9205)
        self.relog(17255, 0)
        self.wait_letter(17255, 17256)
        self.no_duplicate_delivery(9205)
        self.assertNotIn(q.build_result(q.COMMIT_RSP, 9901, 0), self.game.submit(9901, -1))

    def test_shaolin_legacy_9205_delivered_save_and_first_letter(self):
        self.replay_legacy(6)

    def test_conglong_legacy_9205_delivered_save_and_first_letter(self):
        self.replay_legacy(10)

    def test_changsheng_legacy_9205_delivered_save_and_first_letter(self):
        self.replay_legacy(12)


class Chapter63ChainTests(Chapter63ReplayBase):
    def poll(self):
        return self.game.late_story_poll(self.world, self.dungeon)

    def stand(self, point, *, layer_bias=0):
        self.terrain.pos = point['x'], point['y'], point['z'], point['layer']+layer_bias
        return self.poll()

    def talk(self, slot):
        from npc_protocol import build_npc_talk_response

        point = self.world.points[str(slot)]
        self.stand(dict(point['position'], layer=point['layer']))
        actor = point['actor']
        packets = self.game.send(0xcdc, struct.pack('>Q', actor))
        self.assertIn(build_npc_talk_response(actor, (), npc_type=point['definition']['type']), packets)
        return actor

    def choose(self, actor, function, expected=0):
        from npc_protocol import build_npc_function_response

        packets = self.game.send(0x151a, struct.pack('>QiI', actor, function, 0))
        self.assertIn(build_npc_function_response(actor, function, error=expected), packets)
        return packets

    def normal_map(self, map_id):
        from time import sleep
        from build_scene_probe import decode_scene
        from native_travel import MAP_TELEPORT_COOLDOWN_MS, MAP_TELEPORT_IN_CD
        from native_travel_catalog import route
        from static.test_career_session_integration import op
        from static.travel.travel_protocol import MAP_TELEPORT_REQ, teleport_response

        if self.world.map_id == map_id:
            return
        point, transfer, cost, skip_cost = {10012: (63, 6030, 25, 20000),
                                          10097: (249, 1152, 0, 0),
                                          10007: (18, 5049, 10, 20000)}[map_id]
        destination = route(point)
        self.assertEqual((destination['transfer_id'], destination['location']['map_id'],
                          destination['cost'], destination['skip_cd_cost']),
                         (transfer, map_id, cost, skip_cost))
        self.assertEqual(MAP_TELEPORT_COOLDOWN_MS, 780000)
        self.assertIsNone(self.game.store.state.travel['pending'])
        self.assertIsNone(self.game.store.state.travel['instance'])
        previous = copy.deepcopy(self.saved())
        cooldown = previous.travel.get('map_teleport_cooldown')
        skip = 0
        if cooldown and int(self.game.store.wall_clock()*1000) < cooldown['until_ms']:
            packets = self.game.send(MAP_TELEPORT_REQ, struct.pack('>Ii', point, 0))
            self.assertIn(teleport_response(point, error=MAP_TELEPORT_IN_CD), packets)
            self.assertEqual(self.game.store.state, previous)
            if skip_cost == 0:
                skip = 1  # 原山海堂按钮允许0银跳冷却，仍由生产预约并重新计时。
            else:
                # 起点仅投影任务3原65银；按真实wall_clock等原冷却，不改时钟或冷却字段。
                remaining = cooldown['until_ms']/1000-self.game.store.wall_clock()
                while remaining > 0:
                    sleep(min(remaining, 60))
                    remaining = cooldown['until_ms']/1000-self.game.store.wall_clock()
        before = copy.deepcopy(self.saved())
        started_ms = int(self.game.store.wall_clock()*1000)
        packets = self.game.send(MAP_TELEPORT_REQ, struct.pack('>Ii', point, skip))
        ended_ms = int(self.game.store.wall_clock()*1000)
        self.assertIn(teleport_response(point, skip_cd=skip), packets)
        scene = decode_scene(next(packet for packet in packets if op(packet) == 0x3fd))
        self.assertEqual(scene['actor'], self.actor)
        self.assertEqual({key: scene[key] for key in ('map_id', 'x', 'y', 'z', 'layer')},
                         {key: destination['location'][key] for key in ('map_id', 'x', 'y', 'z', 'layer')})
        self.assertFalse(self.game.session.scene_ready)
        fee = cost+skip*skip_cost
        wallets = before.wallets.copy()
        self.assertGreaterEqual(wallets.get('bound_silver', 0), fee)
        wallets['bound_silver'] -= fee
        pending = copy.deepcopy(self.game.store.state.travel['pending'])
        self.assertEqual((pending['teleport_id'], pending['skip_cd']), (point, skip))
        self.assertEqual(pending['costs'], {'bound_silver': fee} if fee else {})
        self.assertEqual(pending['target'], destination['location'])
        self.assertEqual(pending['map_teleport_cooldown']['duration_ms'], 780000)
        self.assertGreaterEqual(pending['map_teleport_cooldown']['until_ms'], started_ms+780000)
        self.assertLessEqual(pending['map_teleport_cooldown']['until_ms'], ended_ms+780000)
        self.assertEqual(self.game.store.state.wallets, wallets)
        self.assertEqual(self.game.store.state.travel.get('map_teleport_cooldown'),
                         before.travel.get('map_teleport_cooldown'))
        self.assertEqual({key: value for key, value in vars(self.game.store.state).items()
                          if key not in ('wallets', 'travel')},
                         {key: value for key, value in vars(before).items()
                          if key not in ('wallets', 'travel')})
        self.wallets = wallets
        self.terrain.pos = scene['x'], scene['y'], scene['z'], scene['layer']
        self.game.late_story_load(map_id)
        self.assertTrue(self.game.session.scene_ready)
        self.assertEqual(self.world.map_id, map_id)
        state = self.saved()
        self.assertIsNone(state.travel['pending'])
        self.assertIsNone(state.travel['instance'])
        self.assertEqual(state.travel['location'], destination['location'])
        self.assertEqual(state.travel['map_teleport_cooldown'], pending['map_teleport_cooldown'])

    def loaded_scene(self, scene, packets, expected):
        from build_scene_probe import decode_scene
        from static.test_career_session_integration import op

        location = decode_scene(next(p for p in packets if op(p) == 0x3fd))
        self.assertEqual(location['map_id'], scene.MAP)
        self.game.late_story_load(scene.MAP)
        self.assertEqual(type(self.event).__module__, scene.__name__)
        self.assertEqual(self.event.step, expected)
        self.terrain.pos = location['x'], location['y'], location['z'], location['layer']
        self.assert_progress(scene.QUEST, expected)

    def enter_area_scene(self, scene, expected=0):
        self.normal_map(scene.STAGE['map_id'])
        self.stand(scene.STAGE['entry_region'])
        packets = self.story.wanxiang.poll()
        self.loaded_scene(scene, packets, expected)

    def enter_debate(self, scene, expected=0):
        self.normal_map(scene.STAGE['map_id'])
        actor = self.talk(5762)
        packets = self.choose(actor, scene.ENTRY_FUNCTION)
        self.loaded_scene(scene, packets, expected)

    def advance_to(self, step):
        for _ in range(500):
            self.poll()
            if self.event.step == step:
                self.saved()
                return
            self.clock.now += 2
        self.fail((type(self.event).__name__, self.event.step, step, self.event.lines))

    def deliver_scene(self, scene, following):
        from static.test_career_session_integration import op

        self.assert_progress(scene.QUEST, scene.DONE)
        self.game.submit(scene.QUEST, -1)
        self.game.submit(9901, -1)
        self.assertIn(0x3fd, map(op, self.poll()))
        self.game.late_story_load(scene.STAGE['map_id'])
        self.assert_progress(scene.QUEST, scene.DONE)
        self.game.submit(scene.QUEST)
        self.assert_progress(following)
        self.no_duplicate_delivery(scene.QUEST)

    def strategy(self):
        import story_wanxiang_strategy as scene

        self.game.submit(scene.QUEST, -1)
        self.game.submit(9901, -1)
        self.enter_area_scene(scene)
        self.stand(scene.STAGE['areas']['300004'], layer_bias=1)
        self.assertEqual(self.event.step, scene.ARRIVE)
        self.stand(scene.STAGE['areas']['300004'])
        self.advance_to(scene.ASSEMBLE)
        self.relog(scene.QUEST, scene.ASSEMBLE)
        self.enter_area_scene(scene, scene.ASSEMBLE)
        self.stand(scene.STAGE['areas']['300005'])
        self.advance_to(scene.VIDEO)
        self.assertIn(self.event.cue(799702), self.poll())
        self.relog(scene.QUEST, scene.VIDEO)
        self.enter_area_scene(scene, scene.VIDEO)
        self.assertIn(self.event.cue(799702), self.poll())
        actor = self.talk(4)
        self.choose(actor, scene.CONTINUE)
        self.advance_to(scene.DISCUSS)
        first, second = (((10, scene.SHEN), (9, scene.TANG)) if self.career == 10 else
                         ((9, scene.TANG), (10, scene.SHEN)))
        actor = self.talk(first[0])
        self.choose(actor, first[1])
        checkpoint = scene.DISCUSS+(2 if first[1] == scene.SHEN else 1)
        self.assert_progress(scene.QUEST, checkpoint)
        self.relog(scene.QUEST, checkpoint)
        self.enter_area_scene(scene, checkpoint)
        actor = self.talk(first[0])
        self.choose(actor, first[1], -1)
        actor = self.talk(second[0])
        self.choose(actor, second[1])
        self.advance_to(scene.DECISION)
        self.relog(scene.QUEST, scene.DECISION)
        self.enter_area_scene(scene, scene.DECISION)
        actor = self.talk(11)
        self.choose(actor, scene.KEEP_MAP if self.career == 12 else scene.GIVE_COURT)
        self.advance_to(scene.DONE)
        self.deliver_scene(scene, 17257)

    def debate(self):
        import story_wanxiang_debate as scene

        self.game.submit(scene.QUEST, -1)
        self.game.submit(9901, -1)
        self.enter_debate(scene)
        self.stand(scene.STAGE['areas']['300004'], layer_bias=1)
        self.assertEqual(self.event.step, scene.ARRIVE)
        self.stand(scene.STAGE['areas']['300004'])
        self.advance_to(scene.GUEST)
        self.relog(scene.QUEST, scene.GUEST)
        self.enter_debate(scene, scene.GUEST)
        self.stand(scene.STAGE['areas']['300005'])
        self.advance_to(scene.SEAT)
        self.relog(scene.QUEST, scene.SEAT)
        self.enter_debate(scene, scene.SEAT)
        self.stand(scene.STAGE['areas']['300006'])
        self.advance_to(scene.DONE)
        self.deliver_scene(scene, 17259)

    def union(self):
        import story_wanxiang_union as scene

        self.game.submit(scene.QUEST, -1)
        self.game.submit(9901, -1)
        self.enter_area_scene(scene)
        actor = self.talk(4)
        self.choose(actor, scene.CONTINUE)
        self.stand(scene.STAGE['areas']['300004'])
        self.advance_to(scene.CINEMATIC)
        self.relog(scene.QUEST, scene.CINEMATIC)
        self.enter_area_scene(scene, scene.CINEMATIC)
        self.advance_to(scene.AFTERMATH)
        self.relog(scene.QUEST, scene.AFTERMATH)
        self.enter_area_scene(scene, scene.AFTERMATH)
        self.advance_to(scene.QUESTION)
        actor = self.talk(53)
        self.choose(actor, scene.THANK)
        self.deliver_scene(scene, 9901)

    def replay(self, career):
        import quest_protocol as q
        import story_wanxiang_cloudsea as cloudsea
        from static.test_story_wanxiang_public63 import continue_public63
        from static.test_story_wanxiang_cloudsea import continue_cloudsea
        from static.test_story_wanxiang_public41604 import continue_public41604
        from native_purchase_store import PurchaseStore
        import story_opening as primary

        self.make_game(career, legacy=True, travel_budget=True)
        self.assertGreaterEqual(self.wallets.get('bound_silver', 0), 60)
        self.relog(17255, 0, migration=True)
        self.wait_letter(17255, 17256)
        self.strategy()
        self.assert_progress(17257)
        self.relog(17257, 0)
        self.wait_letter(17257, 17258)
        self.debate()
        self.assert_progress(17259)
        self.relog(17259, 0)
        self.union()
        self.assert_progress(9901)
        self.relog(9901, 0)
        for quest in SEQUENCE[:-1]:
            self.no_duplicate_delivery(quest)
        packets = self.game.submit(9901)
        self.assertIn(q.build_result(q.ACCEPT_RSP, 41601, 0), packets)
        self.assertIn(q.build_result(q.ACCEPT_RSP, 64001, 0), packets)
        self.assert_progress(64001)
        self.no_duplicate_delivery(9901)
        self.no_duplicate_delivery(9205)
        self.relog(64001, 0)
        self.assert_progress(64001)
        for quest in SEQUENCE:
            self.no_duplicate_delivery(quest)
        # 9901真实交付后沿原公共旅行续接；不重建64001或云海中间进度。
        self.normal_map(10007)
        continue_public63(self, self.game, self.world, self.dungeon, self.terrain, self.clock)
        self.world, self.dungeon = self.game.session.npcs, self.game.session.dungeon
        self.assert_progress(64016)
        self.relog(64016, 0)
        self.enter_area_scene(cloudsea)
        self.assertEqual(self.world.map_id, 260810)
        self.assertEqual(self.game.store.state.travel['instance']['map_id'], cloudsea.MAP)
        self.game.submit(64016, -1)
        self.game.submit(41603, -1)
        self.assert_progress(64016)
        self.world, self.dungeon = continue_cloudsea(
            self, self.game, self.world, self.dungeon, self.terrain, self.clock)
        self.assert_progress(64018)
        self.normal_map(10012)
        continue_public41604(self, self.game, self.world, self.dungeon, self.terrain, self.clock)
        self.world, self.dungeon = self.game.session.npcs, self.game.session.dungeon
        state = PurchaseStore(self.game.store.path, self.game.store.actor, self.game.store.policies).state
        self.assertEqual(state, self.game.store.state)
        self.assertEqual((state.story_opening['wanxiang']['quest'], state.story_opening['wanxiang']['bits']),
                         (41605, 0))
        self.assertEqual((self.game.role['actor_id'], self.game.store.actor, self.game.store.path),
                         (self.actor, self.actor, self.store_path))
        self.assertEqual({k:v for k,v in state.story_opening.items() if k != 'wanxiang'}, self.primary)
        primary.validate(state.story_opening)

    def test_shaolin_same_role_chapter63_chain(self):
        self.replay(6)

    def test_conglong_same_role_chapter63_chain(self):
        self.replay(10)

    def test_changsheng_same_role_chapter63_chain(self):
        self.replay(12)


if __name__ == '__main__':
    unittest.main()

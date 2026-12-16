"""少林真实创角及检查点续行九华、放生池、大殿和小罗汉阵；地形为模拟原生输入。"""
import copy
import hashlib
import json
from pathlib import Path
import socket
import struct
import time
import unittest

EQUIPMENT_INPUT = Path(__file__).resolve().parents[1] / 'static/careers/equipment_profiles.json'
EQUIPMENT_SHA256 = hashlib.sha256(EQUIPMENT_INPUT.read_bytes()).hexdigest()

from static import test_career_session_integration as fixture
from static.world_mobs import test_world_mob_runtime as combat_fixture
from build_scene_probe import decode_scene
from career_session import create_career_handlers
from native_basic_attacks import ROOTS
from native_dungeon_runtime import MAPS, POLICY, actor_id
from native_dungeon_units import position
from native_purchase_store import PurchaseStore
from npc_terrain import TerrainBridge
import quest_protocol as q
from story_opening import rows


class ShaolinFreshChainTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture.CareerSessionTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.fixture.session.close()
        rules = dict(version=1, enabled=True, policy=POLICY, maps=sorted(MAPS))
        (self.fixture.root / 'offline_dungeon_rules.json').write_text(
            json.dumps(rules), encoding='utf8')
        self.clock = combat_fixture.Clock()
        self.clock.now = time.time()
        self.samples = 0
        self.height_results = 0
        self.evidence = dict(career=6, stages=[], rejected=[], samples=[],
                             equipment_input_sha256=EQUIPMENT_SHA256)
        self.fresh()
        self.addCleanup(lambda: self.session.close())

    def fresh(self):
        self.sent = []
        self.native_context = None
        self.terrain = TerrainBridge(self.clock)

        def capture(message):
            self.sent.append(copy.deepcopy(message))
            if message['type'] == 'npc_scene_context':
                self.native_context = copy.deepcopy(message['payload'])

        self.terrain.bind(capture)
        self.session = self.fixture.session = create_career_handlers(
            fixture.CANDIDATE, lambda *a, **kw: None, terrain=self.terrain,
            partner_record_projection=fixture.partner_record_projection)[0]
        tx, rx = socket.socketpair()
        self.addCleanup(tx.close)
        self.addCleanup(rx.close)
        self.session.bind_connection(tx)
        self.fixture.login(self.session)

    def select(self):
        packets = self.fixture.select(self.session, self.role)
        self.store = self.session.active[2].store
        self.assertTrue(self.store.path.is_relative_to(self.fixture.root))
        self.world = self.session.npcs
        self.quick = self.session.calendar.force_quick
        self.world.clock = self.quick.clock = self.session.travel.clock = self.clock
        self.session.dungeon.clock = self.clock
        self.session.active[0].clock = self.session.active[0].entry_skills.clock = self.clock
        self.assertIs(self.world.terrain, self.terrain)
        self.assertIs(self.session.dungeon.terrain, self.terrain)
        self.assertIs(self.session.travel.terrain, self.terrain)
        return decode_scene(next(p for p in packets if fixture.op(p) == 0x3fd))

    def send(self, mid, body):
        return self.session.handle_request(mid, fixture.partner_request(mid, self.role['actor_id'], body))

    def load(self, mid):
        packets = self.send(0xd47, struct.pack('>III', mid, 0, 0))
        self.assertIn(self.quick.snapshot(self.store.state), packets)
        return packets

    def sample(self, x, y, layer=0, *, physical_z=1000):
        # 1000/500仅为模拟地形的physical/wire输入，不是原资源高度。
        self.samples += 1
        payload = dict(self.native_context, kind='npc_player_sample',
            position=[x, y, int(physical_z / 2), layer], physical_position=[x, y, physical_z],
            z_factor=2, source_sequence=self.samples)
        self.assertTrue(self.terrain.receive(payload))
        self.assertEqual(self.terrain.player_sample(
            self.world.scene, self.world.owner, self.world.map_id), payload)
        return payload

    def ground_results(self):
        pending, self.sent = self.sent, []
        for message in pending:
            if message['type'] != 'npc_height_query':
                continue
            result = copy.deepcopy(message['payload'])
            result['kind'] = 'npc_height_result'
            for point in result['points']:
                point.update(ok=True, physical_z=1000, wire_z=500, z_factor=2)
            self.assertTrue(self.terrain.receive(result))
            self.height_results += 1

    def place(self, x, y, layer=0, *, battle=False):
        self.clock.now += 3
        payload = self.sample(x, y, layer)
        for _ in range(3):
            self.world.poll_replies()
            self.session.travel.poll_replies()
            if battle:
                self.session.dungeon.poll_replies()
            self.ground_results()
        return payload

    def meet(self, slot):
        point = self.world.points[str(slot)]
        self.place(point['x'], point['y'], point['layer'])
        self.assertIn(point['actor'], self.world.visible, (slot, self.world.pending, self.world.retry_at))
        self.send(0xcdc, struct.pack('>Q', point['actor']))
        self.assertEqual(self.world.talking, point['actor'])
        return point['actor']

    def submit(self, qid, expected=0):
        saved = self.store.path.read_bytes()
        packets = self.send(q.COMMIT_REQ, struct.pack('>IBI', qid, 0, 0))
        result = next(p for p in packets if fixture.op(p) == q.COMMIT_RSP)
        self.assertEqual(struct.unpack_from('>Ii', result, 12), (qid, expected))
        if expected == -1:
            self.assertEqual(self.store.path.read_bytes(), saved)
            self.evidence['rejected'].append(qid)
        return packets

    def assets(self):
        state = self.store.state
        return copy.deepcopy((state.wallets, state.items, state.actor_experience,
                              state.story_opening['receipt']))

    def checkpoint(self, label):
        accepted, committed = rows(self.store.state.story_opening, self.session.role['level'], self.clock())
        held = next(row for row in accepted if row.quest_id == self.store.state.story_opening['quest'])
        self.evidence['stages'].append(dict(label=label, map=self.world.map_id,
            quest=held.quest_id, bits=self.store.state.story_opening['bits'],
            counters=list(held.counters), committed=sorted(committed)))
        self.evidence['level'] = self.session.role['level']
        loaded = PurchaseStore(self.store.path, self.store.actor, self.store.policies).state
        self.assertEqual(loaded.story_opening, self.store.state.story_opening)
        self.assertEqual(loaded.wallets, self.store.state.wallets)
        self.assertEqual(loaded.items, self.store.state.items)
        self.assertEqual(loaded.actor_experience, self.store.state.actor_experience)
        return held, committed

    def clear_encounter(self, initial_dead, unfinished_bits, finished_bits):
        dungeon = self.session.dungeon
        skills = self.session.active[0]
        targets = {actor_id(dungeon.instance, row['boss_id']) for row in dungeon.rows}
        killed = set(initial_dead)
        notified = []
        casts = 0

        def record(packets):
            for packet in packets:
                if fixture.op(packet) != 0x533:
                    continue
                actor = struct.unpack_from('>Q', packet, 16)[0]
                self.assertIn(actor, targets)
                self.assertNotIn(actor, killed)
                self.assertEqual(dungeon.dungeon_units[actor]['hp'][0], 0)
                killed.add(actor)
                notified.append(actor)
            self.assertEqual(set(dungeon.context['dead']), killed)
            self.assertEqual(len(dungeon.context['dead']), len(killed))
            self.assertEqual(self.store.state.story_opening['bits'],
                             finished_bits if killed == targets else unfinished_bits)
            for actor, node in dungeon.dungeon_units.items():
                self.assertEqual(dungeon.context['hp'][str(actor)], list(node['hp']))

        for row in dungeon.rows:
            actor = actor_id(dungeon.instance, row['boss_id'])
            if actor in killed:
                continue
            point = row['position']
            self.place(point['x'] - 40, point['y'], point['layer'], battle=True)
            if actor not in dungeon.dungeon_units:
                self.clock.now = max([self.clock.now, *(node['story_dead_until']
                    for node in dungeon.dungeon_units.values() if node['visible'])])
                self.sample(point['x'] - 40, point['y'], point['layer'])
                record(dungeon.poll_replies())
                self.ground_results()
                record(dungeon.poll_replies())
            self.assertTrue(actor in dungeon.dungeon_units, (row['boss_id'], dungeon.index))
            boss = dungeon.dungeon_units[actor]
            self.assertGreater(boss['hp'][0], 0)
            for _ in range(150):
                casts += 1
                physical, _ = position(boss, self.clock())
                self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                record(self.session.handle_request(0x172, combat_fixture.request(
                    ROOTS[6], 2000 + casts, actor, actor=self.role['actor_id'])))
                for _ in range(14):
                    self.clock.now += .1
                    physical, _ = position(boss, self.clock())
                    self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                    record(dungeon.accepted(skills.poll_replies()))
                if boss['hp'][0] == 0:
                    break
            self.assertEqual(boss['hp'][0], 0,
                             (row['boss_id'], skills.entry_skills.last_result))
            self.assertIn(actor, killed)
        self.assertEqual(killed, targets)
        self.assertEqual(len(notified), len(targets) - len(initial_dead))
        loaded = PurchaseStore(self.store.path, self.store.actor, self.store.policies).state
        self.assertEqual(loaded.travel['instance']['dead'], dungeon.context['dead'])
        self.assertEqual(loaded.travel['instance']['hp'], dungeon.context['hp'])
        self.assertEqual(loaded.story_opening, self.store.state.story_opening)
        return dict(defeated=len(killed), resumed_dead=len(initial_dead), casts=casts,
                    death_notifications=len(notified), player_hp=self.store.state.powers[0][0])

    def public17_checkpoint(self):
        # 上轮TemporaryDirectory已清除；重建已验任务/原奖励，不冒称旧档原样恢复。
        import actor_experience_state
        from native_purchase_store import Offer
        from story_opening import REWARDS
        from story_skill_rewards import grant
        rules = dict(version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto')
        (self.fixture.root / 'offline_world_mob_rules.json').write_text(
            json.dumps(rules), encoding='utf8')
        self.role = self.fixture.create(6)
        self.select()
        self.load(10001)
        state = copy.deepcopy(self.store.state)
        state.story_opening.update(quest=17, bits=0, since=int(self.clock()), receipt=[])
        for qid in (1, 2, 3, 4):
            reward = REWARDS[qid]
            grant(state, qid, 6, 1)
            for good in reward['goods']:
                if good['career'] in (None, 6) and good['kind'] != 'skill':
                    offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                    self.store._offer(offer)
                    self.store._deliver(state, offer, 1)
            state.wallets['bound_silver'] += reward['silver']
            actor_experience_state.credit(state, self.session.role, reward['experience'])
            state.story_opening['receipt'].append(f"{'a' * 32}.{qid:064x}")
        self.store._commit(state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10001)
        self.session.world_mobs.clock = self.clock
        self.evidence.update(start_kind='reconstructed_public17_checkpoint',
            previous_fresh_prefix_replayed=False, checkpoint_experience=170, checkpoint_reward_silver=220)
        held, done = self.checkpoint('checkpoint_public17')
        self.assertEqual((held.quest_id, held.counters), (17, (0,) * 8))
        self.assertEqual(done, {31, 32, 1, 2, 3, 4})

    def commit_next(self, qid, following):
        from gm_online_level import xp_thresholds
        from story_opening import REWARDS
        reward = REWARDS.get(qid)
        previous = copy.deepcopy(self.store.state)
        self.submit(qid)
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']),
                         (following, 0))
        self.assertEqual(self.store.state.wallets['bound_silver'],
                         previous.wallets['bound_silver'] + (reward['silver'] if reward else 0))
        thresholds = xp_thresholds()
        def earned(value):
            return value['current'] + sum(thresholds[6, level] for level in range(1, value['level']))
        self.assertEqual(earned(self.store.state.actor_experience) - earned(previous.actor_experience),
                         reward['experience'] if reward else 0)
        if reward:
            for good in reward['goods']:
                if good['career'] not in (None, 6) or good['kind'] == 'skill':
                    continue
                old = [item for item in previous.items if item.template_id == good['id']]
                new = [item for item in self.store.state.items if item.template_id == good['id']]
                count = len if good['kind'] == 'equip' else lambda items: sum(item.count for item in items)
                self.assertEqual(count(new) - count(old), good['count'])
        self.submit(qid, -1)
        self.checkpoint('submitted_' + str(qid))
        print(json.dumps(dict(completed=qid, quest=following, bits=0, level=self.session.role['level']),
                         ensure_ascii=True), flush=True)

    def talk_target(self, qid, index, slot):
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.send(q.NPC_TALK_REQ,
            struct.pack('>IQi', qid, self.meet(slot), index))))

    def clear_public_targets(self, qid, required):
        from story_opening import school_counts
        mobs, skills = self.session.world_mobs, self.session.active[0]
        mobs.clock = self.clock
        self.assertTrue(mobs.active())
        if qid == 19:
            self.sample(294501, 308985)
        else:
            self.sample(*self.world.position[:2], self.world.position[3])
        for _ in range(3):
            mobs.poll_replies()
            self.ground_results()
        counts = {tid: 0 for tid in required}
        deaths, points = set(), set()
        casts = 0
        def record():
            for actor, mob in mobs.state['mobs'].items():
                if mob['template_id'] not in counts or mob['alive']:
                    continue
                token = f"{mobs.scene}:{actor}:{mob['generation']}"
                if token in deaths:
                    continue
                self.assertEqual(mob['hp'][0], 0)
                self.assertIn(token, mobs.state['deaths'])
                deaths.add(token)
                points.add(mob['point_id'])
                counts[mob['template_id']] += 1
            if qid == 19:
                self.assertEqual(self.store.state.story_opening['bits'],
                    min(2, counts[20101023]) * 9 + min(8, counts[20101024]))
            else:
                self.assertEqual(school_counts(qid, self.store.state.story_opening['bits']),
                    [min(counts[tid], total) for tid, total in required.items()])
        for tid, total in required.items():
            while counts[tid] < total:
                self.submit(qid, -1)
                candidates = [m for m in mobs.state['mobs'].values()
                              if m['template_id'] == tid and m['alive'] and m['actor'] in mobs.visible]
                if not candidates:
                    point = next(p for p in mobs.points.values()
                                 if p['template_id'] == tid and p['point_id'] not in points)
                    self.place(point['x'] - 40, point['y'], point['layer'])
                    for _ in range(3):
                        mobs.poll_replies()
                        self.ground_results()
                    candidates = [m for m in mobs.state['mobs'].values()
                                  if m['template_id'] == tid and m['alive'] and m['actor'] in mobs.visible]
                self.assertTrue(candidates, (qid, tid, counts, mobs.pending))
                mob = min(candidates, key=lambda m: m['point_id'])
                actor = mob['actor']
                x, y, z, layer = mob['physical_position']
                token = f"{mobs.scene}:{actor}:{mob['generation']}"
                for _ in range(360):
                    casts += 1
                    self.sample(x - 40, y, layer, physical_z=z)
                    mobs.poll_replies()
                    self.session.handle_request(0x172, combat_fixture.request(
                        ROOTS[6], 30000 + casts, actor, actor=self.role['actor_id']))
                    record()
                    for _ in range(14):
                        self.clock.now += .1
                        self.sample(x - 40, y, layer, physical_z=z)
                        mobs.accepted(skills.poll_replies())
                        record()
                        mobs.poll_replies()
                        self.ground_results()
                        record()
                    if token in deaths:
                        break
                self.assertIn(token, deaths, (qid, mob['point_id'], skills.entry_skills.last_result))
                self.session.world_experience.settle()
        self.assertEqual(self.session.world_experience.settle(), [])
        self.evidence['public_' + str(qid)] = dict(counts=counts, deaths=len(deaths), casts=casts)
        self.checkpoint('public_combat_' + str(qid))

    def return_jiuhua(self):
        dungeon = self.session.dungeon
        self.clock.now += 4
        dungeon.poll_replies()
        self.assertIsNotNone(dungeon.return_at)
        self.clock.now = max(self.clock.now, dungeon.return_at)
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10001)
        self.assertIsNone(self.store.state.travel['instance'])

    def continue_public17(self):
        story, dungeon = self.quick.story, self.session.dungeon
        self.submit(17, -1)
        for x, y, layer in ((291800, 307900, 0), (287904, 309970, 1)):
            self.sample(x, y, layer)
            story.poll()
            self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.sample(287904, 309970)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, story.poll()))
        self.commit_next(17, 18)
        self.talk_target(18, 1, 133)
        self.commit_next(18, 19)
        self.continue_public19()

    def continue_public19(self):
        story, dungeon = self.quick.story, self.session.dungeon
        self.clear_public_targets(19, {20101023: 2, 20101024: 8})
        self.assertEqual(self.store.state.story_opening['bits'], 26)
        self.commit_next(19, 20)
        self.talk_target(20, 4, 134)
        self.commit_next(20, 6)
        self.commit_next(6, 7)
        self.sample(303400, 298700)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        self.load(10043)
        self.sample(303788, 298754, 1)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.sample(303788, 298754)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.evidence['cottage'] = self.clear_encounter([], 1, 2)
        self.return_jiuhua()
        self.commit_next(7, 21)
        self.sample(303768, 292887)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, story.poll()))
        self.commit_next(21, 22)
        self.talk_target(22, 0, 212)
        self.commit_next(22, 8)
        self.commit_next(8, 9)
        self.sample(295200, 275700)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        self.load(10044)
        self.evidence['mountain_temple'] = self.clear_encounter([], 0, 1)
        self.sample(292121, 266786, 1)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.sample(292121, 266786)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 2)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x4e2f, struct.pack('>i', 0))))
        self.load(10001)
        self.commit_next(9, 10)
        self.meet(137)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        self.load(10045)
        self.assertEqual(dungeon.rows, [])
        self.meet(211)
        dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.return_jiuhua()
        self.commit_next(10, 25198)

    def finish_shaolin_return(self):
        from story_opening import JIUHUA
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']),
                         (25198, 0))
        self.submit(10, -1)
        self.submit(25198, -1)
        self.checkpoint('quest10_submitted_shaolin_return_children_pending')
        self.assertIn(0x3fd, map(fixture.op, self.quick.story.poll()))
        self.load(10034)
        for qid, x, y, following in ((25198, 64493, 76654, 25199),
                                     (25199, 64343, 95816, 26)):
            self.sample(x, y, 1)
            self.quick.story.poll()
            self.assertEqual(self.store.state.story_opening['bits'], 0)
            self.submit(qid, -1)
            self.sample(x, y)
            self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.quick.story.poll()))
            self.commit_next(qid, following)
        self.commit_next(26, 25200)
        self.submit(25200, -1)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'world_experience'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.submit(26, -1)
        self.submit(25200, -1)
        held, done = self.checkpoint('cold_login_after_shaolin_return_stop_25200')
        self.assertEqual((held.quest_id, held.counters), (25200, (0,) * 8))
        self.assertEqual(done, {*JIUHUA, 25198, 25199, 26})
        self.evidence.update(final_map=self.world.map_id,
            final_quest=held.quest_id, final_bits=self.store.state.story_opening['bits'],
            final_silver=self.store.state.wallets['bound_silver'],
            final_experience=self.store.state.actor_experience,
            final_receipt_count=len(self.store.state.story_opening['receipt']),
            samples_received=self.samples, height_results_received=self.height_results,
            same_role_cold_session=True)
        print(json.dumps(self.evidence, ensure_ascii=True), flush=True)

    def test_public17_checkpoint_to_shaolin_return(self):
        self.public17_checkpoint()
        self.continue_public17()
        self.finish_shaolin_return()

    def shaolin25200_checkpoint(self):
        # 按已验奖励及阅历重建25200；不读取旧归档，也不重放公共56敌。
        import actor_experience_state
        from native_purchase_store import Offer
        from story_opening import JIUHUA, PAID, REWARDS, SCHOOLS
        from story_skill_rewards import grant
        rules = dict(version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto')
        (self.fixture.root / 'offline_world_mob_rules.json').write_text(
            json.dumps(rules), encoding='utf8')
        self.role = self.fixture.create(6)
        self.select()
        self.load(10001)
        state = copy.deepcopy(self.store.state)
        state.story_opening.update(quest=25200, bits=0, since=int(self.clock()), receipt=[])
        for qid in JIUHUA:
            if qid not in REWARDS:
                continue
            reward = REWARDS[qid]
            grant(state, qid, 6, 1)
            for good in reward['goods']:
                if good['career'] in (None, 6) and good['kind'] != 'skill':
                    offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                    self.store._offer(offer)
                    self.store._deliver(state, offer, 1)
            state.wallets['bound_silver'] += reward['silver']
            actor_experience_state.credit(state, self.session.role, reward['experience'])
            if qid in PAID:
                state.story_opening['receipt'].append(f"{'a' * 32}.{qid:064x}")
        actor_experience_state.credit(state, self.session.role, 128)
        self.store._commit(state)
        school = SCHOOLS[6]
        self.session.travel.story_transfer(school['transfer'], school['destination'])
        self.load(10034)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (1, 828))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1000940)
        self.assertEqual(len(self.store.state.story_opening['receipt']), 9)
        held, done = self.checkpoint('reconstructed_shaolin25200')
        self.assertEqual((held.quest_id, held.counters), (25200, (0,) * 8))
        self.assertEqual(done, {*JIUHUA, 25198, 25199, 26})
        self.evidence.update(start_kind='reconstructed_shaolin25200_checkpoint',
            public56_prefix_replayed=False, checkpoint_experience=828, checkpoint_reward_silver=940)

    def finish_dialogue(self, event, *, physical_z=1000):
        packets = []
        x, y, _, layer = self.world.position
        while event.lines:
            self.clock.now = max(self.clock.now, event.next_line)
            self.sample(x, y, layer, physical_z=physical_z)
            packets.extend(self.session.dungeon.poll_replies())
        self.clock.now = max(self.clock.now, event.next_line)
        self.sample(x, y, layer, physical_z=physical_z)
        return packets + self.session.dungeon.poll_replies()

    def test_shaolin25200_checkpoint_through_pond_and_temple_to_training(self):
        import entity_protocol as wire
        from story_opening import story_path
        from story_places import TOURS
        self.shaolin25200_checkpoint()
        story, dungeon = self.quick.story, self.session.dungeon
        self.submit(25200, -1)
        self.talk_target(25200, 0, 8)
        self.commit_next(25200, 25201)
        self.clear_public_targets(25201, {20130018: 20, 20130019: 2})
        self.commit_next(25201, 25202)
        for qid, index, slot, following in ((25202, 3, 42, 25203),
                (25203, 4, 43, 25204), (25204, 5, 42, 25205)):
            self.talk_target(qid, index, slot)
            self.commit_next(qid, following)
        guide = self.meet(4)
        self.assertFalse(story.poll())
        self.send(0x151a, struct.pack('>QiI', guide + 1, 2013002703, 0))
        self.assertIsNone(self.store.state.travel['pending'])
        entered = self.send(0x151a, struct.pack('>QiI', guide, 2013002703, 0))
        self.assertIn(0x3fd, map(fixture.op, entered))
        token = self.store.state.travel['pending']['token']
        self.send(0x151a, struct.pack('>QiI', guide, 2013002703, 0))
        self.assertEqual(self.store.state.travel['pending']['token'], token)
        self.load(13834)
        tour = TOURS[13834]
        started = dungeon.reference_run_started
        self.clock.now = started + tour.duration - .01
        self.assertFalse(dungeon.poll_replies())
        self.submit(25205, -1)
        self.clock.now = started + tour.duration
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.load(10034)
        self.commit_next(25205, 25206)
        self.sample(105361, 140279, 1)
        story.poll()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.submit(25206, -1)
        self.sample(105361, 140279)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, story.poll()))
        self.commit_next(25206, 25070)
        self.commit_next(25070, 25210)

        self.sample(105361, 140279)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        self.load(13809)
        pond = dungeon.school_event
        self.assertEqual(pond.step, 0)
        self.submit(25210, -1)
        self.meet(6)
        self.assertIn(0x138d, map(fixture.op, dungeon.poll_replies()))
        self.assertEqual(pond.step, 1)
        self.finish_dialogue(pond)
        for step in (1, 2):
            obj = pond.objects[step]
            x, y, z = obj.position
            self.sample(x, y, obj.layer, physical_z=z)
            dungeon.poll_replies()
            entity = pond.entity
            self.assertEqual(entity.instance, obj.instance)
            body = struct.pack('>iQQ', 1, entity.actor, self.role['actor_id'])
            self.sample(x + obj.radius + 1, y, obj.layer, physical_z=z)
            self.assertNotIn(0x15f, map(fixture.op, self.send(wire.ACTIVATE_REQ, body)))
            self.assertIsNone(pond.finish_at)
            self.sample(x, y, obj.layer, physical_z=z)
            self.assertIn(0x15f, map(fixture.op, self.send(wire.ACTIVATE_REQ, body)))
            self.assertFalse(self.send(wire.ACTIVATE_REQ, body))
            finish = pond.finish_at
            self.clock.now = finish - .01
            self.sample(x, y, obj.layer, physical_z=z)
            self.assertFalse(dungeon.poll_replies())
            self.assertEqual(pond.step, step)
            self.clock.now = finish
            self.sample(x, y, obj.layer, physical_z=z)
            collected = dungeon.poll_replies()
            self.assertIn(wire.ACTIVATE_NOTIFY, map(fixture.op, collected))
            self.assertEqual(pond.step, step + 1)
            self.send(wire.ACTIVATE_REQ, body)
            self.assertEqual(pond.step, step + 1)
        self.finish_dialogue(pond, physical_z=51999)
        self.meet(6)
        dungeon.poll_replies()
        self.assertEqual(pond.step, 3)
        self.assertIn(0x3fd, map(fixture.op, self.finish_dialogue(pond)))
        self.assertEqual(pond.step, 4)
        self.load(10034)
        self.commit_next(25210, 25211)
        self.talk_target(25211, 1, 5)
        self.commit_next(25211, 25071)
        self.commit_next(25071, 25072)

        self.sample(105397, 148658)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        self.load(13810)
        temple = dungeon.school_event
        self.sample(105401, 152112)
        self.assertFalse(dungeon.poll_replies())
        self.submit(25072, -1)
        monk = self.meet(7)
        self.assertIn(0x138d, map(fixture.op, dungeon.poll_replies()))
        spoken = self.finish_dialogue(temple)
        self.assertIn(temple.cue(651880, monk), spoken)
        self.assertEqual(temple.step, 1)
        for x, y, layer in ((105710, 151358, 0), (105401, 152112, 1), (105701, 152112, 0)):
            self.sample(x, y, layer)
            self.assertFalse(dungeon.poll_replies())
            self.assertEqual(temple.step, 1)
        self.sample(105700, 152112)
        self.assertIn(temple.cue(651826), dungeon.poll_replies())
        self.assertEqual(temple.step, 1)
        self.assertIn(temple.cue(651829), self.finish_dialogue(temple))
        self.assertEqual(temple.step, 2)
        self.place(106010, 151358)
        self.assertTrue({self.world.points[str(slot)]['actor'] for slot in (7, 8, 9)} <= self.world.visible)
        for x, y, layer in ((105401, 152112, 0), (105710, 151358, 1), (106010, 151358, 0)):
            self.sample(x, y, layer)
            self.assertFalse(dungeon.poll_replies())
            self.assertEqual(temple.step, 2)
        self.sample(106009, 151358)
        self.assertIn(temple.cue(652011), dungeon.poll_replies())
        self.assertEqual(temple.step, 2)
        self.submit(25072, -1)
        greeted = self.finish_dialogue(temple)
        self.assertIn(temple.cue(651670, self.world.points['8']['actor']), greeted)
        self.assertIn(temple.cue(651898), greeted)
        self.assertEqual((self.world.points['8']['x'], self.world.points['8']['y']), (105689, 150716))
        self.assertEqual(temple.step, 3)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10034)
        self.commit_next(25072, 25212)
        for qid, index, following in ((25212, 0, 25213), (25213, 1, 25214)):
            self.talk_target(qid, index, 59)
            self.commit_next(qid, following)
        since = self.store.state.story_opening['since']
        self.clock.now = since + 24
        story.poll()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.submit(25214, -1)
        self.clock.now = since + 25
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, story.poll()))
        self.commit_next(25214, 25073)
        self.commit_next(25073, 25196)
        self.submit(25196, -1)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'world_experience'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.submit(25072, -1)
        self.submit(25196, -1)
        held, done = self.checkpoint('cold_login_after_temple_stop_training25196')
        path = story_path(25196)
        self.assertEqual((held.quest_id, held.counters), (25196, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25196)]))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001276)
        self.assertEqual(len(self.store.state.story_opening['receipt']), 13)
        self.evidence.update(final_map=self.world.map_id, final_quest=held.quest_id, final_bits=0,
            final_silver=self.store.state.wallets['bound_silver'], final_experience=self.store.state.actor_experience,
            final_receipt_count=len(self.store.state.story_opening['receipt']), same_role_cold_session=True,
            tour_seconds=tour.duration, pond_step=4, temple_step=3, wait_seconds=25)
        print(json.dumps(self.evidence, ensure_ascii=True), flush=True)

    def shaolin25196_checkpoint(self):
        import actor_experience_state
        from native_purchase_store import Offer
        from native_role_store import save_roles
        from story_opening import REWARDS, story_path
        # 复用原奖励重建helper；只补已验四父奖励，不重放22敌、巡游或对白。
        self.shaolin25200_checkpoint()
        state = copy.deepcopy(self.store.state)
        for qid in (25070, 25071, 25072, 25073):
            reward = REWARDS[qid]
            for good in reward['goods']:
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                self.store._offer(offer)
                self.store._deliver(state, offer, 1)
            state.wallets['bound_silver'] += reward['silver']
            state.story_opening['receipt'].append(f"{'a' * 32}.{qid:064x}")
        actor_experience_state.credit(state, self.session.role,
            sum(REWARDS[qid]['experience'] for qid in (25070, 25071, 25072, 25073)))
        state.story_opening.update(quest=25196, bits=0, since=int(self.clock()))
        self.store._commit(state)
        self.role = next(role for role in self.session.roles.roles if role['actor_id'] == self.role['actor_id'])
        self.role['level'] = state.actor_experience['level']
        save_roles(self.session.roles.store, self.session.roles.roles)
        before = self.assets()
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        self.assertEqual(self.assets(), before)
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (2, 312))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001276)
        self.assertEqual(len(self.store.state.story_opening['receipt']), 13)
        self.evidence.update(stages=[], start_kind='reconstructed_shaolin25196_checkpoint',
            previous_school22_prefix_replayed=False, checkpoint_experience=dict(self.store.state.actor_experience),
            checkpoint_reward_silver=1276)
        held, done = self.checkpoint('reconstructed_shaolin25196')
        path = story_path(25196)
        self.assertEqual((held.quest_id, held.counters), (25196, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25196)]))

    def test_shaolin25196_checkpoint_clears_luohan_parent25074_and_relogin(self):
        from native_dungeon_units import rows as combat_units, target
        from story_opening import story_path
        self.shaolin25196_checkpoint()
        story, dungeon = self.quick.story, self.session.dungeon
        self.submit(25196, -1)
        self.sample(101788, 167588)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        self.load(13811)
        event = dungeon.school_event
        self.assertEqual([r['template_id'] for r in dungeon.rows], [20130068] * 24 + [20130260] * 8)
        self.place(101257, 169110)
        self.assertTrue({self.world.points[str(slot)]['actor'] for slot in range(25, 38)} <= self.world.visible)
        for x, layer in ((101557, 0), (101257, 1)):
            self.sample(x, 169110, layer)
            dungeon.poll_replies()
            self.assertEqual((event.step, event.next_line), (0, 0))
        self.sample(101556, 169110)
        opened = dungeon.poll_replies() + self.finish_dialogue(event)
        self.assertIn(event.cue(656380), opened)
        self.assertEqual(event.step, 1)
        skills = self.session.active[0]
        killed = set()
        targets = {actor_id(dungeon.instance, row['boss_id']) for row in dungeon.rows}
        casts = 0
        demonstrations = 0

        def record(packets):
            for packet in packets:
                if fixture.op(packet) != 0x533:
                    continue
                actor = struct.unpack_from('>Q', packet, 16)[0]
                self.assertIn(actor, targets)
                self.assertNotIn(actor, killed)
                self.assertEqual(target(dungeon, actor)['hp'][0], 0)
                killed.add(actor)
            self.assertEqual(set(dungeon.context['dead']), killed)
            self.assertEqual(len(dungeon.context['dead']), len(killed))
            for actor, node in combat_units(dungeon):
                self.assertEqual(dungeon.context['hp'][str(actor)], list(node['hp']))

        for index, row in enumerate(dungeon.rows):
            if index == 12:
                self.assertEqual(event.step, 13)
                self.clock.now += 4
                self.sample(101257, 169110)
                taught = dungeon.poll_replies() + self.finish_dialogue(event)
                self.assertIn(event.cue(657235), taught)
                self.assertIn(skills.learn_packet, taught)
                self.assertEqual(event.step, 14)
                self.assertGreaterEqual(self.store.state.powers[4][0], 500)
                self.checkpoint('first12_defeated_original_lesson_finished')
            point = row['position']
            self.place(point['x'] - 40, point['y'], point['layer'], battle=True)
            boss = dungeon.boss
            self.assertIsNotNone(boss, (index, dungeon.index, dungeon.pending_height))
            self.assertEqual(boss['row']['boss_id'], row['boss_id'])
            self.assertGreater(boss['hp'][0], 0)
            actor = boss['actor']
            if index == 12:
                before = self.store.state.powers[4][0]
                raw = combat_fixture.request(11013500, 60000, actor, actor=self.role['actor_id'])
                record(self.session.handle_request(0x172, raw))
                self.assertTrue(skills.entry_skills.last_result['accepted'], skills.entry_skills.last_result)
                self.assertEqual(self.store.state.powers[4][0], before - 500)
                demonstrations += 1
                repeated = self.assets()
                record(self.session.handle_request(0x172, raw))
                self.assertEqual(self.assets(), repeated)
                self.assertEqual(self.store.state.powers[4][0], before - 500)
                self.assertEqual(event.step, 15)
                for _ in range(70):
                    self.clock.now += .1
                    physical, _ = position(boss, self.clock())
                    self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                    record(dungeon.accepted(skills.poll_replies()))
                self.assertLess(boss['hp'][0], boss['hp'][1])
            for _ in range(150):
                if boss['hp'][0] == 0:
                    break
                casts += 1
                physical, _ = position(boss, self.clock())
                self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                record(self.session.handle_request(0x172, combat_fixture.request(
                    ROOTS[6], 61000 + casts, actor, actor=self.role['actor_id'])))
                for _ in range(14):
                    self.clock.now += .1
                    physical, _ = position(boss, self.clock())
                    self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                    record(dungeon.accepted(skills.poll_replies()))
            self.assertEqual(boss['hp'][0], 0, (index, skills.entry_skills.last_result))
            self.assertIn(actor, killed)
            self.assertEqual(event.step, index + 2 if index < 12 else 14 + 2 * (index - 11) + 1)
            self.submit(25196, -1)
        self.assertEqual((len(killed), event.step), (32, 55))
        self.checkpoint('all32_naturally_defeated_demonstration_done_thanks_pending')
        self.clock.now += 4
        self.sample(101257, 169110)
        dungeon.poll_replies()
        self.meet(25)
        thanked = dungeon.poll_replies() + self.finish_dialogue(event)
        self.assertIn(event.cue(657635), thanked)
        self.assertEqual(event.step, 56)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10034)
        self.commit_next(25196, 25197)
        self.assertEqual(self.store.state.story_opening['skill_grants']['25196']['skills'], [11013500])
        self.sample(105358, 176595, 1)
        story.poll()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.submit(25197, -1)
        self.sample(105358, 176595)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, story.poll()))
        self.commit_next(25197, 25074)
        self.commit_next(25074, 25215)
        self.assertEqual(self.store.state.story_opening['skill_grants']['25074']['skills'], [1101700])
        self.submit(25215, -1)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.submit(25074, -1)
        self.submit(25215, -1)
        held, done = self.checkpoint('cold_login_after_luohan_parent25074_stop_25215')
        path = story_path(25215)
        self.assertEqual((held.quest_id, held.counters), (25215, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25215)]))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001360)
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (2, 433))
        self.assertEqual(len(self.store.state.story_opening['receipt']), 14)
        self.evidence.update(final_map=self.world.map_id, final_quest=held.quest_id, final_bits=0,
            final_experience=self.store.state.actor_experience, final_silver=self.store.state.wallets['bound_silver'],
            final_receipt_count=len(self.store.state.story_opening['receipt']), same_role_cold_session=True,
            luohan_defeated=len(killed), basic_cast_inputs=casts, xp_cast_inputs=demonstrations,
            player_powers=self.store.state.powers, samples_received=self.samples, height_results_received=self.height_results)
        print(json.dumps(self.evidence, ensure_ascii=True), flush=True)

    def shaolin25215_checkpoint(self):
        import actor_experience_state
        from native_purchase_store import Offer
        from story_opening import REWARDS, story_path
        from story_skill_rewards import grant
        # 重建第四批已验停点及原奖励、技能、实际血蓝；不重放小罗汉阵32敌。
        self.shaolin25196_checkpoint()
        state = copy.deepcopy(self.store.state)
        for qid in (25196, 25074):
            reward = REWARDS[qid]
            grant(state, qid, 6, self.session.role['level'])
            for good in reward['goods']:
                if good['kind'] == 'skill':
                    continue
                offer = Offer(f'story.{qid}', good['id'], good['count'], 'points', 0, int(good['bound']))
                self.store._offer(offer)
                self.store._deliver(state, offer, 1)
            state.wallets['bound_silver'] += reward['silver']
            actor_experience_state.credit(state, self.session.role, reward['experience'])
        state.story_opening['receipt'].append(f"{'a' * 32}.{25074:064x}")
        state.story_opening.update(quest=25215, bits=0, since=int(self.clock()))
        self.assertEqual((state.powers[0][1], state.powers[1][1], state.powers[4][1]), (487, 520, 1000))
        state.powers[0], state.powers[1], state.powers[4] = (443, 487), (520, 520), (0, 1000)
        self.store._commit(state)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (2, 433))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001360)
        self.assertEqual(len(self.store.state.story_opening['receipt']), 14)
        self.assertTrue({11013500, 1101700} <= set(self.session.profile['skills']))
        self.evidence.update(stages=[], start_kind='reconstructed_shaolin25215_checkpoint',
            previous_luohan32_prefix_replayed=False, checkpoint_experience=dict(self.store.state.actor_experience),
            checkpoint_reward_silver=1360, checkpoint_powers=copy.deepcopy(self.store.state.powers))
        held, done = self.checkpoint('reconstructed_shaolin25215')
        path = story_path(25215)
        self.assertEqual((held.quest_id, held.counters), (25215, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25215)]))

    def test_shaolin25215_checkpoint_completes_three_venerables_parent25075_and_relogin(self):
        from native_buff_protocol import build_buff_add, build_buff_remove
        from story_opening import story_path
        self.shaolin25215_checkpoint()
        original_powers = copy.deepcopy(self.store.state.powers)
        medicine = sum(item.count for item in self.store.state.items
            if item.template_id == 2002013 and item.flags == 1)
        for qid, index, slot in ((25215, 0, 60), (25216, 1, 61)):
            self.submit(qid, -1)
            self.submit(25075, -1)
            actor = self.meet(slot)
            point = self.world.points[str(slot)]
            saved = self.store.path.read_bytes()
            for request_index, x, layer in ((index + 1, point['x'], point['layer']),
                    (index, point['x'], point['layer'] + 1),
                    (index, point['x'] + 10000, point['layer'])):
                self.sample(x, point['y'], layer)
                rejected = self.send(q.NPC_TALK_REQ, struct.pack('>IQi', qid, actor, request_index))
                self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, rejected))
                self.assertEqual(self.store.path.read_bytes(), saved)
            self.sample(point['x'], point['y'], point['layer'])
            request = struct.pack('>IQi', qid, actor, index)
            self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.send(q.NPC_TALK_REQ, request)))
            self.assertEqual(self.store.state.story_opening['bits'], 1)
            saved = self.store.path.read_bytes()
            self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, self.send(q.NPC_TALK_REQ, request)))
            self.assertEqual(self.store.path.read_bytes(), saved)
            if qid == 25215:
                self.commit_next(qid, 25216)
            else:
                self.clock.now = float(int(self.clock()) + 1)
                committed = self.submit(qid)
                self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']),
                    (25075, 0))
                self.submit(qid, -1)
        story = self.quick.story
        _, stage, buff, serial, until = story.bridge_effect
        self.assertEqual((stage, buff, until - self.clock()), (25075, 18072, 5))
        self.assertIn(build_buff_add(self.store.actor, buff, self.store.actor, serial, 5000), committed)
        self.checkpoint('both_formal_talks_complete_original_five_second_bridge_effect')
        saved = copy.deepcopy(self.store.state)
        self.clock.now += 2
        self.session.close()
        self.fresh()
        self.select()
        resumed = self.load(10034) + self.quick.story.poll()
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        story = self.quick.story
        _, stage, buff, serial, restored_until = story.bridge_effect
        self.assertEqual((stage, buff, restored_until), (25075, 18072, until))
        self.assertIn(build_buff_add(self.store.actor, buff, self.store.actor, serial, 3000), resumed)
        self.assertFalse(story.poll())
        self.commit_next(25075, 25220)
        self.assertEqual(sum(item.count for item in self.store.state.items
            if item.template_id == 2002013 and item.flags == 1), medicine + 5)
        self.assertEqual(self.store.state.powers, original_powers)
        self.clock.now = until - .001
        self.assertFalse(story.poll())
        self.clock.now = until
        self.assertIn(build_buff_remove(self.store.actor, buff, serial), story.poll())
        self.assertIsNone(story.bridge_effect)
        self.submit(25220, -1)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
        self.assertIsNone(self.quick.story.bridge_effect)
        self.submit(25075, -1)
        self.submit(25220, -1)
        held, done = self.checkpoint('cold_login_after_parent25075_stop_25220')
        path = story_path(25220)
        self.assertEqual((held.quest_id, held.counters), (25220, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25220)]))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001444)
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (2, 554))
        self.assertEqual(len(self.store.state.story_opening['receipt']), 15)
        self.evidence.update(final_map=self.world.map_id, final_quest=held.quest_id, final_bits=0,
            final_experience=self.store.state.actor_experience, final_silver=self.store.state.wallets['bound_silver'],
            final_receipt_count=len(self.store.state.story_opening['receipt']), same_role_cold_session=True,
            enemies_defeated=0, basic_cast_inputs=0, player_deaths=0, medicine_reward=5,
            bridge_buff=18072, bridge_original_ms=5000, bridge_relogin_remaining_ms=3000,
            player_powers=self.store.state.powers, samples_received=self.samples, height_results_received=self.height_results)
        print(json.dumps(self.evidence, ensure_ascii=True), flush=True)

    def shaolin25220_checkpoint(self):
        import actor_experience_state
        from native_purchase_store import Offer
        from story_opening import REWARDS, story_path
        # 按第五批已验原奖励重建25220；不重播三尊交谈或任何旧战斗。
        self.shaolin25215_checkpoint()
        state = copy.deepcopy(self.store.state)
        reward = REWARDS[25075]
        for good in reward['goods']:
            offer = Offer('story.25075', good['id'], good['count'], 'points', 0, int(good['bound']))
            self.store._offer(offer)
            self.store._deliver(state, offer, 1)
        state.wallets['bound_silver'] += reward['silver']
        actor_experience_state.credit(state, self.session.role, reward['experience'])
        state.story_opening['receipt'].append(f"{'a' * 32}.{25075:064x}")
        state.story_opening.update(quest=25220, bits=0, since=int(self.clock()))
        self.store._commit(state)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (2, 554))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001444)
        self.assertEqual(len(self.store.state.story_opening['receipt']), 15)
        self.evidence.update(stages=[], start_kind='reconstructed_shaolin25220_checkpoint',
            previous_three_venerables_prefix_replayed=False,
            checkpoint_experience=dict(self.store.state.actor_experience), checkpoint_reward_silver=1444,
            checkpoint_powers=copy.deepcopy(self.store.state.powers))
        held, done = self.checkpoint('reconstructed_shaolin25220')
        path = story_path(25220)
        self.assertEqual((held.quest_id, held.counters), (25220, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25220)]))

    def test_shaolin25220_checkpoint_completes_chan_cave_parent25076_and_relogin(self):
        from npc_protocol import build_npc_function_response
        from story_opening import story_path
        self.shaolin25220_checkpoint()
        self.submit(25220, -1)
        self.submit(25076, -1)
        self.sample(118715, 220467)
        self.assertIn(0x3fd, map(fixture.op, self.quick.story.poll()))
        self.load(13812)
        dungeon = self.session.dungeon
        event = dungeon.school_event
        self.assertEqual(event.step, 0)
        self.place(121749, 224031, battle=True)
        self.assertIn(self.world.points['2']['actor'], self.world.visible)
        self.assertEqual((event.step, event.next_line), (0, 0))
        self.sample(121449, 224031, 1)
        dungeon.poll_replies()
        self.assertEqual((event.step, event.next_line), (0, 0))
        self.sample(121748, 224031)
        found = dungeon.poll_replies() + self.finish_dialogue(event)
        self.assertIn(event.cue(657140), found)
        self.assertEqual(event.step, 1)
        self.sample(122520, 225757, 1)
        dungeon.poll_replies()
        self.assertEqual((event.step, event.next_line), (1, 0))
        self.sample(122520, 225757)
        invited = dungeon.poll_replies() + self.finish_dialogue(event)
        monk = self.world.points['2']['actor']
        self.assertIn(event.cue(656873, monk), invited)
        self.assertEqual(event.step, 2)
        self.clock.now += 65
        self.sample(122520, 225757)
        dungeon.poll_replies()
        self.assertEqual((event.step, event.next_line), (2, 0))
        self.assertIsNone(self.quick.story.meditation)
        self.meet(2)
        early = self.send(0x151a, struct.pack('>QiI', monk, 2013004907, 0))
        self.assertIn(build_npc_function_response(monk, 2013004907, error=-1), early)
        skills = self.session.active[0]
        entry = skills.entry_skills
        sit_inputs = 0

        def sit():
            nonlocal sit_inputs
            sit_inputs += 1
            self.sample(122520, 225757)
            self.session.handle_request(0x172, combat_fixture.request(
                2104001, 7200 + sit_inputs, 0, actor=self.role['actor_id']))
            self.assertTrue(entry.last_result['accepted'], entry.last_result)

        sit()
        interrupted_start = self.clock()
        self.assertIn(event.cue(657095), dungeon.poll_replies())
        self.clock.now = interrupted_start + 59
        self.sample(122520, 225757, 1)
        interrupted = dungeon.poll_replies()
        self.assertIn(event.cue(657098), interrupted)
        self.assertEqual((event.step, event.next_line), (2, 0))
        self.assertFalse(event.lines)
        self.assertIsNone(self.quick.story.meditation)
        self.sample(122520, 225757)
        sit()
        self.assertNotIn('1102', entry.state['buffs'].get(str(entry.actor), {}))
        self.clock.now += 2
        sit()
        seated_start = self.clock()
        meditated = dungeon.poll_replies()
        while event.lines and event.next_line <= seated_start + 59.999:
            self.clock.now = event.next_line
            self.sample(122520, 225757)
            meditated += dungeon.poll_replies()
        self.clock.now = seated_start + 59.999
        self.sample(122520, 225757)
        meditated += dungeon.poll_replies()
        self.assertEqual(event.step, 2)
        self.assertFalse(event.seated_minute)
        self.submit(25220, -1)
        meditated += self.finish_dialogue(event)
        self.assertIn(event.cue(657056, monk), meditated)
        self.assertTrue(event.seated_minute)
        self.assertEqual(event.step, 3)
        seated_elapsed = self.clock() - seated_start
        self.assertAlmostEqual(seated_elapsed, 70.958, places=4)
        self.checkpoint('formal_meditation_interrupted59_then_original_full_lesson_completed')

        def cold_reenter(step):
            saved = copy.deepcopy(self.store.state)
            self.session.close()
            self.fresh()
            self.select()
            self.load(10034)
            self.assertIsNone(self.store.state.travel['instance'])
            for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
                self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
            self.submit(25220, -1)
            self.sample(118715, 220467)
            self.assertIn(0x3fd, map(fixture.op, self.quick.story.poll()))
            self.load(13812)
            current = self.session.dungeon.school_event
            self.assertEqual(current.step, step)
            return self.session.dungeon, current

        dungeon, event = cold_reenter(3)
        monk = self.meet(2)
        answer = struct.pack('>QiI', monk, 2013004907, 0)
        saved = self.store.path.read_bytes()
        point = self.world.points['2']
        self.sample(point['x'], point['y'], point['layer'] + 1)
        self.assertIn(build_npc_function_response(monk, 2013004907, error=-1), self.send(0x151a, answer))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.sample(point['x'], point['y'], point['layer'])
        self.assertIn(build_npc_function_response(monk, 2013004906, error=0),
            self.send(0x151a, struct.pack('>QiI', monk, 2013004906, 0)))
        self.assertEqual(event.step, 3)
        self.assertIn(build_npc_function_response(monk, 2013004907, error=0), self.send(0x151a, answer))
        self.assertEqual(event.step, 4)
        self.assertIn(build_npc_function_response(monk, 2013004907, error=-1), self.send(0x151a, answer))
        self.checkpoint('original_answer_function_done_closing_pending')
        dungeon, event = cold_reenter(4)
        self.meet(2)
        farewell = dungeon.poll_replies() + self.finish_dialogue(event)
        self.assertIn(event.cue(657123), farewell)
        self.assertEqual((event.step, dungeon.context['phase']), (5, 'complete'))
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10034)
        self.commit_next(25220, 25076)
        self.commit_next(25076, 25225)
        self.assertTrue(any(item.template_id == 7006002 and item.flags == 1 for item in self.store.state.items))
        self.submit(25225, -1)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
        self.assertTrue({11013500, 1101700} <= set(self.session.profile['skills']))
        self.submit(25076, -1)
        self.submit(25225, -1)
        held, done = self.checkpoint('cold_login_after_chan_cave_parent25076_stop_25225')
        path = story_path(25225)
        self.assertEqual((held.quest_id, held.counters), (25225, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25225)]))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001528)
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (2, 675))
        self.assertEqual(len(self.store.state.story_opening['receipt']), 16)
        self.evidence.update(final_map=self.world.map_id, final_quest=held.quest_id, final_bits=0,
            final_experience=self.store.state.actor_experience, final_silver=self.store.state.wallets['bound_silver'],
            final_receipt_count=len(self.store.state.story_opening['receipt']), same_role_cold_session=True,
            enemies_defeated=0, basic_cast_inputs=0, player_deaths=0, meditation_toggle_inputs=sit_inputs,
            original_meditation_seconds=60, completed_lesson_seconds=round(seated_elapsed, 3),
            cold_reentries=[3, 4], player_powers=self.store.state.powers,
            samples_received=self.samples, height_results_received=self.height_results)
        print(json.dumps(self.evidence, ensure_ascii=True), flush=True)

    def shaolin25225_checkpoint(self):
        import actor_experience_state
        from native_purchase_store import Offer
        from story_opening import REWARDS, story_path
        # 重建第六批已验25225及原佛洞父奖励；不重播打坐、问答或旧战斗。
        self.shaolin25220_checkpoint()
        state = copy.deepcopy(self.store.state)
        reward = REWARDS[25076]
        for good in reward['goods']:
            offer = Offer('story.25076', good['id'], good['count'], 'points', 0, int(good['bound']))
            self.store._offer(offer)
            self.store._deliver(state, offer, 1)
        state.wallets['bound_silver'] += reward['silver']
        actor_experience_state.credit(state, self.session.role, reward['experience'])
        state.story_opening['receipt'].append(f"{'a' * 32}.{25076:064x}")
        state.story_opening.update(quest=25225, bits=0, since=int(self.clock()))
        self.store._commit(state)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (2, 675))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001528)
        self.assertEqual(len(self.store.state.story_opening['receipt']), 16)
        self.assertEqual(self.store.state.powers, {0: (443, 487), 1: (520, 520), 4: (0, 1000)})
        self.evidence.update(stages=[], start_kind='reconstructed_shaolin25225_checkpoint',
            previous_chan_cave_prefix_replayed=False,
            checkpoint_experience=dict(self.store.state.actor_experience), checkpoint_reward_silver=1528,
            checkpoint_powers=copy.deepcopy(self.store.state.powers))
        held, done = self.checkpoint('reconstructed_shaolin25225')
        path = story_path(25225)
        self.assertEqual((held.quest_id, held.counters), (25225, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25225)]))

    def test_shaolin25225_checkpoint_collects_ginkgo_parent25077_and_relogin(self):
        import entity_protocol as wire
        from story_opening import story_path
        self.shaolin25225_checkpoint()
        original_powers = copy.deepcopy(self.store.state.powers)
        self.submit(25225, -1)
        self.submit(25077, -1)
        self.talk_target(25225, 0, 62)
        self.commit_next(25225, 25226)
        self.submit(25226, -1)
        self.sample(163800, 225961, physical_z=65508)
        entered = self.quick.story.poll()
        self.assertEqual(list(map(fixture.op, entered)).count(wire.ENTER), 9)
        gathering = self.quick.story.gathering
        self.assertEqual((gathering.skill, gathering.duration_ms, gathering.refresh_seconds), (900202, 1000, 8))
        leaves = {obj.instance: obj for obj in gathering.points.values()}
        self.assertEqual(set(leaves), {40009, 40010, 40011, 40012, 40013, 40014, 40015, 40058, 40060})
        leaf = leaves[40009]
        activations = 0

        def pick(obj):
            nonlocal activations
            activations += 1
            return self.send(wire.ACTIVATE_REQ, struct.pack('>iQQ', 1, obj.actor, self.role['actor_id']))

        saved = self.store.path.read_bytes()
        for x, layer, z in ((leaf.x + 201, leaf.layer, leaf.z),
                (leaf.x, leaf.layer + 1, leaf.z), (leaf.x, leaf.layer, leaf.z + 201)):
            self.sample(x, leaf.y, layer, physical_z=z)
            self.assertIn(wire.build_activate_notify(leaf.actor, self.store.actor, -1), pick(leaf))
            self.assertIsNone(gathering.collecting)
            self.assertEqual(self.store.path.read_bytes(), saved)
        self.sample(leaf.x + 200, leaf.y, leaf.layer, physical_z=leaf.z)
        self.assertIn(wire.build_collect_phase(900202, self.store.actor, leaf.actor, 2, 1000), pick(leaf))
        self.assertFalse(pick(leaf))
        deadline = gathering.collecting[1]
        self.clock.now = deadline - .001
        self.sample(leaf.x + 200, leaf.y, leaf.layer, physical_z=leaf.z)
        self.assertNotIn(wire.ACTIVATE_NOTIFY, map(fixture.op, self.quick.story.poll()))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertIn(wire.build_collect_phase(900202, self.store.actor, leaf.actor, 0x200),
            self.send(0x17c, b'\0'))
        self.assertIsNone(gathering.collecting)
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
        pick(leaf)
        self.clock.now = gathering.collecting[1]
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z + 201)
        self.assertIn(wire.build_collect_phase(900202, self.store.actor, leaf.actor, 0x200), self.quick.story.poll())
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.assertIsNone(gathering.collecting)
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
        pick(leaf)
        self.clock.now = gathering.collecting[1]
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
        collected = self.quick.story.poll()
        self.assertIn(wire.build_collect_phase(900202, self.store.actor, leaf.actor, 0x400), collected)
        self.assertIn(wire.build_activate_notify(leaf.actor, self.store.actor, 0), collected)
        self.assertIn(q.build_events([(1, (25226, 0, 1, None))]), collected)
        self.assertIn(wire.build_leave(leaf.actor), collected)
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.assertIn(wire.build_activate_notify(leaf.actor, self.store.actor, -1), pick(leaf))
        refresh_at = self.store.state.story_opening['picked']['40009'] / 1000
        self.assertAlmostEqual(refresh_at - self.clock(), 8, delta=.001)
        self.submit(25226, -1)
        self.checkpoint('first_ginkgo_collected_original_refresh_pending')
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
        resumed = self.quick.story.poll()
        self.assertEqual(list(map(fixture.op, resumed)).count(wire.ENTER), 8)
        gathering = self.quick.story.gathering
        leaves = {obj.instance: obj for obj in gathering.points.values()}
        self.clock.now = refresh_at - .001
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
        self.assertNotIn(wire.build_enter(leaves[40009]), self.quick.story.poll())
        self.clock.now = refresh_at
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
        self.assertIn(wire.build_enter(leaves[40009]), self.quick.story.poll())
        for count, slot in enumerate((40009, 40010, 40058, 40060), 2):
            leaf = leaves[slot]
            self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
            self.quick.story.poll()
            self.assertIn(wire.build_collect_phase(900202, self.store.actor, leaf.actor, 2, 1000), pick(leaf))
            self.assertFalse(pick(leaf))
            deadline = gathering.collecting[1]
            self.clock.now = deadline - .001
            self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
            self.assertNotIn(wire.ACTIVATE_NOTIFY, map(fixture.op, self.quick.story.poll()))
            self.assertEqual(self.store.state.story_opening['bits'], count - 1)
            self.clock.now = deadline
            self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
            collected = self.quick.story.poll()
            self.assertIn(wire.build_activate_notify(leaf.actor, self.store.actor, 0), collected)
            self.assertIn(q.build_events([(1, (25226, 0, count, None))]), collected)
            self.assertEqual(self.store.state.story_opening['bits'], count)
            self.checkpoint('ginkgo_collected_' + str(count))
        self.assertFalse(gathering.visible)
        self.assertIsNone(gathering.collecting)
        saved = self.store.path.read_bytes()
        self.assertIn(wire.build_activate_notify(leaf.actor, self.store.actor, -1), pick(leaf))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state.powers, original_powers)
        self.commit_next(25226, 25227)
        self.assertNotIn('picked', self.store.state.story_opening)
        self.submit(25227, -1)
        self.submit(25077, -1)
        self.talk_target(25227, 2, 63)
        self.commit_next(25227, 25077)
        self.commit_next(25077, 25078)
        self.assertTrue(any(item.template_id == 7008002 and item.flags == 1 for item in self.store.state.items))
        self.assertEqual(self.store.state.powers, original_powers)
        self.submit(25078, -1)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
        self.assertTrue({11013500, 1101700} <= set(self.session.profile['skills']))
        self.submit(25077, -1)
        self.submit(25078, -1)
        held, done = self.checkpoint('cold_login_after_ginkgo_parent25077_stop_25078')
        path = story_path(25078)
        self.assertEqual((held.quest_id, held.counters), (25078, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25078)]))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001612)
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (2, 796))
        self.assertEqual(len(self.store.state.story_opening['receipt']), 17)
        self.evidence.update(final_map=self.world.map_id, final_quest=held.quest_id, final_bits=0,
            final_experience=self.store.state.actor_experience, final_silver=self.store.state.wallets['bound_silver'],
            final_receipt_count=len(self.store.state.story_opening['receipt']), same_role_cold_session=True,
            enemies_defeated=0, basic_cast_inputs=0, player_deaths=0, collection_activation_inputs=activations,
            collections_completed=5, collection_duration_ms=1000, collection_refresh_seconds=8,
            collection_cancel_inputs=1, collection_height_interruptions=1, cold_resume_collection_count=1,
            player_powers=self.store.state.powers, samples_received=self.samples, height_results_received=self.height_results)
        print(json.dumps(self.evidence, ensure_ascii=True), flush=True)

    def shaolin25078_checkpoint(self):
        import actor_experience_state
        from native_purchase_store import Offer
        from story_opening import REWARDS, story_path
        # 重建已验堂前银杏奖励与25078停点；不重播旧采集、佛洞或战斗。
        self.shaolin25225_checkpoint()
        state = copy.deepcopy(self.store.state)
        reward = REWARDS[25077]
        for good in reward['goods']:
            offer = Offer('story.25077', good['id'], good['count'], 'points', 0, int(good['bound']))
            self.store._offer(offer)
            self.store._deliver(state, offer, 1)
        state.wallets['bound_silver'] += reward['silver']
        actor_experience_state.credit(state, self.session.role, reward['experience'])
        state.story_opening['receipt'].append(f"{'a' * 32}.{25077:064x}")
        state.story_opening.update(quest=25078, bits=0, since=int(self.clock()))
        self.store._commit(state)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (2, 796))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001612)
        self.assertEqual(len(self.store.state.story_opening['receipt']), 17)
        self.assertEqual(self.store.state.powers, {0: (443, 487), 1: (520, 520), 4: (0, 1000)})
        self.evidence.update(stages=[], start_kind='reconstructed_shaolin25078_checkpoint',
            previous_ginkgo_prefix_replayed=False, checkpoint_experience=dict(self.store.state.actor_experience),
            checkpoint_reward_silver=1612, checkpoint_powers=copy.deepcopy(self.store.state.powers))
        held, done = self.checkpoint('reconstructed_shaolin25078')
        path = story_path(25078)
        self.assertEqual((held.quest_id, held.counters), (25078, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25078)]))

    def test_shaolin25078_checkpoint_three_parents_cliff_guests_night_and_relogin(self):
        import entity_protocol as wire
        import story_shaolin_cliff as cliff
        import story_shaolin_guests as guests
        import story_shaolin_night as night
        from native_air_fact import POLICY as AIR_POLICY
        from static.movement.test_native_jump_cleanup import frame
        from story_opening import story_path
        self.shaolin25078_checkpoint()
        dungeon = self.session.dungeon
        airborne = False
        current = (165981, 224361, 65513, 0)
        casts = jumps = collection_inputs = 0
        deaths = []
        durations = []

        def ground(x, y, z, layer=0):
            nonlocal current
            current = x, y, z, layer
            self.samples += 1
            payload = dict(self.native_context, kind='npc_player_sample',
                position=[x, y, int(z / 2), layer], physical_position=[x, y, z], z_factor=2,
                source_sequence=self.samples, native_transport=dict(known=True, mode=0),
                native_air=dict(known=True, value=airborne, flags=0x40000 if airborne else 0,
                    forced=0, extra=0, policy=AIR_POLICY))
            self.assertTrue(self.terrain.receive(payload))

        def heights():
            pending, self.sent = self.sent, []
            for message in pending:
                if message['type'] != 'npc_height_query':
                    continue
                result = copy.deepcopy(message['payload'])
                result['kind'] = 'npc_height_result'
                for point in result['points']:
                    point.update(ok=True, physical_z=current[2], wire_z=int(current[2] / 2), z_factor=2)
                self.assertTrue(self.terrain.receive(result))
                self.height_results += 1

        def tick():
            ground(*current)
            for _ in range(3):
                self.world.poll_replies()
                heights()
            return dungeon.poll_replies()

        def play(event, step):
            self.assertEqual(event.step, step)
            started = self.clock()
            packets = []
            for _ in range(100):
                packets += tick()
                if event.step != step:
                    durations.append((event.spec.quest, step, round(self.clock() - started, 6)))
                    return packets
                if event.spec.quest == 25079 and event.tracks is not None and not event.next_line:
                    self.clock.now = max(self.clock.now + .001,
                        event.started + max(times[-1] for times in event.tracks.times.values()))
                else:
                    self.clock.now = max(self.clock.now + .001, event.next_line)
            self.fail(('shaolin dialogue stopped', event.spec.quest, step, event.next_line,
                self.world.position, sorted(self.world.visible)))

        def cold(label):
            nonlocal dungeon
            expected = copy.deepcopy(self.store.state)
            profile = copy.deepcopy(self.session.profile)
            self.session.close()
            self.fresh()
            self.select()
            self.load(10034)
            dungeon = self.session.dungeon
            for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
                self.assertEqual(getattr(self.store.state, name), getattr(expected, name))
            self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
            self.assertEqual(self.session.profile['skills'], profile['skills'])
            self.checkpoint(label)

        def enter_area(x, y, z, mid):
            before = copy.deepcopy(self.store.state.story_opening)
            ground(x, y, z, 1)
            self.quick.story.poll()
            self.assertIsNone(self.store.state.travel['pending'])
            self.assertEqual(self.store.state.story_opening, before)
            ground(x, y, z)
            self.assertIn(0x3fd, map(fixture.op, self.quick.story.poll()))
            self.load(mid)
            return dungeon.school_event

        def jump():
            nonlocal jumps
            jumps += 1
            ground(*current)
            self.session.handle_request(0x172, frame(1105013, self.role['actor_id'], 58000 + jumps))
            self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'],
                self.session.active[0].entry_skills.last_result)

        self.submit(25078, -1)
        event = enter_area(165981, 224361, 65513, 13813)
        ground(168500, 223857, 65216)
        tick()
        self.assertEqual(event.step, cliff.ENTRY)
        ground(168099, 223857, 65216)
        self.assertIn(event.cue(651072), play(event, cliff.ENTRY))
        self.clock.now += 60
        tick()
        self.assertEqual(event.step, cliff.MEDITATE)
        self.session.handle_request(0x172, combat_fixture.request(2104001, 57999, 0,
            actor=self.role['actor_id']))
        self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'],
            self.session.active[0].entry_skills.last_result)
        ground(168099, 223857, 65216, 1)
        tick()
        self.assertEqual(event.step, cliff.MEDITATE)
        ground(168099, 223857, 65216)
        tick()
        self.assertEqual(event.step, cliff.OBSERVE)
        self.assertIn(event.cue(651086), play(event, cliff.OBSERVE))
        ground(172769, 224996, 65333)
        self.assertIn(event.cue(658541, self.world.points['5']['actor']), play(event, cliff.QUESTION))
        for _ in range(4):
            tick()
        self.assertIsNotNone(event.tracks)
        self.clock.now = event.started + event.tracks.times['5'][-1] + .001
        ground(167765, 235862, 65513)
        tick()
        self.assertEqual(event.step, cliff.CHASE)
        self.submit(25078, -1)
        ground(172769, 224996, 65333)
        jump()
        airborne = True
        ground(171040, 232344, 65790)
        tick()
        self.assertEqual(event.step, cliff.AIRBORNE)
        ground(167765, 235862, 65513)
        tick()
        self.assertEqual(event.step, cliff.AIRBORNE)
        airborne = False
        tick()
        self.assertEqual(event.step, cliff.CONFRONT)
        self.assertIn(event.cue(658636, self.world.points['5']['actor']), play(event, cliff.CONFRONT))
        ground(168096, 233785, 65519)
        for _ in range(4):
            tick()
        boss, = dungeon.dungeon_units.values()
        self.assertEqual((boss['row']['template_id'], boss['hp']), (20130223, (41, 41)))
        skills = self.session.active[0]
        for _ in range(80):
            if boss['hp'][0] == 0:
                break
            self.assertGreater(self.store.state.powers[0][0], 0)
            casts += 1
            physical, _ = position(boss, self.clock())
            ground(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
            raw = combat_fixture.request(ROOTS[6], 59000 + casts, boss['actor'], actor=self.role['actor_id'])
            packets = self.session.handle_request(0x172, raw)
            for _ in range(20):
                self.clock.now += .1
                physical, _ = position(boss, self.clock())
                ground(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                packets += dungeon.accepted(skills.poll_replies())
            deaths += [struct.unpack_from('>Q', p, 16)[0] for p in packets if fixture.op(p) == 0x533]
        self.assertEqual(boss['hp'][0], 0, skills.entry_skills.last_result)
        self.assertEqual(deaths, [boss['actor']])
        self.assertEqual(event.step, cliff.INTERROGATE)
        self.assertIn(event.cue(658741), play(event, cliff.INTERROGATE))
        self.assertIn(0x3fd, map(fixture.op, tick()))
        self.load(10034)
        self.commit_next(25078, 25079)
        cold('cliff_parent25078_completed_cold_login')
        self.submit(25078, -1)
        self.submit(25079, -1)

        event = enter_area(157911, 233069, 65661, 13814)
        ground(161045, 232359, 65896, 1)
        tick()
        self.assertEqual(event.step, guests.MEET)
        ground(161045, 232359, 65896)
        for step in (guests.MEET, guests.RECOUNT, guests.LU, guests.LINGKU, guests.CHENZHOU, guests.LINGJING):
            play(event, step)
        ground(159399, 232368, 65896)
        self.assertIn(event.cue(649969, self.world.points['6']['actor']), play(event, guests.DISPUTE))
        ground(159176, 232451, 65896)
        tick()
        self.assertEqual(event.step, guests.ORDERS)
        mentor = self.world.points['17']['actor']
        self.send(0xcdc, struct.pack('>Q', mentor))
        self.assertEqual(self.world.talking, mentor)
        self.assertIn(event.cue(650012, mentor), play(event, guests.ORDERS))
        ground(166824, 235172, 65513)
        self.assertIn(event.cue(650510, self.world.points['25']['actor']), play(event, guests.READY))
        tick()
        route_seconds = max(times[-1] for times in event.tracks.times.values())
        self.clock.now = event.started + route_seconds - .001
        ground(168462, 238804, 65519)
        tick()
        self.assertEqual(event.step, guests.ESCORT)
        self.submit(25079, -1)
        self.clock.now = event.started + route_seconds
        ground(168462, 238804, 65519, 1)
        tick()
        self.assertEqual(event.step, guests.ESCORT)
        ground(168462, 238804, 65519)
        tick()
        self.assertEqual(event.step, guests.ROOM)
        ground(168391, 238848, 65519)
        tick()
        monk = self.world.points['15']['actor']
        self.send(0xcdc, struct.pack('>Q', monk))
        self.assertEqual(self.world.talking, monk)
        self.assertIn(event.cue(650560), play(event, guests.ROOM))
        self.assertIn(0x3fd, map(fixture.op, tick()))
        self.load(10034)
        self.commit_next(25079, 25081)
        cold('guests_parent25079_completed_cold_login')
        self.submit(25079, -1)
        self.submit(25081, -1)

        def enter_night():
            ground(166410, 234675, 65513)
            for _ in range(3):
                self.world.poll_replies()
                heights()
            guide = self.world.points['64']['actor']
            self.send(0xcdc, struct.pack('>Q', guide))
            self.assertEqual(self.world.talking, guide)
            self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', guide, 2013000704, 0))))
            self.load(13815)
            return dungeon.school_event

        event = enter_night()
        ground(121898, 144554, 53326)
        self.assertIn(event.cue(658186, self.world.points['2']['actor']), play(event, night.MEET))
        ground(*event.crossing[-1])
        tick()
        self.assertEqual(event.step, night.CROSS)
        ground(*event.crossing[0])
        jump()
        airborne = True
        self.assertIn(0x14, map(fixture.op, tick()))
        ground(*event.crossing[-1])
        tick()
        self.assertEqual(event.step, night.CROSS)
        airborne = False
        self.assertIn(event.cue(658476), tick())
        ground(145830, 156779, 51636)
        self.assertIn(event.cue(649591), play(event, night.WATCH))
        guard = self.world.points['11']
        ground(guard['x'], guard['y'], self.world.height_details['11']['physical_z'])
        self.assertIn(event.cue(651464), tick())
        ground(145851, 155523, 51645)
        tick()
        self.assertTrue(event.detected)
        self.assertEqual(event.step, night.PLAN)
        ground(145062, 155950, 51585)
        self.assertIn(event.cue(658506), tick())
        ground(145851, 155523, 51645)
        self.assertIn(event.cue(649191), play(event, night.PLAN))
        ground(*night.CLIMB_LANDING)
        tick()
        self.assertEqual(event.step, night.CLIMB)
        ground(*night.CLIMB_START)
        jump()
        airborne = True
        tick()
        airborne = False
        ground(*night.CLIMB_LANDING)
        tick()
        self.assertEqual(event.step, night.WINDOW)
        play(event, night.WINDOW)
        ground(155223, 152725, 53496, 0)
        tick()
        self.assertEqual(event.step, night.INSIDE)
        ground(155223, 152725, 53496, 1)
        self.assertIn(event.cue(649698), play(event, night.INSIDE))

        def collect(step, *, cancel=False):
            nonlocal collection_inputs
            self.assertEqual(event.step, step)
            obj = event.objects[step]
            ground(*obj.position, obj.layer)
            tick()
            entity = event.entity
            body = struct.pack('>iQQ', 1, entity.actor, self.role['actor_id'])
            for x, layer in ((obj.position[0], 1 - obj.layer), (obj.position[0] + obj.radius + 1, obj.layer)):
                ground(x, *obj.position[1:], layer)
                collection_inputs += 1
                self.assertIn(wire.build_activate_notify(entity.actor, self.role['actor_id'], -1),
                    self.send(wire.ACTIVATE_REQ, body))
                self.assertIsNone(event.finish_at)
            ground(*obj.position, obj.layer)
            collection_inputs += 1
            self.assertIn(wire.build_collect_phase(obj.skill, self.role['actor_id'], entity.actor, 2, obj.duration_ms),
                self.send(wire.ACTIVATE_REQ, body))
            if cancel:
                self.assertIn(wire.build_collect_phase(obj.skill, self.role['actor_id'], entity.actor, 0x200),
                    self.send(0x17c, b'\0'))
                self.clock.now += 4
                tick()
                self.assertEqual(event.step, step)
                collection_inputs += 1
                self.send(wire.ACTIVATE_REQ, body)
            deadline = event.finish_at
            self.clock.now = deadline - .001
            tick()
            self.assertEqual(event.step, step)
            self.clock.now = deadline
            self.assertIn(wire.build_activate_notify(entity.actor, self.role['actor_id'], 0), tick())
            self.assertEqual(event.step, step + 1)

        collect(night.BOOKS, cancel=True)
        play(event, night.BOOKS_LINE)
        self.assertIn(0x3fd, map(fixture.op, self.session.instances._leave(b'shaolin-night-checkpoint-cold')))
        self.load(10034)
        cold('night_books_completed_checkpoint_cold_login')
        self.submit(25081, -1)
        event = enter_night()
        self.assertEqual(event.step, night.NOTES)
        collect(night.NOTES)
        play(event, night.NOTES_LINE)
        collect(night.JAR)
        self.assertIn(event.cue(658293), play(event, night.JAR_LINE))
        collect(night.TRACK)
        self.submit(25081, -1)
        self.assertIn(event.cue(649566), play(event, night.FINAL))
        self.assertIn(0x3fd, map(fixture.op, tick()))
        self.load(10034)
        self.commit_next(25081, 25082)
        self.assertIn(1103200, self.session.profile['skills'])
        cold('night_parent25081_completed_stop25082_cold_login')
        self.submit(25081, -1)
        self.submit(25082, -1)
        held, done = self.checkpoint('three_parents_completed_stop25082')
        path = story_path(25082)
        self.assertEqual((held.quest_id, held.counters), (25082, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25082)]))
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (2, 1159))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001864)
        self.assertEqual(len(self.store.state.story_opening['receipt']), 20)
        self.evidence.update(final_map=self.world.map_id, final_quest=25082, final_bits=0,
            final_experience=self.store.state.actor_experience, final_silver=self.store.state.wallets['bound_silver'],
            final_receipt_count=20, same_role_cold_session=True, completed_parents=[25078, 25079, 25081],
            basic_cast_inputs=casts, enemies_defeated=len(deaths), player_deaths=0, jump_inputs=jumps,
            collection_activation_inputs=collection_inputs, collection_completions=4, collection_cancel_inputs=1,
            escort_seconds=route_seconds, dialogue_elapsed=durations, player_powers=self.store.state.powers,
            samples_received=self.samples, height_results_received=self.height_results)
        print(json.dumps(self.evidence, ensure_ascii=True), flush=True)

    def shaolin25082_checkpoint(self):
        import actor_experience_state
        from native_purchase_store import Offer
        from story_opening import REWARDS
        from story_skill_rewards import grant
        # 重建已验三父原奖励及25082/0；不是fresh或原Store，不重播公共段。
        self.shaolin25078_checkpoint()
        state = copy.deepcopy(self.store.state)
        for qid in (25078, 25079, 25081):
            reward = REWARDS[qid]
            for good in reward['goods']:
                if good['kind'] == 'skill' or good['career'] not in (None, 6):
                    continue
                offer = Offer('story.' + str(qid), good['id'], good['count'], 'points', 0, int(good['bound']))
                self.store._offer(offer)
                self.store._deliver(state, offer, 1)
            state.wallets['bound_silver'] += reward['silver']
            actor_experience_state.credit(state, self.session.role, reward['experience'])
            grant(state, qid, 6, self.session.role['level'])
            state.story_opening['receipt'].append(f"{'a' * 32}.{qid:064x}")
        state.story_opening.update(quest=25082, bits=0, since=int(self.clock()))
        state.powers[1] = 490, 520
        self.store._commit(state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        self.assertEqual(self.store.state, state)
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001864)
        self.assertEqual(self.store.state.actor_experience['current'], 1159)
        self.evidence.update(stages=[], start_kind='reconstructed_shaolin25082_checkpoint',
            previous_three_parents_replayed=False, checkpoint_powers=copy.deepcopy(state.powers))

    def shaolin_tail_inputs(self):
        from types import SimpleNamespace
        from native_air_fact import POLICY as AIR_POLICY
        current = (116902, 117105, 48908, 0)
        tools = SimpleNamespace(airborne=False, casts=0, jumps=0, deaths=[], cold_logins=0, durations=[])

        def ground(x, y, z, layer=0):
            nonlocal current
            current = x, y, z, layer
            self.samples += 1
            self.assertTrue(self.terrain.receive(dict(self.native_context, kind='npc_player_sample',
                position=[x, y, int(z / 2), layer], physical_position=[x, y, z], z_factor=2,
                source_sequence=self.samples, native_transport=dict(known=True, mode=0),
                native_air=dict(known=True, value=tools.airborne, flags=0x40000 if tools.airborne else 0,
                    forced=0, extra=0, policy=AIR_POLICY))))

        def refresh():
            ground(*current)
            for _ in range(3):
                self.world.poll_replies()
                pending, self.sent = self.sent, []
                for message in pending:
                    if message['type'] != 'npc_height_query':
                        continue
                    result = copy.deepcopy(message['payload'])
                    result['kind'] = 'npc_height_result'
                    for point in result['points']:
                        height = self.world.points.get(point['key'], {}).get('position', {}).get('z') or current[2]
                        point.update(ok=True, physical_z=height, wire_z=int(height / 2), z_factor=2)
                    self.assertTrue(self.terrain.receive(result))
                    self.height_results += 1

        def tick():
            refresh()
            return self.session.dungeon.poll_replies()

        def play(event, step, limit=650):
            self.assertEqual(event.step, step)
            started, packets = self.clock(), []
            for _ in range(limit):
                packets += tick()
                if event.step != step:
                    tools.durations.append((event.spec.quest, step, round(self.clock() - started, 6)))
                    return packets
                if event.spec.quest == 25084 and event.walk is not None and not event.next_line:
                    self.clock.now = max(self.clock.now + .5,
                        event.started + max(times[-1] for times in event.walk.times.values()))
                else:
                    self.clock.now = max(self.clock.now + .5, event.next_line)
            self.fail(('tail stopped', event.spec.quest, step, event.next_line, current, sorted(self.world.visible)))

        def contact(slot, z):
            point = self.world.points[str(slot)]
            ground(point['x'], point['y'], z, point['layer'])
            for _ in range(6):
                refresh()
                if point['actor'] in self.world.visible:
                    break
                self.clock.now += .5
            self.send(0xcdc, struct.pack('>Q', point['actor']))
            self.assertEqual(self.world.talking, point['actor'])
            return point['actor']

        def talk(qid, index, slot, z):
            npc = contact(slot, z)
            self.assertIn(q.EVENT_NOTIFY, map(fixture.op,
                self.send(q.NPC_TALK_REQ, struct.pack('>IQi', qid, npc, index))))

        def cold(label):
            expected, profile = copy.deepcopy(self.store.state), copy.deepcopy(self.session.profile)
            self.session.close()
            self.fresh()
            self.select()
            self.load(10034)
            for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
                self.assertEqual(getattr(self.store.state, name), getattr(expected, name))
            self.assertEqual(self.session.profile['skills'], profile['skills'])
            self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
            self.checkpoint(label)
            tools.cold_logins += 1

        def enter_area(x, y, z, mid):
            before = copy.deepcopy(self.store.state.story_opening)
            ground(x, y, z, 1)
            self.quick.story.poll()
            self.assertIsNone(self.store.state.travel['pending'])
            self.assertEqual(self.store.state.story_opening, before)
            ground(x, y, z)
            self.assertIn(0x3fd, map(fixture.op, self.quick.story.poll()))
            self.load(mid)
            return self.session.dungeon.school_event

        def fight(nodes, *, floor=0):
            skills, dungeon = self.session.active[0], self.session.dungeon
            for node in nodes:
                for _ in range(180):
                    if node['hp'][0] <= floor:
                        break
                    self.assertGreater(self.store.state.powers[0][0], 0)
                    tools.casts += 1
                    physical, _ = position(node, self.clock())
                    ground(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                    packets = self.session.handle_request(0x172, combat_fixture.request(
                        ROOTS[6], 40000 + tools.casts, node['actor'], actor=self.role['actor_id']))
                    self.assertTrue(skills.entry_skills.last_result['accepted'], skills.entry_skills.last_result)
                    for _ in range(20):
                        self.clock.now += .1
                        physical, _ = position(node, self.clock())
                        ground(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                        packets += dungeon.accepted(skills.poll_replies())
                    tools.deaths += [struct.unpack_from('>Q', p, 16)[0] for p in packets if fixture.op(p) == 0x533]
                self.assertEqual(node['hp'][0], floor, skills.entry_skills.last_result)

        tools.ground, tools.refresh, tools.tick, tools.play = ground, refresh, tick, play
        tools.contact, tools.talk, tools.cold, tools.enter_area, tools.fight = contact, talk, cold, enter_area, fight
        return tools

    def test_shaolin25082_checkpoint_doubt_rescue_abbot_to25088_and_relogin(self):
        import story_shaolin_doubt as doubt
        import story_shaolin_abbot as abbot
        from static.movement.test_native_jump_cleanup import frame
        self.shaolin25082_checkpoint()
        t = self.shaolin_tail_inputs()
        self.submit(25082, -1)
        t.talk(25082, 0, 65, 48908)
        npc = t.contact(66, 48949)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', npc, 2013004501, 0))))
        self.load(13816)
        event = self.session.dungeon.school_event
        for step, point in ((doubt.INQUIRE, (118338,115190,48949)),
                (doubt.OBSERVE, (119850,117462,48908)), (doubt.HIDE, (120486,116206,48899)),
                (doubt.FOLLOW, (106018,119337,49999))):
            t.ground(*point)
            t.play(event, step)
        t.ground(*event.crossing[-1])
        t.tick()
        self.assertEqual(event.step, doubt.CROSS)
        t.ground(*event.crossing[0])
        self.session.handle_request(0x172, frame(1105013, self.role['actor_id'], 39000))
        self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'])
        t.jumps += 1
        t.airborne = True
        self.assertIn(0x14, map(fixture.op, t.tick()))
        t.ground(*event.crossing[-1])
        t.tick()
        self.assertEqual(event.step, doubt.CROSS)
        t.airborne = False
        t.tick()
        t.ground(76499,155383,61280)
        t.play(event, doubt.WATCH)
        t.play(event, doubt.INTERVENE)
        for _ in range(4):
            t.tick()
        enemy, = self.session.dungeon.dungeon_units.values()
        self.assertEqual(enemy['hp'], (467, 467))
        t.fight((enemy,), floor=93)
        t.tick()
        self.assertEqual(event.step, doubt.WITHDRAW)
        self.assertFalse(t.deaths)
        self.assertNotIn(enemy['actor'], self.session.dungeon.context['dead'])
        self.submit(25082, -1)
        self.session.instances._leave(b'shaolin-doubt-tail-cold')
        self.load(10034)
        t.cold('doubt_hp20_checkpoint_cold')
        npc = t.contact(66, 48949)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', npc, 2013004501, 0))))
        self.load(13816)
        event = self.session.dungeon.school_event
        self.assertEqual(event.step, doubt.WITHDRAW)
        t.ground(76483,155385,61280)
        t.play(event, doubt.WITHDRAW)
        t.play(event, doubt.RESCUE)
        self.assertIn(0x3fd, map(fixture.op, t.tick()))
        self.load(10034)
        self.commit_next(25082, 25084)
        self.assertIn(2101001, self.session.profile['skills'])
        t.cold('doubt_parent_completed_cold')
        t.ground(172982,232341,66151)
        self.quick.story.poll()
        t.talk(25084, 1, 67, 66151)
        since = self.store.state.story_opening['since']
        self.clock.now = since + 4.9
        self.quick.story.poll()
        self.assertEqual(self.store.state.story_opening['bits'], 3)
        self.submit(25084, -1)
        self.clock.now = since + 5
        self.quick.story.poll()
        npc = t.contact(67, 66151)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', npc, 2013007700, 0))))
        self.load(13836)
        event = self.session.dungeon.school_event
        t.ground(173261,232347,66151)
        for step in (abbot.HISTORY, abbot.BLOOD, abbot.DISCIPLE):
            t.play(event, step)
        self.assertIn(0x3fd, map(fixture.op, t.tick()))
        self.load(10034)
        self.commit_next(25084, 25088)
        t.cold('abbot_completed_stop25088_cold')
        self.submit(25088, -1)
        self.assertEqual((self.session.role['level'], self.store.state.actor_experience['current']), (2, 1401))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1002032)
        self.evidence.update(final_quest=25088, final_bits=0, final_map=self.world.map_id,
            player_powers=self.store.state.powers, final_experience=self.store.state.actor_experience,
            final_wallets=self.store.state.wallets, final_receipt_count=len(self.store.state.story_opening['receipt']),
            basic_cast_inputs=t.casts, jump_inputs=t.jumps, enemy_deaths=len(t.deaths), player_deaths=0,
            hp_floor=enemy['hp'], cold_logins=t.cold_logins, dialogue_elapsed=t.durations)
        print(json.dumps(self.evidence, ensure_ascii=True), flush=True)

    def shaolin_tail_checkpoint(self, quest, parents, powers):
        import actor_experience_state
        from native_purchase_store import Offer
        from story_opening import REWARDS
        from story_skill_rewards import grant
        self.shaolin25082_checkpoint()
        state = copy.deepcopy(self.store.state)
        for qid in parents:
            reward = REWARDS[qid]
            for good in reward['goods']:
                if good['kind'] == 'skill' or good['career'] not in (None, 6):
                    continue
                offer = Offer('story.' + str(qid), good['id'], good['count'], 'points', 0, int(good['bound']))
                self.store._offer(offer)
                self.store._deliver(state, offer, 1)
            state.wallets['bound_silver'] += reward['silver']
            actor_experience_state.credit(state, self.session.role, reward['experience'])
            grant(state, qid, 6, state.actor_experience['level'])
            state.story_opening['receipt'].append(f"{'a' * 32}.{qid:064x}")
        state.story_opening.update(quest=quest, bits=0, since=int(self.clock()))
        state.powers = copy.deepcopy(powers)
        self.store._commit(state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        self.assertEqual(self.store.state, state)
        self.evidence.update(stages=[], start_kind='reconstructed_shaolin' + str(quest) + '_checkpoint',
            previous_tail_parents_replayed=False, reconstructed_parents=list(parents),
            checkpoint_powers=copy.deepcopy(state.powers))

    def test_shaolin25088_checkpoint_discipline38_enemies_confession_to25090_and_relogin(self):
        import entity_protocol as wire
        import story_shaolin_discipline as trial
        self.shaolin_tail_checkpoint(25088, (25082, 25084),
            {0: (443, 487), 1: (480, 520), 4: (0, 1000)})
        t = self.shaolin_tail_inputs()
        self.submit(25088, -1)
        event = t.enter_area(130728,94649,34188,13818)
        t.ground(140556,96021,34936)
        t.play(event, trial.ASK)
        t.ground(144204,101738,33846)
        t.play(event, trial.SEARCH)

        def wave(expected):
            for _ in range(8):
                t.tick()
                if self.session.dungeon.dungeon_units:
                    break
                self.clock.now += .5
            nodes = list(self.session.dungeon.dungeon_units.values())
            self.assertEqual({n['row']['boss_id'] for n in nodes}, set(expected))
            t.fight(nodes)
            t.tick()
            self.assertEqual(len(t.deaths), len(set(t.deaths)))
            print(json.dumps(dict(discipline_step=event.step, casts=t.casts,
                deaths=len(t.deaths), powers=self.store.state.powers)), flush=True)
            return nodes

        wave({9,10,19,20,21,22,23,24,31,32,47,48,49,50,51,52})
        self.assertEqual(event.step, trial.BEFORE_SECOND)
        self.submit(25088, -1)
        self.session.instances._leave(b'shaolin-discipline-wave1-cold')
        self.load(10034)
        t.cold('discipline_first16_completed_cold')
        event = t.enter_area(130728,94649,34188,13818)
        self.assertEqual(event.step, trial.BEFORE_SECOND)
        t.ground(149044,109509,32875)
        t.play(event, trial.BEFORE_SECOND)
        wave({11,12,13,14,15,16,17,18,33,34})
        t.ground(154381,116763,31201)
        t.play(event, trial.BEFORE_THIRD)
        wave(range(35,45))
        self.assertEqual(event.step, trial.HUNTER)
        npc = t.contact(25,30289)
        self.assertIn(0x1519, map(fixture.op, self.send(0x151a, struct.pack('>QiI',npc,2013010701,0))))
        self.assertEqual(event.step, trial.CLUE)
        obj = event.objects[trial.CLUE]
        t.ground(*obj.position, obj.layer)
        t.tick()
        entity = event.entity
        self.send(wire.ACTIVATE_REQ, struct.pack('>iQQ',1,entity.actor,self.role['actor_id']))
        self.assertIsNotNone(event.finish_at)
        self.clock.now = event.finish_at - .001
        t.tick()
        self.assertEqual(event.step, trial.CLUE)
        self.clock.now = event.finish_at
        self.assertIn(wire.build_activate_notify(entity.actor,self.role['actor_id'],0), t.tick())
        t.play(event, trial.CLUE_LINE)
        t.ground(162741,130412,30102)
        t.play(event, trial.CONFRONT)
        villain, = wave({28})
        self.assertEqual((villain['row']['template_id'],villain['hp'][1]), (20130102,467))
        t.play(event, trial.BARGAIN)
        xiaoxiao, = wave({26})
        self.assertEqual((xiaoxiao['row']['template_id'],xiaoxiao['hp'][1]), (20130015,450))
        t.play(event, trial.AFTERMATH)
        self.assertIn(0x3fd, map(fixture.op, t.tick()))
        self.load(10034)
        self.commit_next(25088,25089)
        self.assertIn(2110001,self.session.profile['skills'])
        t.cold('discipline38_completed_cold')
        since = self.store.state.story_opening['since']
        self.clock.now = since + 14.9
        self.quick.story.poll()
        self.assertEqual(self.store.state.story_opening['bits'],0)
        self.submit(25089,-1)
        self.clock.now = since + 15
        self.quick.story.poll()
        self.assertEqual(self.store.state.story_opening['bits'],1)
        t.talk(25089,1,98,65897)
        self.commit_next(25089,25090)
        t.cold('confession_completed_stop25090_cold')
        self.submit(25090,-1)
        self.assertEqual(len(t.deaths),38)
        self.evidence.update(final_quest=25090,final_bits=0,final_map=self.world.map_id,
            player_powers=self.store.state.powers, final_experience=self.store.state.actor_experience,
            final_wallets=self.store.state.wallets, final_receipt_count=len(self.store.state.story_opening['receipt']),
            basic_cast_inputs=t.casts,enemy_deaths=len(t.deaths),player_deaths=0,
            collection_completions=1,cold_logins=t.cold_logins,dialogue_elapsed=t.durations)
        print(json.dumps(self.evidence,ensure_ascii=True),flush=True)

    def test_shaolin25090_checkpoint_penance_letters_snowbound_to_level100_gate_and_relogin(self):
        import story_shaolin_penance as penance
        from story_opening import story_path
        self.shaolin_tail_checkpoint(25090, (25082,25084,25088,25089),
            {0: (443,487),1: (480,520),4: (0,1000)})
        self.evidence.update(checkpoint_experience=copy.deepcopy(self.store.state.actor_experience),
            checkpoint_reward_silver=2200)
        t = self.shaolin_tail_inputs()
        self.submit(25090,-1)
        event = t.enter_area(157442,232325,65635,13819)
        t.ground(160729,232376,65635)
        t.play(event,penance.CONFESS)
        t.ground(166981,235375,65513)
        t.tick()
        self.assertEqual(event.step,penance.ESCORT)
        t.tick()
        started = event.started
        walk_duration = event.escort.times['2'][-1]
        while event.lines:
            self.clock.now = event.next_line
            t.tick()
        t.ground(169164,240105,65516)
        self.clock.now = max(self.clock.now,event.next_line,started+walk_duration-.001)
        t.tick()
        self.assertEqual(event.step,penance.ESCORT)
        self.clock.now = started+walk_duration+.001
        t.ground(169164,240105,65516,1)
        t.tick()
        self.assertEqual(event.step,penance.ESCORT)
        t.ground(169164,240105,65516)
        t.tick()
        t.play(event,penance.ARRIVE)
        t.ground(170610,244570,65519)
        t.play(event,penance.ASCEND)
        t.ground(174435,247578,65757)
        letter_started, letters = self.clock(), []
        for _ in range(620):
            letters += t.tick()
            if event.step != penance.LETTERS:
                break
            self.clock.now = event.next_line if event.next_line else self.clock.now+.5
        self.assertEqual(event.step,penance.MEDITATE)
        letter_seconds = self.clock()-letter_started
        callbacks = penance.letter_callbacks()
        self.assertEqual(len(callbacks),608)
        self.assertAlmostEqual(letter_seconds,608*.1+3,places=3)
        self.assertEqual([packet for packet in letters if packet in {event.cue(c) for c in callbacks}],
            [event.cue(c) for c in callbacks])
        self.assertIn(event.cue(651819),letters)
        self.session.instances._leave(b'shaolin-penance-letters-cold')
        self.load(10034)
        expected = copy.deepcopy(self.store.state)
        t.cold('penance608_letters_checkpoint_cold')
        self.assertEqual(self.store.state,expected)
        event = t.enter_area(157442,232325,65635,13819)
        self.assertEqual(event.step,penance.MEDITATE)
        t.ground(174312,247571,65757)
        t.tick()
        self.assertEqual(event.step,penance.MEDITATE)
        self.session.handle_request(0x172,combat_fixture.request(2104001,39001,0,actor=self.role['actor_id']))
        self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'])
        t.tick()
        self.assertEqual(event.step,penance.MESSAGE)
        ending = t.play(event,penance.MESSAGE)
        self.assertIn(event.cue(653367),ending)
        self.assertIn(0x3fd,map(fixture.op,t.tick()))
        self.load(10034)
        self.commit_next(25090,25091)
        expected = copy.deepcopy(self.store.state)
        t.cold('penance_parent_completed_cold')
        self.assertEqual(self.store.state,expected)
        before_wallets = copy.deepcopy(self.store.state.wallets)
        t.talk(25091,0,118,65531)
        since = self.store.state.story_opening['since']
        self.clock.now = since+14.9
        self.quick.story.poll()
        self.assertEqual(self.store.state.story_opening['bits'],1)
        self.submit(25091,-1)
        self.clock.now = since+15
        self.quick.story.poll()
        t.talk(25091,2,118,65531)
        self.commit_next(25091,25093)
        t.talk(25093,0,119,50000)
        self.commit_next(25093,25094)
        t.talk(25094,0,123,50000)
        self.commit_next(25094,25260)
        t.talk(25260,0,101,50000)
        self.commit_next(25260,25261)
        self.assertIn(0x3fd,map(fixture.op,self.quick.story.poll()))
        self.assertEqual(self.store.state.travel['pending']['teleport_id'],2013004)
        self.load(10034)
        t.talk(25261,1,103,65897)
        self.commit_next(25261,25262)
        t.talk(25262,2,102,65897)
        self.commit_next(25262,25095)
        self.commit_next(25095,25265)
        t.talk(25265,0,124,65897)
        self.commit_next(25265,25266)
        npc = t.contact(121,65897)
        self.assertIn(0x3fd,map(fixture.op,self.send(0x151a,struct.pack('>QiI',npc,2013019004,0))))
        self.load(13827)
        event = self.session.dungeon.school_event
        self.clock.now = event.intro_until-.001
        t.ground(105009,118641,50000)
        t.tick()
        self.assertEqual(event.step,0)
        self.assertFalse(event.next_line)
        self.clock.now = event.intro_until
        t.play(event,0)
        self.submit(25266,-1)
        t.ground(63007,94081,50000)
        assembly = t.play(event,1)
        self.assertIn(event.cue(652267),assembly)
        self.assertIn(0x3fd,map(fixture.op,t.tick()))
        self.load(10034)
        self.commit_next(25266,25096)
        self.commit_next(25096,25098)
        self.assertEqual(self.store.state.wallets['bound_silver']-before_wallets['bound_silver'],8000000)
        self.assertEqual(self.store.state.wallets['xiuwei']-before_wallets.get('xiuwei',0),650000)
        expected = copy.deepcopy(self.store.state)
        t.cold('snowbound_completed_level100_gate_cold')
        self.assertEqual(self.store.state,expected)
        saved = self.store.path.read_bytes()
        self.clock.now += 3600
        self.quick.story.poll()
        self.submit(25098,-1)
        self.assertEqual(self.store.path.read_bytes(),saved)
        held,done = self.checkpoint('actual_level100_gate_25098')
        path = story_path(25098,6)
        self.assertEqual((held.quest_id,held.counters),(25098,(0,)*8))
        self.assertEqual(done,set(path[:path.index(25098)]))
        self.assertEqual(self.session.role['level'],2)
        self.assertEqual(self.store.state.story_opening['bits'],0)
        self.assertEqual(self.store.state.actor_experience['current'],1778)
        self.assertEqual(self.store.state.wallets['bound_silver'],9002284)
        self.assertEqual(len(self.store.state.story_opening['receipt']),25)
        self.assertEqual(self.store.state.powers,{0:(443,487),1:(480,520),4:(0,1000)})
        self.evidence.update(final_quest=25098,final_bits=0,final_map=self.world.map_id,
            actual_gate=dict(kind='QRT_LEVEL_UP',required=100,actual=self.session.role['level']),
            public5414_reached=False,player_powers=self.store.state.powers,
            final_experience=self.store.state.actor_experience,final_wallets=self.store.state.wallets,
            final_receipt_count=len(self.store.state.story_opening['receipt']),
            letter_callbacks=len(callbacks),letter_seconds=letter_seconds,
            meditation_cast_inputs=1,enemy_deaths=0,player_deaths=0,
            temporary_root=str(self.fixture.root),full_state_cold_verified=True,
            cold_logins=t.cold_logins,escort_seconds=walk_duration,dialogue_elapsed=t.durations)
        print(json.dumps(self.evidence,ensure_ascii=True),flush=True)

    def test_fresh_dialogues_first_bamboo_enemy_and_relogin_refuse_unfinished_event(self):
        self.role = self.fixture.create(6)
        scene = self.select()
        self.assertEqual(scene['map_id'], 10001)
        self.assertEqual(self.session.role['level'], 1)
        self.load(10001)
        self.evidence['starter_equipment'] = [item.template_id for item in self.store.state.equipped]
        self.evidence['initial_bound_silver'] = self.store.state.wallets['bound_silver']
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (31, 0))
        self.checkpoint('fresh_login_select_D47')
        self.place(scene['x'], scene['y'])
        self.assertFalse(self.session.travel.ground_pending)
        self.submit(31, -1)
        self.submit(32, -1)

        actor = self.meet(927)
        point = self.world.points['927']
        before = copy.deepcopy(self.store.state.story_opening)
        wrong = self.place(point['x'], point['y'], 1)
        self.send(0xcdc, struct.pack('>Q', actor))
        packets = self.send(q.NPC_TALK_REQ, struct.pack('>IQi', 31, actor, 0))
        self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, packets))
        self.assertEqual(self.store.state.story_opening, before)
        self.assertIsNone(self.world.interaction_point(actor))
        self.assertEqual(self.world.position[3], 1)
        self.evidence['samples'].append(dict(label='wrong_layer_refused', payload=wrong))

        for qid, index, slot in ((31, 0, 927), (32, 1, 136), (32, 2, 143)):
            actor = self.meet(slot)
            packets = self.send(q.NPC_TALK_REQ, struct.pack('>IQi', qid, actor, index))
            self.assertIn(q.EVENT_NOTIFY, map(fixture.op, packets))
            saved = copy.deepcopy(self.store.state.story_opening)
            duplicate = self.send(q.NPC_TALK_REQ, struct.pack('>IQi', qid, actor, index))
            self.assertIn(self.quick.snapshot(self.store.state), duplicate)
            self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, duplicate))
            self.assertEqual(self.store.state.story_opening, saved)
            self.submit(qid, -1 if slot == 136 else 0)
            self.checkpoint('dialogue_' + str(slot))

        before = self.assets()
        self.submit(1)
        self.assertEqual(self.store.state.story_opening['quest'], 2)
        self.assertEqual(self.store.state.wallets['bound_silver'], before[0].get('bound_silver', 0) + 20)
        self.assertEqual(self.store.state.actor_experience['current'], 15)
        self.assertEqual(sum(i.template_id == 6006001 for i in self.store.state.items),
                         sum(i.template_id == 6006001 for i in before[1]) + 1)
        rewarded = self.assets()
        self.submit(1, -1)
        self.submit(2, -1)
        self.assertEqual(self.assets(), rewarded)
        self.checkpoint('quest1_reward_once')

        guide = self.meet(117)
        packets = self.send(0x151a, struct.pack('>QiI', guide, 1010100701, 0))
        target = decode_scene(next(p for p in packets if fixture.op(p) == 0x3fd))
        self.assertEqual(tuple(target[k] for k in ('map_id', 'x', 'y', 'z', 'layer')),
                         (10042, 277413, 358758, 0, 0))
        self.assertEqual(self.store.state.travel['instance']['plane_id'], 10101)
        self.assertEqual(self.store.state.travel['instance']['phase'], 'loading')
        self.load(10042)
        self.assertTrue(self.session.travel.ground_pending)
        landing = self.place(target['x'], target['y'], battle=True)
        self.assertFalse(self.session.travel.ground_pending)
        self.assertEqual(self.session.travel.location['z'], 500)
        self.evidence['samples'].append(dict(label='private_ground_received', payload=landing))
        dungeon = self.session.dungeon
        self.assertTrue(dungeon.active())
        self.assertEqual((dungeon.index, len(dungeon.rows), dungeon.context['dead']), (0, 39, []))
        self.assertEqual(dungeon.context['phase'], 'active')
        definitions = json.loads((Path(__file__).parent / 'jiuhua_story_npcs.json').read_bytes())
        expected = []
        formations = ((20101001, 280434, 355529, 8), (20101002, 282016, 351292, 8),
                      (20101003, 275945, 346420, 8), (20101005, 276294, 346438, 1),
                      (20101002, 269749, 345313, 6), (20101003, 270403, 342284, 6),
                      (20101005, 269611, 345143, 1), (20101012, 267499, 338129, 1))
        for template, x, y, count in formations:
            spacing = 2 * int(definitions[str(template)]['nPhysicalRadius']) + 20
            offsets = {1: ((0, 0),),
                       6: ((-1, -.5), (0, -.5), (1, -.5), (-1, .5), (0, .5), (1, .5)),
                       8: ((-1, -1), (0, -1), (1, -1), (-1, 0), (0, 0), (1, 0), (-1, 1), (0, 1))}[count]
            expected.extend((template, x + round(dx * spacing), y + round(dy * spacing))
                            for dx, dy in offsets)
        loaded_rows = [(r['template_id'], r['position']['x'], r['position']['y']) for r in dungeon.rows]
        self.assertEqual(loaded_rows, expected)
        self.assertTrue(all(r['position']['layer'] == 0 for r in dungeon.rows))
        self.evidence['loaded_enemy_rows'] = loaded_rows
        row = dungeon.rows[0]
        self.assertEqual((row['template_id'], row['max_hp']), (20101001, 60))
        point = row['position']
        self.place(point['x'] - 40, point['y'], point['layer'], battle=True)
        self.assertEqual({node['row']['boss_id'] for node in dungeon.dungeon_units.values()}, set(range(1, 25)))
        boss = dungeon.dungeon_units[actor_id(dungeon.instance, row['boss_id'])]
        self.assertIsNotNone(boss)
        self.assertEqual((boss['row']['boss_id'], boss['row']['template_id']), (1, 20101001))
        self.assertEqual(boss['hp'], (60, 60))
        self.checkpoint('first_original_template_spawned')

        skills = self.session.active[0]
        combat_packets = []
        for attack in range(24):
            physical, _ = position(boss, self.clock())
            self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
            combat_packets.extend(self.session.handle_request(0x172, combat_fixture.request(
                ROOTS[6], 1000 + attack, boss['actor'], actor=self.role['actor_id'])))
            for _ in range(14):
                self.clock.now += .1
                physical, _ = position(boss, self.clock())
                self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                combat_packets.extend(dungeon.accepted(skills.poll_replies()))
                if boss['hp'][0] == 0:
                    break
                combat_packets.extend(dungeon.poll_replies())
                self.ground_results()
            if boss['hp'][0] == 0:
                break
        self.assertEqual(boss['hp'][0], 0, (boss['hp'], skills.entry_skills.last_result))
        dead = list(dungeon.context['dead'])
        self.assertIn(boss['actor'], dead)
        self.assertEqual(len(dead), len(set(dead)))
        self.assertLess(len(dead), len(dungeon.rows))
        self.assertEqual(set(dead), {actor for actor, node in dungeon.dungeon_units.items()
                                     if node['hp'][0] == 0})
        death_packets = [struct.unpack_from('>Q', packet, 16)[0] for packet in combat_packets
                         if fixture.op(packet) == 0x533]
        self.assertCountEqual(death_packets, dead)
        for actor, node in dungeon.dungeon_units.items():
            self.assertEqual(dungeon.context['hp'][str(actor)], list(node['hp']))
        self.assertEqual(dungeon.context['phase'], 'active')
        held, done = self.checkpoint('first_enemy_dead_event_still_unfinished')
        self.assertEqual((held.quest_id, held.counters), (2, (0,) * 8))
        self.assertEqual(done, {31, 32, 1})
        saved = PurchaseStore(self.store.path, self.store.actor, self.store.policies).state
        self.assertEqual(saved.travel['instance']['dead'], dead)
        self.assertEqual(saved.travel['instance']['hp'], dungeon.context['hp'])
        self.evidence['combat'] = dict(template=row['template_id'], original_hp=row['max_hp'],
            remaining_hp=boss['hp'][0], casts=attack + 1, dead_count=len(dead),
            death_notifications=len(death_packets), spell=ROOTS[6])
        progress = copy.deepcopy(self.store.state.story_opening)
        assets = self.assets()
        self.submit(2, -1)
        self.submit(1, -1)
        self.load(10042)
        self.assertEqual(self.store.state.story_opening, progress)
        self.assertEqual(self.assets(), assets)
        self.assertEqual(dungeon.context['dead'], dead)
        old_instance = dungeon.context['id']
        self.session.close()

        self.fresh()
        resumed = self.select()
        self.assertEqual(resumed['map_id'], 10042)
        self.assertEqual(self.session.travel.disconnected_instance['id'], old_instance)
        self.assertEqual(self.session.travel.disconnected_instance['dead'], dead)
        self.assertEqual(self.session.travel.restored_instance_id, old_instance)
        self.assertEqual(self.store.state.travel['instance']['id'], old_instance)
        self.assertEqual(self.store.state.travel['instance']['dead'], dead)
        self.assertIsNone(self.store.state.travel['pending'])
        self.load(10042)
        self.assertEqual(self.session.dungeon.rows, dungeon.rows)
        self.assertEqual(self.session.dungeon.context['hp'], saved.travel['instance']['hp'])
        self.assertEqual(self.store.state.story_opening, progress)
        self.assertEqual(self.assets(), assets)
        self.submit(2, -1)
        self.assertEqual(self.session.role['level'], 1)
        self.assertEqual(self.session.dungeon.context['id'], old_instance)
        self.evidence['bamboo'] = self.clear_encounter(dead, 0, 1)
        self.assertEqual(self.session.dungeon.context['phase'], 'complete')
        held, done = self.checkpoint('same_instance_cold_resume_all_39_dead')
        self.assertEqual((held.quest_id, held.counters), (2, (1,) + (0,) * 7))
        self.assertEqual(done, {31, 32, 1})
        self.submit(2, -1)
        dungeon = self.session.dungeon
        self.clock.now += 4
        point = dungeon.rows[-1]['position']
        self.sample(point['x'] - 40, point['y'], point['layer'])
        dungeon.poll_replies()
        self.assertIsNotNone(dungeon.return_at)
        self.clock.now = dungeon.return_at
        returning = dungeon.poll_replies()
        returned = decode_scene(next(p for p in returning if fixture.op(p) == 0x3fd))
        self.assertEqual(returned['map_id'], 10001)
        pending = copy.deepcopy(self.store.state.travel['pending'])
        self.assertEqual(pending['scope'], 'instance_exit')
        self.assertEqual(pending['previous_instance']['phase'], 'complete')
        self.assertEqual(self.send(0xd47, struct.pack('>III', 10042, 0, 0)), [])
        self.assertEqual(self.store.state.travel['pending'], pending)
        self.load(10001)
        self.assertIsNone(self.store.state.travel['pending'])
        self.assertIsNone(self.store.state.travel['instance'])
        self.place(returned['x'], returned['y'])
        before = self.assets()
        self.submit(2)
        self.assertEqual(self.store.state.story_opening['quest'], 3)
        self.assertEqual(self.store.state.wallets['bound_silver'], before[0]['bound_silver'] + 45)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 2002009),
                         sum(i.count for i in before[1] if i.template_id == 2002009) + 5)
        paid = self.assets()
        self.submit(2, -1)
        self.assertEqual(self.assets(), paid)
        self.checkpoint('quest2_submitted_reward_once')

        self.submit(3, -1)
        actor = self.meet(146)
        packets = self.send(q.NPC_TALK_REQ, struct.pack('>IQi', 3, actor, 0))
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, packets))
        progress = copy.deepcopy(self.store.state.story_opening)
        duplicate = self.send(q.NPC_TALK_REQ, struct.pack('>IQi', 3, actor, 0))
        self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, duplicate))
        self.assertEqual(self.store.state.story_opening, progress)
        before = self.assets()
        self.submit(3)
        self.assertEqual(self.store.state.story_opening['quest'], 4)
        self.assertEqual(self.store.state.wallets['bound_silver'], before[0]['bound_silver'] + 65)
        paid = self.assets()
        self.submit(3, -1)
        self.submit(4, -1)
        self.assertEqual(self.assets(), paid)
        self.checkpoint('quest3_dialogue_submitted_reward_once')

        self.place(270300, 329300)
        self.assertIsNone(self.store.state.travel['instance'])
        entering = self.quick.story.poll()
        water = decode_scene(next(p for p in entering if fixture.op(p) == 0x3fd))
        self.assertEqual(water['map_id'], 10041)
        self.load(10041)
        self.place(water['x'], water['y'])
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.meet(238)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.assertEqual(len(self.session.dungeon.rows), 26)
        self.evidence['water'] = self.clear_encounter([], 1, 2)
        self.submit(4, -1)
        self.meet(237)
        self.session.dungeon.poll_replies()
        self.assertEqual(self.store.state.story_opening['bits'], 3)
        self.submit(4, -1)
        for x, y, layer in ((287904, 309970, 1), (289905, 309970, 0), (287949, 318528, 0)):
            self.sample(x, y, layer)
            self.assertFalse(self.session.dungeon.water_poll())
            self.assertEqual(self.store.state.story_opening['bits'], 3)
        self.sample(289904, 311970)
        self.assertTrue(self.session.dungeon.water_poll())
        self.assertEqual(self.store.state.story_opening['bits'], 4)
        self.submit(4, -1)
        exiting = self.session.dungeon.water_poll()
        self.assertIn(0x3fd, map(fixture.op, exiting))
        self.load(10001)
        self.assertIsNone(self.store.state.travel['instance'])
        before = self.assets()
        self.submit(4)
        self.assertEqual(self.store.state.story_opening['quest'], 17)
        self.assertEqual(self.store.state.wallets['bound_silver'], before[0]['bound_silver'] + 90)
        self.assertEqual(sum(i.template_id == 6005001 and i.flags == 1 for i in self.store.state.items),
                         sum(i.template_id == 6005001 and i.flags == 1 for i in before[1]) + 1)
        self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 2002013),
                         sum(i.count for i in before[1] if i.template_id == 2002013) + 5)
        paid = self.assets()
        for qid in (1, 2, 3, 4, 17):
            self.submit(qid, -1)
        self.assertEqual(self.assets(), paid)
        self.assertEqual(self.store.state.wallets['bound_silver'],
                         self.evidence['initial_bound_silver'] + 220)
        self.checkpoint('quest4_submitted_stop_at_public17')
        progress = copy.deepcopy(self.store.state.story_opening)
        self.session.close()
        self.fresh()
        final_scene = self.select()
        self.assertEqual(final_scene['map_id'], 10001)
        self.load(10001)
        self.assertEqual(self.store.state.story_opening, progress)
        self.assertEqual(self.assets(), paid)
        self.submit(4, -1)
        held, done = self.checkpoint('final_cold_login_rewards_unchanged')
        self.assertEqual((held.quest_id, held.counters), (17, (0,) * 8))
        self.assertEqual(done, {31, 32, 1, 2, 3, 4})
        self.evidence.update(samples_received=self.samples, height_results_received=self.height_results,
            level=self.session.role['level'], cold_resume_map=resumed['map_id'],
            final_map=final_scene['map_id'], quest_rewards_silver=[20, 45, 65, 90],
            final_receipt_count=len(self.store.state.story_opening['receipt']),
            duplicate_rewards=False, offline_bamboo_complete=True,
            original_server_success_verified=False)
        print(json.dumps(self.evidence, ensure_ascii=True))


    def continue_created_school_intro(self):
        import entity_protocol as wire
        from story_opening import story_path
        from story_places import TOURS
        story, dungeon = self.quick.story, self.session.dungeon
        self.submit(25200, -1)
        self.talk_target(25200, 0, 8)
        self.commit_next(25200, 25201)
        self.clear_public_targets(25201, {20130018: 20, 20130019: 2})
        self.commit_next(25201, 25202)
        for qid, index, slot, following in ((25202, 3, 42, 25203),
                (25203, 4, 43, 25204), (25204, 5, 42, 25205)):
            self.talk_target(qid, index, slot)
            self.commit_next(qid, following)
        guide = self.meet(4)
        self.assertFalse(story.poll())
        self.send(0x151a, struct.pack('>QiI', guide + 1, 2013002703, 0))
        self.assertIsNone(self.store.state.travel['pending'])
        entered = self.send(0x151a, struct.pack('>QiI', guide, 2013002703, 0))
        self.assertIn(0x3fd, map(fixture.op, entered))
        token = self.store.state.travel['pending']['token']
        self.send(0x151a, struct.pack('>QiI', guide, 2013002703, 0))
        self.assertEqual(self.store.state.travel['pending']['token'], token)
        self.load(13834)
        tour = TOURS[13834]
        started = dungeon.reference_run_started
        self.clock.now = started + tour.duration - .01
        self.assertFalse(dungeon.poll_replies())
        self.submit(25205, -1)
        self.clock.now = started + tour.duration
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.load(10034)
        self.commit_next(25205, 25206)
        self.sample(105361, 140279, 1)
        story.poll()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.submit(25206, -1)
        self.sample(105361, 140279)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, story.poll()))
        self.commit_next(25206, 25070)
        self.commit_next(25070, 25210)

        self.sample(105361, 140279)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        self.load(13809)
        pond = dungeon.school_event
        self.assertEqual(pond.step, 0)
        self.submit(25210, -1)
        self.meet(6)
        self.assertIn(0x138d, map(fixture.op, dungeon.poll_replies()))
        self.assertEqual(pond.step, 1)
        self.finish_dialogue(pond)
        for step in (1, 2):
            obj = pond.objects[step]
            x, y, z = obj.position
            self.sample(x, y, obj.layer, physical_z=z)
            dungeon.poll_replies()
            entity = pond.entity
            self.assertEqual(entity.instance, obj.instance)
            body = struct.pack('>iQQ', 1, entity.actor, self.role['actor_id'])
            self.sample(x + obj.radius + 1, y, obj.layer, physical_z=z)
            self.assertNotIn(0x15f, map(fixture.op, self.send(wire.ACTIVATE_REQ, body)))
            self.assertIsNone(pond.finish_at)
            self.sample(x, y, obj.layer, physical_z=z)
            self.assertIn(0x15f, map(fixture.op, self.send(wire.ACTIVATE_REQ, body)))
            self.assertFalse(self.send(wire.ACTIVATE_REQ, body))
            finish = pond.finish_at
            self.clock.now = finish - .01
            self.sample(x, y, obj.layer, physical_z=z)
            self.assertFalse(dungeon.poll_replies())
            self.assertEqual(pond.step, step)
            self.clock.now = finish
            self.sample(x, y, obj.layer, physical_z=z)
            collected = dungeon.poll_replies()
            self.assertIn(wire.ACTIVATE_NOTIFY, map(fixture.op, collected))
            self.assertEqual(pond.step, step + 1)
            self.send(wire.ACTIVATE_REQ, body)
            self.assertEqual(pond.step, step + 1)
        self.finish_dialogue(pond, physical_z=51999)
        self.meet(6)
        dungeon.poll_replies()
        self.assertEqual(pond.step, 3)
        self.assertIn(0x3fd, map(fixture.op, self.finish_dialogue(pond)))
        self.assertEqual(pond.step, 4)
        self.load(10034)
        self.commit_next(25210, 25211)
        self.talk_target(25211, 1, 5)
        self.commit_next(25211, 25071)
        self.commit_next(25071, 25072)

        self.sample(105397, 148658)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        self.load(13810)
        temple = dungeon.school_event
        self.sample(105401, 152112)
        self.assertFalse(dungeon.poll_replies())
        self.submit(25072, -1)
        monk = self.meet(7)
        self.assertIn(0x138d, map(fixture.op, dungeon.poll_replies()))
        spoken = self.finish_dialogue(temple)
        self.assertIn(temple.cue(651880, monk), spoken)
        self.assertEqual(temple.step, 1)
        for x, y, layer in ((105710, 151358, 0), (105401, 152112, 1), (105701, 152112, 0)):
            self.sample(x, y, layer)
            self.assertFalse(dungeon.poll_replies())
            self.assertEqual(temple.step, 1)
        self.sample(105700, 152112)
        self.assertIn(temple.cue(651826), dungeon.poll_replies())
        self.assertEqual(temple.step, 1)
        self.assertIn(temple.cue(651829), self.finish_dialogue(temple))
        self.assertEqual(temple.step, 2)
        self.place(106010, 151358)
        self.assertTrue({self.world.points[str(slot)]['actor'] for slot in (7, 8, 9)} <= self.world.visible)
        for x, y, layer in ((105401, 152112, 0), (105710, 151358, 1), (106010, 151358, 0)):
            self.sample(x, y, layer)
            self.assertFalse(dungeon.poll_replies())
            self.assertEqual(temple.step, 2)
        self.sample(106009, 151358)
        self.assertIn(temple.cue(652011), dungeon.poll_replies())
        self.assertEqual(temple.step, 2)
        self.submit(25072, -1)
        greeted = self.finish_dialogue(temple)
        self.assertIn(temple.cue(651670, self.world.points['8']['actor']), greeted)
        self.assertIn(temple.cue(651898), greeted)
        self.assertEqual((self.world.points['8']['x'], self.world.points['8']['y']), (105689, 150716))
        self.assertEqual(temple.step, 3)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10034)
        self.commit_next(25072, 25212)
        for qid, index, following in ((25212, 0, 25213), (25213, 1, 25214)):
            self.talk_target(qid, index, 59)
            self.commit_next(qid, following)
        since = self.store.state.story_opening['since']
        self.clock.now = since + 24
        story.poll()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.submit(25214, -1)
        self.clock.now = since + 25
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, story.poll()))
        self.commit_next(25214, 25073)
        self.commit_next(25073, 25196)
        self.submit(25196, -1)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'world_experience'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.submit(25072, -1)
        self.submit(25196, -1)
        held, done = self.checkpoint('cold_login_after_temple_stop_training25196')
        path = story_path(25196)
        self.assertEqual((held.quest_id, held.counters), (25196, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25196)]))
        self.assertEqual(self.store.state.wallets['bound_silver'], 1001276)
        self.assertEqual(len(self.store.state.story_opening['receipt']), 13)

    def recover_created_role(self):
        if self.store.state.powers[0][0] > 0:
            return
        dungeon = self.session.dungeon
        before = copy.deepcopy(self.store.state.story_opening)
        dead = list(dungeon.context['dead'])
        packets = dungeon.poll_replies()
        self.assertIsNotNone(dungeon.dead_at)
        self.clock.now = max(self.clock.now, dungeon.dead_at)
        x, y, _, layer = self.world.position
        self.sample(x, y, layer)
        packets += dungeon.poll_replies()
        self.assertIn(0x53d, map(fixture.op, packets))
        self.assertGreater(self.store.state.powers[0][0], 0)
        self.assertEqual(self.store.state.story_opening, before)
        self.assertEqual(dungeon.context['dead'], dead)
        self.evidence['natural_revives'] = self.evidence.get('natural_revives', 0) + 1

    def continue_created_luohan(self):
        from native_dungeon_units import rows as combat_units, target
        from story_opening import story_path
        story, dungeon = self.quick.story, self.session.dungeon
        self.submit(25196, -1)
        self.sample(101788, 167588)
        self.assertIn(0x3fd, map(fixture.op, story.poll()))
        self.load(13811)
        event = dungeon.school_event
        self.assertEqual([r['template_id'] for r in dungeon.rows], [20130068] * 24 + [20130260] * 8)
        self.place(101257, 169110)
        self.assertTrue({self.world.points[str(slot)]['actor'] for slot in range(25, 38)} <= self.world.visible)
        for x, layer in ((101557, 0), (101257, 1)):
            self.sample(x, 169110, layer)
            dungeon.poll_replies()
            self.assertEqual((event.step, event.next_line), (0, 0))
        self.sample(101556, 169110)
        opened = dungeon.poll_replies() + self.finish_dialogue(event)
        self.assertIn(event.cue(656380), opened)
        self.assertEqual(event.step, 1)
        skills = self.session.active[0]
        killed = set()
        targets = {actor_id(dungeon.instance, row['boss_id']) for row in dungeon.rows}
        casts = 0
        demonstrations = 0

        def record(packets):
            for packet in packets:
                if fixture.op(packet) != 0x533:
                    continue
                actor = struct.unpack_from('>Q', packet, 16)[0]
                self.assertIn(actor, targets)
                self.assertNotIn(actor, killed)
                self.assertEqual(target(dungeon, actor)['hp'][0], 0)
                killed.add(actor)
            self.assertEqual(set(dungeon.context['dead']), killed)
            self.assertEqual(len(dungeon.context['dead']), len(killed))
            for actor, node in combat_units(dungeon):
                self.assertEqual(dungeon.context['hp'][str(actor)], list(node['hp']))

        for index, row in enumerate(dungeon.rows):
            if index == 12:
                self.assertEqual(event.step, 13)
                self.clock.now += 4
                self.sample(101257, 169110)
                taught = dungeon.poll_replies() + self.finish_dialogue(event)
                self.assertIn(event.cue(657235), taught)
                self.assertIn(skills.learn_packet, taught)
                self.assertEqual(event.step, 14)
                self.assertGreaterEqual(self.store.state.powers[4][0], 500)
                self.checkpoint('first12_defeated_original_lesson_finished')
            point = row['position']
            self.place(point['x'] - 40, point['y'], point['layer'], battle=True)
            self.recover_created_role()
            boss = dungeon.boss
            self.assertIsNotNone(boss, (index, dungeon.index, dungeon.pending_height))
            self.assertEqual(boss['row']['boss_id'], row['boss_id'])
            self.assertGreater(boss['hp'][0], 0)
            actor = boss['actor']
            if index == 12:
                before = self.store.state.powers[4][0]
                raw = combat_fixture.request(11013500, 60000, actor, actor=self.role['actor_id'])
                record(self.session.handle_request(0x172, raw))
                self.assertTrue(skills.entry_skills.last_result['accepted'], skills.entry_skills.last_result)
                self.assertEqual(self.store.state.powers[4][0], before - 500)
                demonstrations += 1
                repeated = self.assets()
                record(self.session.handle_request(0x172, raw))
                self.assertEqual(self.assets(), repeated)
                self.assertEqual(self.store.state.powers[4][0], before - 500)
                self.assertEqual(event.step, 15)
                for _ in range(70):
                    self.clock.now += .1
                    physical, _ = position(boss, self.clock())
                    self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                    record(dungeon.accepted(skills.poll_replies()))
                self.assertLess(boss['hp'][0], boss['hp'][1])
            for _ in range(150):
                if self.store.state.powers[0][0] <= 0:
                    self.recover_created_role()
                    boss = dungeon.boss
                if boss['hp'][0] == 0:
                    break
                casts += 1
                physical, _ = position(boss, self.clock())
                self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                record(self.session.handle_request(0x172, combat_fixture.request(
                    ROOTS[6], 61000 + casts, actor, actor=self.role['actor_id'])))
                for _ in range(14):
                    self.clock.now += .1
                    physical, _ = position(boss, self.clock())
                    self.sample(round(physical[0]) - 40, round(physical[1]), physical[3])
                    record(dungeon.accepted(skills.poll_replies()))
            self.assertEqual(boss['hp'][0], 0, (index, skills.entry_skills.last_result))
            self.assertIn(actor, killed)
            self.assertEqual(event.step, index + 2 if index < 12 else 14 + 2 * (index - 11) + 1)
            self.submit(25196, -1)
        self.assertEqual((len(killed), event.step), (32, 55))
        self.checkpoint('all32_naturally_defeated_demonstration_done_thanks_pending')
        self.clock.now += 4
        self.sample(101257, 169110)
        dungeon.poll_replies()
        self.meet(25)
        thanked = dungeon.poll_replies() + self.finish_dialogue(event)
        self.assertIn(event.cue(657635), thanked)
        self.assertEqual(event.step, 56)
        self.assertEqual(dungeon.context['phase'], 'complete')
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10034)
        self.commit_next(25196, 25197)
        self.assertEqual(self.store.state.story_opening['skill_grants']['25196']['skills'], [11013500])
        self.sample(105358, 176595, 1)
        story.poll()
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.submit(25197, -1)
        self.sample(105358, 176595)
        self.assertIn(q.EVENT_NOTIFY, map(fixture.op, story.poll()))
        self.commit_next(25197, 25074)
        self.commit_next(25074, 25215)
        self.assertEqual(self.store.state.story_opening['skill_grants']['25074']['skills'], [1101700])
        self.submit(25215, -1)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.submit(25074, -1)
        self.submit(25215, -1)
        held, done = self.checkpoint('cold_login_after_luohan_parent25074_stop_25215')
        path = story_path(25215)
        self.assertEqual((held.quest_id, held.counters), (25215, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25215)]))
        self.evidence["continuous_luohan"] = dict(casts=casts, demonstrations=demonstrations, deaths=len(killed))

    def continue_created_venerables(self):
        from native_buff_protocol import build_buff_add, build_buff_remove
        from story_opening import story_path
        original_powers = copy.deepcopy(self.store.state.powers)
        medicine = sum(item.count for item in self.store.state.items
            if item.template_id == 2002013 and item.flags == 1)
        for qid, index, slot in ((25215, 0, 60), (25216, 1, 61)):
            self.submit(qid, -1)
            self.submit(25075, -1)
            actor = self.meet(slot)
            point = self.world.points[str(slot)]
            saved = self.store.path.read_bytes()
            for request_index, x, layer in ((index + 1, point['x'], point['layer']),
                    (index, point['x'], point['layer'] + 1),
                    (index, point['x'] + 10000, point['layer'])):
                self.sample(x, point['y'], layer)
                rejected = self.send(q.NPC_TALK_REQ, struct.pack('>IQi', qid, actor, request_index))
                self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, rejected))
                self.assertEqual(self.store.path.read_bytes(), saved)
            self.sample(point['x'], point['y'], point['layer'])
            request = struct.pack('>IQi', qid, actor, index)
            self.assertIn(q.EVENT_NOTIFY, map(fixture.op, self.send(q.NPC_TALK_REQ, request)))
            self.assertEqual(self.store.state.story_opening['bits'], 1)
            saved = self.store.path.read_bytes()
            self.assertNotIn(q.EVENT_NOTIFY, map(fixture.op, self.send(q.NPC_TALK_REQ, request)))
            self.assertEqual(self.store.path.read_bytes(), saved)
            if qid == 25215:
                self.commit_next(qid, 25216)
            else:
                self.clock.now = float(int(self.clock()) + 1)
                committed = self.submit(qid)
                self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']),
                    (25075, 0))
                self.submit(qid, -1)
        story = self.quick.story
        _, stage, buff, serial, until = story.bridge_effect
        self.assertEqual((stage, buff, until - self.clock()), (25075, 18072, 5))
        self.assertIn(build_buff_add(self.store.actor, buff, self.store.actor, serial, 5000), committed)
        self.checkpoint('both_formal_talks_complete_original_five_second_bridge_effect')
        saved = copy.deepcopy(self.store.state)
        self.clock.now += 2
        self.session.close()
        self.fresh()
        self.select()
        resumed = self.load(10034) + self.quick.story.poll()
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        story = self.quick.story
        _, stage, buff, serial, restored_until = story.bridge_effect
        self.assertEqual((stage, buff, restored_until), (25075, 18072, until))
        self.assertIn(build_buff_add(self.store.actor, buff, self.store.actor, serial, 3000), resumed)
        self.assertFalse(story.poll())
        self.commit_next(25075, 25220)
        self.assertEqual(sum(item.count for item in self.store.state.items
            if item.template_id == 2002013 and item.flags == 1), medicine + 5)
        self.assertEqual(self.store.state.powers, original_powers)
        self.clock.now = until - .001
        self.assertFalse(story.poll())
        self.clock.now = until
        self.assertIn(build_buff_remove(self.store.actor, buff, serial), story.poll())
        self.assertIsNone(story.bridge_effect)
        self.submit(25220, -1)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
        self.assertIsNone(self.quick.story.bridge_effect)
        self.submit(25075, -1)
        self.submit(25220, -1)
        held, done = self.checkpoint('cold_login_after_parent25075_stop_25220')
        path = story_path(25220)
        self.assertEqual((held.quest_id, held.counters), (25220, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25220)]))

    def continue_created_chan_cave(self):
        from npc_protocol import build_npc_function_response
        from story_opening import story_path
        self.submit(25220, -1)
        self.submit(25076, -1)
        self.sample(118715, 220467)
        self.assertIn(0x3fd, map(fixture.op, self.quick.story.poll()))
        self.load(13812)
        dungeon = self.session.dungeon
        event = dungeon.school_event
        self.assertEqual(event.step, 0)
        self.place(121749, 224031, battle=True)
        self.assertIn(self.world.points['2']['actor'], self.world.visible)
        self.assertEqual((event.step, event.next_line), (0, 0))
        self.sample(121449, 224031, 1)
        dungeon.poll_replies()
        self.assertEqual((event.step, event.next_line), (0, 0))
        self.sample(121748, 224031)
        found = dungeon.poll_replies() + self.finish_dialogue(event)
        self.assertIn(event.cue(657140), found)
        self.assertEqual(event.step, 1)
        self.sample(122520, 225757, 1)
        dungeon.poll_replies()
        self.assertEqual((event.step, event.next_line), (1, 0))
        self.sample(122520, 225757)
        invited = dungeon.poll_replies() + self.finish_dialogue(event)
        monk = self.world.points['2']['actor']
        self.assertIn(event.cue(656873, monk), invited)
        self.assertEqual(event.step, 2)
        self.clock.now += 65
        self.sample(122520, 225757)
        dungeon.poll_replies()
        self.assertEqual((event.step, event.next_line), (2, 0))
        self.assertIsNone(self.quick.story.meditation)
        self.meet(2)
        early = self.send(0x151a, struct.pack('>QiI', monk, 2013004907, 0))
        self.assertIn(build_npc_function_response(monk, 2013004907, error=-1), early)
        skills = self.session.active[0]
        entry = skills.entry_skills
        sit_inputs = 0

        def sit():
            nonlocal sit_inputs
            sit_inputs += 1
            self.sample(122520, 225757)
            self.session.handle_request(0x172, combat_fixture.request(
                2104001, 7200 + sit_inputs, 0, actor=self.role['actor_id']))
            self.assertTrue(entry.last_result['accepted'], entry.last_result)

        sit()
        interrupted_start = self.clock()
        self.assertIn(event.cue(657095), dungeon.poll_replies())
        self.clock.now = interrupted_start + 59
        self.sample(122520, 225757, 1)
        interrupted = dungeon.poll_replies()
        self.assertIn(event.cue(657098), interrupted)
        self.assertEqual((event.step, event.next_line), (2, 0))
        self.assertFalse(event.lines)
        self.assertIsNone(self.quick.story.meditation)
        self.sample(122520, 225757)
        sit()
        self.assertNotIn('1102', entry.state['buffs'].get(str(entry.actor), {}))
        self.clock.now += 2
        sit()
        seated_start = self.clock()
        meditated = dungeon.poll_replies()
        while event.lines and event.next_line <= seated_start + 59.999:
            self.clock.now = max(self.clock.now, event.next_line)
            self.sample(122520, 225757)
            meditated += dungeon.poll_replies()
        self.clock.now = seated_start + 59.999
        self.sample(122520, 225757)
        meditated += dungeon.poll_replies()
        self.assertEqual(event.step, 2)
        self.assertFalse(event.seated_minute)
        self.submit(25220, -1)
        meditated += self.finish_dialogue(event)
        self.assertIn(event.cue(657056, monk), meditated)
        self.assertTrue(event.seated_minute)
        self.assertEqual(event.step, 3)
        seated_elapsed = self.clock() - seated_start
        self.assertAlmostEqual(seated_elapsed, 70.958, places=4)
        self.checkpoint('formal_meditation_interrupted59_then_original_full_lesson_completed')

        def cold_reenter(step):
            saved = copy.deepcopy(self.store.state)
            self.session.close()
            self.fresh()
            self.select()
            self.load(10034)
            self.assertIsNone(self.store.state.travel['instance'])
            for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
                self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
            self.submit(25220, -1)
            self.sample(118715, 220467)
            self.assertIn(0x3fd, map(fixture.op, self.quick.story.poll()))
            self.load(13812)
            current = self.session.dungeon.school_event
            self.assertEqual(current.step, step)
            return self.session.dungeon, current

        dungeon, event = cold_reenter(3)
        monk = self.meet(2)
        answer = struct.pack('>QiI', monk, 2013004907, 0)
        saved = self.store.path.read_bytes()
        point = self.world.points['2']
        self.sample(point['x'], point['y'], point['layer'] + 1)
        self.assertIn(build_npc_function_response(monk, 2013004907, error=-1), self.send(0x151a, answer))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.sample(point['x'], point['y'], point['layer'])
        self.assertIn(build_npc_function_response(monk, 2013004906, error=0),
            self.send(0x151a, struct.pack('>QiI', monk, 2013004906, 0)))
        self.assertEqual(event.step, 3)
        self.assertIn(build_npc_function_response(monk, 2013004907, error=0), self.send(0x151a, answer))
        self.assertEqual(event.step, 4)
        self.assertIn(build_npc_function_response(monk, 2013004907, error=-1), self.send(0x151a, answer))
        self.checkpoint('original_answer_function_done_closing_pending')
        dungeon, event = cold_reenter(4)
        self.meet(2)
        farewell = dungeon.poll_replies() + self.finish_dialogue(event)
        self.assertIn(event.cue(657123), farewell)
        self.assertEqual((event.step, dungeon.context['phase']), (5, 'complete'))
        self.assertIn(0x3fd, map(fixture.op, dungeon.poll_replies()))
        self.load(10034)
        self.commit_next(25220, 25076)
        self.commit_next(25076, 25225)
        self.assertTrue(any(item.template_id == 7006002 and item.flags == 1 for item in self.store.state.items))
        self.submit(25225, -1)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
        self.assertTrue({11013500, 1101700} <= set(self.session.profile['skills']))
        self.submit(25076, -1)
        self.submit(25225, -1)
        held, done = self.checkpoint('cold_login_after_chan_cave_parent25076_stop_25225')
        path = story_path(25225)
        self.assertEqual((held.quest_id, held.counters), (25225, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25225)]))

    def continue_created_ginkgo(self):
        import entity_protocol as wire
        from story_opening import story_path
        original_powers = copy.deepcopy(self.store.state.powers)
        self.submit(25225, -1)
        self.submit(25077, -1)
        self.talk_target(25225, 0, 62)
        self.commit_next(25225, 25226)
        self.submit(25226, -1)
        self.sample(163800, 225961, physical_z=65508)
        entered = self.quick.story.poll()
        self.assertEqual(list(map(fixture.op, entered)).count(wire.ENTER), 9)
        gathering = self.quick.story.gathering
        self.assertEqual((gathering.skill, gathering.duration_ms, gathering.refresh_seconds), (900202, 1000, 8))
        leaves = {obj.instance: obj for obj in gathering.points.values()}
        self.assertEqual(set(leaves), {40009, 40010, 40011, 40012, 40013, 40014, 40015, 40058, 40060})
        leaf = leaves[40009]
        activations = 0

        def pick(obj):
            nonlocal activations
            activations += 1
            return self.send(wire.ACTIVATE_REQ, struct.pack('>iQQ', 1, obj.actor, self.role['actor_id']))

        saved = self.store.path.read_bytes()
        for x, layer, z in ((leaf.x + 201, leaf.layer, leaf.z),
                (leaf.x, leaf.layer + 1, leaf.z), (leaf.x, leaf.layer, leaf.z + 201)):
            self.sample(x, leaf.y, layer, physical_z=z)
            self.assertIn(wire.build_activate_notify(leaf.actor, self.store.actor, -1), pick(leaf))
            self.assertIsNone(gathering.collecting)
            self.assertEqual(self.store.path.read_bytes(), saved)
        self.sample(leaf.x + 200, leaf.y, leaf.layer, physical_z=leaf.z)
        self.assertIn(wire.build_collect_phase(900202, self.store.actor, leaf.actor, 2, 1000), pick(leaf))
        self.assertFalse(pick(leaf))
        deadline = gathering.collecting[1]
        self.clock.now = deadline - .001
        self.sample(leaf.x + 200, leaf.y, leaf.layer, physical_z=leaf.z)
        self.assertNotIn(wire.ACTIVATE_NOTIFY, map(fixture.op, self.quick.story.poll()))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertIn(wire.build_collect_phase(900202, self.store.actor, leaf.actor, 0x200),
            self.send(0x17c, b'\0'))
        self.assertIsNone(gathering.collecting)
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
        pick(leaf)
        self.clock.now = gathering.collecting[1]
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z + 201)
        self.assertIn(wire.build_collect_phase(900202, self.store.actor, leaf.actor, 0x200), self.quick.story.poll())
        self.assertEqual(self.store.state.story_opening['bits'], 0)
        self.assertIsNone(gathering.collecting)
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
        pick(leaf)
        self.clock.now = gathering.collecting[1]
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
        collected = self.quick.story.poll()
        self.assertIn(wire.build_collect_phase(900202, self.store.actor, leaf.actor, 0x400), collected)
        self.assertIn(wire.build_activate_notify(leaf.actor, self.store.actor, 0), collected)
        self.assertIn(q.build_events([(1, (25226, 0, 1, None))]), collected)
        self.assertIn(wire.build_leave(leaf.actor), collected)
        self.assertEqual(self.store.state.story_opening['bits'], 1)
        self.assertIn(wire.build_activate_notify(leaf.actor, self.store.actor, -1), pick(leaf))
        refresh_at = self.store.state.story_opening['picked']['40009'] / 1000
        self.assertAlmostEqual(refresh_at - self.clock(), 8, delta=.001)
        self.submit(25226, -1)
        self.checkpoint('first_ginkgo_collected_original_refresh_pending')
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
        resumed = self.quick.story.poll()
        self.assertEqual(list(map(fixture.op, resumed)).count(wire.ENTER), 8)
        gathering = self.quick.story.gathering
        leaves = {obj.instance: obj for obj in gathering.points.values()}
        self.clock.now = refresh_at - .001
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
        self.assertNotIn(wire.build_enter(leaves[40009]), self.quick.story.poll())
        self.clock.now = refresh_at
        self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
        self.assertIn(wire.build_enter(leaves[40009]), self.quick.story.poll())
        for count, slot in enumerate((40009, 40010, 40058, 40060), 2):
            leaf = leaves[slot]
            self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
            self.quick.story.poll()
            self.assertIn(wire.build_collect_phase(900202, self.store.actor, leaf.actor, 2, 1000), pick(leaf))
            self.assertFalse(pick(leaf))
            deadline = gathering.collecting[1]
            self.clock.now = deadline - .001
            self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
            self.assertNotIn(wire.ACTIVATE_NOTIFY, map(fixture.op, self.quick.story.poll()))
            self.assertEqual(self.store.state.story_opening['bits'], count - 1)
            self.clock.now = deadline
            self.sample(leaf.x, leaf.y, leaf.layer, physical_z=leaf.z)
            collected = self.quick.story.poll()
            self.assertIn(wire.build_activate_notify(leaf.actor, self.store.actor, 0), collected)
            self.assertIn(q.build_events([(1, (25226, 0, count, None))]), collected)
            self.assertEqual(self.store.state.story_opening['bits'], count)
            self.checkpoint('ginkgo_collected_' + str(count))
        self.assertFalse(gathering.visible)
        self.assertIsNone(gathering.collecting)
        saved = self.store.path.read_bytes()
        self.assertIn(wire.build_activate_notify(leaf.actor, self.store.actor, -1), pick(leaf))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.store.state.powers, original_powers)
        self.commit_next(25226, 25227)
        self.assertNotIn('picked', self.store.state.story_opening)
        self.submit(25227, -1)
        self.submit(25077, -1)
        self.talk_target(25227, 2, 63)
        self.commit_next(25227, 25077)
        self.commit_next(25077, 25078)
        self.assertTrue(any(item.template_id == 7008002 and item.flags == 1 for item in self.store.state.items))
        self.assertEqual(self.store.state.powers, original_powers)
        self.submit(25078, -1)
        saved = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
            self.assertEqual(getattr(self.store.state, name), getattr(saved, name))
        self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
        self.assertTrue({11013500, 1101700} <= set(self.session.profile['skills']))
        self.submit(25077, -1)
        self.submit(25078, -1)
        held, done = self.checkpoint('cold_login_after_ginkgo_parent25077_stop_25078')
        path = story_path(25078)
        self.assertEqual((held.quest_id, held.counters), (25078, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25078)]))

    def continue_created_cliff_guests_night(self):
        import entity_protocol as wire
        import story_shaolin_cliff as cliff
        import story_shaolin_guests as guests
        import story_shaolin_night as night
        from native_air_fact import POLICY as AIR_POLICY
        from static.movement.test_native_jump_cleanup import frame
        from story_opening import story_path
        dungeon = self.session.dungeon
        airborne = False
        current = (165981, 224361, 65513, 0)
        casts = jumps = collection_inputs = 0
        deaths = []
        durations = []

        def ground(x, y, z, layer=0):
            nonlocal current
            current = x, y, z, layer
            self.samples += 1
            payload = dict(self.native_context, kind='npc_player_sample',
                position=[x, y, int(z / 2), layer], physical_position=[x, y, z], z_factor=2,
                source_sequence=self.samples, native_transport=dict(known=True, mode=0),
                native_air=dict(known=True, value=airborne, flags=0x40000 if airborne else 0,
                    forced=0, extra=0, policy=AIR_POLICY))
            self.assertTrue(self.terrain.receive(payload))

        def heights():
            pending, self.sent = self.sent, []
            for message in pending:
                if message['type'] != 'npc_height_query':
                    continue
                result = copy.deepcopy(message['payload'])
                result['kind'] = 'npc_height_result'
                for point in result['points']:
                    point.update(ok=True, physical_z=current[2], wire_z=int(current[2] / 2), z_factor=2)
                self.assertTrue(self.terrain.receive(result))
                self.height_results += 1

        def tick():
            ground(*current)
            for _ in range(3):
                self.world.poll_replies()
                heights()
            return dungeon.poll_replies()

        def play(event, step):
            self.assertEqual(event.step, step)
            started = self.clock()
            packets = []
            for _ in range(100):
                packets += tick()
                if event.step != step:
                    durations.append((event.spec.quest, step, round(self.clock() - started, 6)))
                    return packets
                if event.spec.quest == 25079 and event.tracks is not None and not event.next_line:
                    self.clock.now = max(self.clock.now + .001,
                        event.started + max(times[-1] for times in event.tracks.times.values()))
                else:
                    self.clock.now = max(self.clock.now + .001, event.next_line)
            self.fail(('shaolin dialogue stopped', event.spec.quest, step, event.next_line,
                self.world.position, sorted(self.world.visible)))

        def cold(label):
            nonlocal dungeon
            expected = copy.deepcopy(self.store.state)
            profile = copy.deepcopy(self.session.profile)
            self.session.close()
            self.fresh()
            self.select()
            self.load(10034)
            dungeon = self.session.dungeon
            for name in ('story_opening', 'actor_experience', 'wallets', 'items', 'equipped', 'powers'):
                self.assertEqual(getattr(self.store.state, name), getattr(expected, name))
            self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
            self.assertEqual(self.session.profile['skills'], profile['skills'])
            self.checkpoint(label)

        def enter_area(x, y, z, mid):
            before = copy.deepcopy(self.store.state.story_opening)
            ground(x, y, z, 1)
            self.quick.story.poll()
            self.assertIsNone(self.store.state.travel['pending'])
            self.assertEqual(self.store.state.story_opening, before)
            ground(x, y, z)
            self.assertIn(0x3fd, map(fixture.op, self.quick.story.poll()))
            self.load(mid)
            return dungeon.school_event

        def jump():
            nonlocal jumps
            jumps += 1
            ground(*current)
            self.session.handle_request(0x172, frame(1105013, self.role['actor_id'], 58000 + jumps))
            self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'],
                self.session.active[0].entry_skills.last_result)

        self.submit(25078, -1)
        event = enter_area(165981, 224361, 65513, 13813)
        ground(168500, 223857, 65216)
        tick()
        self.assertEqual(event.step, cliff.ENTRY)
        ground(168099, 223857, 65216)
        self.assertIn(event.cue(651072), play(event, cliff.ENTRY))
        self.clock.now += 60
        tick()
        self.assertEqual(event.step, cliff.MEDITATE)
        self.session.handle_request(0x172, combat_fixture.request(2104001, 57999, 0,
            actor=self.role['actor_id']))
        self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'],
            self.session.active[0].entry_skills.last_result)
        ground(168099, 223857, 65216, 1)
        tick()
        self.assertEqual(event.step, cliff.MEDITATE)
        ground(168099, 223857, 65216)
        tick()
        self.assertEqual(event.step, cliff.OBSERVE)
        self.assertIn(event.cue(651086), play(event, cliff.OBSERVE))
        ground(172769, 224996, 65333)
        self.assertIn(event.cue(658541, self.world.points['5']['actor']), play(event, cliff.QUESTION))
        for _ in range(4):
            tick()
        self.assertIsNotNone(event.tracks)
        self.clock.now = event.started + event.tracks.times['5'][-1] + .001
        ground(167765, 235862, 65513)
        tick()
        self.assertEqual(event.step, cliff.CHASE)
        self.submit(25078, -1)
        ground(172769, 224996, 65333)
        jump()
        airborne = True
        ground(171040, 232344, 65790)
        tick()
        self.assertEqual(event.step, cliff.AIRBORNE)
        ground(167765, 235862, 65513)
        tick()
        self.assertEqual(event.step, cliff.AIRBORNE)
        airborne = False
        tick()
        self.assertEqual(event.step, cliff.CONFRONT)
        self.assertIn(event.cue(658636, self.world.points['5']['actor']), play(event, cliff.CONFRONT))
        ground(168096, 233785, 65519)
        for _ in range(4):
            tick()
        boss, = dungeon.dungeon_units.values()
        self.assertEqual((boss['row']['template_id'], boss['hp']), (20130223, (41, 41)))
        skills = self.session.active[0]
        for _ in range(80):
            if boss['hp'][0] == 0:
                break
            self.assertGreater(self.store.state.powers[0][0], 0)
            casts += 1
            physical, _ = position(boss, self.clock())
            ground(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
            raw = combat_fixture.request(ROOTS[6], 59000 + casts, boss['actor'], actor=self.role['actor_id'])
            packets = self.session.handle_request(0x172, raw)
            for _ in range(20):
                self.clock.now += .1
                physical, _ = position(boss, self.clock())
                ground(round(physical[0]) - 40, round(physical[1]), round(physical[2]), physical[3])
                packets += dungeon.accepted(skills.poll_replies())
            deaths += [struct.unpack_from('>Q', p, 16)[0] for p in packets if fixture.op(p) == 0x533]
        self.assertEqual(boss['hp'][0], 0, skills.entry_skills.last_result)
        self.assertEqual(deaths, [boss['actor']])
        self.assertEqual(event.step, cliff.INTERROGATE)
        self.assertIn(event.cue(658741), play(event, cliff.INTERROGATE))
        self.assertIn(0x3fd, map(fixture.op, tick()))
        self.load(10034)
        self.commit_next(25078, 25079)
        cold('cliff_parent25078_completed_cold_login')
        self.submit(25078, -1)
        self.submit(25079, -1)

        event = enter_area(157911, 233069, 65661, 13814)
        ground(161045, 232359, 65896, 1)
        tick()
        self.assertEqual(event.step, guests.MEET)
        ground(161045, 232359, 65896)
        for step in (guests.MEET, guests.RECOUNT, guests.LU, guests.LINGKU, guests.CHENZHOU, guests.LINGJING):
            play(event, step)
        ground(159399, 232368, 65896)
        self.assertIn(event.cue(649969, self.world.points['6']['actor']), play(event, guests.DISPUTE))
        ground(159176, 232451, 65896)
        tick()
        self.assertEqual(event.step, guests.ORDERS)
        mentor = self.world.points['17']['actor']
        self.send(0xcdc, struct.pack('>Q', mentor))
        self.assertEqual(self.world.talking, mentor)
        self.assertIn(event.cue(650012, mentor), play(event, guests.ORDERS))
        ground(166824, 235172, 65513)
        self.assertIn(event.cue(650510, self.world.points['25']['actor']), play(event, guests.READY))
        tick()
        route_seconds = max(times[-1] for times in event.tracks.times.values())
        self.clock.now = event.started + route_seconds - .001
        ground(168462, 238804, 65519)
        tick()
        self.assertEqual(event.step, guests.ESCORT)
        self.submit(25079, -1)
        self.clock.now = event.started + route_seconds
        ground(168462, 238804, 65519, 1)
        tick()
        self.assertEqual(event.step, guests.ESCORT)
        ground(168462, 238804, 65519)
        tick()
        self.assertEqual(event.step, guests.ROOM)
        ground(168391, 238848, 65519)
        tick()
        monk = self.world.points['15']['actor']
        self.send(0xcdc, struct.pack('>Q', monk))
        self.assertEqual(self.world.talking, monk)
        self.assertIn(event.cue(650560), play(event, guests.ROOM))
        self.assertIn(0x3fd, map(fixture.op, tick()))
        self.load(10034)
        self.commit_next(25079, 25081)
        cold('guests_parent25079_completed_cold_login')
        self.submit(25079, -1)
        self.submit(25081, -1)

        def enter_night():
            ground(166410, 234675, 65513)
            for _ in range(3):
                self.world.poll_replies()
                heights()
            guide = self.world.points['64']['actor']
            self.send(0xcdc, struct.pack('>Q', guide))
            self.assertEqual(self.world.talking, guide)
            self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', guide, 2013000704, 0))))
            self.load(13815)
            return dungeon.school_event

        event = enter_night()
        ground(121898, 144554, 53326)
        self.assertIn(event.cue(658186, self.world.points['2']['actor']), play(event, night.MEET))
        ground(*event.crossing[-1])
        tick()
        self.assertEqual(event.step, night.CROSS)
        ground(*event.crossing[0])
        jump()
        airborne = True
        self.assertIn(0x14, map(fixture.op, tick()))
        ground(*event.crossing[-1])
        tick()
        self.assertEqual(event.step, night.CROSS)
        airborne = False
        self.assertIn(event.cue(658476), tick())
        ground(145830, 156779, 51636)
        self.assertIn(event.cue(649591), play(event, night.WATCH))
        guard = self.world.points['11']
        ground(guard['x'], guard['y'], self.world.height_details['11']['physical_z'])
        self.assertIn(event.cue(651464), tick())
        ground(145851, 155523, 51645)
        tick()
        self.assertTrue(event.detected)
        self.assertEqual(event.step, night.PLAN)
        ground(145062, 155950, 51585)
        self.assertIn(event.cue(658506), tick())
        ground(145851, 155523, 51645)
        self.assertIn(event.cue(649191), play(event, night.PLAN))
        ground(*night.CLIMB_LANDING)
        tick()
        self.assertEqual(event.step, night.CLIMB)
        ground(*night.CLIMB_START)
        jump()
        airborne = True
        tick()
        airborne = False
        ground(*night.CLIMB_LANDING)
        tick()
        self.assertEqual(event.step, night.WINDOW)
        play(event, night.WINDOW)
        ground(155223, 152725, 53496, 0)
        tick()
        self.assertEqual(event.step, night.INSIDE)
        ground(155223, 152725, 53496, 1)
        self.assertIn(event.cue(649698), play(event, night.INSIDE))

        def collect(step, *, cancel=False):
            nonlocal collection_inputs
            self.assertEqual(event.step, step)
            obj = event.objects[step]
            ground(*obj.position, obj.layer)
            tick()
            entity = event.entity
            body = struct.pack('>iQQ', 1, entity.actor, self.role['actor_id'])
            for x, layer in ((obj.position[0], 1 - obj.layer), (obj.position[0] + obj.radius + 1, obj.layer)):
                ground(x, *obj.position[1:], layer)
                collection_inputs += 1
                self.assertIn(wire.build_activate_notify(entity.actor, self.role['actor_id'], -1),
                    self.send(wire.ACTIVATE_REQ, body))
                self.assertIsNone(event.finish_at)
            ground(*obj.position, obj.layer)
            collection_inputs += 1
            self.assertIn(wire.build_collect_phase(obj.skill, self.role['actor_id'], entity.actor, 2, obj.duration_ms),
                self.send(wire.ACTIVATE_REQ, body))
            if cancel:
                self.assertIn(wire.build_collect_phase(obj.skill, self.role['actor_id'], entity.actor, 0x200),
                    self.send(0x17c, b'\0'))
                self.clock.now += 4
                tick()
                self.assertEqual(event.step, step)
                collection_inputs += 1
                self.send(wire.ACTIVATE_REQ, body)
            deadline = event.finish_at
            self.clock.now = deadline - .001
            tick()
            self.assertEqual(event.step, step)
            self.clock.now = deadline
            self.assertIn(wire.build_activate_notify(entity.actor, self.role['actor_id'], 0), tick())
            self.assertEqual(event.step, step + 1)

        collect(night.BOOKS, cancel=True)
        play(event, night.BOOKS_LINE)
        self.assertIn(0x3fd, map(fixture.op, self.session.instances._leave(b'shaolin-night-checkpoint-cold')))
        self.load(10034)
        cold('night_books_completed_checkpoint_cold_login')
        self.submit(25081, -1)
        event = enter_night()
        self.assertEqual(event.step, night.NOTES)
        collect(night.NOTES)
        play(event, night.NOTES_LINE)
        collect(night.JAR)
        self.assertIn(event.cue(658293), play(event, night.JAR_LINE))
        collect(night.TRACK)
        self.submit(25081, -1)
        self.assertIn(event.cue(649566), play(event, night.FINAL))
        self.assertIn(0x3fd, map(fixture.op, tick()))
        self.load(10034)
        self.commit_next(25081, 25082)
        self.assertIn(1103200, self.session.profile['skills'])
        cold('night_parent25081_completed_stop25082_cold_login')
        self.submit(25081, -1)
        self.submit(25082, -1)
        held, done = self.checkpoint('three_parents_completed_stop25082')
        path = story_path(25082)
        self.assertEqual((held.quest_id, held.counters), (25082, (0,) * 8))
        self.assertEqual(done, set(path[:path.index(25082)]))
        self.evidence["continuous_cliff_guests_night"] = dict(casts=casts, jumps=jumps, deaths=len(deaths), collections=4)

    def continue_created_doubt_abbot(self):
        import story_shaolin_doubt as doubt
        import story_shaolin_abbot as abbot
        from static.movement.test_native_jump_cleanup import frame
        t = self.shaolin_tail_inputs()
        self.submit(25082, -1)
        t.talk(25082, 0, 65, 48908)
        npc = t.contact(66, 48949)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', npc, 2013004501, 0))))
        self.load(13816)
        event = self.session.dungeon.school_event
        for step, point in ((doubt.INQUIRE, (118338,115190,48949)),
                (doubt.OBSERVE, (119850,117462,48908)), (doubt.HIDE, (120486,116206,48899)),
                (doubt.FOLLOW, (106018,119337,49999))):
            t.ground(*point)
            t.play(event, step)
        t.ground(*event.crossing[-1])
        t.tick()
        self.assertEqual(event.step, doubt.CROSS)
        t.ground(*event.crossing[0])
        self.session.handle_request(0x172, frame(1105013, self.role['actor_id'], 39000))
        self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'])
        t.jumps += 1
        t.airborne = True
        self.assertIn(0x14, map(fixture.op, t.tick()))
        t.ground(*event.crossing[-1])
        t.tick()
        self.assertEqual(event.step, doubt.CROSS)
        t.airborne = False
        t.tick()
        t.ground(76499,155383,61280)
        t.play(event, doubt.WATCH)
        t.play(event, doubt.INTERVENE)
        for _ in range(4):
            t.tick()
        enemy, = self.session.dungeon.dungeon_units.values()
        self.assertEqual(enemy['hp'], (467, 467))
        t.fight((enemy,), floor=93)
        t.tick()
        self.assertEqual(event.step, doubt.WITHDRAW)
        self.assertFalse(t.deaths)
        self.assertNotIn(enemy['actor'], self.session.dungeon.context['dead'])
        self.submit(25082, -1)
        self.session.instances._leave(b'shaolin-doubt-tail-cold')
        self.load(10034)
        t.cold('doubt_hp20_checkpoint_cold')
        npc = t.contact(66, 48949)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', npc, 2013004501, 0))))
        self.load(13816)
        event = self.session.dungeon.school_event
        self.assertEqual(event.step, doubt.WITHDRAW)
        t.ground(76483,155385,61280)
        t.play(event, doubt.WITHDRAW)
        t.play(event, doubt.RESCUE)
        self.assertIn(0x3fd, map(fixture.op, t.tick()))
        self.load(10034)
        self.commit_next(25082, 25084)
        self.assertIn(2101001, self.session.profile['skills'])
        t.cold('doubt_parent_completed_cold')
        t.ground(172982,232341,66151)
        self.quick.story.poll()
        t.talk(25084, 1, 67, 66151)
        since = self.store.state.story_opening['since']
        self.clock.now = since + 4.9
        self.quick.story.poll()
        self.assertEqual(self.store.state.story_opening['bits'], 3)
        self.submit(25084, -1)
        self.clock.now = since + 5
        self.quick.story.poll()
        npc = t.contact(67, 66151)
        self.assertIn(0x3fd, map(fixture.op, self.send(0x151a, struct.pack('>QiI', npc, 2013007700, 0))))
        self.load(13836)
        event = self.session.dungeon.school_event
        t.ground(173261,232347,66151)
        for step in (abbot.HISTORY, abbot.BLOOD, abbot.DISCIPLE):
            t.play(event, step)
        self.assertIn(0x3fd, map(fixture.op, t.tick()))
        self.load(10034)
        self.commit_next(25084, 25088)
        t.cold('abbot_completed_stop25088_cold')
        self.submit(25088, -1)
        self.evidence["continuous_doubt_abbot"] = dict(casts=t.casts, jumps=t.jumps, deaths=len(t.deaths), enemy_hp=enemy["hp"])

    def continue_created_discipline(self):
        import entity_protocol as wire
        import story_shaolin_discipline as trial
        t = self.shaolin_tail_inputs()
        self.submit(25088, -1)
        event = t.enter_area(130728,94649,34188,13818)
        t.ground(140556,96021,34936)
        t.play(event, trial.ASK)
        t.ground(144204,101738,33846)
        t.play(event, trial.SEARCH)

        def wave(expected):
            for _ in range(8):
                t.tick()
                if self.session.dungeon.dungeon_units:
                    break
                self.clock.now += .5
            nodes = list(self.session.dungeon.dungeon_units.values())
            self.assertEqual({n['row']['boss_id'] for n in nodes}, set(expected))
            t.fight(nodes)
            t.tick()
            self.assertEqual(len(t.deaths), len(set(t.deaths)))
            print(json.dumps(dict(discipline_step=event.step, casts=t.casts,
                deaths=len(t.deaths), powers=self.store.state.powers)), flush=True)
            return nodes

        wave({9,10,19,20,21,22,23,24,31,32,47,48,49,50,51,52})
        self.assertEqual(event.step, trial.BEFORE_SECOND)
        self.submit(25088, -1)
        self.session.instances._leave(b'shaolin-discipline-wave1-cold')
        self.load(10034)
        t.cold('discipline_first16_completed_cold')
        event = t.enter_area(130728,94649,34188,13818)
        self.assertEqual(event.step, trial.BEFORE_SECOND)
        t.ground(149044,109509,32875)
        t.play(event, trial.BEFORE_SECOND)
        wave({11,12,13,14,15,16,17,18,33,34})
        t.ground(154381,116763,31201)
        t.play(event, trial.BEFORE_THIRD)
        wave(range(35,45))
        self.assertEqual(event.step, trial.HUNTER)
        npc = t.contact(25,30289)
        self.assertIn(0x1519, map(fixture.op, self.send(0x151a, struct.pack('>QiI',npc,2013010701,0))))
        self.assertEqual(event.step, trial.CLUE)
        obj = event.objects[trial.CLUE]
        t.ground(*obj.position, obj.layer)
        t.tick()
        entity = event.entity
        self.send(wire.ACTIVATE_REQ, struct.pack('>iQQ',1,entity.actor,self.role['actor_id']))
        self.assertIsNotNone(event.finish_at)
        self.clock.now = event.finish_at - .001
        t.tick()
        self.assertEqual(event.step, trial.CLUE)
        self.clock.now = event.finish_at
        self.assertIn(wire.build_activate_notify(entity.actor,self.role['actor_id'],0), t.tick())
        t.play(event, trial.CLUE_LINE)
        t.ground(162741,130412,30102)
        t.play(event, trial.CONFRONT)
        villain, = wave({28})
        self.assertEqual((villain['row']['template_id'],villain['hp'][1]), (20130102,467))
        t.play(event, trial.BARGAIN)
        xiaoxiao, = wave({26})
        self.assertEqual((xiaoxiao['row']['template_id'],xiaoxiao['hp'][1]), (20130015,450))
        t.play(event, trial.AFTERMATH)
        self.assertIn(0x3fd, map(fixture.op, t.tick()))
        self.load(10034)
        self.commit_next(25088,25089)
        self.assertIn(2110001,self.session.profile['skills'])
        t.cold('discipline38_completed_cold')
        since = self.store.state.story_opening['since']
        self.clock.now = since + 14.9
        self.quick.story.poll()
        self.assertEqual(self.store.state.story_opening['bits'],0)
        self.submit(25089,-1)
        self.clock.now = since + 15
        self.quick.story.poll()
        self.assertEqual(self.store.state.story_opening['bits'],1)
        t.talk(25089,1,98,65897)
        self.commit_next(25089,25090)
        t.cold('confession_completed_stop25090_cold')
        self.submit(25090,-1)
        self.assertEqual(len(t.deaths),38)
        self.evidence["continuous_discipline"] = dict(casts=t.casts, deaths=len(t.deaths))

    def continue_created_penance_gate(self):
        import story_shaolin_penance as penance
        from story_opening import story_path
        t = self.shaolin_tail_inputs()
        self.submit(25090,-1)
        event = t.enter_area(157442,232325,65635,13819)
        t.ground(160729,232376,65635)
        t.play(event,penance.CONFESS)
        t.ground(166981,235375,65513)
        t.tick()
        self.assertEqual(event.step,penance.ESCORT)
        t.tick()
        started = event.started
        walk_duration = event.escort.times['2'][-1]
        while event.lines:
            self.clock.now = max(self.clock.now, event.next_line)
            t.tick()
        t.ground(169164,240105,65516)
        self.clock.now = max(self.clock.now,event.next_line,started+walk_duration-.001)
        t.tick()
        self.assertEqual(event.step,penance.ESCORT)
        self.clock.now = started+walk_duration+.001
        t.ground(169164,240105,65516,1)
        t.tick()
        self.assertEqual(event.step,penance.ESCORT)
        t.ground(169164,240105,65516)
        t.tick()
        t.play(event,penance.ARRIVE)
        t.ground(170610,244570,65519)
        t.play(event,penance.ASCEND)
        t.ground(174435,247578,65757)
        letter_started, letters = self.clock(), []
        for _ in range(620):
            letters += t.tick()
            if event.step != penance.LETTERS:
                break
            self.clock.now = event.next_line if event.next_line else self.clock.now+.5
        self.assertEqual(event.step,penance.MEDITATE)
        letter_seconds = self.clock()-letter_started
        callbacks = penance.letter_callbacks()
        self.assertEqual(len(callbacks),608)
        self.assertAlmostEqual(letter_seconds,608*.1+3,places=3)
        self.assertEqual([packet for packet in letters if packet in {event.cue(c) for c in callbacks}],
            [event.cue(c) for c in callbacks])
        self.assertIn(event.cue(651819),letters)
        self.session.instances._leave(b'shaolin-penance-letters-cold')
        self.load(10034)
        expected = copy.deepcopy(self.store.state)
        t.cold('penance608_letters_checkpoint_cold')
        self.assertEqual(self.store.state,expected)
        event = t.enter_area(157442,232325,65635,13819)
        self.assertEqual(event.step,penance.MEDITATE)
        t.ground(174312,247571,65757)
        t.tick()
        self.assertEqual(event.step,penance.MEDITATE)
        self.session.handle_request(0x172,combat_fixture.request(2104001,39001,0,actor=self.role['actor_id']))
        self.assertTrue(self.session.active[0].entry_skills.last_result['accepted'])
        t.tick()
        self.assertEqual(event.step,penance.MESSAGE)
        ending = t.play(event,penance.MESSAGE)
        self.assertIn(event.cue(653367),ending)
        self.assertIn(0x3fd,map(fixture.op,t.tick()))
        self.load(10034)
        self.commit_next(25090,25091)
        expected = copy.deepcopy(self.store.state)
        t.cold('penance_parent_completed_cold')
        self.assertEqual(self.store.state,expected)
        before_wallets = copy.deepcopy(self.store.state.wallets)
        t.talk(25091,0,118,65531)
        since = self.store.state.story_opening['since']
        self.clock.now = since+14.9
        self.quick.story.poll()
        self.assertEqual(self.store.state.story_opening['bits'],1)
        self.submit(25091,-1)
        self.clock.now = since+15
        self.quick.story.poll()
        t.talk(25091,2,118,65531)
        self.commit_next(25091,25093)
        t.talk(25093,0,119,50000)
        self.commit_next(25093,25094)
        t.talk(25094,0,123,50000)
        self.commit_next(25094,25260)
        t.talk(25260,0,101,50000)
        self.commit_next(25260,25261)
        self.assertIn(0x3fd,map(fixture.op,self.quick.story.poll()))
        self.assertEqual(self.store.state.travel['pending']['teleport_id'],2013004)
        self.load(10034)
        t.talk(25261,1,103,65897)
        self.commit_next(25261,25262)
        t.talk(25262,2,102,65897)
        self.commit_next(25262,25095)
        self.commit_next(25095,25265)
        t.talk(25265,0,124,65897)
        self.commit_next(25265,25266)
        npc = t.contact(121,65897)
        self.assertIn(0x3fd,map(fixture.op,self.send(0x151a,struct.pack('>QiI',npc,2013019004,0))))
        self.load(13827)
        event = self.session.dungeon.school_event
        self.clock.now = event.intro_until-.001
        t.ground(105009,118641,50000)
        t.tick()
        self.assertEqual(event.step,0)
        self.assertFalse(event.next_line)
        self.clock.now = event.intro_until
        t.play(event,0)
        self.submit(25266,-1)
        t.ground(63007,94081,50000)
        assembly = t.play(event,1)
        self.assertIn(event.cue(652267),assembly)
        self.assertIn(0x3fd,map(fixture.op,t.tick()))
        self.load(10034)
        self.commit_next(25266,25096)
        self.commit_next(25096,25098)
        self.assertEqual(self.store.state.wallets['bound_silver']-before_wallets['bound_silver'],8000000)
        self.assertEqual(self.store.state.wallets['xiuwei']-before_wallets.get('xiuwei',0),650000)
        expected = copy.deepcopy(self.store.state)
        t.cold('snowbound_completed_level100_gate_cold')
        self.assertEqual(self.store.state,expected)
        saved = self.store.path.read_bytes()
        self.clock.now += 3600
        self.quick.story.poll()
        self.submit(25098,-1)
        self.assertEqual(self.store.path.read_bytes(),saved)
        held,done = self.checkpoint('actual_level100_gate_25098')
        path = story_path(25098,6)
        self.assertEqual((held.quest_id,held.counters),(25098,(0,)*8))
        self.assertEqual(done,set(path[:path.index(25098)]))
        self.assertLess(self.session.role["level"], 100)
        self.evidence["continuous_penance"] = dict(letter_callbacks=len(callbacks), letter_seconds=letter_seconds, escort_seconds=walk_duration)

    def test_created_shaolin_same_store_offline_chain_to_original_level100_gate(self):
        from collections import Counter
        from dataclasses import fields
        from unittest.mock import patch
        from native_force_calendar import ForceCalendar
        from native_force_quick import ForceQuick

        # 本方法验证既有离线重建实现；10200自然击败/六秒返程不证明原成功图恢复。
        case = self
        class ForwardClock:
            def __init__(self, now):
                self.value = now
            @property
            def now(self):
                return self.value
            @now.setter
            def now(self, value):
                case.assertGreaterEqual(value, self.value, ('clock moved backwards', self.value, value))
                self.value = value
            def __call__(self):
                return self.value

        self.clock = ForwardClock(self.clock())
        original_select, original_checkpoint = self.select, self.checkpoint
        actors_before = {role['actor_id'] for role in self.session.roles.roles}
        observed_deaths, spell_inputs = set(), Counter()
        selected = False
        original_store = None
        cold_count = 0
        self.evidence.update(start_kind='created_role_same_store_offline_reconstruction',
            original_server_success_verified=False, intermediate_state_reconstructed=False,
            actor_baseline=sorted(actors_before), temporary_root=str(self.fixture.root))

        def record(packets):
            if not packets:
                return packets
            context = self.store.state.travel['instance']
            for packet in packets:
                if fixture.op(packet) == 0x533:
                    actor = struct.unpack_from('>Q', packet, 16)[0]
                    observed_deaths.add((self.store.state.story_opening['quest'],
                        context['id'] if context else 0, actor))
            return packets

        def select():
            nonlocal selected, original_store, cold_count
            expected = copy.deepcopy(self.store.state) if selected else None
            scene = original_select()
            self.session.calendar.force.clock = self.clock
            self.session.fashion_summons.clock = self.clock
            self.session.world_mobs.clock = self.clock
            self.session.dungeon.clock = self.clock
            skills = self.session.active[0]
            self.assertIs(skills.clock, self.clock)
            self.assertIs(skills.entry_skills.clock, self.clock)
            if original_store is None:
                original_store = self.store.path
            self.assertEqual(self.store.path, original_store)
            self.assertEqual({role['actor_id'] for role in self.session.roles.roles},
                actors_before | {self.role['actor_id']})
            if selected:
                for field in fields(expected):
                    if field.name in ('travel', 'items'):
                        continue
                    self.assertEqual(getattr(self.store.state, field.name), getattr(expected, field.name), field.name)
                self.assertEqual(sorted(self.store.state.items, key=lambda item: item.guid),
                    sorted(expected.items, key=lambda item: item.guid))
                cold_count += 1
            selected = True
            handler = self.session.handle_request
            def handle(mid, raw):
                if mid == 0x172:
                    spell_inputs[struct.unpack_from('>I', raw, 28)[0]] += 1
                return record(handler(mid, raw))
            self.session.handle_request = handle
            for name in ('accepted', 'poll_replies'):
                method = getattr(self.session.dungeon, name)
                def observe(*args, _method=method, **kwargs):
                    return record(_method(*args, **kwargs))
                setattr(self.session.dungeon, name, observe)
            return scene

        def checkpoint(label):
            result = original_checkpoint(label)
            loaded = PurchaseStore(self.store.path, self.store.actor, self.store.policies).state
            self.assertEqual(loaded, self.store.state)
            print(json.dumps(dict(continuous=label, quest=self.store.state.story_opening['quest'],
                bits=self.store.state.story_opening['bits'], map=self.world.map_id,
                level=self.session.role['level'], powers=self.store.state.powers,
                inputs=sum(spell_inputs.values()), enemy_deaths=len(observed_deaths)), ensure_ascii=True), flush=True)
            return result

        self.enterContext(patch('native_force_calendar.ForceCalendar',
            side_effect=lambda *args, **kwargs: ForceCalendar(*args, clock=self.clock, **kwargs)))
        self.enterContext(patch('native_force_quick.ForceQuick',
            side_effect=lambda *args, **kwargs: ForceQuick(*args, clock=self.clock, **kwargs)))
        self.enterContext(patch.object(self, 'select', side_effect=select))
        self.enterContext(patch.object(self, 'checkpoint', side_effect=checkpoint))
        rules = dict(version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto')
        (self.fixture.root / 'offline_world_mob_rules.json').write_text(json.dumps(rules), encoding='utf8')
        self.test_fresh_dialogues_first_bamboo_enemy_and_relogin_refuse_unfinished_event()
        self.continue_public17()
        self.finish_shaolin_return()
        for continuation in (self.continue_created_school_intro, self.continue_created_luohan,
                self.continue_created_venerables, self.continue_created_chan_cave,
                self.continue_created_ginkgo, self.continue_created_cliff_guests_night,
                self.continue_created_doubt_abbot, self.continue_created_discipline,
                self.continue_created_penance_gate):
            continuation()
        self.assertEqual((self.store.state.story_opening['quest'], self.store.state.story_opening['bits']), (25098, 0))
        self.assertLess(self.session.role['level'], 100)
        self.assertEqual(self.session.role['actor_id'], self.role['actor_id'])
        expected = copy.deepcopy(self.store.state)
        self.session.close()
        self.fresh()
        self.select()
        self.load(10034)
        self.assertEqual(self.store.state, expected)
        self.submit(25098, -1)
        self.evidence.update(final_quest=25098, final_bits=0, final_map=self.world.map_id,
            final_experience=self.store.state.actor_experience, final_wallets=self.store.state.wallets,
            final_powers=self.store.state.powers, final_receipts=len(self.store.state.story_opening['receipt']),
            skills=self.session.profile['skills'], cold_logins=cold_count, spell_inputs=dict(spell_inputs),
            observed_death_notifications=len(observed_deaths), actual_level_gate=100,
            original_server_success_verified=False, intermediate_state_reconstructed=False,
            equipment_input_sha256=EQUIPMENT_SHA256)
        print(json.dumps(self.evidence, ensure_ascii=True), flush=True)



if __name__ == '__main__':
    unittest.main()

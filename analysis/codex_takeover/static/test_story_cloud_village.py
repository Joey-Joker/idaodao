"""荒村原资源、公共场景战斗及真实交付；仅使用临时角色。"""
import copy
import gc
import hashlib
import json
import mmap
from pathlib import Path
import random
import struct
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import entity_protocol as entity
import quest_protocol as quest
import story_cloud_village as village


ROOT = Path(__file__).resolve().parents[1]
ACTOR = 0x1000000004321
COMPLETE = quest.build_events([(1, (2802, 0, 1, None))])


def request(mid, body, actor=ACTOR):
    return struct.pack('>IIQQI', 28 + len(body), mid, 0, actor, mid) + body


class CloudVillageSourcesTests(unittest.TestCase):
    def test_original_archive_and_quest_evidence(self):
        from compression.zstd import decompress
        source = village.SOURCE
        for name, row in source['assets'].items():
            with self.subTest(asset=name), open(row['archive'], 'rb') as f:
                f.seek(row['frame'] - 4)
                size, = struct.unpack('<I', f.read(4))
                raw = decompress(f.read(size))
                self.assertEqual(hashlib.sha256(raw).hexdigest(), row['sha256'])
        client = source['client']
        self.assertEqual(hashlib.sha256((ROOT / client['path']).read_bytes()).hexdigest(), client['sha256'])
        with open(source['source_table'], 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
            for name, row in source['quests'].items():
                with self.subTest(quest=name):
                    start = row['offset']
                    close = data.find(b'</mQuests>', start, start + 65536)
                    self.assertGreater(close, start)
                    end = close + len(b'</mQuests>')
                    self.assertEqual(hashlib.sha256(data[start:end]).hexdigest(), row['sha256'])

    def test_successor_keeps_three_original_goals(self):
        row = village.SOURCE['quests']['2901']
        self.assertEqual(row['conditions']['dwForwardQuestsIdArray'], [dict(v='2802')])
        self.assertEqual([(a['enumGoal'], int(a['dwGoalParam1']), int(a['nGoalParam2']))
                          for a in row['targets']],
                         [('QRT_ENTER_AREA', 10046, 80074), ('QRT_ENTER_AREA', 10046, 80099),
                          ('QRT_TRIG_ENTITY', 10150031, 1)])
        self.assertEqual(village.SOURCE['quests']['2902']['conditions']['dwForwardQuestsIdArray'], [dict(v='2901')])
        self.assertEqual(village.SOURCE['quests']['2803']['conditions']['dwForwardQuestsIdArray'], [dict(v='2908')])

    def test_2902_remains_locked_without_original_event_completion_evidence(self):
        import story_opening

        source = json.loads((ROOT / 'static/cloud_trace_sources.json').read_text('utf8'))
        target, = village.SOURCE['quests']['2902']['targets']
        self.assertEqual((target['enumGoal'], target['dwGoalParam1']), ('QRT_COMPLETE_EVENT', '18811'))
        self.assertEqual(target['szTraceText'],
                         '[CloudCityQuestTarget,跟随地面残留的足迹,10046,224479,119163,37183,5000,1]')
        self.assertFalse(source['completion']['implemented'])
        self.assertNotIn(2902, story_opening.EVENT_END)
        self.assertNotIn(2902, story_opening.PUBLIC_EVENT_COMPLETION)
        self.assertEqual(story_opening.story_path(2902)[-1], 2902)
        held, committed = story_opening.rows(dict(quest=2902, bits=0, since=100), 130, 100)
        accepted, = [row for row in held if row.quest_id == 2902]
        self.assertEqual(accepted.counters[0], 0)
        self.assertNotIn(2902, committed)


class CloudVillageComponentTests(unittest.TestCase):
    def setUp(self):
        from native_world_npcs import WorldNpcs
        from static.world_mobs.test_world_mob_runtime import Terrain, Clock
        self.terrain, self.clock = Terrain(), Clock()
        self.clock.now = 100
        self.store = NS(state=NS(story_opening=dict(quest=2802, bits=0),
                                travel=dict(instance=None, pending=None), powers={0: (1000, 1000)}))
        self.store._commit = lambda state: setattr(self.store, 'state', state)
        catalog = {}
        village.add_npcs(catalog)
        manifest, functions = catalog[10046]
        self.world = WorldNpcs(dict(actor_id=ACTOR, career=11), self.terrain, lambda *a, **k: None,
                               manifest=manifest, functions=functions, clock=self.clock)
        self.world.story_stage = lambda: self.store.state.story_opening['quest']
        self.world.story_progress = lambda: self.bits
        self.world.scene_ready(10046)
        self.quick = NS(c=NS(npcs=self.world, travel=NS(location=dict(map_id=10046)), scene_ready=True,
                            movement=NS(moving=False), profile={'_role_gender': 0}),
                        mall=NS(actor=ACTOR, store=self.store), clock=self.clock)
        self.event = village.CloudVillage(self.quick)
        self.place(241277, 146609, 37266)

    @property
    def bits(self):
        return self.store.state.story_opening['bits']

    def place(self, x, y, z, layer=0):
        self.terrain.pos = x, y, z, layer

    def poll(self):
        return self.event.poll(self.store.state.story_opening)

    def finish_lines(self):
        packets = []
        for _ in range(24):
            if not self.event.lines:
                return packets
            self.clock.now = max(self.clock.now, self.event.next_at)
            packets.extend(self.poll())
        self.fail('荒村原动作序列没有结束')

    def talk(self, slot, layer=0):
        p = self.world.points[str(slot)]
        raw = village.SOURCE['placements'][str(slot)]
        z = int(raw['PosZ'])
        self.place(p['x'], p['y'], z, layer)
        self.world.visible.add(p['actor'])
        self.world.height_details[str(slot)] = dict(z_factor=2, physical_z=z)
        return self.event.handle(0xcdc, request(0xcdc, struct.pack('>Q', p['actor'])))

    def activate(self):
        actor = self.event.letter.actor
        body = struct.pack('>iQQ', 1, actor, ACTOR)
        return self.event.handle(entity.ACTIVATE_REQ, request(entity.ACTIVATE_REQ, body))

    def test_area_and_wrong_layer_cannot_replace_npc_or_combat(self):
        self.place(241277, 146609, 37266, 1)
        self.assertEqual(self.poll(), [])
        self.assertIsNone(self.event.scene)
        self.place(241277, 146609, 37266)
        self.poll()
        self.assertFalse(village.active_groups(self.store.state.story_opening, 10046))
        self.talk(39)
        self.assertEqual(self.bits, village.INTRO)
        self.finish_lines()
        self.assertEqual(self.bits, village.ASK)
        self.talk(39, layer=1)
        self.assertEqual(self.bits, village.ASK)
        self.talk(39)
        self.assertEqual(self.bits, village.TRANSFORM)
        self.assertFalse(village.active_groups(self.store.state.story_opening, 10046))
        self.finish_lines()
        self.assertEqual(self.bits, village.FIRST)
        self.place(240075, 150414, 37278)
        self.poll()
        self.assertEqual(self.bits, village.FIRST)
        self.assertNotIn(COMPLETE, self.poll())

    def test_2902_is_not_started_or_progressed_by_the_2802_component(self):
        row = dict(quest=2902, bits=0)
        self.store.state.story_opening = row
        before = copy.deepcopy(row)
        self.assertEqual(self.event.poll(row), [])
        self.assertIsNone(self.event.scene)
        self.assertEqual(village.active_groups(row, 10046), set())
        self.assertEqual(row, before)

    def test_2902_camera_cancel_and_new_component_never_credit_completion(self):
        import story_cloud_trace as trace
        from intro_protocol import build_generic_event
        from static.dungeons.designer_event_protocol import actor_membership

        self.store.state.story_opening = dict(quest=2902, bits=0)
        before = copy.deepcopy(self.store.state.story_opening)
        event = trace.CloudTrace(self.quick)
        event.replay('camera_start')
        self.assertEqual(event.cancel(), [build_generic_event(0, 18811, 760349),
                                          actor_membership(ACTOR, 18811, leave=True)])
        self.assertEqual(event.cancel(), [])
        self.clock.now += 100
        self.assertEqual(event.poll(before), [])
        self.assertEqual(trace.CloudTrace(self.quick).poll(before), [])
        self.assertEqual(self.store.state.story_opening, before)

    def test_letter_rejects_wrong_layer_movement_and_premature_completion(self):
        self.event.set_step(village.LETTER)
        self.place(241616, 149376, 37349, 1)
        self.poll()
        self.assertIn(entity.build_activate_notify(self.event.letter.actor, ACTOR, -1), self.activate())
        self.assertIsNone(self.event.collecting)
        self.place(241616, 149376, 37349)
        self.assertIn(entity.build_collect_phase(900202, ACTOR, self.event.letter.actor, 2, 1000), self.activate())
        self.clock.now += .999
        self.poll()
        self.assertEqual(self.bits, village.LETTER)
        self.quick.c.movement.moving = True
        self.assertIn(entity.build_collect_phase(900202, ACTOR, self.event.letter.actor, 0x200), self.poll())
        self.assertEqual(self.bits, village.LETTER)
        self.quick.c.movement.moving = False
        self.activate()
        self.quick.c.scene_ready = False
        self.assertIn(entity.build_collect_phase(900202, ACTOR, self.event.letter.actor, 0x200), self.poll())
        self.assertEqual(self.bits, village.LETTER)

    def test_completion_notification_is_once_and_resumed_snapshot_is_complete(self):
        import story_opening
        self.event.set_step(village.RIBBON)
        self.place(240075, 150414, 37278, 1)
        self.poll()
        self.assertEqual(self.bits, village.RIBBON)
        self.place(240075, 150414, 37278)
        packets = self.poll()
        self.assertNotIn(COMPLETE, packets)
        self.assertEqual(self.bits, village.RIBBON_SPEECH)
        self.clock.now += 4.999
        self.assertNotIn(COMPLETE, self.poll())
        self.assertEqual(self.bits, village.RIBBON_SPEECH)
        packets.extend(self.finish_lines())
        self.assertEqual(packets.count(COMPLETE), 1)
        final_panel = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x138b][-1]
        self.assertEqual(struct.unpack_from('>6i', final_panel, 24), (1, 3, 1, 5, 1, 1))
        self.assertEqual(self.bits, village.DONE)
        self.assertIsNone(self.event.scene)
        self.assertNotIn(COMPLETE, self.poll())
        resumed = village.CloudVillage(self.quick)
        self.assertNotIn(COMPLETE, resumed.poll(self.store.state.story_opening))
        held, _ = story_opening.rows(dict(quest=2802, bits=52, since=1760000000), 1, 1760000100)
        self.assertEqual(next(r for r in held if r.quest_id == 2802).counters[0], 1)


class CloudVillageReplayTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.play = opening.OpeningTests()
        self.play.setUp()
        self.addCleanup(self.release)

    def release(self):
        self.play.doCleanups()
        del self.play
        gc.collect()

    def replay(self, expanded, *, progressed_level):
        import socket
        import story_opening
        from native_dungeon_runtime import MAPS, POLICY
        from native_purchase_store import PurchaseStore
        from native_basic_attacks import DIRECT_ONLY, ROOTS
        from static.world_mobs.test_world_mob_runtime import Terrain, Clock, request as cast_request
        p = self.play
        (p.fixture.root / 'offline_world_mob_rules.json').write_text(json.dumps(
            dict(version=1, enabled=True, policy=POLICY, spawns='original-fixed-auto')), encoding='utf8')
        if expanded:
            p.use_expanded_dungeon_rules()
        else:
            (p.fixture.root / 'offline_dungeon_rules.json').write_text(
                json.dumps(dict(version=1, enabled=True, policy=POLICY, maps=sorted(MAPS))), encoding='utf8')
            p.session = p.fixture.session = p.fixture.fresh()
            p.fixture.login(p.session)
        tx, rx = socket.socketpair()
        self.addCleanup(tx.close)
        self.addCleanup(rx.close)
        p.session.bind_connection(tx)
        p.start(11)
        from gm_online_level import OnlineLevel
        OnlineLevel(p.session)(p.session.active[2], p.session.role,
                               dict(action='set_level', level=progressed_level), 'e' * 32)
        p.role = p.session.role
        p.store = p.session.active[2].store
        # 130级角色从16502检查点验收2802；此前剧情与养成不属于本回放。
        path = story_opening.story_path(16502)
        state = copy.deepcopy(p.store.state)
        state.story_opening = dict(quest=16502, bits=1, since=int(p.session.calendar.force_quick.clock()),
                                  receipt=[f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(16502)]
                                           if qid in story_opening.PAID])
        p.store._commit(state)
        from native_travel_catalog import tables, transfer_location
        p.session.travel.story_transfer(1054, transfer_location(tables()[1][1054]))
        p.send(0xd47, struct.pack('>III', 10046, 0, 0))
        p.submit(16502)
        p.submit(2801)
        self.assertEqual(p.store.state.story_opening['quest'], 2802)
        quick, world, mobs = p.session.calendar.force_quick, p.session.npcs, p.session.world_mobs
        event, terrain, clock = quick.story.cloud_village, Terrain(), Clock()
        clock.now = quick.clock()
        quick.clock = world.clock = mobs.clock = clock
        world.terrain = mobs.terrain = terrain
        mobs.rng = random.Random(0)
        log = []
        mobs.emit = lambda tag, **details: log.append((tag, details))
        self.assertEqual((mobs.map_id, mobs.scene), (10046, world.scene))
        self.assertEqual(set(village.COMBAT_POINTS) - {int(k) for k in mobs.points}, set())
        packets = []

        def poll():
            out = quick.story.poll()
            packets.extend(out)
            return out

        def lines():
            for _ in range(24):
                if not event.lines:
                    return
                clock.now = max(clock.now, event.next_at)
                poll()
            self.fail('公共场景荒村动作没有结束')

        def npc(slot, layer=0):
            point = world.points[str(slot)]
            raw = village.SOURCE['placements'][str(slot)]
            z = int(raw['PosZ'])
            terrain.pos = point['x'], point['y'], z, layer
            world.height_details[str(slot)] = dict(z_factor=2, physical_z=z)
            world.visible.add(point['actor'])
            out = p.send(0xcdc, struct.pack('>Q', point['actor']))
            packets.extend(out)
            return out

        terrain.pos = 241277, 146609, 37266, 1
        poll()
        self.assertEqual(p.store.state.story_opening['bits'], 0)
        terrain.pos = 241277, 146609, 37266, 0
        poll()
        p.submit(2802, -1)
        lines()
        npc(39, 1)
        self.assertEqual(p.store.state.story_opening['bits'], village.ASK)
        npc(39)
        self.assertEqual(p.store.state.story_opening['bits'], village.TRANSFORM)
        lines()
        self.assertEqual(p.store.state.story_opening['bits'], village.FIRST)
        skills = p.session.active[0]
        spell = (ROOTS | DIRECT_ONLY)[11]
        flow = 2000

        def reconnect():
            nonlocal quick, world, mobs, event, terrain, skills
            position = terrain.pos
            p.session.sister_runtime.close()
            p.session = p.fixture.session = p.fixture.fresh()
            p.fixture.login(p.session)
            tx2, rx2 = socket.socketpair()
            self.addCleanup(tx2.close)
            self.addCleanup(rx2.close)
            p.session.bind_connection(tx2)
            out = p.fixture.select(p.session, p.role)
            out.extend(p.send(0xd47, struct.pack('>III', 10046, 0, 0)))
            p.store = p.session.active[2].store
            quick, world, mobs = p.session.calendar.force_quick, p.session.npcs, p.session.world_mobs
            event, skills = quick.story.cloud_village, p.session.active[0]
            terrain = Terrain()
            terrain.pos = position
            quick.clock = world.clock = mobs.clock = clock
            world.terrain = mobs.terrain = terrain
            mobs.rng = random.Random(0)
            mobs.emit = lambda tag, **details: log.append((tag, details))
            return out

        def battle(slots, *, complete_group=True):
            nonlocal flow
            with patch.object(skills, 'clock', clock), patch.object(skills.entry_skills, 'clock', clock):
                for slot in slots:
                    if slot not in village.active_groups(p.store.state.story_opening, 10046):
                        continue
                    point = mobs.points[str(slot)]
                    terrain.pos = point['x'] - 40, point['y'], 1000, point['layer']
                    clock.now += 3
                    mobs.poll_replies()
                    if mobs.pending:
                        terrain.complete()
                        mobs.poll_replies()
                    entry = mobs.entries[str(slot)]
                    self.assertTrue(entry['alive'])
                    self.assertIn(entry['actor'], mobs.visible)
                    for _ in range(256):
                        flow += 1
                        raw = cast_request(spell, flow, entry['actor'], actor=p.role['actor_id'])
                        p.session.handle_request(0x172, raw)
                        for _ in range(12):
                            clock.now += .1
                            mobs.accepted(skills.poll_replies())
                        if not entry['alive']:
                            break
                    self.assertFalse(entry['alive'], (slot, entry['hp'], skills.entry_skills.last_result, log[-5:]))
                    before = copy.deepcopy(p.store.state.story_opening)
                    p.session.handle_request(0x172, raw)
                    self.assertEqual(p.store.state.story_opening, before)
            if complete_group:
                self.assertFalse(village.active_groups(p.store.state.story_opening, 10046))

        if not expanded:
            battle(village.FIRST_SLOTS[:1], complete_group=False)
            partial = copy.deepcopy(p.store.state.story_opening)
            remaining = village.active_groups(partial, 10046)
            self.assertTrue(remaining)
            self.assertNotIn(village.FIRST_SLOTS[0], remaining)
            self.assertNotIn(COMPLETE, reconnect())
            self.assertEqual(p.store.state.story_opening, partial)
            poll()
            mobs.poll_replies()
            if mobs.pending:
                terrain.complete()
                mobs.poll_replies()
            alive = {int(key) for key, entry in mobs.entries.items() if entry['alive']
                     and mobs.points[key].get('story_group')}
            self.assertEqual(alive, remaining)
        battle(village.FIRST_SLOTS)
        poll()
        lines()
        self.assertEqual(p.store.state.story_opening['bits'], village.STONE)
        battle((1106,))
        poll()
        lines()
        self.assertEqual(p.store.state.story_opening['bits'], village.SECOND)
        battle(village.SECOND_SLOTS)
        poll()
        lines()
        self.assertEqual(p.store.state.story_opening['bits'], village.PAGE)
        npc(1031)
        lines()
        self.assertEqual(p.store.state.story_opening['bits'], village.LETTER)
        poll()
        self.assertIn(entity.build_enter(event.letter), packets)
        actor = p.role['actor_id']
        body = struct.pack('>iQQ', 1, event.letter.actor, actor)
        terrain.pos = event.letter.x, event.letter.y, event.letter.z, 1
        self.assertIn(entity.build_activate_notify(event.letter.actor, actor, -1), p.send(0xbce, body))
        terrain.pos = event.letter.x, event.letter.y, event.letter.z, 0
        self.assertIn(entity.build_collect_phase(900202, actor, event.letter.actor, 2, 1000), p.send(0xbce, body))
        clock.now += .999
        poll()
        self.assertEqual(p.store.state.story_opening['bits'], village.LETTER)
        clock.now += .0011
        self.assertIn(entity.build_activate_notify(event.letter.actor, actor, 0), poll())
        lines()
        self.assertEqual(p.store.state.story_opening['bits'], village.RIBBON)
        p.submit(2802, -1)
        terrain.pos = 240075, 150414, 37278, 1
        poll()
        self.assertEqual(p.store.state.story_opening['bits'], village.RIBBON)
        terrain.pos = 240075, 150414, 37278, 0
        poll()
        self.assertNotIn(COMPLETE, packets)
        lines()
        self.assertEqual(packets.count(COMPLETE), 1)
        self.assertEqual(p.store.state.story_opening['bits'], village.DONE)
        self.assertNotIn(COMPLETE, poll())
        reloaded = PurchaseStore(p.store.path, p.store.actor, p.store.policies).state.story_opening
        self.assertEqual(reloaded, p.store.state.story_opening)
        held, _ = story_opening.rows(reloaded, p.role['level'], clock())
        self.assertEqual(next(r for r in held if r.quest_id == 2802).counters[0], 1)
        # 真实重登并检查原6C3目标计数，完成事件不应再补发一次1BE5。
        resumed = reconnect()
        snapshots = [v for v in resumed if int.from_bytes(v[4:8], 'big') == quest.SNAPSHOT]
        self.assertTrue(snapshots)
        # 原快照头12 + actor/serverTime12 + accepted数量4；accepted前18字节后是目标计数。
        self.assertEqual(struct.unpack_from('>I', snapshots[-1], 28)[0], 2802)
        self.assertEqual(struct.unpack_from('>8i', snapshots[-1], 46), (1, 0, 0, 0, 0, 0, 0, 0))
        self.assertNotIn(COMPLETE, resumed)
        self.assertNotIn(COMPLETE, poll())
        p.submit(2802)
        self.assertEqual(p.store.state.story_opening['quest'], 2901)
        self.assertIsNone(event.scene)
        for pos in ((221632, 142451, 39061, 0), (220553, 141391, 37394, 0), (220861, 142233, 39061, 0)):
            terrain.pos = pos
            poll()
        held, committed = story_opening.rows(p.store.state.story_opening, p.role['level'], clock())
        self.assertIn(2802, committed)
        self.assertEqual(next(r for r in held if r.quest_id == 2901).counters[:3], (0, 0, 0))
        p.submit(2901, -1)
        self.assertFalse(village.active_groups(p.store.state.story_opening, 10046))

    def test_2902_terminal_commit_stays_locked_after_retry_and_relogin(self):
        import socket
        import story_opening
        from native_purchase_store import PurchaseStore
        from native_travel_catalog import tables, transfer_location

        p = self.play
        p.start(11)
        p.session.travel.story_transfer(1054, transfer_location(tables()[1][1054]))
        p.send(0xd47, struct.pack('>III', 10046, 0, 0))
        p.store = p.session.active[2].store

        path = story_opening.story_path(16502)
        receipt = [f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(16502)]
                   if qid in story_opening.PAID]
        state = copy.deepcopy(p.store.state)
        state.story_opening = dict(quest=16502, bits=1,
                                   since=int(p.session.calendar.force_quick.clock()), receipt=receipt)
        p.store._commit(state)
        p.submit(16502)
        p.submit(2801)

        state = copy.deepcopy(p.store.state)
        state.story_opening['bits'] = village.DONE
        p.store._commit(state)
        p.submit(2802)
        state = copy.deepcopy(p.store.state)
        state.story_opening['bits'] = 7
        p.store._commit(state)
        p.submit(2901)
        self.assertEqual(p.store.state.story_opening['quest'], 2902)

        before = copy.deepcopy(p.store.state.story_opening)
        p.submit(2902, -1)
        self.assertEqual(p.store.state.story_opening, before)
        p.submit(2902, -1)
        self.assertEqual(p.store.state.story_opening, before)
        self.assertEqual(PurchaseStore(p.store.path, p.store.actor, p.store.policies).state.story_opening, before)

        p.session = p.fixture.session = p.fixture.fresh()
        p.fixture.login(p.session)
        tx, rx = socket.socketpair()
        self.addCleanup(rx.close)
        self.addCleanup(tx.close)
        p.session.bind_connection(tx)
        p.fixture.select(p.session, p.role)
        p.send(0xd47, struct.pack('>III', 10046, 0, 0))
        p.store = p.session.active[2].store
        self.assertEqual(p.store.state.story_opening, before)
        held, _ = story_opening.rows(before, p.role['level'], p.session.calendar.force_quick.clock())
        self.assertEqual(next(row for row in held if row.quest_id == 2902).counters[0], 0)
        p.submit(2902, -1)
        self.assertEqual(p.store.state.story_opening, before)

    def test_normal_progressed_role_public_event_to_locked_2901(self):
        self.replay(False, progressed_level=130)

    def test_expanded_progressed_role_public_event_to_locked_2901(self):
        self.replay(True, progressed_level=130)

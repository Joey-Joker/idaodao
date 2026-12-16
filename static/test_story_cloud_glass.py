"""2901原证据、机关协议及隔离存档回放；按TestCase单独运行。"""
import copy
import gc
import hashlib
import json
import mmap
from pathlib import Path
import struct
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

import entity_protocol as entity
import quest_protocol as quest
import story_cloud_glass as glass


ROOT = Path(__file__).resolve().parents[1]
ACTOR = 0x1000000004321


def request(mid, body, actor=ACTOR):
    return struct.pack('>IIQQI', 28 + len(body), mid, 0, actor, mid) + body


def notice(index):
    return quest.build_events([(1, (2901, index, 1, None))])


class CloudGlassSourcesTests(unittest.TestCase):
    def test_original_frames_and_table_slices(self):
        from compression.zstd import decompress
        s = glass.SOURCE
        for a in (*s['assets'].values(), *s['common_review']):
            with self.subTest(frame=a['frame']), open(a['archive'], 'rb') as f:
                f.seek(a['frame'] - 4)
                raw = decompress(f.read(struct.unpack('<I', f.read(4))[0]))
                self.assertEqual(hashlib.sha256(raw).hexdigest(), a['sha256'])
                if a in s['common_review']:
                    self.assertEqual(raw, (ROOT / a['path']).read_bytes())
        with open(s['source_table'], 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
            for qid, a in s['quests'].items():
                end = data.find(b'</mQuests>', a['offset'], a['offset'] + 65536) + len(b'</mQuests>')
                self.assertGreater(end, a['offset'])
                self.assertEqual(hashlib.sha256(data[a['offset']:end]).hexdigest(), a['sha256'], qid)
            a = s['entity']
            raw = data[a['offset']:a['offset'] + a['length']]
            self.assertEqual(hashlib.sha256(raw).hexdigest(), a['sha256'])
            self.assertEqual(raw.decode('utf8'), a['xml'])

    def test_goals_interaction_parameters_and_evidence_boundary(self):
        s = glass.SOURCE
        self.assertEqual([(t['enumGoal'], int(t['dwGoalParam1']), int(t['nGoalParam2']))
                          for t in s['quests']['2901']['targets']],
                         [('QRT_ENTER_AREA', 10046, 80074), ('QRT_ENTER_AREA', 10046, 80099),
                          ('QRT_TRIG_ENTITY', 10150031, 1)])
        self.assertEqual(s['quests']['2901']['conditions']['dwForwardQuestsIdArray'], [dict(v='2802')])
        self.assertEqual(s['quests']['2902']['conditions']['dwForwardQuestsIdArray'], [dict(v='2901')])
        self.assertEqual(s['quests']['2912']['targets'][0]['dwGoalParam1'], '18812')
        self.assertEqual(s['quests']['2912']['targets'][0]['enumGoal'], 'QRT_COMPLETE_EVENT')
        self.assertEqual(s['successor_contract']['initial_counts'], [0, 0, 0])
        self.assertEqual((glass.SKILL, glass.DURATION_MS, glass.RADIUS), (900202, 1000, 200))
        self.assertEqual(s['entity']['attributes']['m_szName'], '留言')
        self.assertEqual(s['assets']['EntityPointConfig.xml']['matching_entity_10150031_placements'], 0)
        self.assertEqual(s['placement']['position'], [220861, 142233, 39061])
        self.assertIn('离线', s['placement']['instance_source'])
        self.assertEqual(s['areas']['80074']['LRange'], '4000')
        self.assertEqual(s['areas']['80099']['LRange'], '200')


class CloudGlassComponentTests(unittest.TestCase):
    def setUp(self):
        self.clock = NS(now=100.)
        self.sample = dict(position=(0, 0, 0, 0), physical_position=(0, 0, 0))
        self.store = NS(state=NS(story_opening=dict(quest=2901, bits=0),
            travel=dict(instance=None, pending=None), powers={0: (1000, 1000)}))
        self.store._commit = lambda state: setattr(self.store, 'state', state)
        self.world = NS(map_id=10046, scene='glass-scene-1', _refresh_native_position=lambda: self.sample)
        self.quick = NS(mall=NS(actor=ACTOR, store=self.store), clock=lambda: self.clock.now,
            c=NS(npcs=self.world, travel=NS(location=dict(map_id=10046)), scene_ready=True, movement=NS(moving=False)))
        self.event = glass.CloudGlass(self.quick)

    @property
    def bits(self):
        return self.store.state.story_opening['bits']

    def place(self, x, y, z, layer=0):
        self.sample = dict(position=(x, y, z / 2, layer), physical_position=(x, y, z))

    def poll(self):
        return self.event.poll(self.store.state.story_opening)

    def ready(self):
        self.place(220705, 142671, 37369)
        self.assertEqual(self.poll(), [notice(0)])
        self.place(220563, 141368, 37393)
        self.assertEqual(self.poll(), [notice(1)])
        out = self.poll()
        self.assertIn(entity.build_enter(self.event.entity), out)
        self.place(220861, 142233, 39061)
        return self.event.entity.actor

    def activate(self, selected=None, actor=ACTOR):
        selected = (self.event.entity.actor,) if selected is None else selected
        body = struct.pack('>i', len(selected)) + b''.join(struct.pack('>Q', v) for v in selected) + struct.pack('>Q', actor)
        return self.event.handle(entity.ACTIVATE_REQ, request(entity.ACTIVATE_REQ, body, actor))

    def test_original_area_geometry_layer_and_passive_arrival(self):
        self.place(224705, 142671, 37369)
        self.assertEqual(self.poll(), [])
        self.assertEqual(self.bits, 0)
        self.place(220705, 142671, 37369, 1)
        self.assertEqual(self.poll(), [])
        self.place(220705, 142671, 37369)
        self.assertEqual(self.poll(), [notice(0)])
        self.assertIsNone(self.event.entity)
        self.assertEqual(self.poll(), [])
        self.place(220763, 141368, 37393)
        self.assertEqual(self.poll(), [])
        self.assertEqual(self.bits, 1)
        self.place(220563, 141368, 37393, 1)
        self.assertEqual(self.poll(), [])
        self.place(220563, 141368, 37393)
        self.assertEqual(self.poll(), [notice(1)])
        self.poll()
        self.place(220861, 142233, 39061)
        self.clock.now += 100
        self.assertEqual(self.poll(), [])
        self.assertEqual(self.bits, 3, '到达遗骸不能代替阅读机关')

    def test_activate_checks_real_distance_layer_owner_and_exact_target(self):
        rid = self.ready()
        denied = [entity.build_activate_notify(rid, ACTOR, -1)]
        self.place(221062, 142233, 39061)
        self.assertEqual(self.activate(), denied)
        self.place(220861, 142233, 39262)
        self.assertEqual(self.activate(), denied)
        self.place(220861, 142233, 39061, 1)
        self.assertEqual(self.activate(), denied)
        self.place(220861, 142233, 39061)
        self.quick.c.movement.moving = True
        self.assertEqual(self.activate(), denied)
        self.quick.c.movement.moving = False
        self.assertEqual(self.activate((rid, rid)), denied)
        self.assertEqual(self.activate((rid, rid + 1)), denied)
        self.assertIsNone(self.activate((rid + 1,)))
        with self.assertRaises(ValueError):
            self.activate(actor=ACTOR + 1)
        self.assertIsNone(self.event.handle(quest.NPC_TALK_REQ, request(quest.NPC_TALK_REQ, struct.pack('>IQi', 2901, rid, 2))))
        self.place(221061, 142233, 39061)
        self.assertEqual(self.activate(), [entity.build_collect_phase(900202, ACTOR, rid, 2, 1000)])

    def test_timed_completion_notifications_and_duplicate_replay(self):
        rid = self.ready()
        self.assertEqual(self.activate(), [entity.build_collect_phase(900202, ACTOR, rid, 2, 1000)])
        deadline = self.event.collecting
        self.clock.now += .5
        self.assertEqual(self.activate(), [])
        self.assertEqual(self.event.collecting, deadline)
        self.clock.now = deadline - .001
        self.assertEqual(self.poll(), [])
        self.assertEqual(self.bits, 3)
        self.clock.now = deadline
        self.assertEqual(self.poll(), [entity.build_collect_phase(900202, ACTOR, rid, 0x400),
            entity.build_activate_notify(rid, ACTOR, 0), notice(2), entity.build_leave(rid)])
        self.assertEqual(self.bits, 7)
        self.assertEqual(self.poll(), [])
        self.assertEqual(self.event.cancel(), [])
        self.assertIsNone(self.activate((rid,)))
        self.event = glass.CloudGlass(self.quick)
        self.assertEqual(self.poll(), [])

    def test_cancel_and_relogin_require_a_new_full_collection(self):
        rid = self.ready()
        self.activate()
        self.clock.now += .5
        cancel = self.event.handle(0x17c, request(0x17c, b'\0'))
        self.assertEqual(cancel, [entity.build_collect_phase(900202, ACTOR, rid, 0x200)])
        self.clock.now += 2
        self.assertEqual(self.poll(), [])
        self.assertEqual(self.bits, 3)
        self.activate()
        self.world.scene = 'glass-scene-after-relogin'
        out = self.poll()
        self.assertEqual(out[:2], [entity.build_collect_phase(900202, ACTOR, rid, 0x200), entity.build_leave(rid)])
        replacement = self.event.entity.actor
        self.assertNotEqual(replacement, rid)
        self.assertIsNone(self.activate((rid,)))
        self.clock.now += 100
        self.assertEqual(self.poll(), [])
        self.assertEqual(self.bits, 3)
        self.activate()
        self.clock.now += 1
        self.assertIn(notice(2), self.poll())
        self.assertEqual(self.bits, 7)

    def test_collection_interrupts_on_movement_layer_distance_and_session_boundaries(self):
        for reason in ('movement', 'distance', 'layer', 'missing_sample', 'pending', 'instance',
                       'death', 'loading', 'map', 'quest'):
            with self.subTest(reason=reason):
                self.setUp()
                rid = self.ready()
                self.activate()
                if reason == 'movement': self.quick.c.movement.moving = True
                elif reason == 'distance': self.place(220861, 142233, 39262)
                elif reason == 'layer': self.place(220861, 142233, 39061, 1)
                elif reason == 'missing_sample': self.sample = None
                elif reason in ('pending', 'instance'): self.store.state.travel[reason] = dict(test=True)
                elif reason == 'death': self.store.state.powers[0] = (0, 1000)
                elif reason == 'loading': self.quick.c.scene_ready = False
                elif reason == 'map': self.quick.c.travel.location['map_id'] = 10001
                elif reason == 'quest': self.store.state.story_opening['quest'] = 2902
                self.clock.now += 2
                out = self.poll()
                self.assertIn(entity.build_collect_phase(900202, ACTOR, rid, 0x200), out)
                self.assertNotIn(notice(2), out)
                self.assertEqual(self.bits, 3)
                self.assertIsNone(self.event.collecting)

    def test_failed_persistence_does_not_emit_success_or_destroy_retry(self):
        rid = self.ready()
        self.activate()
        self.clock.now += 1
        with patch.object(self.store, '_commit', side_effect=OSError('isolated write failure')):
            with self.assertRaisesRegex(OSError, 'isolated write failure'):
                self.poll()
        self.assertEqual(self.bits, 3)
        self.assertIsNotNone(self.event.collecting)
        self.assertIn(entity.build_activate_notify(rid, ACTOR, 0), self.poll())
        self.assertEqual(self.bits, 7)


class CloudGlassReplayTests(unittest.TestCase):
    def setUp(self):
        from static import test_story_opening as opening
        self.play = opening.OpeningTests()
        self.play.setUp()
        self.addCleanup(self.release)

    def release(self):
        self.play.session.close(release_connection=False)
        self.play.doCleanups()
        del self.play
        gc.collect()

    def replay(self, expanded):
        import story_opening
        from native_purchase_store import PurchaseStore
        from native_travel_catalog import tables, transfer_location
        p = self.play
        if expanded:
            p.use_expanded_dungeon_rules()
        p.start(11)
        self.assertEqual(p.session.expanded, expanded)
        path = story_opening.story_path(2802)
        state = copy.deepcopy(p.store.state)
        state.story_opening = dict(quest=2802, bits=52, since=int(p.session.calendar.force_quick.clock()),
            receipt=[f"{'a' * 32}.{qid:064x}" for qid in path[:path.index(2802)] if qid in story_opening.PAID])
        p.store._commit(state)
        p.session.travel.story_transfer(1054, transfer_location(tables()[1][1054]))
        p.send(0xd47, struct.pack('>III', 10046, 0, 0))
        p.submit(2802)
        self.assertEqual(p.store.state.story_opening['quest'], 2901)
        self.assertEqual(p.store.state.story_opening['bits'], 0)
        quick = p.session.calendar.force_quick
        clock = NS(now=quick.clock())
        quick.clock = lambda: clock.now
        self.assertIs(quick.story, p.session.calendar.story)
        event = quick.story.cloud_glass
        sample = dict(position=(0, 0, 0, 0), physical_position=(0, 0, 0))
        position_patch = patch.object(quick.c.npcs, '_refresh_native_position', side_effect=lambda: sample)
        position_patch.start()
        self.addCleanup(position_patch.stop)

        def place(x, y, z, layer=0):
            sample.update(position=(x, y, z / 2, layer), physical_position=(x, y, z))

        def poll():
            return quick.story.poll()

        def activate(rid):
            actor = quick.mall.actor
            body = struct.pack('>iQQ', 1, rid, actor)
            return p.send(entity.ACTIVATE_REQ, body)

        def stored():
            disk = PurchaseStore(p.store.path, p.store.actor, p.store.policies)
            self.assertEqual(disk.state.story_opening, p.store.state.story_opening)
            return disk.state.story_opening

        def snapshot_counts():
            held, _ = story_opening.rows(p.store.state.story_opening, p.role['level'], int(clock.now))
            return next(row for row in held if row.quest_id == 2901).counters[:3]

        def reconnect():
            nonlocal quick, event
            p.session.close(release_connection=False)
            p.session = p.fixture.session = p.fixture.fresh()
            p.fixture.login(p.session)
            p.fixture.select(p.session, p.role)
            out = p.send(0xd47, struct.pack('>III', 10046, 0, 0))
            p.store = p.session.active[2].store
            quick = p.session.calendar.force_quick
            quick.clock = lambda: clock.now
            position_patch = patch.object(quick.c.npcs, '_refresh_native_position', side_effect=lambda: sample)
            position_patch.start()
            self.addCleanup(position_patch.stop)
            self.assertEqual(p.session.expanded, expanded)
            self.assertIs(quick.story, p.session.calendar.story)
            event = quick.story.cloud_glass
            snapshot = next(packet for packet in out if int.from_bytes(packet[4:8], 'big') == quest.SNAPSHOT)
            self.assertEqual(struct.unpack_from('>I', snapshot, 28)[0], 2901)
            self.assertEqual(struct.unpack_from('>3i', snapshot, 46), snapshot_counts())
            return out

        self.assertEqual(snapshot_counts(), (0, 0, 0))
        p.submit(2901, -1)
        place(220705, 142671, 37369)
        self.assertEqual(poll(), [notice(0)])
        self.assertEqual(stored()['bits'], 1)
        self.assertEqual(snapshot_counts(), (1, 0, 0))
        place(220563, 141368, 37393)
        self.assertEqual(poll(), [notice(1)])
        poll()
        rid = event.entity.actor
        place(220861, 142233, 39061)
        clock.now += 5
        self.assertEqual(poll(), [])
        p.submit(2901, -1)
        self.assertEqual(snapshot_counts(), (1, 1, 0))
        start = entity.build_collect_phase(900202, quick.mall.actor, rid, 2, 1000)
        self.assertIn(start, activate(rid))
        clock.now += .5
        cancel = entity.build_collect_phase(900202, quick.mall.actor, rid, 0x200)
        self.assertIn(cancel, p.send(0x17c, b'\0'))
        self.assertIsNone(event.collecting)
        clock.now += 2
        self.assertNotIn(notice(2), poll())
        self.assertEqual(stored()['bits'], 3)
        self.assertIn(start, activate(rid))
        clock.now += .5
        # 正式Travel事务调用Coordinator.transfer_scene，加载回执带回清理协议。
        away_id, away = next((identity, transfer_location(row)) for identity, row in tables()[1].items()
                             if int(row['MapId']) == 10001)
        p.session.travel.story_transfer(away_id, away)
        self.assertIsNone(event.collecting)
        self.assertIsNone(event.entity)
        self.assertIsNone(event.scene)
        out = p.send(0xd47, struct.pack('>III', 10001, 0, 0))
        self.assertEqual(out.count(cancel), 1)
        self.assertEqual(out.count(entity.build_leave(rid)), 1)
        clock.now += 2
        self.assertNotIn(notice(2), poll())
        self.assertEqual(stored()['bits'], 3)
        p.session.travel.story_transfer(1054, transfer_location(tables()[1][1054]))
        p.send(0xd47, struct.pack('>III', 10046, 0, 0))
        poll()
        returned = event.entity.actor
        self.assertNotEqual(returned, rid)
        self.assertNotIn(notice(2), activate(rid) or [])
        self.assertIsNone(event.collecting)
        rid = returned
        self.assertIn(entity.build_collect_phase(900202, quick.mall.actor, rid, 2, 1000), activate(rid))
        clock.now += .5
        self.assertEqual(stored()['bits'], 3)
        # 从同一隔离存档重建角色会话：未完成读条不写入持久化状态。
        reconnect()
        self.assertEqual(stored()['bits'], 3)
        poll()
        replacement = event.entity.actor
        self.assertNotEqual(rid, replacement)
        clock.now += 100
        self.assertEqual(poll(), [])
        self.assertNotIn(notice(2), activate(rid) or [])
        self.assertIsNone(event.collecting)
        self.assertIn(entity.build_collect_phase(900202, quick.mall.actor, replacement, 2, 1000), activate(replacement))
        clock.now += .999
        self.assertEqual(poll(), [])
        clock.now += .0011
        out = poll()
        self.assertEqual(out.count(notice(2)), 1)
        self.assertEqual(stored()['bits'], 7)
        self.assertEqual(snapshot_counts(), (1, 1, 1))
        self.assertEqual(poll(), [])
        self.assertNotIn(notice(2), activate(replacement) or [])
        self.assertEqual(stored()['bits'], 7)
        resumed = reconnect()
        self.assertNotIn(notice(2), resumed)
        self.assertEqual(stored()['bits'], 7)
        self.assertEqual(snapshot_counts(), (1, 1, 1))
        self.assertEqual(poll(), [])
        self.assertIsNone(event.entity)
        p.submit(2901)
        self.assertEqual(stored()['quest'], 2902)
        self.assertEqual(p.store.state.story_opening['bits'], 0)
        held, finished = story_opening.rows(p.store.state.story_opening, p.role['level'], int(clock.now))
        self.assertIn(2901, finished)
        self.assertNotIn(2901, {row.quest_id for row in held})
        p.submit(2901, -1)
        p.submit(2902, -1)
        self.assertEqual(stored()['quest'], 2902)

    def test_normal_protocol_delivery_and_relogin(self):
        self.replay(False)

    def test_expanded_protocol_delivery_and_relogin(self):
        self.replay(True)

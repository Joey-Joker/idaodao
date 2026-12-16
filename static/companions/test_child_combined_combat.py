import copy
import json
import socket
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

import child_adoption
import child_protocol as protocol
import fashion_child_companion as child
from child_combined_combat import COOLDOWN_SECONDS, cooldown_bindings, entrances, reach_bindings, stage_bindings
from cooldown_protocol import CooldownRow, decode_cooldown
from native_purchase_store import Offer
from static.world_mobs import test_world_mob_runtime as world
from test_offline_companion_progression import request, result
import test_partner_world_assist as session_fixture


class ChildCombinedCombatTests(unittest.TestCase):
    setUp = session_fixture.PartnerAssistSessionTests.setUp
    tearDown = session_fixture.PartnerAssistSessionTests.tearDown
    fresh = session_fixture.PartnerAssistSessionTests.fresh
    login = session_fixture.PartnerAssistSessionTests.login
    select = session_fixture.PartnerAssistSessionTests.select
    enter_world = session_fixture.PartnerAssistSessionTests.enter_world
    combat_clock = session_fixture.PartnerAssistSessionTests.combat_clock

    def test_captured_cooldown_bindings_cover_all_combined_skill_levels(self):
        rows = cooldown_bindings()
        self.assertEqual(set(rows), set(entrances()))
        self.assertTrue(all(row == dict(id=spell, cd_id=spell, native_cd_ms=120000)
                            for spell, row in rows.items()))

    def test_original_reach_bindings_cover_every_combined_skill_level(self):
        source = json.loads(Path(__file__).with_name('companion_skill_lookup_20261123.json').read_bytes())['skills']
        rows = reach_bindings()
        self.assertEqual(len(rows), 560)
        self.assertEqual(set(rows), set(entrances()))
        self.assertTrue(all(reach == int(source[str(spell)]['fields']['m_nNeedsDistanceMax'])
                            for spell, reach in rows.items()))

    def test_original_cast_group_stages_cover_all_combined_skill_levels(self):
        rows = stage_bindings()
        self.assertEqual(len(rows), 3000)
        self.assertEqual(rows[17141102], (17141002, 1, 7))
        self.assertEqual(rows[17141702], (17141002, 7, 7))

    def test_stage_request_cancels_after_equipped_combined_skill_is_unloaded(self):
        role, _, _ = self.enter_world()
        clock, runtime, _ = self.combat_clock()
        session = self.session
        actor = role['actor_id']
        manager = session.fashion_summons
        manager.clock = clock
        store = runtime.store
        proposed = copy.deepcopy(store.state)
        pupil = child_adoption.new_child(dict(name='小师妹', nickname='师兄', trend=3, powers=[6, 9]),
                                         slot=1, rid=123, now=int(store.wall_clock()), career=role['career'])
        pupil['growth'][1] = 2
        pupil['prime'][:5] = [250] * 5
        proposed.children['children'] = [pupil]
        proposed.children['skills']['entries'] = [[10702, 0, 0]]
        proposed.children['skills']['pages'][1]['practice'] = 1
        store._deliver(proposed, Offer('fixture.call-child', 88573, 1, 'points', 0, 1), 1)
        store._commit(proposed)
        session.active[2]._restore()
        from static.learning.test_skill_books import use
        book = next(item for item in store.state.items if item.template_id == 88573)
        session.handle_request(0x3e80, use(actor=actor, position=book.position))
        for seq, mid, fmt, values in (
            (1, protocol.PRACTICE_REQ, '>i', (1,)),
            (2, protocol.SKILL_UNLOCK_REQ, '>3i', (1, 0, 0)),
            (3, protocol.SKILL_LOAD_REQ, '>4i', (1, 0, 0, 10702)),
        ):
            session.handle_request(mid, request(mid, struct.pack(fmt, *values), seq, actor))

        sender, receiver = socket.socketpair()
        with sender, receiver:
            session.bind_connection(sender)
            sample = dict(self.terrain.player_sample(), native_status={'battle': {'known': True, 'value': False}})
            with patch.object(self.terrain, 'player_sample', return_value=sample):
                summon = session.handle_request(0x172, world.request(child.SPELL, 10, 0, actor=actor))
            for owned in [packet for packet in summon if hasattr(packet, 'delivery')]:
                self.assertTrue(session.send_owned_response(sender, owned))

            target = next(a for a, mob in runtime.state['mobs'].items() if mob['point_id'] == '888')
            mob = runtime.state['mobs'][target]
            mob['hp'] = (10000, 10000)
            runtime.entries[mob['point_id']]['hp'] = mob['hp']
            root = session.handle_request(0x172, world.request(17141002, 11, target, actor=actor))
            self.assertIn(0x15f, map(world.op, root))
            self.assertEqual(session.children.combined_combat_stage['stage'], 1)

            unload = protocol.SKILL_UNLOAD_REQ
            session.handle_request(unload, request(unload, struct.pack('>3i', 1, 0, 0), 12, actor))
            before = copy.deepcopy(runtime.state)
            saved = store.path.read_bytes()
            ready_at = session.children.combined_combat_ready_at
            stage = session.handle_request(0x172, world.request(17141102, 13, target, actor=actor))

        self.assertEqual(list(map(world.op, stage)), [0x17d])
        self.assertEqual(runtime.state, before)
        self.assertEqual(store.path.read_bytes(), saved)
        self.assertEqual(session.children.combined_combat_ready_at, ready_at)
        self.assertIsNone(session.children.combined_combat_stage)

    def test_equipped_skill_requires_delivery_range_and_current_rank_and_awards_experience_once(self):
        role, _, _ = self.enter_world()
        clock, runtime, _ = self.combat_clock()
        session = self.session
        store = runtime.store
        actor = role['actor_id']
        manager = session.fashion_summons
        manager.clock = clock
        proposed = copy.deepcopy(store.state)
        pupil = child_adoption.new_child(dict(name='小师妹', nickname='师兄', trend=3, powers=[6, 9]),
                                         slot=1, rid=123, now=int(store.wall_clock()), career=role['career'])
        pupil['growth'][1] = 2
        pupil['prime'][:5] = [250] * 5
        proposed.children['children'] = [pupil]
        proposed.children['skills']['entries'] = [[10702, 0, 0]]
        proposed.children['skills']['pages'][1]['practice'] = 1
        store._deliver(proposed, Offer('fixture.call-child', 88573, 1, 'points', 0, 1), 1)
        store._commit(proposed)
        session.active[2]._restore()
        from static.learning.test_skill_books import use
        book = next(item for item in store.state.items if item.template_id == 88573)
        session.handle_request(0x3e80, use(actor=actor, position=book.position))
        self.assertIn(child.SPELL, session.profile['_literal_book_skills'])
        for seq, mid, fmt, values in (
            (1, protocol.PRACTICE_REQ, '>i', (1,)),
            (2, protocol.SKILL_UNLOCK_REQ, '>3i', (1, 0, 0)),
            (3, protocol.SKILL_LOAD_REQ, '>4i', (1, 0, 0, 10702)),
        ):
            packets = session.handle_request(mid, request(mid, struct.pack(fmt, *values), seq, actor))
            self.assertEqual(result(packets, mid + 1), 0)
        target = next(a for a, mob in runtime.state['mobs'].items() if mob['point_id'] == '888')
        other = next(a for a in runtime.visible if a != target)
        other_hp = runtime.state['mobs'][other]['hp']

        def cast(flow, spell=17141002, selected=target):
            return session.handle_request(0x172, world.request(spell, flow, selected, actor=actor))

        def rejected(packets):
            self.assertIn(0x17d, [world.op(p) for p in packets])
            self.assertEqual(runtime.state['mobs'][target]['hp'], (112, 112))

        def stage_rejected(flow, selected, hp, spell=17141102):
            serial, casts = runtime.serial, tuple(runtime.casts)
            receipts = tuple(runtime.state['receipts'])
            ready_at = session.children.combined_combat_ready_at
            saved = store.path.read_bytes()
            packets = cast(flow, spell=spell, selected=selected)
            self.assertEqual(list(map(world.op, packets)), [0x17d])
            self.assertEqual(runtime.state['mobs'][selected]['hp'], hp)
            self.assertEqual((runtime.serial, tuple(runtime.casts)), (serial, casts))
            self.assertEqual(tuple(runtime.state['receipts']), receipts)
            self.assertEqual(session.children.combined_combat_ready_at, ready_at)
            self.assertEqual(store.path.read_bytes(), saved)

        stage_rejected(19, target, (112, 112))

        sender, receiver = socket.socketpair()
        with sender, receiver:
            session.bind_connection(sender)
            sample = dict(self.terrain.player_sample(), native_status={'battle': {'known': True, 'value': False}})
            with patch.object(self.terrain, 'player_sample', return_value=sample):
                summon = cast(20, spell=child.SPELL, selected=0)
            owned = [p for p in summon if hasattr(p, 'delivery')]
            self.assertEqual([p.kind for p in owned], ['spawn', 'link'],
                             self.events[-1:])
            rejected(cast(21))
            self.assertTrue(session.send_owned_response(sender, owned[0]))
            rejected(cast(22))
            self.assertTrue(session.send_owned_response(sender, owned[1]))
            rejected(cast(23, spell=17141001))
            rejected(cast(24, selected=0))
            page = protocol.SKILL_PAGE_SELECT_REQ
            session.handle_request(page, request(page, b'\x01', 25, actor))
            rejected(cast(26))
            session.handle_request(page, request(page, b'\x00', 27, actor))
            pos = self.terrain.pos
            self.terrain.pos = (pos[0] - 600, *pos[1:])
            rejected(cast(28))
            self.terrain.pos = pos

            saved = store.path.read_bytes()
            before = copy.deepcopy(runtime.state)
            with patch('native_purchase_store.os.replace', side_effect=OSError('test save failure')):
                failed = cast(29)
            self.assertEqual(list(map(world.op, failed)), [0x17d, 0x1343])
            self.assertIn(b'test save failure', failed[1])
            self.assertEqual(store.path.read_bytes(), saved)
            self.assertEqual(runtime.state, before)
            self.assertEqual(session.children.combined_combat_ready_at, 0)

            packets = cast(29)
            self.assertTrue(all(mid in map(world.op, packets) for mid in (0x15f, 0xda3, 0x533)))
            [cooldown] = [packet for packet in packets if world.op(packet) == 0x4269]
            self.assertEqual(decode_cooldown(cooldown),
                             (None, [CooldownRow(1, 17141002, 120000, 120000)]))
            self.assertEqual(sum(world.op(p) == 0x533 for p in packets), 1)
            self.assertEqual(runtime.state['mobs'][target]['hp'], (0, 112))
            self.assertEqual(runtime.state['mobs'][other]['hp'], other_hp)
            self.assertEqual(session.children.combined_combat_ready_at, clock.now + COOLDOWN_SECONDS)
            before_stages = copy.deepcopy(runtime.state)
            serial_before_stages = runtime.serial
            casts_before_stages = tuple(runtime.casts)
            receipts_before_stages = tuple(runtime.state['receipts'])
            saved_before_stages = store.path.read_bytes()
            stage_rejected(40, target, (0, 112), spell=17141202)
            for index, spell in enumerate(range(17141102, 17141802, 100), start=1):
                flow = 40 + index
                packets = cast(flow, spell=spell, selected=target)
                self.assertEqual(list(map(world.op, packets)), [0x15f])
                self.assertEqual(struct.unpack_from('>I', packets[0], 12)[0], spell)
                self.assertEqual(runtime.state, before_stages)
                self.assertEqual(runtime.serial, serial_before_stages)
                self.assertEqual(tuple(runtime.casts), casts_before_stages)
                self.assertEqual(tuple(runtime.state['receipts']), receipts_before_stages)
                self.assertEqual(store.path.read_bytes(), saved_before_stages)
                self.assertEqual(session.children.combined_combat_ready_at, clock.now + COOLDOWN_SECONDS)
                if index == 1:
                    self.assertEqual(cast(flow, spell=spell, selected=target), [])
            self.assertIsNone(session.children.combined_combat_stage)
            stage_rejected(49, target, (0, 112))
            earned = store.state.actor_experience['current']
            self.assertGreater(earned, 0)
            self.assertEqual(cast(29), [])
            self.assertIn(0x17d, map(world.op, cast(30, selected=other)))
            self.assertEqual(store.state.actor_experience['current'], earned)
            self.assertEqual(len(runtime.state['deaths']), 1)
            [hit] = [data for kind, data in self.events if kind == ('child_combined_hit',)]
            self.assertEqual((hit['actor'], hit['target'], hit['skill'], hit['damage']),
                             (manager.child_delivery.registered.actor, target, 17141002, 112))

            draft = copy.deepcopy(store.state)
            draft.children['children'][0]['prime'][:5] = [50, 0, 0, 50, 200]
            store._commit(draft)
            clock.now += COOLDOWN_SECONDS
            session.poll_replies()
            fresh = runtime.entries['888']['actor']
            self.assertNotEqual(fresh, target)
            self.assertEqual(runtime.state['mobs'][fresh]['hp'], (112, 112))
            self.assertEqual(cast(29, selected=fresh), [])
            retry = cast(31, selected=fresh)
            self.assertIn(0x15f, list(map(world.op, retry)),
                          [p[12:].decode('utf8', errors='ignore') for p in retry if world.op(p) == 0x1343])
            self.assertEqual(runtime.state['mobs'][fresh]['hp'], (48, 112))
            self.assertEqual(store.state.actor_experience['current'], earned)
            packets = cast(31, spell=17141102, selected=fresh)
            self.assertEqual(list(map(world.op, packets)), [0x15f])
            stage_rejected(32, fresh, (48, 112), spell=17141102)
            packets = cast(33, spell=17141202, selected=fresh)
            self.assertEqual(list(map(world.op, packets)), [0x15f])
            stage_rejected(34, fresh, (48, 112), spell=17141102)
            for sequence, selected in ((40, 0), (41, 1)):
                mid = protocol.PRACTICE_REQ
                session.handle_request(mid, request(mid, struct.pack('>i', selected), sequence, actor))
            clock.now += COOLDOWN_SECONDS
            self.assertIn(0x17d, map(world.op, cast(42, selected=fresh)))
            self.assertEqual(runtime.state['mobs'][fresh]['hp'], (48, 112))
            stage_rejected(50, fresh, (48, 112), spell=17141302)
            self.assertIsNone(session.children.combined_combat_stage)

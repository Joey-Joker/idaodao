"""合击原阶段、同层约束与突破升级的隔离会话回归。"""

import copy
import json
import random
import socket
import struct
import unittest
from pathlib import Path
from unittest.mock import patch

import child_adoption
import child_care
import child_protocol as protocol
import fashion_child_companion as companion
from child_combined_combat import COOLDOWN_SECONDS, entrances, stage_bindings
from child_skill_books import combined_book
from child_skill_progression import rules
from native_purchase_store import Offer
from static.learning.test_skill_books import use
from static.world_mobs import test_world_mob_runtime as world
from test_offline_companion_progression import request, result
import test_partner_world_assist as fixture


class ChildCombinedRuntimeTests(unittest.TestCase):
    setUp = fixture.PartnerAssistSessionTests.setUp
    tearDown = fixture.PartnerAssistSessionTests.tearDown
    fresh = fixture.PartnerAssistSessionTests.fresh
    login = fixture.PartnerAssistSessionTests.login
    select = fixture.PartnerAssistSessionTests.select
    enter_world = fixture.PartnerAssistSessionTests.enter_world

    def combat_clock(self):
        clock = world.Clock()
        clock.now = 100.
        runtime = self.session.world_mobs
        skills = self.session.active[0]
        runtime.clock = skills.clock = skills.entry_skills.clock = clock
        runtime.rng = random.Random(0)
        if self.session.role['career'] == 5:
            skills.wudu_advanced.clock = clock
        return clock, runtime, skills.wudu_advanced

    def open_combined(self, career=5):
        self.role, _, _ = self.enter_world(career=career)
        self.clock, self.runtime, _ = self.combat_clock()
        self.store = self.runtime.store
        self.actor = self.role['actor_id']
        self.sequence = 1000
        self.group = combined_book()['book']['career_skills'][str(career)]
        draft = copy.deepcopy(self.store.state)
        child = child_adoption.new_child(
            dict(name='小师妹', nickname='师兄', trend=3, powers=[6, 9]),
            slot=1, rid=123, now=int(self.store.wall_clock()), career=career)
        child['growth'][1] = 2
        child['prime'][:5] = [250] * 5
        draft.children['children'] = [child]
        child_care.settle(draft.children, int(self.store.wall_clock()))
        draft.wallets['silver'] = 100_000_000
        for template, quantity in ((88573, 1), (1090132, 1), (1083002, 500), (1083004, 25)):
            self.store._deliver(draft, Offer(f'fixture.combined.{template}', template, quantity, 'points', 0, 1), 1)
        self.store._commit(draft)
        self.session.active[2]._restore()
        for template in (88573, 1090132):
            item = next(item for item in self.store.state.items if item.template_id == template)
            self.sequence += 1
            packets = self.session.handle_request(0x3e80, use(item.position, self.sequence, actor=self.actor))
            ack = next(packet for packet in packets if world.op(packet) == 0x3e81)
            self.assertEqual(struct.unpack_from('>i', ack, 13)[0], 0)
        self.assertEqual(self.store.state.children['skills']['entries'], [[self.group, 0, 0]])
        for mid, fmt, values in (
                (protocol.PRACTICE_REQ, '>i', (1,)),
                (protocol.SKILL_UNLOCK_REQ, '>3i', (1, 0, 0)),
                (protocol.SKILL_LOAD_REQ, '>4i', (1, 0, 0, self.group))):
            _, packets = self.call(mid, struct.pack(fmt, *values))
            self.assertEqual(result(packets, mid + 1), 0)
        sender, receiver = socket.socketpair()
        self.addCleanup(sender.close)
        self.addCleanup(receiver.close)
        self.sender = sender
        self.session.bind_connection(sender)
        self.delivery = self.session.fashion_summons.child_delivery
        self.session.fashion_summons.clock = self.clock
        sample = dict(self.terrain.player_sample(), native_status={'battle': {'known': True, 'value': False}})
        with patch.object(self.terrain, 'player_sample', return_value=sample):
            summon = self.cast(companion.SPELL, target=0)
        for packet in summon:
            if hasattr(packet, 'delivery'):
                self.assertTrue(self.session.send_owned_response(sender, packet))
        self.assertIsNotNone(self.delivery.registered)
        self.target = next(actor for actor, mob in self.runtime.state['mobs'].items() if mob['point_id'] == '888')
        mob = self.runtime.state['mobs'][self.target]
        mob['hp'] = (10000, 10000)
        self.runtime.entries[mob['point_id']]['hp'] = mob['hp']

    def call(self, mid, body):
        self.sequence += 1
        raw = request(mid, body, self.sequence, self.actor)
        return raw, self.session.handle_request(mid, raw)

    def cast(self, spell, target=None):
        self.sequence += 1
        return self.session.handle_request(0x172, world.request(
            spell, self.sequence, self.target if target is None else target, actor=self.actor))

    def snapshot(self):
        return (copy.deepcopy(self.runtime.state), self.runtime.serial,
                copy.deepcopy(self.runtime.casts), self.store.path.read_bytes(),
                self.session.children.combined_combat_ready_at,
                copy.deepcopy(self.session.children.combined_combat_requests))

    def test_owner_layer_change_ends_stage_even_after_return(self):
        self.open_combined()
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        before = self.snapshot()
        position = self.terrain.pos
        self.terrain.pos = (*position[:3], position[3] + 1)
        packets = self.cast(17141101)
        self.assertEqual(list(map(world.op, packets)), [0x17d])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.snapshot(), before)
        self.terrain.pos = position
        self.assertEqual(list(map(world.op, self.cast(17141101))), [0x17d])
        self.assertEqual(self.snapshot(), before)

    def test_sent_child_layer_change_ends_stage(self):
        self.open_combined()
        self.assertIn(0x15f, map(world.op, self.cast(17141001)))
        position = self.terrain.pos
        self.terrain.pos = (*position[:3], position[3] + 1)
        self.clock.now += 0.5
        packets = self.delivery.poll()
        self.assertEqual([packet.kind for packet in packets], ['move'])
        self.assertTrue(self.session.send_owned_response(self.sender, packets[0]))
        self.terrain.pos = position
        self.assertEqual(self.delivery.registered.npc.layer, position[3] + 1)
        before = self.snapshot()
        self.assertEqual(list(map(world.op, self.cast(17141101))), [0x17d])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.snapshot(), before)

    def test_lethal_save_failure_replies_and_same_request_can_retry(self):
        from native_dungeon_packets import npc_damage_feedback

        self.open_combined()
        messages = fixture.observe_damage_bridge(self, self.runtime)
        mob = self.runtime.state['mobs'][self.target]
        mob['hp'] = (112, 112)
        self.runtime.entries[mob['point_id']]['hp'] = mob['hp']
        self.sequence += 1
        raw = world.request(17141001, self.sequence, self.target, actor=self.actor)
        before = self.snapshot()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('combined lethal save failure')):
            packets = self.session.handle_request(0x172, raw)
        self.assertEqual(list(map(world.op, packets)), [0x17d, 0x1343])
        self.assertIn(b'combined lethal save failure', packets[1])
        self.assertIsNone(self.session.children.combined_combat_stage)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(fixture.damage_hits(messages), [])
        packets = self.session.handle_request(0x172, raw)
        self.assertEqual(sum(world.op(packet) == 0x533 for packet in packets), 1)
        self.assertEqual(sum(world.op(packet) == 0x4269 for packet in packets), 1)
        self.assertEqual(self.runtime.state['mobs'][self.target]['hp'], (0, 112))
        self.assertGreater(self.store.state.actor_experience['current'], 0)
        after = self.snapshot()
        self.assertEqual(self.session.handle_request(0x172, raw), [])
        self.assertEqual(self.snapshot(), after)
        expected = [(True, hit) for packet in packets for hit in npc_damage_feedback(packet, self.actor)]
        self.assertEqual(len(expected), 1)
        self.assertEqual(fixture.damage_hits(messages), expected)

    def test_shared_stage_branches_finish_without_extra_hit_or_save(self):
        self.open_combined(career=4)
        self.assertIn(0x15f, map(world.op, self.cast(14131001)))
        baseline = self.snapshot()
        self.assertEqual(stage_bindings()[14131101], (14131001, 1, 3))
        self.assertEqual(stage_bindings()[14131201], (14131001, 1, 3))
        for branch, other in ((14131101, 14131201), (14131201, 14131101)):
            if branch == 14131201:
                self.clock.now += COOLDOWN_SECONDS
                self.assertIn(0x15f, map(world.op, self.cast(14131001)))
                baseline = self.snapshot()
            self.assertEqual(list(map(world.op, self.cast(branch))), [0x15f])
            self.assertEqual(self.session.children.combined_combat_stage['stage'], 2)
            self.assertEqual(list(map(world.op, self.cast(other))), [0x17d])
            self.assertEqual(self.session.children.combined_combat_stage['stage'], 2)
            for spell in (14131301, 14131401):
                self.assertEqual(list(map(world.op, self.cast(spell))), [0x15f])
            self.assertIsNone(self.session.children.combined_combat_stage)
            self.assertEqual(list(map(world.op, self.cast(14131401))), [0x17d])
            after = self.snapshot()
            self.assertEqual(after[:5], baseline[:5])
        hits = [data for name, data in self.events if name == ('child_combined_hit',)]
        self.assertEqual(len(hits), 2)

    def test_four_breakthroughs_upgrade_ten_pages_and_invalidate_old_stages(self):
        self.open_combined()
        ranks = rules()[0]
        for level in (20, 25, 30, 35):
            with self.subTest(level=level):
                rank = self.group + level - 1
                draft = copy.deepcopy(self.store.state)
                skills = draft.children['skills']
                skills['entries'] = [[rank, ranks[rank][2] - 1, 0]]
                for page in skills['pages']:
                    page['practice'] = 1
                    page['children'][0].update(index=1, combine=[rank, 0])
                self.store._commit(draft)
                self.session.active[2]._restore()
                self.clock.now += COOLDOWN_SECONDS
                root = next(spell for spell, entry in entrances().items() if entry[0] == rank)
                self.assertIn(0x15f, map(world.op, self.cast(root)))
                before = self.store.path.read_bytes()
                with patch('native_children.randbelow') as roll:
                    _, blocked = self.call(protocol.SKILL_UPGRADE_REQ, struct.pack('>2i', rank, 1))
                self.assertEqual(result(blocked, protocol.SKILL_UPGRADE_RSP), -120008)
                roll.assert_not_called()
                self.assertEqual(self.store.path.read_bytes(), before)
                cost = ranks[rank][5][0][1]
                stock = sum(item.count for item in self.store.state.items if item.template_id == 1083004)
                breaking, packets = self.call(protocol.SKILL_BREAK_REQ, struct.pack('>i', rank))
                self.assertEqual(result(packets, protocol.SKILL_BREAK_RSP), 0)
                self.assertEqual(sum(item.count for item in self.store.state.items if item.template_id == 1083004), stock - cost)
                self.assertEqual(self.store.state.children['skills']['entries'][0], [rank, ranks[rank][2] - 1, 1])
                with patch('native_children.randbelow', return_value=9999):
                    upgrade, packets = self.call(protocol.SKILL_UPGRADE_REQ, struct.pack('>2i', rank, 1))
                self.assertEqual(result(packets, protocol.SKILL_UPGRADE_RSP), 0)
                self.assertEqual(self.store.state.children['skills']['entries'], [[rank + 1, 3, 0]])
                self.assertTrue(all(page['children'][0]['combine'] == [rank + 1, 0]
                                    for page in self.store.state.children['skills']['pages']))
                saved = self.store.path.read_bytes()
                for mid, raw in ((protocol.SKILL_BREAK_REQ, breaking), (protocol.SKILL_UPGRADE_REQ, upgrade)):
                    self.assertEqual(result(self.session.handle_request(mid, raw), mid + 1), 0)
                    self.assertEqual(self.store.path.read_bytes(), saved)
                stage = next(spell for spell, binding in stage_bindings().items() if binding[:2] == (root, 1))
                before = self.snapshot()
                self.assertEqual(list(map(world.op, self.cast(stage))), [0x17d])
                self.assertIsNone(self.session.children.combined_combat_stage)
                self.assertEqual(self.snapshot(), before)
                new_root = next(spell for spell, entry in entrances().items() if entry[0] == rank + 1)
                self.assertIn(0x17d, map(world.op, self.cast(new_root)))
                self.clock.now += COOLDOWN_SECONDS
                self.assertIn(0x15f, map(world.op, self.cast(new_root)))
        before = copy.deepcopy(self.store.state.children)
        cold = self.fresh()
        self.login(cold)
        self.select(cold, self.role)
        self.assertEqual(cold.active[2].store.state.children, before)

    def test_all_original_entrances_have_complete_ordered_stage_bindings(self):
        source = json.loads(Path(__file__).with_name('companion_skill_lookup_20261123.json').read_bytes())['skills']
        bindings = stage_bindings()
        self.assertEqual(len(entrances()), 560)
        self.assertEqual(len(bindings), 3000)
        for entrance in entrances():
            subskills = source[str(entrance)]['fields']['m_kSubSkillsArray']
            expected = {int(source[str(spell)]['fields']['m_nCastGroupSN']) for spell in subskills}
            self.assertEqual(expected, set(range(1, max(expected) + 1)))
            self.assertEqual({bindings[spell][0] for spell in subskills}, {entrance})
            self.assertEqual({bindings[spell][2] for spell in subskills}, {max(expected)})


if __name__ == '__main__':
    unittest.main()

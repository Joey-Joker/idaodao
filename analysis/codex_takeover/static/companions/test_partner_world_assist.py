"""Offline partner assists through a sent actor and the public world hit transaction."""
import copy
import socket
import struct
import unittest
from unittest.mock import patch

import native_partner_catalog as catalog
import partner_state
from native_partners import NativePartners
from native_partner_summons import PARTNER_REACH, PartnerSummons, _attack_profiles
from native_world_mob_runtime import PARTNER_ASSIST_SECONDS, PARTNER_ENGAGEMENT_SECONDS
from native_dungeon_packets import npc_damage_feedback
from npc_terrain import TerrainBridge
from skill_protocol import build_cast_visual_probe
from static.calendar import test_world_experience as experience
from static.world_mobs import test_world_mob_runtime as world
from static.world_mobs import test_world_mob_session as session_fixture


SPELL = 17121901


def observe_damage_bridge(test, runtime):
    terrain = runtime.terrain
    bridge = TerrainBridge(clock=runtime.clock)
    bridge.player_sample, bridge.request, bridge.take = terrain.player_sample, terrain.request, terrain.take
    messages = []
    bridge.bind(messages.append)
    bridge.activate(runtime.scene, runtime.mall.actor, runtime.map_id)
    runtime.terrain = bridge
    test.addCleanup(setattr, runtime, 'terrain', terrain)
    return messages


def damage_hits(messages):
    return [(msg['payload'].get('when_native_record_missing'), hit)
            for msg in messages if msg['type'] == 'npc_damage_numbers' for hit in msg['payload']['hits']]


class PartnerWorldAssistTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        world.RuntimeTests.setUpClass()

    def setUp(self):
        self.f = world.RuntimeTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        f = self.f
        self.exp = experience.bind(f.c, f.tmp.name)
        self.rt, self.store = f.rt, f.store
        self.rt.rng = lambda: 0.5
        for i in (2, 3, 7, 8):
            f.profile['fight'][i] = 10
        proposed = copy.deepcopy(self.store.state)
        proposed.partners['owned']['1'] = partner_state.new_partner()
        proposed.partners['skills']['1'] = list(map(int, catalog.partners()[1]['skills'].split(';')))
        proposed.partners['infight'] = 1
        self.store._commit(proposed)
        self.sender, self.receiver = socket.socketpair()
        self.addCleanup(self.sender.close)
        self.addCleanup(self.receiver.close)
        self.receiver.settimeout(1)
        f.c.connection = self.sender
        f.c.instance_id = 0
        f.c.session_nonce = 'world-assist'
        f.c.partners = NativePartners(f.mall, f.c.role, self.rt.emit)
        self.summons = f.c.partner_summons = PartnerSummons(f.c, f.terrain, self.rt.emit, f.clock)
        f.spawn()

    def deliver(self, packet):
        self.assertTrue(self.summons.send(self.sender, packet))
        def read(length):
            data = bytearray()
            while len(data) < length:
                block = self.receiver.recv(length - len(data))
                self.assertTrue(block)
                data.extend(block)
            return bytes(data)
        (length,) = struct.unpack('<I', read(4))
        return read(length)

    def spawn_partner(self):
        spawn, = self.summons.poll()
        self.assertEqual(self.deliver(spawn), spawn)
        listed, = self.summons.poll()
        self.assertEqual(self.deliver(listed), self.f.c.partners.initial())
        return self.summons.entity

    def open_cast(self, flow, target):
        self.assertIsNone(self.rt.preflight(0x172, world.request(SPELL, flow, target)))
        return build_cast_visual_probe(SPELL, world.ACTOR, flow, routine=0x100)

    def assists(self):
        return [data for name, data in self.f.events if name == 'partner_assist_hit']

    def test_partner_profiles_rank_confirmed_direct_and_composite_damage_together(self):
        self.assertEqual(len(_attack_profiles()), 17)
        self.assertEqual(PartnerSummons.attack_profile({'npc_id': 20211001}), (22211103, 900, 10000))
        self.assertEqual(PartnerSummons.attack_profile({'npc_id': 20211008}), (22211801, 450, 0))
        self.assertEqual(PartnerSummons.attack_profile({'npc_id': 20211015}), (22212401, 450, 0))
        self.assertEqual(PartnerSummons.attack_profile({'npc_id': 20211007}), (22211704, 250, 0))
        self.assertEqual(PartnerSummons.attack_profile({'npc_id': 20211014}), (22212304, 250, 0))
        self.assertEqual(PartnerSummons.attack_profile({'npc_id': 20211009}), (22211901, 400, 0))
        self.assertEqual(PartnerSummons.attack_profile({'npc_id': 20211010}), (22212001, 400, 0))
        self.assertEqual(PartnerSummons.attack_profile({'npc_id': 20211004}), (22211404, 1500, 10000))
        direct, _, composite = _attack_profiles()['20211004']
        self.assertIn((23, 22211404, 0, 1500, 10000), composite)
        self.assertIn((22, 22211408, 0, 1500, 60000), direct)

    def test_attack_profile_selects_highest_priority_candidate_inside_range(self):
        entity = {'npc_id': 20211006}
        self.assertEqual(PartnerSummons.attack_profile(entity, 600), (22211602, 600, 0))
        self.assertEqual(PartnerSummons.attack_profile(entity, 601), (22211603, 650, 15000))
        self.assertEqual(PartnerSummons.attack_profile(entity, 650), (22211603, 650, 15000))
        self.assertEqual(PartnerSummons.attack_profile(entity, 651), (22211601, 10000, 18000))
        self.assertEqual(PartnerSummons.attack_profile(entity, 10000), (22211601, 10000, 18000))
        self.assertIsNone(PartnerSummons.attack_profile(entity, 10001))
        self.assertEqual(PartnerSummons.attack_profile({'npc_id': 20211001}, 1000),
                         (22211101, 1500, 8000))
        ranged = dict(npc_id=20211001, combat_skill_ready_at={22211103: 200, 20211103: 200})
        self.assertIsNone(PartnerSummons.attack_profile(ranged, 499, now=100))
        self.assertEqual(PartnerSummons.attack_profile(ranged, 500, now=100), (22211101, 1500, 8000))
        self.assertEqual(PartnerSummons.attack_profile(ranged, 1500, now=100), (22211101, 1500, 8000))
        self.assertIsNone(PartnerSummons.attack_profile(ranged, 1501, now=100))

    def test_original_skill_cooldown_blocks_early_retry_and_releases_at_deadline(self):
        partner_id = next(pid for pid, row in catalog.partners().items()
                          if int(row['npc_id']) == 20211004)
        proposed = copy.deepcopy(self.store.state)
        proposed.partners['owned'][str(partner_id)] = partner_state.new_partner()
        proposed.partners['skills'][str(partner_id)] = list(
            map(int, catalog.partners()[partner_id]['skills'].split(';')))
        proposed.partners['infight'] = partner_id
        self.store._commit(proposed)
        entity = self.spawn_partner()
        self.assertEqual(entity['npc_id'], 20211004)
        target = self.f.target()
        mob = self.rt.state['mobs'][target]
        mob['hp'] = (10000, 10000)
        self.rt.entries[mob['point_id']]['hp'] = mob['hp']
        generation = mob['generation']
        start = self.f.clock.now
        direct, _, composite = _attack_profiles()[str(entity['npc_id'])]
        self.assertIn((22, 22211408, 0, 1500, 60000), direct)
        entity['combat_skill_ready_at'] = {row[1]: start + 120
                                          for row in (*direct, *composite) if row[1] != 22211408}
        self.rt.partner_engagement = (entity, target, generation,
                                      start, start + PARTNER_ENGAGEMENT_SECONDS)
        packets = self.rt._poll_partner_engagement(self.rt._sample(), start)
        self.assertEqual(world.op(packets[0]), 0x15f)
        self.assertEqual(int.from_bytes(packets[0][12:16], 'big'), 22211408)
        self.assertEqual(entity['combat_skill_ready_at'][22211408], start + 60)
        hp = self.rt.state['mobs'][target]['hp']
        ready_at = dict(entity['combat_skill_ready_at'])
        next_due = start + PARTNER_ASSIST_SECONDS
        self.assertEqual(self.rt.partner_engagement,
                         (entity, target, generation, next_due, start + PARTNER_ENGAGEMENT_SECONDS))
        self.f.clock.now = next_due - 0.01
        self.assertEqual(self.rt._poll_partner_engagement(self.rt._sample(), self.f.clock.now), [])
        self.f.clock.now = next_due
        self.assertEqual(self.rt._poll_partner_engagement(self.rt._sample(), self.f.clock.now), [])
        self.assertEqual(self.rt.state['mobs'][target]['hp'], hp)
        self.assertEqual(entity['combat_skill_ready_at'], ready_at)
        self.assertEqual(self.rt.partner_engagement[4], start + PARTNER_ENGAGEMENT_SECONDS)
        self.assertIsNone(self.summons.attack_profile(entity, 200, now=start + 59.99))
        self.assertEqual(self.summons.attack_profile(entity, 200, now=start + 60),
                         (22211408, 1500, 60000))
        self.f.clock.now = start + 60
        self.assertEqual(self.rt._poll_partner_engagement(self.rt._sample(), self.f.clock.now), [])
        self.assertIsNone(self.rt.partner_engagement)
        # A fresh engagement can use the real candidate once its cooldown has elapsed.
        self.rt.partner_engagement = (entity, target, generation, self.f.clock.now,
                                      self.f.clock.now + PARTNER_ENGAGEMENT_SECONDS)
        packets = self.rt._poll_partner_engagement(self.rt._sample(), self.f.clock.now)
        self.assertEqual(world.op(packets[0]), 0x15f)
        self.assertEqual(int.from_bytes(packets[0][12:16], 'big'), 22211408)
        self.assertEqual(entity['combat_skill_ready_at'][22211408], start + 120)
        self.assertLess(self.rt.state['mobs'][target]['hp'][0], hp[0])
        self.assertGreater(self.rt.state['mobs'][target]['hp'][0], 0)

    def test_temporary_missing_player_sample_preserves_partner_engagement(self):
        entity = self.spawn_partner()
        target = self.f.target()
        mob = self.rt.state['mobs'][target]
        mob['hp'] = (10000, 10000)
        self.rt.entries[mob['point_id']]['hp'] = mob['hp']
        generation = mob['generation']
        now = self.f.clock.now
        self.rt.partner_engagement = (entity, target, generation, now, now + 16)

        with patch.object(self.f.terrain, 'player_sample', return_value=None):
            packets = self.rt._poll_replies()

        self.assertEqual(self.rt.partner_engagement, (entity, target, generation, now, now + 16))
        self.assertFalse(any(world.op(packet) == 0x15f for packet in packets))
        self.assertEqual(self.rt.state['mobs'][target]['hp'], (10000, 10000))

        self.f.clock.now += 1
        packets = self.rt._poll_replies()
        self.assertTrue(any(world.op(packet) == 0x15f
                            and int.from_bytes(packet[16:24], 'big') == entity['actor']
                            for packet in packets))
        self.assertLess(self.rt.state['mobs'][target]['hp'][0], 10000)

    def test_missing_player_sample_does_not_extend_partner_engagement_window(self):
        entity = self.spawn_partner()
        target = self.f.target()
        mob = self.rt.state['mobs'][target]
        mob['hp'] = (10000, 10000)
        self.rt.entries[mob['point_id']]['hp'] = mob['hp']
        generation = mob['generation']
        now = self.f.clock.now
        self.rt.partner_engagement = (entity, target, generation, now, now + 3)

        with patch.object(self.f.terrain, 'player_sample', return_value=None):
            self.rt._poll_replies()
            self.assertIsNotNone(self.rt.partner_engagement)
            self.f.clock.now += 4
            self.rt._poll_replies()
            self.assertIsNotNone(self.rt.partner_engagement)

        packets = self.rt._poll_replies()
        self.assertFalse(any(world.op(packet) == 0x15f for packet in packets))
        self.assertIsNone(self.rt.partner_engagement)
        self.assertEqual(self.rt.state['mobs'][target]['hp'], (10000, 10000))

    def test_composite_partner_attack_sends_original_ai_root_skill(self):
        partner_id = 7
        proposed = copy.deepcopy(self.store.state)
        proposed.partners['owned'][str(partner_id)] = partner_state.new_partner()
        proposed.partners['skills'][str(partner_id)] = list(
            map(int, catalog.partners()[partner_id]['skills'].split(';')))
        proposed.partners['infight'] = partner_id
        self.store._commit(proposed)
        entity = self.spawn_partner()
        target = self.f.target()
        mob = self.rt.state['mobs'][target]
        point = mob['point_id']
        mob['hp'] = (10000, 10000)
        self.rt.entries[point]['hp'] = mob['hp']
        self.rt.partner_engagement = (entity, target, mob['generation'],
                                      self.f.clock.now, self.f.clock.now + 16)

        packets = self.rt._poll_partner_engagement(self.rt._sample(), self.f.clock.now)

        self.assertEqual(world.op(packets[0]), 0x15f)
        self.assertEqual(int.from_bytes(packets[0][12:16], 'big'), 22211704)
        self.assertEqual(entity['npc_id'], 20211007)

    def test_sent_partner_kills_in_same_transaction_and_rewards_once(self):
        from static.combat.test_basic_attack_real_routes import decode_visual

        f = self.f
        entity = self.spawn_partner()
        messages = observe_damage_bridge(self, self.rt)
        target = f.target()
        other = next(actor for actor in self.rt.visible if actor != target)
        accepted = self.open_cast(20, target)
        before = copy.deepcopy(self.rt.state)
        saved = self.store.path.read_bytes()
        with patch('native_purchase_store.os.replace', side_effect=OSError('test save failure')):
            with self.assertRaises(OSError):
                self.rt.accepted([accepted])
        self.assertEqual(self.rt.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.assists(), [])
        self.assertEqual(self.rt.partner_assist_at, 0)
        self.assertEqual(damage_hits(messages), [])

        accepted = self.open_cast(20, target)
        packets = self.rt.accepted([accepted])
        self.assertEqual([world.op(p) for p in packets[:5]], [0x15f, 0xda3, 0x15f, 0xda3, 0x533])
        self.assertEqual([world.op(p) for p in packets].count(0x533), 1)
        self.assertEqual([struct.unpack_from('>ii', packets[index], 28) for index in (1, 3)],
                         [(75, 112), (0, 112)])
        self.assertEqual(int.from_bytes(packets[2][16:24], 'big'), entity['actor'])
        partner_hit = decode_visual(packets[2])
        self.assertEqual(partner_hit['hits'], [dict(actor=target, power=0, amount=75, hp=0)])
        self.assertEqual(partner_hit['tags'].count(13), 1)
        sources = [(packets[0], world.ACTOR), (packets[2], entity['actor'])]
        expected = [(True, hit if source == world.ACTOR else dict(hit, source=str(source)))
                    for packet, source in sources for hit in npc_damage_feedback(packet, source)]
        self.assertEqual(damage_hits(messages), expected)
        self.assertEqual(self.rt.state['mobs'][other], before['mobs'][other])
        self.assertEqual([r['target'] for r in self.store.state.world_experience['pending']], [target])
        [assist] = self.assists()
        self.assertEqual((assist['actor'], assist['owner'], assist['target'], assist['damage'], assist['killed']),
                         (entity['actor'], world.ACTOR, target, 75, True))
        self.assertEqual(self.rt.partner_assist_at, f.clock.now + PARTNER_ASSIST_SECONDS)
        self.rt.accepted([accepted])
        self.exp.settle()
        self.exp.settle()
        self.assertEqual(self.store.state.actor_experience['current'], 58)
        self.assertEqual(len(self.rt.state['deaths']), 1)
        self.assertEqual(len(self.assists()), 1)
        self.assertEqual(damage_hits(messages), expected)

        point = before['mobs'][target]['point_id']
        f.clock.now = self.rt.entries[point]['respawn_at']
        self.rt.poll_replies()
        fresh = self.rt.entries[point]['actor']
        self.assertNotEqual(fresh, target)
        self.rt.accepted([accepted])
        self.assertEqual(self.rt.state['mobs'][fresh]['hp'], (112, 112))
        self.rt.accepted([self.open_cast(21, fresh)])
        self.exp.settle()
        self.assertEqual(self.store.state.actor_experience['current'], 116)
        self.assertEqual([r['generation'] for r in self.assists()], [1, 2])

    def test_not_sent_at_cast_start_and_withdrawn_partner_do_not_assist(self):
        target = self.f.target()
        spawn, = self.summons.poll()
        accepted = self.open_cast(30, target)
        self.deliver(spawn)
        self.deliver(self.summons.poll()[0])
        self.rt.accepted([accepted])
        self.assertEqual(self.rt.state['mobs'][target]['hp'], (75, 112))
        self.assertEqual(self.assists(), [])
        self.f.clock.now += 8
        accepted = self.open_cast(31, target)
        self.f.c.partners.set_infight(0)
        self.f.c.partners.set_infight(1)
        self.rt.accepted([accepted])
        self.assertEqual(self.rt.state['mobs'][target]['hp'], (38, 112))
        self.assertEqual(self.assists(), [])
        previous = self.summons.entity['actor']
        leave, spawn = self.summons.poll()
        self.assertEqual((leave.kind, spawn.kind), ('leave', 'spawn'))
        self.assertEqual(leave.entity['actor'], previous)
        self.assertNotEqual(spawn.entity['actor'], previous)

    def test_cast_triggered_assist_requires_original_skill_reach(self):
        partner_id = 9
        proposed = copy.deepcopy(self.store.state)
        proposed.partners['owned'][str(partner_id)] = partner_state.new_partner()
        proposed.partners['skills'][str(partner_id)] = list(
            map(int, catalog.partners()[partner_id]['skills'].split(';')))
        proposed.partners['infight'] = partner_id
        self.store._commit(proposed)
        entity = self.spawn_partner()
        self.assertEqual(entity['npc_id'], 20211009)
        self.f.terrain.pos = (650, 1000, 1000, 0)
        self.f.clock.now += 1
        move, = self.summons.poll()
        self.deliver(move)
        self.f.terrain.pos = (1000, 1000, 1000, 0)
        target = self.f.target()
        mob = self.rt.state['mobs'][target]
        self.assertEqual(mob['wire_position'], (1200, 1000, 500, 0))
        self.assertEqual(entity['position'], (650, 1000, 500, 0))
        self.assertIsNone(self.summons.attack_profile(entity, 550))

        self.rt.accepted([self.open_cast(60, target)])

        mob = self.rt.state['mobs'][target]
        self.assertEqual(mob['hp'], (75, 112))
        self.assertEqual(self.assists(), [])
        self.assertNotIn('combat_skill_ready_at', entity)
        self.f.clock.now += 8
        move, = self.summons.poll()
        self.assertEqual(move.kind, 'move')
        self.deliver(move)
        self.assertEqual(entity['position'], (1000, 1000, 500, 0))
        self.assertEqual(self.summons.attack_profile(entity, 200, now=self.f.clock.now),
                         (22211901, 400, 0))
        self.rt.accepted([self.open_cast(61, target)])
        mob = self.rt.state['mobs'][target]
        self.assertEqual(mob['hp'], (0, 112))
        self.assertEqual(len(self.assists()), 1)
        self.assertEqual(self.assists()[0]['actor'], entity['actor'])

    def test_range_cooldown_and_session_rebind_do_not_reuse_an_assist(self):
        entity = self.spawn_partner()
        f = self.f
        target = f.target()
        other = next(actor for actor in self.rt.visible if actor != target)
        direct, _, composite = _attack_profiles()[str(entity['npc_id'])]
        reach = max(row[3] for row in (*direct, *composite))
        x, y, _, layer = self.rt.state['mobs'][target]['wire_position']
        # Keep the player near the monsters while the partner is at its last sent location.
        f.clock.now += 1
        f.terrain.pos = (x + reach + 1, y, 1000, layer)
        move, = self.summons.poll()
        self.deliver(move)
        f.terrain.pos = (1000, 1000, 1000, 0)
        self.rt.accepted([self.open_cast(40, target)])
        self.assertEqual(self.rt.state['mobs'][target]['hp'], (75, 112))
        self.assertEqual(self.assists(), [])

        f.clock.now += 8
        self.deliver(self.summons.poll()[0])
        self.rt.accepted([self.open_cast(41, target)])
        self.assertEqual(len(self.assists()), 1)
        ready_at = dict(entity['combat_skill_ready_at'])
        f.clock.now += PARTNER_ASSIST_SECONDS - 0.01
        with patch('native_world_mob_runtime.cd_binding', return_value=None):
            self.rt.cooldowns.pop(SPELL, None)
            self.rt.accepted([self.open_cast(42, other)])
        self.assertEqual(self.rt.state['mobs'][other]['hp'], (75, 112))
        self.assertEqual(len(self.assists()), 1)

        f.clock.now += 8
        accepted = self.open_cast(43, other)
        f.c.session_nonce = 'rebound'
        fresh = self.spawn_partner()
        self.assertNotEqual(fresh['actor'], entity['actor'])
        self.assertNotIn('combat_skill_ready_at', fresh)
        self.rt.accepted([accepted])
        self.assertEqual(self.rt.state['mobs'][other]['hp'], (38, 112))
        self.assertEqual(len(self.assists()), 1)
        self.assertEqual(entity['combat_skill_ready_at'], ready_at)
        self.assertNotIn('combat_skill_ready_at', fresh)
        f.clock.now += 8
        self.rt.accepted([self.open_cast(44, other)])
        self.assertEqual(self.rt.state['mobs'][other]['hp'], (0, 112))
        self.assertEqual(len(self.assists()), 2)
        self.assertEqual(self.assists()[-1]['actor'], fresh['actor'])

    def test_active_partner_attack_kills_through_the_saved_world_xp_transaction(self):
        f = self.f
        entity = self.spawn_partner()
        target = f.target()
        self.rt.partner_assist_at = f.clock.now + 1
        accepted = self.open_cast(50, target)
        self.rt.accepted([accepted])
        messages = observe_damage_bridge(self, self.rt)
        mob = self.rt.state['mobs'][target]
        point = mob['point_id']
        damage = self.summons.attack_damage(entity, mob, self.summons.combat_stats(entity, mob))
        mob['hp'] = damage, 112
        self.rt.entries[point]['hp'] = mob['hp']
        f.clock.now += PARTNER_ASSIST_SECONDS

        packets = self.rt._poll_partner_engagement(self.rt._sample(), f.clock.now)
        self.assertEqual([world.op(packet) for packet in packets], [0x15f, 0xda3, 0x533])
        self.assertEqual(int.from_bytes(packets[0][16:24], 'big'), entity['actor'])
        expected = [(True, dict(hit, source=str(entity['actor'])))
                    for hit in npc_damage_feedback(packets[0], entity['actor'])]
        self.assertEqual(len(expected), 1)
        self.assertEqual(damage_hits(messages), expected)
        self.assertFalse(self.rt.state['mobs'][target]['alive'])
        self.assertEqual([row['target'] for row in self.store.state.world_experience['pending']], [target])
        f.clock.now += 1
        self.assertEqual(len(self.store.state.world_experience['pending']), 1)
        self.assertEqual(sum(name == 'partner_active_hit' for name, _ in f.events), 1)

    def test_active_partner_attack_waits_for_original_spell_reach(self):
        f = self.f
        proposed = copy.deepcopy(self.store.state)
        proposed.partners['owned']['9'] = partner_state.new_partner()
        proposed.partners['skills']['9'] = list(map(int, catalog.partners()[9]['skills'].split(';')))
        proposed.partners['infight'] = 9
        self.store._commit(proposed)
        target = f.target()
        mob = self.rt.state['mobs'][target]
        x, y, _, layer = mob['wire_position']
        reach = PartnerSummons.attack_profile({'npc_id': int(catalog.partners()[9]['npc_id'])})[1]
        allowed_distance = min(PARTNER_REACH, reach)
        f.terrain.pos = (x + allowed_distance + 1, y, 1000, layer)
        entity = self.spawn_partner()
        generation = mob['generation']
        self.rt.partner_engagement = (entity, target, generation, f.clock.now, f.clock.now + 16)
        before = copy.deepcopy(self.rt.state)
        self.assertEqual(self.rt._poll_partner_engagement(self.rt._sample(), f.clock.now), [])
        self.assertEqual(self.rt.state, before)
        self.assertEqual(self.rt.partner_engagement,
                         (entity, target, generation, f.clock.now + PARTNER_ASSIST_SECONDS,
                          f.clock.now + 16))
        self.assertEqual(entity['hp'][0], entity['hp'][1])

        f.clock.now += 1
        f.terrain.pos = (x - allowed_distance, y, 1000, layer)
        move, = self.summons.poll()
        self.assertEqual(move.kind, 'move')
        self.deliver(move)
        f.clock.now += PARTNER_ASSIST_SECONDS - 1
        packets = self.rt._poll_partner_engagement(self.rt._sample(), f.clock.now)
        self.assertEqual(world.op(packets[0]), 0x15f)
        self.assertLess(self.rt.state['mobs'][target]['hp'][0], before['mobs'][target]['hp'][0])

    def test_active_partner_attack_uses_other_original_action_when_primary_is_out_of_range(self):
        proposed = copy.deepcopy(self.store.state)
        partner_id = 6
        proposed.partners['owned'][str(partner_id)] = partner_state.new_partner()
        proposed.partners['skills'][str(partner_id)] = list(
            map(int, catalog.partners()[partner_id]['skills'].split(';')))
        proposed.partners['infight'] = partner_id
        self.store._commit(proposed)

        target = self.f.target()
        mob = self.rt.state['mobs'][target]
        x, y, _, layer = mob['wire_position']
        mob['hp'] = (10000, 10000)
        self.rt.entries[mob['point_id']]['hp'] = mob['hp']
        self.f.terrain.pos = (x + 700, y, 1000, layer)
        entity = self.spawn_partner()
        self.f.terrain.pos = (x + 400, y, 1000, layer)
        self.rt.partner_engagement = (entity, target, mob['generation'],
                                      self.f.clock.now, self.f.clock.now + 16)
        self.assertEqual(self.summons.attack_profile(entity, 700), (22211601, 10000, 18000))
        self.assertIsNone(self.summons.combat_stats(entity, mob))
        self.assertIsNotNone(self.summons.combat_stats(entity, mob, maximum_range=10000))

        packets = self.rt._poll_partner_engagement(self.rt._sample(), self.f.clock.now)

        attack, = [packet for packet in packets if world.op(packet) == 0x15f]
        self.assertEqual(int.from_bytes(attack[12:16], 'big'), 22211601)
        self.assertLess(self.rt.state['mobs'][target]['hp'][0], mob['hp'][0])
        self.assertEqual(self.rt.partner_engagement[3:],
                         (self.f.clock.now + PARTNER_ASSIST_SECONDS,
                          self.f.clock.now + PARTNER_ENGAGEMENT_SECONDS))

        self.f.clock.now += PARTNER_ASSIST_SECONDS
        self.assertEqual(entity['combat_skill_ready_at'][22211601], self.f.clock.now + 14)
        self.assertEqual(self.summons.attack_profile(entity, 700, now=self.f.clock.now),
                         (20211601, 10000, 18000))
        packets = self.rt._poll_partner_engagement(self.rt._sample(), self.f.clock.now)
        attack, = [packet for packet in packets if world.op(packet) == 0x15f]
        self.assertEqual(int.from_bytes(attack[12:16], 'big'), 20211601)
        self.assertEqual(entity['combat_skill_ready_at'][20211601], self.f.clock.now + 18)
        self.assertEqual(entity['combat_skill_ready_at'][22211601], self.f.clock.now + 14)

    def test_active_kill_save_failure_does_not_publish_damage_or_cooldown(self):
        entity = self.spawn_partner()
        target = self.f.target()
        self.rt.partner_assist_at = self.f.clock.now + 1
        self.rt.accepted([self.open_cast(51, target)])
        messages = observe_damage_bridge(self, self.rt)
        mob = self.rt.state['mobs'][target]
        point = mob['point_id']
        damage = self.summons.attack_damage(entity, mob, self.summons.combat_stats(entity, mob))
        mob['hp'] = damage, 112
        self.rt.entries[point]['hp'] = mob['hp']
        before = copy.deepcopy(self.rt.state)
        saved = self.store.path.read_bytes()
        self.f.clock.now += PARTNER_ASSIST_SECONDS
        with patch('native_purchase_store.os.replace', side_effect=OSError('test save failure')):
            self.assertEqual(self.rt._poll_partner_engagement(self.rt._sample(), self.f.clock.now), [])
        self.assertEqual(self.rt.state, before)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.rt.partner_assist_at, 101)
        self.assertEqual([event for event in self.f.events if event[0] == 'partner_active_hit'], [])
        self.assertEqual(damage_hits(messages), [])

    def test_partner_death_is_sent_before_leave_and_recovery_spawn(self):
        entity = self.spawn_partner()
        target = self.f.target()
        self.rt.partner_assist_at = self.f.clock.now + 1
        attrs = self.rt.state['mobs'][target]['original_definition']['attributes']
        attrs['nWAIGONG_DEF'] = '2000'
        attrs['nNEIGONG_DEF'] = '2000'
        attrs['nWAIGONG_ATK_MIN'] = '1000000000'
        attrs['nWAIGONG_ATK_MAX'] = '1000000000'
        self.rt.accepted([self.open_cast(52, target)])
        mob = self.rt.state['mobs'][target]
        entity['hp'] = (1, entity['hp'][1])
        self.f.clock.now += PARTNER_ASSIST_SECONDS
        packets = self.rt._poll_partner_engagement(self.rt._sample(), self.f.clock.now)
        self.assertEqual([world.op(packet) for packet in packets], [0x15f, 0xda3, 0xda3, 0x533])
        self.assertIsNone(self.summons.entity)
        leave, = self.summons.poll()
        self.assertEqual(leave.kind, 'leave')
        self.assertEqual(world.op(self.deliver(leave)), 0x597)
        listed, = self.summons.poll()
        self.assertEqual(listed.kind, 'list')
        self.deliver(listed)
        self.f.clock.now += 29
        self.assertEqual(self.summons.poll(), [])
        self.f.clock.now += 1
        spawn, = self.summons.poll()
        self.assertEqual(spawn.kind, 'spawn')
        self.assertNotEqual(spawn.entity['actor'], entity['actor'])


class PartnerAssistSessionTests(unittest.TestCase):
    tearDown = session_fixture.fixtures.CareerSessionTests.tearDown
    fresh = session_fixture.WorldSessionTests.fresh
    login = session_fixture.fixtures.CareerSessionTests.login
    select = session_fixture.fixtures.CareerSessionTests.select
    enter_world = session_fixture.WorldSessionTests.enter_world
    combat_clock = session_fixture.WorldSessionTests.combat_clock

    def setUp(self):
        self.terrain = world.Terrain()
        session_fixture.fixtures.CareerSessionTests.setUp(self)

    def test_entry_skill_assists_selected_monster_in_real_coordinator(self):
        role, _, _ = self.enter_world()
        clock, runtime, _ = self.combat_clock()
        session = self.session
        proposed = copy.deepcopy(runtime.store.state)
        proposed.partners['owned']['1'] = partner_state.new_partner()
        proposed.partners['skills']['1'] = list(map(int, catalog.partners()[1]['skills'].split(';')))
        proposed.partners['infight'] = 1
        runtime.store._commit(proposed)
        sender, receiver = socket.socketpair()
        with sender, receiver:
            session.bind_connection(sender)
            spawn, = session.partner_summons.poll()
            self.assertTrue(session.send_owned_response(sender, spawn))
            for i in (2, 3, 7, 8):
                session.profile['fight'][i] = 10
            target = next(a for a, m in runtime.state['mobs'].items() if m['point_id'] == '888')
            messages = observe_damage_bridge(self, runtime)
            raw = world.request(SPELL, 610, target, actor=role['actor_id'])
            opening = session.handle_request(0x172, raw)
            self.assertTrue(any(world.op(packet) == 0x15f for packet in opening))
            self.assertTrue(runtime.state['mobs'][target]['alive'])
            clock.now += 1
            packets = session.poll_replies()
            self.assertEqual(sum(world.op(packet) == 0x533 for packet in packets), 1)
            self.assertFalse(runtime.state['mobs'][target]['alive'])
            [assist] = [data for kind, data in self.events if kind == ('partner_assist_hit',)]
            self.assertEqual((assist['target'], assist['damage'], assist['hp']), (target, 38, (0, 112)))
            self.assertEqual(session.handle_request(0x172, raw), [])
            sources = (role['actor_id'], assist['actor'])
            expected = [(True, hit if source == sources[0] else dict(hit, source=str(source)))
                        for packet in packets for source in sources for hit in npc_damage_feedback(packet, source)
                        if hit['target'] == str(target)]
            self.assertEqual(len(expected), 2)
            self.assertEqual(damage_hits(messages), expected)

    def test_active_partner_strike_runs_through_real_session_poll(self):
        role, _, _ = self.enter_world()
        clock, runtime, _ = self.combat_clock()
        session = self.session
        proposed = copy.deepcopy(runtime.store.state)
        proposed.partners['owned']['1'] = partner_state.new_partner()
        proposed.partners['skills']['1'] = list(map(int, catalog.partners()[1]['skills'].split(';')))
        proposed.partners['infight'] = 1
        runtime.store._commit(proposed)
        sender, receiver = socket.socketpair()
        with sender, receiver:
            session.bind_connection(sender)
            spawn, = session.partner_summons.poll()
            self.assertTrue(session.send_owned_response(sender, spawn))
            partner = session.partner_summons.entity
            runtime.partner_assist_at = clock.now + 2
            for i in (2, 3, 7, 8):
                session.profile['fight'][i] = 10
            target = next(a for a, m in runtime.state['mobs'].items() if m['point_id'] == '888')
            before = runtime.state['mobs'][target]['hp'][0]
            raw = world.request(SPELL, 611, target, actor=role['actor_id'])
            opening = session.handle_request(0x172, raw)
            self.assertTrue(any(world.op(packet) == 0x15f for packet in opening))
            clock.now += 1
            session.poll_replies()
            self.assertGreater(runtime.state['mobs'][target]['hp'][0], 0)
            self.assertIsNotNone(runtime.partner_engagement)
            clock.now += PARTNER_ASSIST_SECONDS
            packets = session.poll_replies()
            active = [packet for packet in packets
                      if world.op(packet) == 0x15f
                      and int.from_bytes(packet[16:24], 'big') == partner['actor']]
            self.assertTrue(active)
            self.assertLess(runtime.state['mobs'][target]['hp'][0], before)

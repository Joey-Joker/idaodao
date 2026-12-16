"""伙伴选招与协攻：仅使用临时存档的离线回归。"""
import copy
import unittest
from unittest.mock import patch

from static.companions import test_partner_world_assist as fixture
from native_world_mob_runtime import PARTNER_ASSIST_SECONDS


class PartnerOfficialAIRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.PartnerWorldAssistTests.setUpClass()

    def setUp(self):
        fixture.PartnerWorldAssistTests.setUp(self)
        damage = patch.object(self.summons, 'attack_damage', return_value=10)
        damage.start()
        self.addCleanup(damage.stop)

    deliver = fixture.PartnerWorldAssistTests.deliver
    spawn_partner = fixture.PartnerWorldAssistTests.spawn_partner
    open_cast = fixture.PartnerWorldAssistTests.open_cast
    assists = fixture.PartnerWorldAssistTests.assists

    def ready(self, npc_id=20211001):
        entity = self.spawn_partner()
        entity['npc_id'] = npc_id
        target = self.f.target()
        mob = self.rt.state['mobs'][target]
        mob['hp'] = (112, 112)
        self.rt.entries[mob['point_id']]['hp'] = mob['hp']
        now = self.f.clock.now
        self.rt.partner_engagement = (entity, target, mob['generation'], now, now + 16)
        return entity, target

    def profiles(self, entity, *rows):
        return patch('native_partner_summons._attack_profiles', return_value={
            str(entity['npc_id']): (tuple(rows), (), ())})

    def attacks(self, packets):
        return [int.from_bytes(p[12:16], 'big') for p in packets if fixture.world.op(p) == 0x15f]

    def tick(self):
        return self.rt._poll_partner_engagement(self.rt._sample(), self.f.clock.now)

    def test_per_skill_cooldown_replaces_repeat_every_four_seconds(self):
        entity, target = self.ready()
        with self.profiles(entity, (23, 22211103, 0, 900, 60000)):
            self.assertEqual(self.attacks(self.tick()), [22211103])
            hp = self.rt.state['mobs'][target]['hp']
            self.f.clock.now += PARTNER_ASSIST_SECONDS
            self.assertEqual(self.tick(), [])
            self.assertEqual(self.rt.state['mobs'][target]['hp'], hp)

    def test_cooling_skill_falls_through_to_ready_lower_priority_skill(self):
        entity, _ = self.ready()
        with self.profiles(entity, (23, 22211103, 0, 900, 10000),
                           (20, 22211101, 0, 1500, 8000)):
            self.assertEqual(self.attacks(self.tick()), [22211103])
            self.f.clock.now += PARTNER_ASSIST_SECONDS
            self.assertEqual(self.attacks(self.tick()), [22211101])

    def test_priority_compares_direct_and_composite_damage_candidates(self):
        entity, _ = self.ready(20211004)
        self.assertEqual(self.attacks(self.tick()), [22211404])

    def test_cast_assist_rejects_skill_outside_its_own_range(self):
        entity, target = self.ready(20211009)
        mob = self.rt.state['mobs'][target]
        x, y, z, layer = mob['wire_position']
        entity['position'] = (x - 500, y, z, layer)
        self.rt.accepted([self.open_cast(701, target)])
        self.assertEqual(self.assists(), [])
        self.assertEqual(self.rt.state['mobs'][target]['hp'], (75, 112))

    def test_cast_assist_uses_skill_reach_above_old_shared_six_hundred(self):
        entity, target = self.ready()
        x, y, z, layer = self.rt.state['mobs'][target]['wire_position']
        entity['position'] = (x - 800, y, z, layer)
        with self.profiles(entity, (23, 22211103, 0, 900, 10000)):
            self.rt.accepted([self.open_cast(705, target)])
        self.assertEqual(len(self.assists()), 1)
        self.assertEqual(self.rt.state['mobs'][target]['hp'], (65, 112))

    def test_cast_assist_checks_original_skill_minimum_distance(self):
        entity, target = self.ready()
        with self.profiles(entity, (20, 22211101, 500, 1500, 8000)):
            self.rt.accepted([self.open_cast(706, target)])
        self.assertEqual(self.assists(), [])
        self.assertEqual(self.rt.state['mobs'][target]['hp'], (75, 112))

    def test_cast_and_active_attack_share_per_skill_cooldown(self):
        entity, target = self.ready()
        with self.profiles(entity, (23, 22211103, 0, 900, 10000)):
            self.rt.accepted([self.open_cast(702, target)])
            self.assertEqual(len(self.assists()), 1)
            self.f.clock.now += PARTNER_ASSIST_SECONDS
            self.assertEqual(self.tick(), [])

    def test_active_attack_and_cast_share_per_skill_cooldown(self):
        entity, target = self.ready()
        with self.profiles(entity, (23, 22211103, 0, 900, 10000)):
            self.assertEqual(self.attacks(self.tick()), [22211103])
            self.f.clock.now += PARTNER_ASSIST_SECONDS
            self.rt.accepted([self.open_cast(703, target)])
            self.assertEqual(self.assists(), [])

    def test_failed_kill_can_retry_without_consuming_skill_cooldown(self):
        entity, target = self.ready()
        mob = self.rt.state['mobs'][target]
        damage = self.summons.attack_damage(entity, mob, self.summons.combat_stats(entity, mob))
        mob['hp'] = (damage, 112)
        self.rt.entries[mob['point_id']]['hp'] = mob['hp']
        saved = self.store.path.read_bytes()
        before = copy.deepcopy(self.rt.state)
        with self.profiles(entity, (23, 22211103, 0, 900, 60000)):
            with patch('native_purchase_store.os.replace', side_effect=OSError('AI test save failure')):
                self.assertEqual(self.tick(), [])
            self.assertEqual(self.rt.state, before)
            self.assertEqual(self.store.path.read_bytes(), saved)
            self.assertEqual(entity.get('combat_skill_ready_at', {}), {})
            self.assertEqual(self.rt.partner_assist_at, 0)
            self.f.clock.now += 1
            self.assertEqual(self.attacks(self.tick()), [22211103])
            self.assertEqual(entity['combat_skill_ready_at'][22211103], self.f.clock.now + 60)

    def test_zero_damage_does_not_extend_engagement_or_consume_cooldown(self):
        entity, _ = self.ready()
        expires = self.rt.partner_engagement[4]
        self.f.clock.now += PARTNER_ASSIST_SECONDS
        with patch.object(self.summons, 'attack_damage', return_value=0):
            self.assertEqual(self.tick(), [])
        self.assertEqual(self.rt.partner_engagement[4], expires)
        self.assertEqual(entity.get('combat_skill_ready_at', {}), {})
        self.assertEqual(self.rt.partner_assist_at, 0)

    def test_all_skills_cooling_does_not_renew_engagement_deadline(self):
        entity, _ = self.ready()
        with self.profiles(entity, (23, 22211103, 0, 900, 60000)):
            self.tick()
            expires = self.rt.partner_engagement[4]
            ready_at = dict(entity['combat_skill_ready_at'])
            self.f.clock.now += PARTNER_ASSIST_SECONDS
            self.assertEqual(self.tick(), [])
            self.assertEqual(self.rt.partner_engagement[4], expires)
            self.f.clock.now = expires
            self.assertEqual(self.tick(), [])
            self.assertIsNone(self.rt.partner_engagement)
            self.assertEqual(entity['combat_skill_ready_at'], ready_at)

    def test_failed_cast_assist_kill_can_retry_without_consuming_skill_cooldown(self):
        entity, target = self.ready()
        mob = self.rt.state['mobs'][target]
        mob['hp'] = (47, 112)
        self.rt.entries[mob['point_id']]['hp'] = mob['hp']
        saved = self.store.path.read_bytes()
        before = copy.deepcopy(self.rt.state)
        with self.profiles(entity, (23, 22211103, 0, 900, 60000)):
            accepted = self.open_cast(707, target)
            with patch('native_purchase_store.os.replace', side_effect=OSError('AI assist save failure')):
                with self.assertRaises(OSError):
                    self.rt.accepted([accepted])
            self.assertEqual(self.rt.state, before)
            self.assertEqual(self.store.path.read_bytes(), saved)
            self.assertEqual(entity.get('combat_skill_ready_at', {}), {})
            self.assertEqual(self.assists(), [])
            self.f.clock.now += 1
            self.rt.accepted([self.open_cast(707, target)])
            self.assertEqual(len(self.assists()), 1)
            self.assertEqual(entity['combat_skill_ready_at'][22211103], self.f.clock.now + 60)

    def test_duplicate_cast_does_not_move_cooldown_or_apply_assist_again(self):
        entity, target = self.ready()
        with self.profiles(entity, (23, 22211103, 0, 900, 10000)):
            accepted = self.open_cast(704, target)
            self.rt.accepted([accepted])
            ready_at = dict(entity['combat_skill_ready_at'])
            hp = self.rt.state['mobs'][target]['hp']
            self.f.clock.now += 1
            self.rt.accepted([accepted])
            self.assertEqual(entity['combat_skill_ready_at'], ready_at)
            self.assertEqual(self.rt.state['mobs'][target]['hp'], hp)
            self.assertEqual(len(self.assists()), 1)

    def test_old_deployment_cooldown_does_not_reach_new_entity(self):
        entity, target = self.ready()
        with self.profiles(entity, (23, 22211103, 0, 900, 60000)):
            self.tick()
            self.assertIn(22211103, entity['combat_skill_ready_at'])
            self.f.c.partners.set_infight(0)
            self.f.c.partners.set_infight(1)
            for packet in self.summons.poll():
                self.deliver(packet)
            for packet in self.summons.poll():
                self.deliver(packet)
            fresh = self.summons.entity
            self.assertIsNot(fresh, entity)
            self.assertNotIn('combat_skill_ready_at', fresh)
            fresh['npc_id'] = entity['npc_id']
            self.f.clock.now += PARTNER_ASSIST_SECONDS
            mob = self.rt.state['mobs'][target]
            self.rt.partner_engagement = (fresh, target, mob['generation'],
                                          self.f.clock.now, self.f.clock.now + 16)
            self.assertEqual(self.attacks(self.tick()), [22211103])


class PartnerOfficialAISelectionTests(unittest.TestCase):
    def setUp(self):
        import native_partner_combat_ai as ai
        self.ai = ai
        self.entity = {'npc_id': 20211001}
        source = patch('native_partner_summons._attack_profiles', return_value={
            '20211001': (((23, 22211103, 500, 900, 10000),
                         (20, 22211101, 0, 1500, 8000)), (), ())})
        source.start()
        self.addCleanup(source.stop)

    def test_minimum_and_maximum_distance_are_inclusive(self):
        for distance, expected in ((499, 22211101), (500, 22211103),
                                   (900, 22211103), (901, 22211101)):
            with self.subTest(distance=distance):
                self.assertEqual(self.ai.select_attack(self.entity, distance, 100)[0], expected)
        self.assertIsNone(self.ai.select_attack(self.entity, 1501, 100))

    def test_selection_is_pure_until_committed(self):
        before = copy.deepcopy(self.entity)
        for _ in range(2):
            self.assertEqual(self.ai.select_attack(self.entity, 600, 100)[0], 22211103)
        self.assertEqual(self.entity, before)

    def test_cooldown_uses_milliseconds_and_exact_ready_boundary(self):
        profile = self.ai.select_attack(self.entity, 600, 100)
        self.ai.commit_attack(self.entity, profile, 100)
        self.assertEqual(self.entity['combat_skill_ready_at'], {22211103: 110})
        self.assertEqual(self.ai.select_attack(self.entity, 600, 109.999)[0], 22211101)
        self.assertEqual(self.ai.select_attack(self.entity, 600, 110)[0], 22211103)

    def test_all_skills_cooling_returns_no_attack_without_mutating_timers(self):
        self.entity['combat_skill_ready_at'] = {22211103: 110, 22211101: 108}
        before = copy.deepcopy(self.entity)
        self.assertIsNone(self.ai.select_attack(self.entity, 600, 107))
        self.assertEqual(self.entity, before)

    def test_entities_do_not_share_skill_cooldown(self):
        profile = self.ai.select_attack(self.entity, 600, 100)
        self.ai.commit_attack(self.entity, profile, 100)
        self.assertEqual(self.ai.select_attack({'npc_id': 20211001}, 600, 101)[0], 22211103)

    def test_zero_cooldown_stays_available_to_runtime_throttle(self):
        self.ai.commit_attack(self.entity, (22211103, 900, 0), 100)
        self.assertEqual(self.ai.select_attack(self.entity, 600, 100)[0], 22211103)

    def test_no_resource_profile_has_no_fabricated_default_attack(self):
        self.assertIsNone(self.ai.select_attack({'npc_id': 0}, 600, 100))

    def test_no_distance_metadata_query_does_not_hide_cooling_capability(self):
        self.entity['combat_skill_ready_at'] = {22211103: 110, 22211101: 108}
        self.assertEqual(self.ai.select_attack(self.entity, None, 100), (22211103, 900, 10000))

    def test_behavior_only_without_confirmed_damage_is_not_a_damage_candidate(self):
        with patch('native_partner_summons._attack_profiles', return_value={
                '20211001': ((), ((99, 22211104, 0, 650, 4500),), ())}):
            self.assertIsNone(self.ai.select_attack(self.entity, 600, 100))


if __name__ == '__main__':
    unittest.main()

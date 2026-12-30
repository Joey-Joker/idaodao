"""蝙蝠七杀的实际施法、原速度包和同事务失败边界。"""
from pathlib import Path
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_wudu_parasite_production as fixture
from static.skill_semantics.audit_description_forms import pump
from native_bianfu_effects import QISHA_SPEED_BUFF
from native_wudu_bianfu import ENTRY, QISHA, WUQU
from native_career_speed_owner import KEY, decode
from native_roles import Roles


class BianfuSpeedProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.ParasiteProductionTests.setUpClass()
        cls.profiles = fixture.ParasiteProductionTests.profiles

    def ready(self, variant=QISHA):
        f, e = fixture.ParasiteProductionTests.fixture(self, variant)
        f.c.role = dict(actor_id=e.actor, career=5)
        f.c.roles = Roles(fixture.audit.CORE/'player_speed_candidate.dat',
                          Path(f.f.tmp.name)/'roles.json', f.emit,
                          lambda *a: None, lambda *a: True, lambda *a: [])
        f.effect.powers[9] = (200, 1000)  # 不触发满蜃气煞气的另一份加速。
        return f, e

    def speeds(self, packets):
        return [decode(p) for p in packets
                if len(p) == 32 and int.from_bytes(p[4:8], 'big') == 0xda3 and p[22] == 11]

    def test_actual_qisha_publishes_walk_bonus_once_and_cancel_preserves_it_until_expiry(self):
        f, e = self.ready()
        base = self.speeds(f.c.roles.scene_packets)[0]
        packets = f.route(ENTRY, 6501)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertEqual([(p['walk'], p['back']) for p in self.speeds(packets)],
                         [(round(base['walk']*1.5), base['back'])])
        self.assertEqual(f.route(ENTRY, 6501), [])
        pump(f, .2)
        until = e.state['status']['bianfu_native_speed']['until']
        packets = f.route(ENTRY, 6502)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertFalse(self.speeds(packets))
        self.assertEqual(e.state['status'][KEY]['effective'],
                         (round(base['walk']*1.5), base['back']))
        f.clock.now = until
        packets = e.poll()
        self.assertEqual([(p['walk'], p['back']) for p in self.speeds(packets)],
                         [(base['walk'], base['back'])])
        self.assertNotIn(str(QISHA_SPEED_BUFF), e.state.get('buffs', {}).get(str(e.actor), {}))
        f.clock.advance(.1)
        self.assertFalse(self.speeds(e.poll()))

    def test_failed_actual_qisha_store_emits_no_speed_and_same_flow_retries_once(self):
        f, e = self.ready()
        before = copy.deepcopy((e.state, e.serial, e.bianfu_controller.state, f.effect.powers))
        disk = f.store.path.read_bytes()
        with patch.object(f.store, '_commit', side_effect=OSError('qisha speed Store')):
            packets = f.route(ENTRY, 6511)
        self.assertFalse(e.last_result['accepted'])
        self.assertFalse(self.speeds(packets))
        self.assertEqual((e.state, e.serial, e.bianfu_controller.state, f.effect.powers), before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        packets = f.route(ENTRY, 6511)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertEqual(len(self.speeds(packets)), 1)
        self.assertEqual(f.route(ENTRY, 6511), [])

    def test_speed_expiry_boundary_and_failed_restore_retry_through_real_entry_poll(self):
        f, e = self.ready()
        base = self.speeds(f.c.roles.scene_packets)[0]
        f.route(ENTRY, 6531)
        pump(f, .2)
        until = e.state['status']['bianfu_native_speed']['until']
        f.route(ENTRY, 6532)  # Canceling the shield leaves Qisha speed alive.
        f.clock.now = until - .001
        self.assertFalse(self.speeds(e.poll()))
        self.assertIn('bianfu_native_speed', e.state['status'])

        before = copy.deepcopy((e.state, e.serial, e.bianfu_controller.state,
                                f.store.state, f.effect.powers))
        disk = f.store.path.read_bytes()
        f.clock.now = until
        with patch.object(f.store, '_commit', side_effect=OSError('qisha speed expiry Store')):
            self.assertFalse(self.speeds(e.poll()))
        self.assertEqual((e.state, e.serial, e.bianfu_controller.state,
                          f.store.state, f.effect.powers), before)
        self.assertEqual(f.store.path.read_bytes(), disk)

        packets = e.poll()
        self.assertEqual([(p['walk'], p['back']) for p in self.speeds(packets)],
                         [(base['walk'], base['back'])])
        self.assertNotIn('bianfu_native_speed', e.state['status'])
        self.assertNotIn(str(QISHA_SPEED_BUFF), e.state.get('buffs', {}).get(str(e.actor), {}))
        self.assertFalse(self.speeds(e.poll()))

    def test_knack_switch_restores_actual_scene_speed_and_removes_qisha_buff(self):
        f, e = self.ready()
        base = self.speeds(f.c.roles.scene_packets)[0]
        f.route(ENTRY, 6541)
        pump(f, .2)
        self.assertEqual(e.state['status']['career_speed_projection']['effective'],
                         (round(base['walk'] * 1.5), base['back']))
        from native_knack_effects import expand_groups
        profile = copy.deepcopy(f.c.profile)
        old = set(expand_groups(profile.get('_knack_deco_groups', ())))
        groups = [WUQU]
        profile['_knack_deco_groups'] = groups
        profile['deco_ids'] = sorted((set(profile.get('deco_ids', ())) - old)
                                     | set(expand_groups(groups)))
        f.c.profile = profile
        f.skills.update_profile(profile)
        packets = e.poll()
        self.assertEqual([(p['walk'], p['back']) for p in self.speeds(packets)],
                         [(base['walk'], base['back'])])
        self.assertNotIn(str(QISHA_SPEED_BUFF), e.state.get('buffs', {}).get(str(e.actor), {}))
        self.assertNotIn('career_speed_projection', e.state['status'])

    def die(self, f):
        draft = copy.deepcopy(f.store.state)
        draft.powers[0] = (0, draft.powers[0][1])
        f.store._commit(draft)
        f.effect.powers[0] = draft.powers[0]

    def test_death_restores_cached_speed_without_healing_or_returning_resources(self):
        for cancel in (False, True):
            with self.subTest(cancel=cancel):
                f, e = self.ready()
                base = self.speeds(f.c.roles.scene_packets)[0]
                f.route(ENTRY, 6551)
                self.assertTrue(e.last_result['accepted'], e.last_result)
                pump(f, .2)
                if cancel:
                    f.route(ENTRY, 6552)
                    self.assertTrue(e.last_result['accepted'], e.last_result)
                self.die(f)
                powers = copy.deepcopy(f.effect.powers)
                with patch.object(f.store, '_commit', wraps=f.store._commit) as saves:
                    packets = e.poll()
                self.assertEqual(saves.call_count, 1)
                self.assertEqual([(p['walk'], p['back']) for p in self.speeds(packets)],
                                 [(base['walk'], base['back'])])
                self.assertEqual(f.effect.powers, powers)
                self.assertEqual(f.store.state.powers[0][0], 0)
                self.assertNotIn('bianfu_native_speed', e.state['status'])
                self.assertNotIn(KEY, e.state['status'])
                self.assertNotIn(str(QISHA_SPEED_BUFF), e.state.get('buffs', {}).get(str(e.actor), {}))
                self.assertFalse(e.bianfu_controller.state.instance)
                self.assertFalse(self.speeds(e.poll()))

    def test_death_store_failure_preserves_owned_speed_until_successful_retry(self):
        f, e = self.ready()
        base = self.speeds(f.c.roles.scene_packets)[0]
        f.route(ENTRY, 6561)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        pump(f, .2)
        self.die(f)
        before = copy.deepcopy((e.state, e.serial, e.bianfu_controller.state,
                                f.store.state, f.effect.powers))
        disk = f.store.path.read_bytes()
        with patch.object(f.store, '_commit', side_effect=OSError('qisha death Store')) as saves:
            self.assertFalse(self.speeds(e.poll()))
        self.assertEqual(saves.call_count, 1)
        self.assertEqual((e.state, e.serial, e.bianfu_controller.state,
                          f.store.state, f.effect.powers), before)
        self.assertEqual(f.store.path.read_bytes(), disk)
        packets = e.poll()
        self.assertEqual([(p['walk'], p['back']) for p in self.speeds(packets)],
                         [(base['walk'], base['back'])])
        self.assertEqual(f.effect.powers, before[-1])
        self.assertNotIn('bianfu_native_speed', e.state['status'])
        self.assertNotIn(KEY, e.state['status'])
        self.assertFalse(self.speeds(e.poll()))

    def test_non_qisha_variant_has_no_speed_bonus(self):
        f, e = self.ready(WUQU)
        packets = f.route(ENTRY, 6521)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertFalse(self.speeds(packets))
        self.assertNotIn('bianfu_native_speed', e.state['status'])


if __name__ == '__main__':
    unittest.main()

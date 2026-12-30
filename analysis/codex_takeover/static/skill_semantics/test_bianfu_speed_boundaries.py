"""蝙蝠七杀与真实煞气、普通施法、移动和换场的速度边界。"""
import copy
import struct
import unittest
from pathlib import Path

from static.skill_semantics import test_bianfu_speed_projection as fixture
from static.skill_semantics import test_wudu_parasite_production as parasite_fixture
from native_bianfu_effects import QISHA_SPEED_BUFF
from native_career_speed_owner import KEY
from native_wudu_bianfu import ENTRY, QISHA
from native_roles import Roles


class BianfuSpeedBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.BianfuSpeedProjectionTests.setUpClass()
        cls.profiles = fixture.BianfuSpeedProjectionTests.profiles

    def ready(self, extra_groups=()):
        f, e = parasite_fixture.ParasiteProductionTests.fixture(self, QISHA)
        if extra_groups:
            from native_knack_effects import expand_groups
            from native_career_enhancements import enhance_profile
            profile = copy.deepcopy(f.c.profile)
            groups = [QISHA, *extra_groups]
            old = set(expand_groups(profile.get('_knack_deco_groups', ())))
            profile['_knack_deco_groups'] = groups
            profile['deco_ids'] = sorted((set(profile.get('deco_ids', ())) - old)
                                         | set(expand_groups(groups)))
            profile = enhance_profile(profile)
            f.c.profile = profile
            f.skills.update_profile(profile)
        f.c.role = dict(actor_id=e.actor, career=5)
        f.c.roles = Roles(parasite_fixture.audit.CORE/'player_speed_candidate.dat',
                          Path(f.f.tmp.name)/'roles.json', f.emit,
                          lambda *a: None, lambda *a: True, lambda *a: [])
        maximum = f.effect.powers[9][1]
        f.effect.powers[9] = (maximum, maximum)
        base = self.speeds(f.c.roles.scene_packets)[0]
        f.route(17100001, 6599)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        f.drain()
        self.assertTrue(f.r.boss['aggro'])
        f.clock.advance(1.1)
        e.poll()
        self.assertEqual(e.state['status']['career_effect_leases'][
            f'{e.actor}:17131101:conditional:171087']['modifiers']['speed_multiplier'], 1.2)
        packets = f.route(ENTRY, 6601)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertEqual(len(self.speeds(packets)), 1)
        f.drain()
        return f, e, base, e.state['status']['bianfu_native_speed']['until']

    def speeds(self, packets):
        return fixture.BianfuSpeedProjectionTests.speeds(self, packets)

    def shaqi(self, f, e):
        packets = e.poll()
        leases = e.state['status']['career_effect_leases']
        owned = {key: copy.deepcopy(row) for key, row in leases.items()
                 if row['source'] == 17131101 and row['target'] == e.actor}
        self.assertEqual(len(owned), 1)
        self.assertTrue(all(row['until'] > f.clock.now for row in owned.values()))
        return packets, owned

    def test_qisha_expiry_keeps_real_full_mirage_shaqi_speed_and_back_contribution(self):
        f, e, base, until = self.ready()
        f.clock.now = until - .1
        packets, leases = self.shaqi(f, e)
        combined = (round(base['walk'] * 1.2 * 1.5), round(base['back'] * 1.2))
        self.assertEqual(e.state['status'][KEY]['effective'], combined)
        self.assertFalse(self.speeds(packets))
        f.clock.now = until
        packets = e.poll()
        shaqi = (round(base['walk'] * 1.2), round(base['back'] * 1.2))
        self.assertEqual([(p['walk'], p['back']) for p in self.speeds(packets)], [shaqi])
        self.assertEqual(e.state['status'][KEY]['effective'], shaqi)
        self.assertNotIn('bianfu_native_speed', e.state['status'])
        self.assertNotIn(str(QISHA_SPEED_BUFF), e.state['buffs'].get(str(e.actor), {}))
        for key, row in leases.items():
            self.assertEqual(e.state['status']['career_effect_leases'][key], row)

    def test_shaqi_condition_loss_keeps_qisha_walk_bonus_and_restores_only_back(self):
        f, e, base, until = self.ready()
        maximum = f.effect.powers[9][1]
        f.effect.powers[9] = (maximum - 1, maximum)
        f.clock.now = until - 1.1
        packets = e.poll()
        qisha = (round(base['walk'] * 1.5), base['back'])
        self.assertEqual([(p['walk'], p['back']) for p in self.speeds(packets)], [qisha])
        self.assertEqual(e.state['status'][KEY]['effective'], qisha)
        self.assertIn('bianfu_native_speed', e.state['status'])
        self.assertIn(str(QISHA_SPEED_BUFF), e.state['buffs'][str(e.actor)])

    def test_scene_reset_does_not_send_old_speed_to_new_scene(self):
        f, e, _, _ = self.ready()
        f.c.npcs.scene = 'b' * 32
        e.reset()
        packets = e.poll()
        self.assertFalse(self.speeds(packets))
        self.assertNotIn('bianfu_native_speed', (e.state or {}).get('status', {}))
        self.assertNotIn(KEY, (e.state or {}).get('status', {}))

    def test_qisha_expiry_restores_speed_while_real_basic_pending_and_moving(self):
        f, e, base, until = self.ready((19001300,))
        maximum = f.effect.powers[9][1]
        f.effect.powers[9] = (maximum - 1, maximum)
        f.clock.now = until - .1
        e.poll()
        f.route(17105001, 6604)
        self.assertTrue(e.last_result['accepted'], e.last_result)
        self.assertIsNotNone(e.pending)
        e.poll()
        self.assertEqual(e.state['status']['bianfu_native_speed']['until'], until)
        self.assertEqual(e.state['status'][KEY]['effective'],
                         (round(base['walk'] * 1.5), base['back']))
        pending = copy.deepcopy(e.pending)
        self.assertGreater(pending['next_at'], until)
        x, y, z, layer = f.movement.position
        points = [(x, y, z, layer), (x + 100, y, z, layer)]
        body = struct.pack('>i', len(points))
        body += b''.join(struct.pack('>iiiB', *point) for point in points)
        body += struct.pack('>IBfIiB', 1, 1, 0., base['walk'], 0, 0)
        raw = struct.pack('>IIQQI', 28 + len(body), 0x4, 6605, e.actor, 0x4) + body
        self.assertTrue(f.movement.observe(0x4, raw))
        self.assertTrue(f.movement.moving)
        f.clock.now = until
        packets = e.poll()
        self.assertEqual([(p['walk'], p['back']) for p in self.speeds(packets)],
                         [(base['walk'], base['back'])])
        self.assertEqual(e.pending, pending)
        self.assertTrue(f.movement.moving)
        self.assertNotIn('bianfu_native_speed', e.state['status'])


if __name__ == '__main__':
    unittest.main()

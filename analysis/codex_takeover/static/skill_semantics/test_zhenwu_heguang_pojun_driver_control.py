"""和光破军剑气替换连斩后，不继承普通连斩首斩击倒。"""
import unittest

from native_player_combat_skills import DRIVER
from static.skill_semantics.test_zhenwu_heguang_pojun_driver_area import HeguangPojunDriverAreaTests


class HeguangPojunDriverControlTests(unittest.TestCase):
    def check_first_wave(self, empowered):
        f = HeguangPojunDriverAreaTests()
        self.addCleanup(f.doCleanups)
        f.prepare(empowered=empowered)
        f.wait_for(lambda: len(f.jobs(1)) == 2 and all(job.status == 'settled' for job in f.jobs(1)))
        x = f.x
        for job in f.jobs(1):
            self.assertTrue(job.target_committed and job.ack.accepted and job.ack.value['hit'])
            self.assertGreater(job.ack.value['plan']['damage'], 0)
        self.assertEqual(x.a.state()['powers'][10], (1, 3))
        for owner in (x.b, f.extra[0]):
            with self.subTest(player=owner.e.actor):
                controls = owner.state()['entry']['status'].get('player_control_layers', {})
                self.assertFalse(any(row['source'] == DRIVER and row['control'] == 'knockdown'
                                     for row in controls.values()), '破军剑气错误继承普通连斩首斩击倒')
        source = x.a.state()
        for actor in f.npc_inside:
            with self.subTest(npc=actor):
                self.assertLess(source['mobs']['mobs'][actor]['hp'][0], f.driver_npc_hp_before[actor])
                row = source['entry']['status'].get('career_controls', {}).get(str(actor))
                self.assertFalse(row and row['source'] == DRIVER and row['control'] == 'knockdown',
                                 '破军剑气错误继承普通连斩首斩击倒')

    def test_ordinary_pojun_sword_does_not_apply_old_slash_knockdown(self):
        self.check_first_wave(False)

    def test_empowered_pojun_swords_do_not_apply_old_slash_knockdown(self):
        self.check_first_wave(True)


if __name__ == '__main__':
    unittest.main()

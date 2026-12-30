"""燕回诀要通过实际玩家控制来源核对减调息及剑意保留。"""
import copy
import unittest
from unittest.mock import patch

from native_skill_cooldowns import binding
from native_taibai_mechanics import YANHUI
from static.skill_semantics import test_player_combat_taibai_yanhui as fixture
from static.skill_semantics.player_daosheng_20261117.test_boundaries import select_knack


class YanhuiPlayerKnackTests(unittest.TestCase):
    setUp = fixture.YanhuiPlayerTests.setUp
    live = fixture.YanhuiPlayerTests.live
    heguang = fixture.YanhuiPlayerTests.heguang
    suppress = fixture.YanhuiPlayerTests.suppress
    cast = fixture.YanhuiPlayerTests.cast

    def test_pojun_actual_suppression_keeps_full_cooldown_and_clears_control(self):
        x = self.x
        select_knack(x, 36904, 16112300, owner=x.b)
        self.suppress()
        now = x.now
        self.cast(4550)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-8:])
        self.assertEqual(self.live(), {})
        expected = now + x.b.call(lambda: x.b.e.row(YANHUI)['cdLength'])/1000
        self.assertEqual(x.b.state()['cooldowns'][binding(YANHUI)['cd_id']], expected)

    def test_pojun_actual_knockup_keeps_full_cooldown_and_clears_linked_down(self):
        x = self.x
        select_knack(x, 36904, 16112300, owner=x.b)
        self.heguang()
        self.assertEqual(set(self.live()), {'knockup', 'knockdown'})
        now = x.now
        self.cast(4551)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-8:])
        self.assertEqual(self.live(), {})
        expected = now + x.b.call(lambda: x.b.e.row(YANHUI)['cdLength'])/1000
        self.assertEqual(x.b.state()['cooldowns'][binding(YANHUI)['cd_id']], expected)

    def test_pojun_expired_suppression_reduces_cooldown_twenty_seconds_once(self):
        x = self.x
        select_knack(x, 36904, 16112300, owner=x.b)
        self.suppress()
        x.advance(self.live()['suppression']['until']-x.now+.01)
        self.assertEqual(self.live(), {})
        now = x.now
        raw = self.cast(4552)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-8:])
        expected = now + x.b.call(lambda: x.b.e.row(YANHUI)['cdLength'])/1000 - 20
        self.assertEqual(x.b.state()['cooldowns'][binding(YANHUI)['cd_id']], expected)
        before = copy.deepcopy(x.b.state())
        x.b.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['cooldowns'], before['cooldowns'])
        self.assertEqual(x.b.state()['powers'], before['powers'])

    def test_pojun_failed_controlled_cast_keeps_cd_then_retry_after_expiry_reduces(self):
        x = self.x
        select_knack(x, 36904, 16112300, owner=x.b)
        self.suppress()
        before = self.live(), x.b.state()['powers'], x.b.state()['cooldowns'], x.b.store.path.read_bytes()
        with patch.object(x.b.store, '_commit', side_effect=OSError('燕回破军写盘暂缓')):
            self.cast(4553)
        self.assertEqual((self.live(), x.b.state()['powers'], x.b.state()['cooldowns'], x.b.store.path.read_bytes()), before)
        x.advance(self.live()['suppression']['until']-x.now+.01)
        now = x.now
        self.cast(4554)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-8:])
        expected = now + x.b.call(lambda: x.b.e.row(YANHUI)['cdLength'])/1000 - 20
        self.assertEqual(x.b.state()['cooldowns'][binding(YANHUI)['cd_id']], expected)

    def test_wuqu_actual_suppression_clears_and_retains_at_most_two_sword(self):
        for sword in (1, 5):
            with self.subTest(sword=sword):
                if sword == 5:
                    self.setUp()
                x = self.x
                select_knack(x, 36902, 16112100, owner=x.b)
                x.b.call(lambda: x.b.effect.powers.update({9: (sword, 5)}))
                self.suppress()
                raw = self.cast(4555)
                self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']), x.b.events[-8:])
                self.assertEqual(self.live(), {})
                self.assertEqual(x.b.state()['powers'][9], (min(sword, 2), 5))
                before = copy.deepcopy(x.b.state())
                x.b.dispatch(raw)
                x.flush(2)
                self.assertEqual(x.b.state()['powers'], before['powers'])
                self.assertEqual(x.b.state()['cooldowns'], before['cooldowns'])


if __name__ == '__main__':
    unittest.main()

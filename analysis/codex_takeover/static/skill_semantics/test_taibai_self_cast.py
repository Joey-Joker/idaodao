"""太白自身技能不受无关首领目标限制；真实连接与临时Store验证。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_longshou_party_entry as entry_fixture
from static.skill_semantics import test_longshou_party_combat as combat_fixture
from static.skill_semantics.test_longshou_party_entry import skill_request


class SelfCastCase(combat_fixture.ThreatProtocol, entry_fixture.LongshouPartyCase):
    career_pair = (0, 1)
    shared = True

    def setUp(self):
        super().setUp()
        if self.shared:
            self.enter_pair()
            self.actor = combat_fixture.SharedDriverTests.steady_boss(self)
            self.boss_owner = self.a
        else:
            self.enter(self.b)
            self.flush(4)
            self.boss_owner = self.b
            self.actor = self.b.call(lambda: self.b.c.dungeon.boss['actor'])
            def freeze():
                self.b.c.dungeon.boss.update(next_move=float('inf'), next_attack=float('inf'))
            self.b.call(freeze)
        self.flush(2)

    def place(self, *, other_layer):
        x, y, _, layer = self.boss_owner.dungeon_state()['boss']['physical']
        self.record(self.b, self.b.at(x + 150, y, layer + int(other_layer)))
        self.flush(2)

    def resources(self):
        def prepare():
            r = self.b.c.dungeon
            draft = copy.deepcopy(self.b.store.state)
            maximum = self.b.effect.powers[1][1]
            self.assertGreater(maximum, 250)
            draft.powers[1] = (10, maximum)
            self.b.store._commit(draft)
            self.b.effect.powers[1] = (10, maximum)
            r.cooldowns[r._cd_key(16105001)] = self.now + 100
        self.b.call(prepare)

    def cast(self, root, *, target=0, flow=8701):
        raw = skill_request(root, flow, target, actor=self.b.role['actor_id'])
        self.record(self.b, self.b.dispatch(raw))
        return raw

    def committed_state(self):
        return self.b.call(lambda: copy.deepcopy((self.b.store.path.read_bytes(), self.b.e.state,
                                                  self.b.effect.powers, self.b.c.dungeon.cooldowns)))

    def assert_effect(self, root):
        self.assertTrue(self.b.call(lambda: self.b.e.last_result.get('accepted')), self.b.events[-10:])
        state = self.b.dungeon_state()
        if root == 16102001:
            guard = state['entry']['career_semantics']['1']['statuses']['wuhen']
            self.assertFalse(guard['counter_only'])
            self.assertAlmostEqual(guard['until'] - self.now, 3)
        else:
            self.assertEqual(state['powers'][1][0], 250)
            self.assertEqual(self.b.call(lambda: self.b.store.state.powers[1]), state['powers'][1])
            r = self.b.c.dungeon
            self.assertLessEqual(self.b.call(lambda: r.cooldowns[r._cd_key(16105001)]), self.now)
            self.assertGreater(self.b.call(lambda: r.cooldowns[r._cd_key(16111001)]), self.now)


class SharedSelfCastTests(SelfCastCase):
    def test_wuhen_without_selection_ignores_other_layer_boss(self):
        self.place(other_layer=True)
        self.cast(16102001)
        self.assert_effect(16102001)

    def test_yanxia_without_selection_ignores_other_layer_boss(self):
        self.place(other_layer=True)
        self.resources()
        self.cast(16111001)
        self.assert_effect(16111001)

    def test_wuhen_ignores_stale_selection(self):
        self.place(other_layer=False)
        self.cast(16102001, target=self.actor + 123456)
        self.assert_effect(16102001)

    def test_yanxia_ignores_stale_selection(self):
        self.place(other_layer=False)
        self.resources()
        self.cast(16111001, target=self.actor + 123456)
        self.assert_effect(16111001)

    def test_yanhui_ignores_stale_selection(self):
        self.place(other_layer=False)
        self.cast(16112001, target=self.actor + 123456)
        self.assertTrue(self.b.call(lambda: self.b.e.last_result.get('accepted')), self.b.events[-10:])
        self.advance(1.4)
        motion = self.b.dungeon_state()['entry']['status']['career_motion_issued']
        self.assertEqual(motion['root'], 16112001)
        self.assertTrue(motion['motion_issued'])

    def test_wuhen_selected_other_layer_boss_still_opens_guard(self):
        self.place(other_layer=True)
        self.cast(16102001, target=self.actor)
        self.assert_effect(16102001)

    def test_yanxia_selected_other_layer_boss_still_restores(self):
        self.place(other_layer=True)
        self.resources()
        self.cast(16111001, target=self.actor)
        self.assert_effect(16111001)

    def test_wuhen_save_failure_retry_and_replay_keep_one_guard(self):
        self.place(other_layer=True)
        before = self.committed_state()
        with patch.object(self.b.store, '_commit', side_effect=OSError('无痕自身施放保存失败')):
            raw = self.cast(16102001, target=self.actor + 123456)
        self.assertFalse(self.b.call(lambda: self.b.e.last_result.get('accepted')))
        self.assertEqual(self.committed_state(), before)
        self.record(self.b, self.b.dispatch(raw))
        self.assert_effect(16102001)
        after = self.committed_state()
        self.record(self.b, self.b.dispatch(raw))
        self.assertEqual(self.committed_state(), after)

    def test_yanxia_save_failure_retry_and_replay_restore_once(self):
        self.place(other_layer=True)
        self.resources()
        before = self.committed_state()
        with patch.object(self.b.store, '_commit', side_effect=OSError('烟霞自身施放保存失败')):
            raw = self.cast(16111001, target=self.actor + 123456)
        self.assertFalse(self.b.call(lambda: self.b.e.last_result.get('accepted')))
        self.assertEqual(self.committed_state(), before)
        self.record(self.b, self.b.dispatch(raw))
        self.assert_effect(16111001)
        after = self.committed_state()
        self.record(self.b, self.b.dispatch(raw))
        self.assertEqual(self.committed_state(), after)

    def test_wuqu_extra_guard_ignores_target_but_keeps_first_cooldown(self):
        self.select_knack(16122100)
        self.place(other_layer=True)
        self.cast(16102001)
        self.assert_effect(16102001)
        first_cd = self.b.call(lambda: copy.deepcopy(self.b.c.dungeon.cooldowns))
        self.advance(19.9)
        from native_taibai_mechanics import WUHEN_SECOND
        self.cast(WUHEN_SECOND, target=self.actor + 123456, flow=8702)
        self.assertTrue(self.b.call(lambda: self.b.e.last_result.get('accepted')), self.b.events[-8:])
        guard = self.b.dungeon_state()['entry']['career_semantics']['1']['statuses']['wuhen']
        self.assertTrue(guard['counter_only'])
        self.assertAlmostEqual(guard['until'] - self.now, 1.5)
        self.assertEqual(self.b.call(lambda: self.b.c.dungeon.cooldowns), first_cd)
        after = self.committed_state()
        packets = self.b.dispatch(skill_request(16102001, 8703, self.actor, actor=self.b.role['actor_id']))
        self.assertTrue(any(entry_fixture.op(p) == 0x17d for p in packets))
        self.assertEqual(self.committed_state(), after)

    def test_targeted_attack_still_rejects_wrong_layer_and_stale_target(self):
        self.place(other_layer=True)
        before = self.committed_state()
        for flow, target in ((8701, self.actor), (8702, self.actor + 123456)):
            with self.subTest(target=target):
                packets = self.b.dispatch(skill_request(16101001, flow, target, actor=self.b.role['actor_id']))
                self.assertTrue(any(entry_fixture.op(p) == 0x17d for p in packets), self.b.events[-6:])
                self.assertEqual(self.committed_state(), before)


class PrivateSelfCastTests(SelfCastCase):
    shared = False

    def test_expired_native_wuqu_recast_clears_the_button_and_keeps_first_cooldown(self):
        from native_taibai_mechanics import WUHEN, WUHEN_SECOND, WUHEN_SECOND_BUFF

        self.select_knack(16122100)
        self.cast(WUHEN)
        self.assert_effect(WUHEN)
        actor = str(self.b.role['actor_id'])
        key = str(WUHEN_SECOND_BUFF)
        self.assertIn(key, self.b.dungeon_state()['entry']['buffs'][actor])
        self.advance(20.)
        self.flush(3)
        self.assertNotIn(key, self.b.dungeon_state()['entry']['buffs'].get(actor, {}))
        before = self.committed_state()
        out = self.b.dispatch(skill_request(WUHEN_SECOND, 8709, self.actor, actor=int(actor)))
        self.assertTrue(any(entry_fixture.op(p) == 0x17d and int.from_bytes(p[12:16], 'big') == WUHEN_SECOND
                            for p in out))
        self.assertEqual(self.committed_state(), before)

    def test_wuhen_without_selection_ignores_other_layer_boss(self):
        self.place(other_layer=True)
        self.cast(16102001)
        self.assert_effect(16102001)

    def test_yanxia_ignores_stale_selection(self):
        self.place(other_layer=False)
        self.resources()
        self.cast(16111001, target=self.actor + 123456)
        self.assert_effect(16111001)

    def test_wuhen_selected_other_layer_boss_still_opens_guard(self):
        self.place(other_layer=True)
        self.cast(16102001, target=self.actor)
        self.assert_effect(16102001)

    def test_yanxia_without_selection_ignores_other_layer_boss(self):
        self.place(other_layer=True)
        self.resources()
        self.cast(16111001)
        self.assert_effect(16111001)


if __name__ == '__main__':
    unittest.main()

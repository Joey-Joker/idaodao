"""实际离渊入阵记录在单次位置采样缺失后的阵末交付。"""
import unittest
from unittest.mock import patch

import native_player_combat_control as control
from static.skill_semantics.test_player_combat_liyuan_seal import LiyuanSealTests


class LiyuanContactLifecycleTests(unittest.TestCase):
    def prepare(self):
        f = LiyuanSealTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        x = f.x
        x.duel()
        f.liyuan()
        x.advance(3.8)
        area = x.a.state()['entry']['career_semantics']['0']['statuses']['liyuan_area']
        contacts = self.contacts(x)
        self.assertEqual(len(contacts), 1)
        self.assertTrue(next(iter(contacts.values()))[2])
        self.assertFalse(self.live(x))
        return x, area, contacts

    def contacts(self, x):
        return x.b.call(lambda: dict(x.b.c.player_combat.liyuan_contacts))

    def live(self, x):
        return x.b.call(lambda: {row['control']: row for _, row in
            control._lives(x.b.e, x.b.e.state, x.b.e.scope, x.now)})

    def finish(self, x, area, *, delay=.01):
        x.now = area['until'] + delay
        for owner in (x.a, x.b):
            owner.call(owner.sample)
            owner.call(owner.c.fashion_youyu.publish_current)
        for _ in range(2):
            x.a.pump()
        statuses = x.a.state()['entry']['career_semantics']['0']['statuses']
        from native_zhenwu_mechanics import LIYUAN_DELIVERY
        if delay >= LIYUAN_DELIVERY:
            self.assertNotIn('liyuan_finished', statuses)
            return None
        finished = statuses['liyuan_finished']
        self.assertEqual(finished['cast_key'], area['cast_key'])
        self.assertEqual(finished['until'], area['until'] + LIYUAN_DELIVERY)
        self.assertGreater(finished['until'], x.now)
        return finished

    def missing_contact_sample(self, x):
        original = control.poll_liyuan

        def poll(player):
            self.assertIs(player, x.b.c.player_combat)
            with patch.object(player.host, '_sample', return_value=None):
                return original(player)

        # 只在控制轮询读取样本时制造缺失，发布和原玩家可见性照常运行。
        with patch.object(control, 'poll_liyuan', side_effect=poll) as observed:
            x.b.pump()
        self.assertTrue(observed.called)

    def delivered(self, x, area):
        hp = x.b.state()['hp']
        x.flush(3)
        live = self.live(x)
        self.assertIn('knockup', live)
        self.assertEqual(live['knockup']['source_event'], f'liyuan:{x.a.e.actor}:{area["cast_key"]}')
        self.assertFalse(self.contacts(x))
        x.flush(2)
        self.assertEqual(self.live(x), live)
        self.assertEqual(x.b.state()['hp'], hp)

    def test_finish_delivers_once_from_actual_contact(self):
        x, area, _ = self.prepare()
        self.finish(x, area)
        self.delivered(x, area)

    def test_missing_active_sample_does_not_mark_actual_contact_as_outside(self):
        x, area, contacts = self.prepare()
        self.missing_contact_sample(x)
        self.assertEqual(self.contacts(x), contacts)
        self.finish(x, area)
        self.delivered(x, area)

    def test_missing_finish_sample_preserves_pending_contact(self):
        x, area, contacts = self.prepare()
        self.finish(x, area)
        self.missing_contact_sample(x)
        self.assertFalse(self.live(x))
        self.assertEqual(self.contacts(x), contacts)
        self.delivered(x, area)

    def test_missing_sample_does_not_extend_original_delivery_deadline(self):
        from native_zhenwu_mechanics import LIYUAN_DELIVERY
        x, area, _ = self.prepare()
        self.finish(x, area)
        self.missing_contact_sample(x)
        deadline = area['until'] + LIYUAN_DELIVERY + .02
        while x.now < deadline:
            x.now = min(deadline, x.now + .2)
            for owner in (x.a, x.b):
                owner.call(owner.sample)
            x.a.pump()
            self.missing_contact_sample(x)
        self.assertFalse(self.contacts(x))
        for owner in (x.a, x.b):
            owner.call(owner.sample)
        x.flush(3)
        self.assertFalse(self.live(x))

    def test_recovered_sample_outside_area_discards_pending_finish(self):
        from native_zhenwu_mechanics import ARRAY_RADIUS
        x, area, _ = self.prepare()
        self.finish(x, area)
        self.missing_contact_sample(x)
        x.b.x = round(area['position'][0] + ARRAY_RADIUS + 1)
        x.b.call(x.b.sample)
        x.flush(3)
        self.assertFalse(self.contacts(x))
        self.assertFalse(self.live(x))
        x.b.x = round(area['position'][0])
        x.b.call(x.b.sample)
        x.flush(3)
        self.assertFalse(self.live(x))

    def test_late_source_finish_cannot_revive_expired_contact(self):
        from native_zhenwu_mechanics import LIYUAN_DELIVERY
        x, area, _ = self.prepare()
        self.finish(x, area, delay=LIYUAN_DELIVERY + .02)
        x.b.pump()
        self.assertFalse(self.contacts(x))
        self.assertFalse(self.live(x))


class LiyuanPlayerDebuffContactTests(unittest.TestCase):
    def prepare(self):
        f = LiyuanSealTests()
        self.addCleanup(f.doCleanups)
        f.setUp()
        x = f.x
        x.duel()
        x.b.x = 10401
        x.advance(.05)
        f.liyuan()
        return x

    def debuff(self, x):
        return x.b.state()['entry'].get('status', {}).get('career_effect_leases', {}).get(
            str(x.b.e.actor) + ':zhenwu.longzhu.external_defense')

    def test_player_outside_area_never_receives_contact_debuff(self):
        x = self.prepare()
        self.assertIsNone(self.debuff(x))
        x.advance(1.1)
        self.assertIsNone(self.debuff(x))

    def test_entering_before_next_pulse_starts_full_debuff_once(self):
        x = self.prepare()
        x.b.x = 10400
        x.advance(.05)
        debuff = self.debuff(x)
        self.assertIsNotNone(debuff)
        self.assertAlmostEqual(debuff['until'], x.now + 6)
        x.flush(3)
        self.assertEqual(self.debuff(x), debuff)

    def test_leaving_area_preserves_debuff_deadline_without_refresh(self):
        x = self.prepare()
        x.b.x = 10400
        x.advance(.05)
        debuff = self.debuff(x)
        self.assertIsNotNone(debuff)
        x.b.x = 10401
        x.advance(2.1)
        self.assertEqual(self.debuff(x), debuff)

    def test_guarded_player_receives_no_debuff_until_actual_contact(self):
        from static.world_mobs.test_world_mob_runtime import request
        x = self.prepare()
        b = x.b
        b.dispatch(request(18110001, 1280, 0, actor=b.e.actor, direction=0.))
        self.assertTrue(b.call(lambda: b.e.last_result['accepted']))
        guard = b.state()['entry']['career_semantics']['0']['statuses']['shangshan_guard']
        b.x = 10400
        x.advance(.05)
        self.assertIsNone(self.debuff(x))
        x.advance(guard['until'] - x.now + .01)
        self.assertAlmostEqual(self.debuff(x)['until'], x.now + 6)


if __name__ == '__main__':
    unittest.main()

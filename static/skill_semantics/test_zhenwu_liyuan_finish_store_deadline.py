"""离渊阵末成功保存跨过原交付期限时不再安装新控制。"""
import copy
import unittest
from unittest.mock import patch

import native_career_tick_owner as tick
from native_zhenwu_mechanics import LIYUAN_DELIVERY
from static.skill_semantics import test_zhenwu_liyuan_finish_deadline as deadline


class LiyuanFinishStoreDeadlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        deadline.LiyuanFinishDeadlineTests.setUpClass()
        cls.profiles = deadline.LiyuanFinishDeadlineTests.profiles

    ready = deadline.LiyuanFinishDeadlineTests.ready
    cast = deadline.LiyuanFinishDeadlineTests.cast
    prepare = deadline.LiyuanFinishDeadlineTests.prepare

    def test_successful_slow_save_does_not_install_expired_finish(self):
        for private in (False, True):
            with self.subTest(private=private):
                owner, entry, actor, area, tag, lease = self.prepare(private)
                before = copy.deepcopy(entry.state['status']['career_controls'][str(actor)])
                owner.clock.now = area['until'] + .75
                commit = owner.store._commit
                saved = []

                def slow_commit(draft):
                    saved.append(True)
                    owner.clock.now = area['until'] + LIYUAN_DELIVERY + .25
                    return commit(draft)

                with patch.object(owner.store, '_commit', side_effect=slow_commit):
                    packets = tick.poll(entry)
                self.assertTrue(saved)
                self.assertFalse(entry.controlled(actor), '成功保存越过阵末期限后仍安装击飞')
                self.assertEqual(entry.state['status']['career_controls'][str(actor)], before)
                self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)
                self.assertNotIn('1004', entry.state.get('buffs', {}).get(str(actor), {}))
                self.assertNotIn('liyuan_area', entry.state['career_semantics']['0']['statuses'])
                self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x161
                                     and int.from_bytes(p[24:28], 'big') == 1004 for p in packets))
                if private:
                    self.assertEqual(owner.boss['career_control_until'], area['until'])
                self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 7 for p in packets))
                self.doCleanups()

    def test_slow_finish_preserves_previous_committed_airborne_and_debuff(self):
        import native_career_effects as effects
        from native_career_target_registry import bind
        from native_entry_runtime import _snapshot
        from native_entry_world import snapshot
        for private in (False, True):
            with self.subTest(private=private):
                owner, entry, actor, area, tag, lease = self.prepare(private)
                owner.clock.now = area['until'] - .25
                context = (_snapshot if private else snapshot)(owner,
                    dict(spell=18105001, flow=6744, target=0, observe_only=True))
                context.update(root=18105001, now=entry.clock(), flow=6744, target=actor)
                registry = bind(owner, entry, context)
                proposal = effects.prepare(entry, [dict(kind='control', target=actor,
                    source_root=18105001, feature='daosheng.driver', control='knockup', seconds=3)],
                    entry.fresh_state(context['scope']), context, registry=registry)
                effects.validate(proposal)
                owner.store._commit(copy.deepcopy(owner.store.state))
                effects.install(proposal)
                control = copy.deepcopy(entry.state['status']['career_controls'][str(actor)])
                airborne = copy.deepcopy(entry.state['buffs'][str(actor)]['1004'])
                owner.clock.now = area['until'] + .75
                commit = owner.store._commit

                def slow_commit(draft):
                    owner.clock.now = area['until'] + LIYUAN_DELIVERY
                    return commit(draft)

                with patch.object(owner.store, '_commit', side_effect=slow_commit):
                    packets = tick.poll(entry)
                self.assertTrue(entry.controlled(actor))
                self.assertEqual(entry.state['status']['career_controls'][str(actor)], control)
                self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)
                self.assertEqual(entry.state['buffs'][str(actor)]['1004'], airborne)
                if private:
                    self.assertEqual(owner.boss['career_control_until'], control['until'])
                self.assertFalse(any(int.from_bytes(p[4:8], 'big') in (7, 0x161, 0x162)
                                     and int.from_bytes(p[12:20], 'big') == actor for p in packets))
                self.doCleanups()

    def test_slow_finish_still_in_window_installs_remaining_airborne_and_full_debuff(self):
        for private in (False, True):
            with self.subTest(private=private):
                owner, entry, actor, area, tag, _ = self.prepare(private)
                owner.clock.now = area['until'] + .75
                commit = owner.store._commit

                def slow_commit(draft):
                    owner.clock.now = area['until'] + .9
                    return commit(draft)

                with patch.object(owner.store, '_commit', side_effect=slow_commit):
                    packets = tick.poll(entry)
                self.assertTrue(entry.controlled(actor))
                self.assertEqual(entry.state['status']['career_effect_leases'][tag]['until'], entry.clock() + 6)
                self.assertEqual(entry.state['status']['career_controls'][str(actor)]['until'], area['until'] + 2.75)
                launches = [p for p in packets if int.from_bytes(p[4:8], 'big') == 0x161
                            and int.from_bytes(p[12:20], 'big') == actor and int.from_bytes(p[24:28], 'big') == 1004]
                self.assertEqual(len(launches), 1)
                self.assertEqual(int.from_bytes(launches[0][41:45], 'big'), 1850)
                lease = copy.deepcopy(entry.state['status']['career_effect_leases'][tag])
                owner.clock.now += .25
                tick.poll(entry)
                self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)
                self.doCleanups()


class SharedLiyuanFinishStoreDeadlineTests(unittest.TestCase):
    def finish_after_save(self, delay):
        from static.skill_semantics.test_longshou_party_combat import SharedLiyuanTests
        h = SharedLiyuanTests()
        self.addCleanup(h.doCleanups)
        h.setUp()
        actor = h.cast_liyuan(6743)
        h.steps(4)
        area = h.b.call(lambda: copy.deepcopy(h.b.e.state['career_semantics']['0']['statuses']['liyuan_area']))
        before = h.a.dungeon_state()['boss']
        h.now = area['until'] + .75
        for owner in (h.a, h.b):
            owner.call(owner.sample)
        commit = h.a.store._commit
        saved = []

        def slow_commit(draft):
            job = h.a.c.shared_npc.encounter.combat_active
            if job and job['status'] == 'target_committing' and job['event'].endswith(':end'):
                saved.append(True)
                h.now = area['until'] + delay
                h.a.sample()
            return commit(draft)

        with patch.object(h.a.store, '_commit', side_effect=slow_commit):
            h.flush(8)
        self.assertEqual(saved, [True])
        return h, actor, area, before

    def test_successful_slow_target_save_does_not_install_expired_finish(self):
        h, actor, area, before = self.finish_after_save(LIYUAN_DELIVERY + .25)
        after = h.a.dungeon_state()['boss']
        self.assertEqual(after['career_control_until'], before['career_control_until'])
        self.assertEqual(after['career_longzhu_until'], before['career_longzhu_until'])
        self.assertEqual(h.launches(actor), [[], []])
        self.assertNotIn('liyuan_area', h.b.call(lambda: h.b.e.state['career_semantics']['0']['statuses']))

    def test_slow_target_save_in_window_publishes_remaining_airborne_lifetime(self):
        h, actor, area, _ = self.finish_after_save(.9)
        after = h.a.dungeon_state()['boss']
        self.assertEqual(after['career_airborne_until'], area['until'] + 2.75)
        self.assertEqual(after['career_control_until'], after['career_airborne_until'])
        self.assertEqual(after['career_longzhu_until'], h.now + 6)
        for packets in h.launches(actor):
            self.assertEqual(len(packets), 1)
            self.assertEqual(int.from_bytes(packets[0][41:45], 'big'), 1850)


if __name__ == '__main__':
    unittest.main()

"""离渊原阵末交付期限：实际公共／话本入口及保存重试。"""
import copy
import unittest
from unittest.mock import patch

import native_career_tick_owner as tick
from native_zhenwu_mechanics import LIYUAN_DELIVERY
from static.skill_semantics import test_zhenwu_control_channel as controls


class LiyuanFinishDeadlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        controls.ControlChannelTests.setUpClass()
        cls.profiles = controls.ControlChannelTests.profiles

    ready = controls.ControlChannelTests.ready
    cast = controls.ControlChannelTests.cast

    def prepare(self, private):
        f, owner, entry = self.ready(private=private)
        if private:
            actor = owner.boss['actor']
        else:
            origin = tuple(f.f.terrain.pos)
            actor = sorted(owner.state['mobs'])[0]
            for node in owner.state['mobs'].values():
                node['physical_position'] = (origin[0] + 100, *origin[1:])
        self.cast(f, owner, entry, 18106001, 6740)
        self.assertTrue(entry.controlled(actor))
        area = copy.deepcopy(entry.state['career_semantics']['0']['statuses']['liyuan_area'])
        tag = str(actor) + ':zhenwu.longzhu.external_defense'
        lease = copy.deepcopy(entry.state['status']['career_effect_leases'][tag])
        return owner, entry, actor, area, tag, lease

    def assert_finished_without_late_control(self, entry, actor, area, tag, lease, packets):
        self.assertFalse(entry.controlled(actor), '迟到的阵末事件重新控制了NPC')
        self.assertNotIn('1004', entry.state.get('buffs', {}).get(str(actor), {}))
        self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)
        statuses = entry.state['career_semantics']['0']['statuses']
        self.assertNotIn('liyuan_area', statuses)
        self.assertNotIn('liyuan_finished', statuses)
        self.assertFalse(any(int.from_bytes(p[4:8], 'big') == 0x161
                             and int.from_bytes(p[24:28], 'big') == 1004 for p in packets))

    def test_expired_finish_does_not_revive_npc_control_or_refresh_debuff(self):
        for private in (False, True):
            with self.subTest(private=private):
                owner, entry, actor, area, tag, lease = self.prepare(private)
                owner.clock.now = area['until'] + LIYUAN_DELIVERY + .01
                packets = tick.poll(entry)
                self.assert_finished_without_late_control(entry, actor, area, tag, lease, packets)
                self.doCleanups()

    def test_finish_before_deadline_delivers_once_with_original_deadline(self):
        for private in (False, True):
            with self.subTest(private=private):
                owner, entry, actor, area, tag, _ = self.prepare(private)
                owner.clock.now = area['until'] + .25
                packets = tick.poll(entry)
                self.assertTrue(entry.controlled(actor))
                self.assertEqual(entry.state['status']['career_controls'][str(actor)]['control'], 'knockup')
                self.assertIn('1004', entry.state['buffs'][str(actor)])
                self.assertTrue(any(int.from_bytes(p[4:8], 'big') == 0x161
                                    and int.from_bytes(p[24:28], 'big') == 1004 for p in packets))
                if not private:
                    finish = entry.state['career_semantics']['0']['statuses']['liyuan_finished']
                    self.assertEqual(finish['until'], area['until'] + LIYUAN_DELIVERY)
                lease = copy.deepcopy(entry.state['status']['career_effect_leases'][tag])
                control = copy.deepcopy(entry.state['status']['career_controls'][str(actor)])
                owner.clock.now += .25
                tick.poll(entry)
                self.assertEqual(entry.state['status']['career_effect_leases'][tag], lease)
                self.assertEqual(entry.state['status']['career_controls'][str(actor)], control)
                self.doCleanups()

    def test_failed_finish_save_retries_cleanup_after_original_deadline(self):
        for private in (False, True):
            with self.subTest(private=private):
                owner, entry, actor, area, tag, lease = self.prepare(private)
                before = copy.deepcopy(entry.state)
                disk = owner.store.path.read_bytes()
                owner.clock.now = area['until'] + .25
                with patch.object(owner.store, '_commit', side_effect=OSError('离渊阵末保存失败')):
                    self.assertFalse(tick.poll(entry))
                self.assertEqual(entry.state, before)
                self.assertEqual(owner.store.path.read_bytes(), disk)
                owner.clock.now = area['until'] + LIYUAN_DELIVERY + .01
                packets = tick.poll(entry)
                self.assert_finished_without_late_control(entry, actor, area, tag, lease, packets)
                self.doCleanups()


class SharedLiyuanFinishDeadlineTests(unittest.TestCase):
    def test_prepared_shared_finish_expires_at_original_delivery_deadline(self):
        from static.skill_semantics.test_longshou_party_combat import SharedLiyuanTests
        h = SharedLiyuanTests()
        self.addCleanup(h.doCleanups)
        h.setUp()
        actor = h.cast_liyuan(6742)
        h.steps(4)
        area = h.b.call(lambda: copy.deepcopy(h.b.e.state['career_semantics']['0']['statuses']['liyuan_area']))
        before = h.a.dungeon_state()['boss']
        h.now = area['until'] + .75
        for owner in (h.a, h.b):
            owner.call(owner.sample)
        for _ in range(6):
            h.record(h.b, h.b.pump())
            job = h.a.call(lambda: h.a.c.shared_npc.encounter.combat_active)
            if job and job['status'] == 'prepared' and job['event'].endswith(':end'):
                break
            h.record(h.a, h.a.pump())
        else:
            self.fail('离渊阵末未进入共享受方待提交状态')
        self.assertEqual(h.launches(actor), [[], []])
        h.now = area['until'] + LIYUAN_DELIVERY + .01
        for owner in (h.a, h.b):
            owner.call(owner.sample)
        h.flush(8)
        after = h.a.dungeon_state()['boss']
        self.assertEqual(after['career_control_until'], before['career_control_until'])
        self.assertEqual(after['career_longzhu_until'], before['career_longzhu_until'])
        self.assertEqual(h.launches(actor), [[], []])
        self.assertNotIn('liyuan_area', h.b.call(lambda: h.b.e.state['career_semantics']['0']['statuses']))

    def test_late_shared_tick_cleans_array_without_new_control_or_debuff(self):
        from static.skill_semantics.test_longshou_party_combat import SharedLiyuanTests
        h = SharedLiyuanTests()
        self.addCleanup(h.doCleanups)
        h.setUp()
        actor = h.cast_liyuan(6741)
        h.steps(4)
        area = h.b.call(lambda: copy.deepcopy(h.b.e.state['career_semantics']['0']['statuses']['liyuan_area']))
        before = h.a.dungeon_state()['boss']
        self.assertEqual(before['career_control_until'], area['until'])
        h.now = area['until'] + LIYUAN_DELIVERY + .01
        for owner in (h.a, h.b):
            owner.call(owner.sample)
        h.flush(6)
        after = h.a.dungeon_state()['boss']
        self.assertEqual(after['career_control_until'], before['career_control_until'])
        self.assertEqual(after['career_longzhu_until'], before['career_longzhu_until'])
        self.assertEqual(h.launches(actor), [[], []])
        self.assertNotIn('liyuan_area', h.b.call(lambda: h.b.e.state['career_semantics']['0']['statuses']))


if __name__ == '__main__':
    unittest.main()

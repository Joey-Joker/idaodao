"""真武和太白共享NPC控制在受方保存后读取实际霸体状态。"""
import unittest
from unittest.mock import patch

from static.skill_semantics import test_longshou_party_combat as shared
from static.skill_semantics import test_taibai_contact_shared as taibai
import native_taibai_mechanics as tb


class SharedSchoolControlCommitTests(unittest.TestCase):
    def long_then_short(self, rejected):
        helper = taibai.SharedTaibaiContactTests()
        self.addCleanup(helper.doCleanups)
        helper.setUp()
        helper.select_knack(16107100)
        actor = helper.ready_floor()
        helper.a.call(lambda: helper.a.c.dungeon.boss.update(dingli=(0, 100000)))
        helper.a.call(lambda: helper.a.c.shared_npc.publish())
        helper.flush(2)
        helper.prepare_skill_hit(tb.FENGLEI, 6366)
        job = helper.a.call(lambda: helper.a.c.shared_npc.encounter.combat_active)
        if rejected:
            self.armor_on_store(helper, job)
        else:
            helper.flush(4)
        previous = helper.b.call(lambda: helper.b.e.state['status']['career_controls'][str(actor)]['until'])
        self.assertEqual(helper.b.call(lambda: helper.b.e.controlled(actor)), not rejected)
        until = helper.b.call(lambda: helper.b.c.fashion_summons.cooldowns[(helper.b.e.actor, 0)])
        helper.advance(max(0., until - helper.now))
        helper.a.call(lambda: helper.a.c.dungeon.boss.update(superarmor=False))
        helper.a.call(lambda: helper.a.c.shared_npc.publish())
        x, y, _, layer = helper.a.dungeon_state()['boss']['physical']
        helper.record(helper.b, helper.b.at(x + 150, y, layer))
        helper.flush(2)
        from static.world_mobs.test_world_mob_runtime import request
        raw = request(tb.TIANFENG, 6367, actor, actor=helper.b.e.actor, direction=3.141592653589793)
        helper.record(helper.b, helper.b.dispatch(raw))
        self.assertTrue(helper.b.call(lambda: helper.b.e.last_result['accepted']))
        expected = helper.now + 1.0
        self.assertGreater(previous, expected)
        helper.flush(4)
        return helper, previous, expected

    def test_rejected_long_control_does_not_extend_next_short_control(self):
        helper, previous, expected = self.long_then_short(True)
        actual = helper.a.dungeon_state()['boss']['career_control_until']
        self.assertAlmostEqual(actual, expected)
        helper.advance(expected - helper.now + .01)
        self.assertLess(helper.now, previous)
        actor = helper.a.dungeon_state()['boss']['actor']
        self.assertFalse(helper.b.call(lambda: helper.b.e.controlled(actor)))

    def test_committed_long_control_retains_deadline_on_next_short_control(self):
        helper, previous, expected = self.long_then_short(False)
        actual = helper.a.dungeon_state()['boss']['career_control_until']
        self.assertAlmostEqual(actual, previous)
        helper.advance(expected - helper.now + .01)
        actor = helper.a.dungeon_state()['boss']['actor']
        self.assertTrue(helper.b.call(lambda: helper.b.e.controlled(actor)))

    def armor_on_store(self, helper, job):
        commit = helper.a.store._commit
        injected = []
        def armored_commit(state):
            commit(state)
            if job['status'] == 'target_committing':
                helper.a.c.dungeon.boss['superarmor'] = True
                injected.append(True)
        with patch.object(helper.a.store, '_commit', side_effect=armored_commit):
            helper.record(helper.a, helper.a.pump())
        helper.flush(3)
        self.assertEqual(injected, [True])

    def test_guixuan_wuqu_superarmor_gained_at_store_rejects_suppression(self):
        helper = shared.SharedGuixuanTests()
        self.addCleanup(helper.doCleanups)
        helper.setUp()
        before, raw = helper.guixuan(6360, knack=18112100)
        for _ in range(25):
            helper.advance(.2)
            job = helper.a.call(lambda: helper.a.c.shared_npc.encounter.combat_active)
            if job and job['status'] == 'prepared' and job['payload']['patches']:
                break
        else:
            self.fail('未取得原共享归玄控制提案')
        self.armor_on_store(helper, job)
        after = helper.a.dungeon_state()['boss']
        self.assertLess(after['hp'][0], before['hp'][0])
        self.assertEqual(after.get('career_control_until', 0), before.get('career_control_until', 0))
        self.assertFalse(helper.b.call(lambda: helper.b.e.controlled(after['actor'])))
        helper.record(helper.b, helper.b.dispatch(raw))
        helper.flush(3)
        self.assertEqual(helper.a.dungeon_state()['boss']['hp'], after['hp'])

    def test_tianfeng_superarmor_gained_at_store_rejects_first_suppression(self):
        helper = taibai.SharedTaibaiContactTests()
        self.addCleanup(helper.doCleanups)
        helper.setUp()
        helper.ready_floor()
        raw = helper.prepare_skill_hit(tb.TIANFENG, 6361)
        job = helper.a.call(lambda: helper.a.c.shared_npc.encounter.combat_active)
        before = helper.a.dungeon_state()['boss']
        self.armor_on_store(helper, job)
        after = helper.a.dungeon_state()['boss']
        self.assertEqual(after['hp'], before['hp'])
        self.assertEqual(after.get('career_control_until', 0), before.get('career_control_until', 0))
        for key in ('shangshan_suppression', 'shangshan_brace_until'):
            self.assertEqual(after.get(key), before.get(key))
        for buff in (1005, 1049):
            self.assertFalse(helper.b.call(lambda: helper.b.e.members(
                helper.b.e.state, before['actor'], 'ID', buff, helper.now)))
        self.assertFalse(helper.b.call(lambda: helper.b.e.controlled(after['actor'])))
        helper.record(helper.b, helper.b.dispatch(raw))
        helper.flush(3)
        self.assertEqual(helper.a.dungeon_state()['boss']['hp'], before['hp'])

    def test_shared_tianfeng_floor_suppression_without_armor_installs_then_expires(self):
        helper = taibai.SharedTaibaiContactTests()
        self.addCleanup(helper.doCleanups)
        helper.setUp()
        actor = helper.ready_floor()
        helper.prepare_skill_hit(tb.TIANFENG, 6362)
        helper.flush(3)
        after = helper.a.dungeon_state()['boss']
        self.assertAlmostEqual(after['career_control_until'], helper.now + 1.)
        self.assertAlmostEqual(after['shangshan_suppression'][str(helper.b.e.actor)], helper.now + 1.)
        self.assertAlmostEqual(after['shangshan_brace_until']['1049'], helper.now + 1.)
        self.assertTrue(helper.b.call(lambda: helper.b.e.controlled(actor)))
        helper.advance(after['career_control_until'] - helper.now + .01)
        self.assertFalse(helper.b.call(lambda: helper.b.e.controlled(actor)))

    def test_shared_tianfeng_applies_full_original_status_lifetimes_after_slow_store(self):
        helper = taibai.SharedTaibaiContactTests()
        self.addCleanup(helper.doCleanups)
        helper.setUp()
        from static.world_mobs.test_world_mob_runtime import request

        actor = helper.ready_floor()
        caster = helper.b.e.actor
        raw = request(tb.TIANFENG, 6365, actor, actor=caster, direction=3.141592653589793)
        reply = helper.record(helper.b, helper.b.dispatch(raw))
        self.assertTrue(helper.b.call(lambda: helper.b.c.shared_npc.combat.pending is not None))
        buffs = [(int.from_bytes(p[24:28], 'big'), int.from_bytes(p[41:45], 'big'))
                 for p in reply if shared.op(p) == 0x161 and int.from_bytes(p[12:20], 'big') == caster
                 and int.from_bytes(p[24:28], 'big') in (1002, 1066)]
        self.assertEqual(buffs, [(1002, 900), (1066, 903)])
        source_buffs = helper.b.call(lambda: dict(helper.b.e.state['buffs'][str(caster)]))
        self.assertAlmostEqual(source_buffs['1002']['until'], helper.now + .9)
        helper.record(helper.b, helper.b.pump())
        helper.record(helper.a, helper.a.pump())
        helper.record(helper.b, helper.b.pump())
        job = helper.a.call(lambda: helper.a.c.shared_npc.encounter.combat_active)
        self.assertEqual(job['status'], 'prepared')
        offsets = {owner: len(helper.sent[owner.e.actor]) for owner in (helper.a, helper.b)}
        commit = helper.a.store._commit
        installed = []

        def slow_commit(state):
            commit(state)
            if job['status'] == 'target_committing':
                helper.now += 1.25
                installed.append(helper.now)

        with patch.object(helper.a.store, '_commit', side_effect=slow_commit):
            helper.record(helper.a, helper.a.pump())
        source_commit = helper.b.store._commit

        def delayed_receipt(state):
            source_commit(state)
            if job['status'] == 'committed':
                helper.now += .2

        with patch.object(helper.b.store, '_commit', side_effect=delayed_receipt):
            helper.flush(4)
        self.assertEqual(job['status'], 'settled')
        at, = installed
        node = helper.a.dungeon_state()['boss']
        self.assertAlmostEqual(node['career_control_until'], at + 1.)
        self.assertAlmostEqual(node['shangshan_suppression'][str(helper.b.e.actor)], at + 1.)
        self.assertAlmostEqual(node['shangshan_brace_until']['1049'], at + 1.)
        self.assertGreater(helper.now, at)
        for buff in (1002,1066):
            self.assertFalse(helper.b.call(lambda: helper.b.e.members(helper.b.e.state,caster,'ID',buff,helper.now)))
        for buff in ('1005', '1049'):
            self.assertAlmostEqual(helper.b.call(lambda: helper.b.e.state['buffs'][str(actor)][buff]['until']), at + 1.)
        for owner, offset in offsets.items():
            delivered = [(int.from_bytes(p[24:28], 'big'), int.from_bytes(p[41:45], 'big'))
                         for p in helper.sent[owner.e.actor][offset:] if shared.op(p) == 0x161
                         and int.from_bytes(p[12:20], 'big') == actor]
            self.assertCountEqual(delivered, [(1005, 1000), (1049, 1000)])
        receipts = helper.a.dungeon_state()['context']['casts']
        helper.record(helper.b, helper.b.dispatch(raw))
        helper.flush(3)
        self.assertEqual(helper.a.dungeon_state()['context']['casts'], receipts)
        helper.advance(1.01)
        self.assertFalse(helper.b.call(lambda: helper.b.e.controlled(actor)))

    def test_shared_tianfeng_fifth_float_is_committed_with_its_own_lifetime(self):
        helper = taibai.SharedTaibaiContactTests()
        self.addCleanup(helper.doCleanups)
        helper.setUp()
        actor = helper.ready_floor()
        for index in range(4):
            helper.prepare_skill_hit(tb.TIANFENG, 6370 + index)
            helper.flush(4)
            self.assertFalse(helper.b.call(lambda: helper.b.e.members(
                helper.b.e.state, actor, 'ID', 1004, helper.now)))
            helper.advance(.8)

        offsets = {owner: len(helper.sent[owner.e.actor]) for owner in (helper.a, helper.b)}
        raw = helper.prepare_skill_hit(tb.TIANFENG, 6374)
        job = helper.a.call(lambda: helper.a.c.shared_npc.encounter.combat_active)
        commit = helper.a.store._commit
        committed_at = []

        def slow_commit(state):
            commit(state)
            if job['status'] == 'target_committing':
                helper.now += 1.25
                committed_at.append(helper.now)

        with patch.object(helper.a.store, '_commit', side_effect=slow_commit):
            helper.record(helper.a, helper.a.pump())
        helper.flush(4)
        at, = committed_at
        self.assertEqual(job['status'], 'settled')
        node = helper.a.dungeon_state()['boss']
        self.assertAlmostEqual(node['career_airborne_until'], at + .8)
        self.assertAlmostEqual(node['tianfeng_received_statuses'][1004][2], at + .8)
        self.assertAlmostEqual(helper.b.call(lambda: helper.b.e.state['buffs'][str(actor)]['1004']['until']), at + .8)
        self.assertAlmostEqual(node['shangshan_suppression'][str(helper.b.e.actor)], at + 1.2)
        for owner, offset in offsets.items():
            rows = [(int.from_bytes(p[24:28], 'big'), int.from_bytes(p[41:45], 'big'))
                    for p in helper.sent[owner.e.actor][offset:] if shared.op(p) == 0x161
                    and int.from_bytes(p[12:20], 'big') == actor]
            self.assertCountEqual(rows, [(1004, 800), (1005, 1200), (1049, 1200)])
        receipts = helper.a.dungeon_state()['context']['casts']
        helper.record(helper.b, helper.b.dispatch(raw))
        helper.flush(3)
        self.assertEqual(helper.a.dungeon_state()['context']['casts'], receipts)
        helper.advance(.81)
        self.assertFalse(helper.b.call(lambda: helper.b.e.members(helper.b.e.state, actor, 'ID', 1004, helper.now)))
        self.assertTrue(helper.b.call(lambda: helper.b.e.controlled(actor)))

    def test_shared_tianfeng_refresh_uses_actual_receiver_acceptance(self):
        from native_career_manual_groups import _module

        for resisted in (False, True):
            with self.subTest(resisted=resisted):
                helper = taibai.SharedTaibaiContactTests()
                self.addCleanup(helper.doCleanups)
                helper.setUp()
                actor = helper.ready_floor()
                helper.prepare_skill_hit(tb.TIANFENG, 6368)
                helper.flush(4)
                buffs = helper.b.call(lambda: dict(helper.b.e.state['buffs'][str(actor)]))
                original_serials = {buff: buffs[str(buff)]['serial'] for buff in (1005, 1049)}
                eligible = helper.b.call(lambda: _module()._rows(helper.b.e)[tb.TIANFENG].eligible_at)
                helper.advance(eligible - helper.now)
                offsets = {owner: len(helper.sent[owner.e.actor]) for owner in (helper.a, helper.b)}
                helper.prepare_skill_hit(tb.TIANFENG, 6369)
                job = helper.a.call(lambda: helper.a.c.shared_npc.encounter.combat_active)
                if resisted:
                    self.armor_on_store(helper, job)
                else:
                    helper.flush(4)
                updated = helper.b.call(lambda: dict(helper.b.e.state['buffs'][str(actor)]))
                node = helper.a.dungeon_state()['boss']
                for buff, serial in original_serials.items():
                    old, current = buffs[str(buff)], updated[str(buff)]
                    self.assertGreater(old['until'], helper.now)
                    if resisted:
                        self.assertEqual(current, old)
                    else:
                        self.assertNotEqual(current['serial'], serial)
                        self.assertAlmostEqual(current['until'], helper.now + .9)
                    self.assertAlmostEqual(node['tianfeng_received_statuses'][buff][2], current['until'])
                expected = [] if resisted else [(op, buff) for op in (0x162, 0x161) for buff in (1005, 1049)]
                for owner, offset in offsets.items():
                    wire = []
                    for p in helper.sent[owner.e.actor][offset:]:
                        mode = shared.op(p)
                        if mode not in (0x161, 0x162) or int.from_bytes(p[12:20], 'big') != actor:
                            continue
                        start = 24 if mode == 0x161 else 28
                        buff = int.from_bytes(p[start:start+4], 'big')
                        if buff in (1005, 1049):
                            wire.append((mode, buff))
                    self.assertCountEqual(wire, expected)
                self.doCleanups()

    def test_shared_tianfeng_source_save_retry_does_not_publish_rejected_control(self):
        helper = taibai.SharedTaibaiContactTests()
        self.addCleanup(helper.doCleanups)
        helper.setUp()
        actor = helper.ready_floor()
        raw = helper.prepare_skill_hit(tb.TIANFENG, 6363)
        job = helper.a.call(lambda: helper.a.c.shared_npc.encounter.combat_active)
        before = helper.b.dungeon_state()
        commit = helper.a.store._commit
        injected = []
        def armored_commit(state):
            commit(state)
            if job['status'] == 'target_committing':
                helper.a.c.dungeon.boss['control_immune'] = True
                injected.append(True)
        with patch.object(helper.a.store, '_commit', side_effect=armored_commit):
            helper.record(helper.a, helper.a.pump())
        self.assertEqual(injected, [True])
        target = helper.a.dungeon_state()
        with patch.object(helper.b.store, '_commit', side_effect=OSError('共享天峰源方保存失败')) as write:
            helper.record(helper.b, helper.b.pump())
            write.assert_called_once()
        self.assertEqual(helper.b.dungeon_state()['file'], before['file'])
        self.assertEqual(helper.a.dungeon_state()['file'], target['file'])
        self.assertEqual(job['status'], 'committed')
        helper.flush(4)
        self.assertFalse(helper.b.call(lambda: helper.b.e.controlled(actor)))
        self.assertEqual(helper.a.dungeon_state()['context']['casts'], target['context']['casts'])
        helper.record(helper.b, helper.b.dispatch(raw))
        helper.flush(3)
        self.assertEqual(helper.a.dungeon_state()['context']['casts'], target['context']['casts'])

    def test_shared_guixuan_dead_npc_patch_rejects_terminal_control(self):
        helper = shared.SharedGuixuanTests()
        self.addCleanup(helper.doCleanups)
        helper.setUp()
        before, _ = helper.guixuan(6364, knack=18112100)
        for _ in range(25):
            helper.advance(.2)
            job = helper.a.call(lambda: helper.a.c.shared_npc.encounter.combat_active)
            if job and job['status'] == 'prepared' and job['payload']['patches']:
                break
        else:
            self.fail('未取得原共享归玄控制提案')
        self.assertTrue(job['payload']['patches'])
        from native_longshou_party_combat import apply_npc_patch
        import copy
        dead = copy.deepcopy(before)
        dead['hp'] = (0, dead['hp'][1])
        _, proposal = job['payload']['patches'][0]
        after, packet = apply_npc_patch(dead, job['npc'], proposal, helper.now)
        self.assertEqual(after['hp'][0], 0)
        self.assertEqual(after.get('career_control_until', 0), before.get('career_control_until', 0))
        self.assertIsNone(packet)

    def test_owner_tianfeng_rejected_control_does_not_leave_own_controller_locked(self):
        from static.world_mobs.test_world_mob_runtime import request
        helper = taibai.SharedTaibaiContactTests()
        helper.career_pair = (1, 1)
        self.addCleanup(helper.doCleanups)
        helper.setUp()
        actor = helper.ready_floor()
        before = helper.a.dungeon_state()['boss']
        commit = helper.a.store._commit
        injected = []
        def armored_commit(state):
            commit(state)
            job = helper.a.c.shared_npc.encounter.combat_active
            if job is not None and job['status'] == 'target_committing':
                helper.a.c.dungeon.boss['super_armor'] = True
                injected.append(True)
        raw = request(tb.TIANFENG, 6365, actor, actor=helper.a.e.actor, direction=3.141592653589793)
        with patch.object(helper.a.store, '_commit', side_effect=armored_commit):
            helper.record(helper.a, helper.a.dispatch(raw))
            self.assertTrue(helper.a.call(lambda: helper.a.e.last_result['accepted']))
            helper.advance(.4)
            helper.flush(4)
        self.assertEqual(injected, [True])
        after = helper.a.dungeon_state()['boss']
        self.assertEqual(after['hp'], before['hp'])
        self.assertEqual(after.get('career_control_until', 0), before.get('career_control_until', 0))
        self.assertFalse(helper.a.call(lambda: helper.a.e.controlled(actor)))
        receipts = helper.a.dungeon_state()['context']['casts']
        helper.record(helper.a, helper.a.dispatch(raw))
        helper.flush(3)
        self.assertEqual(helper.a.dungeon_state()['context']['casts'], receipts)


if __name__ == '__main__':
    unittest.main(verbosity=2)

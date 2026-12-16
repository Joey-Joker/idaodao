"""实际归玄与大驱影阵聚拢：地形等待中的原生霸体及破穴变化。"""
import copy
import struct
import unittest
from unittest.mock import patch

from native_player_combat_control import _immune_lease, superarmor
from native_player_combat_skills import DAFA, TAIBAI_POXUE
from static.skill_semantics import test_player_combat_guixuan as guixuan
from static.skill_semantics import test_player_combat_session as session
from static.skill_semantics import test_player_combat_zhenwu_fusion as fusion
from static.world_mobs.test_world_mob_runtime import request


class ZhenwuGatherLifecycleTests(unittest.TestCase):
    def qisha_pending(self, careers=(0, 0), *, duel=False):
        f = guixuan.GuixuanTests()
        self.addCleanup(f.doCleanups)
        x = f.x = session.PlayerCombatSessionTests()
        f.addCleanup(x.doCleanups)
        x.setUp(careers=careers)
        for owner in (x.a, x.b):
            def accurate():
                profile = copy.deepcopy(owner.c.profile)
                profile['fight'][37] = 100000
                return owner.c.sync_shenbing_profile(profile)
            for packet in owner.call(accurate):
                owner.send(packet)
        if duel:
            x.duel()
            f.mixed()
            extra = ()
        else:
            rival = f.xiaoye_with_second_enemy()
            extra = (rival,)
        f.select(44103, 18112200)
        x.a.dispatch(request(guixuan.ROOT, 1800, 0, actor=x.a.e.actor, direction=0.))
        for _ in range(24):
            if duel:
                fusion.ZhenwuFusionPlayerTests.ground(self, x.a)
            x.advance(.1, extra=extra)
            pending = x.b.call(lambda: x.b.c.player_combat.zhenwu_gather)
            if pending is not None and pending.ticket is not None:
                break
        first = next(job for job in f.jobs() if job.request.target.actor == x.b.e.actor)
        pending = x.b.call(lambda: x.b.c.player_combat.zhenwu_gather)
        self.assertIsNotNone(pending)
        self.assertIsNotNone(pending.ticket)
        self.assertEqual(pending.event, first.request.token)
        self.assertFalse(x.b.state()['entry']['status'].get('player_control_layers'))
        x.flush(4, extra=extra)
        return f, extra, first, pending

    def answer_ground(self, owner, pending):
        def answer():
            query = owner.terrain.waiting[pending.ticket][1]
            return owner.terrain.receive(dict(query, kind='npc_height_result', points=[
                dict(p, ok=True, physical_z=3000, wire_z=1500, z_factor=2) for p in query['points']]))
        self.assertTrue(owner.call(answer))

    def test_qisha_pending_ground_is_cancelled_by_real_counter_armor(self):
        f, extra, first, pending = self.qisha_pending()
        x = f.x
        x.b.dispatch(request(18110001, 1801, 0, actor=x.b.e.actor, direction=0.))
        x.flush(2, extra=extra)
        x.a.dispatch(request(DAFA, 1802, x.b.e.actor, actor=x.a.e.actor, direction=0.))
        x.advance(.1, extra=extra)
        x.flush(7, extra=extra)
        buffs = x.b.state()['entry']['buffs'][str(x.b.e.actor)]
        self.assertIn('1023', buffs, (x.a.events[-12:], x.b.events[-12:], x.a.call(lambda: x.a.e.last_result)))
        armor = buffs['1023']
        self.assertTrue(x.b.call(lambda: superarmor(x.b.e, x.b.e.state, x.b.e.scope, x.now)))
        self.assertFalse(x.b.call(lambda: _immune_lease(x.b.e, x.b.e.state, x.b.e.scope, x.now)))
        self.assertLess(x.now, min(pending.until, armor['until']))
        hp = x.b.state()['hp']

        self.answer_ground(x.b, pending)
        x.flush(3, extra=extra)
        self.assertIsNone(x.b.call(lambda: x.b.c.player_combat.zhenwu_gather))
        self.assertFalse(any(name == 'player_guixuan_gather_issued' and row['source_event'] == pending.event
                             for name, row in x.b.events))
        self.assertEqual(x.b.state()['hp'], hp)
        self.assertTrue(first.target_committed and first.ack.value['hit'])

    def test_pojun_pending_ground_is_cancelled_by_real_counter_armor(self):
        from static.skill_semantics.test_player_combat_dafa import DafaTests
        f = fusion.ZhenwuFusionPlayerTests()
        self.addCleanup(f.doCleanups)
        x = f.x = f.merge(14, source='a')
        enemy, ally = extra = DafaTests.xiaoye_enemies(f)
        enemy.x = x.a.x + 500
        ally.x = enemy.x - 100
        x.advance(.01, extra=extra)
        x.a.dispatch(request(fusion.POJUN, 1810, 0, actor=x.a.e.actor, direction=0.))
        x.advance(.31, extra=extra)
        x.flush(4, extra=extra)
        pending = enemy.call(lambda: enemy.c.player_combat.zhenwu_gather)
        self.assertIsNotNone(pending)
        self.assertIsNotNone(pending.ticket)
        self.assertEqual(pending.root, fusion.POJUN)
        enemy.dispatch(request(18110001, 1811, 0, actor=enemy.e.actor, direction=0.))
        x.flush(2, extra=extra)
        ally.dispatch(request(DAFA, 1812, enemy.e.actor, actor=ally.e.actor, direction=0.))
        x.advance(.1, extra=extra)
        x.flush(7, extra=extra)
        self.assertTrue(enemy.call(lambda: superarmor(enemy.e, enemy.e.state, enemy.e.scope, x.now)))
        self.assertFalse(enemy.call(lambda: _immune_lease(enemy.e, enemy.e.state, enemy.e.scope, x.now)))
        self.assertLess(x.now, pending.until)
        hp = enemy.state()['hp']
        self.answer_ground(enemy, pending)
        x.flush(3, extra=extra)
        self.assertIsNone(enemy.call(lambda: enemy.c.player_combat.zhenwu_gather))
        self.assertFalse(any(name == 'player_pojun_gather_issued' and row['source_event'] == pending.event
                             for name, row in enemy.events))
        self.assertEqual(enemy.state()['hp'], hp)
        armor_until = enemy.state()['entry']['buffs'][str(enemy.e.actor)]['1023']['until']
        x.advance(armor_until - x.now + .02, extra=extra)
        self.assertFalse(enemy.call(lambda: superarmor(enemy.e, enemy.e.state, enemy.e.scope, x.now)))
        restored = None
        for _ in range(10):
            x.advance(.1, extra=extra)
            restored = enemy.call(lambda: enemy.c.player_combat.zhenwu_gather)
            if restored is not None and restored.ticket is not None:
                break
        self.assertIsNotNone(restored)
        self.assertIsNotNone(restored.ticket)
        self.assertNotEqual(restored.event, pending.event)
        self.answer_ground(enemy, restored)
        x.flush(4, extra=extra)
        issued = [row for name, row in enemy.events if name == 'player_pojun_gather_issued']
        self.assertEqual([row['source_event'] for row in issued], [restored.event])
        self.assertEqual(issued[0]['endpoint'][:2], (x.a.x, x.a.y))

    def test_qisha_pending_ground_is_cancelled_after_source_receives_poxue(self):
        self.check_poxue()

    def test_duel_qisha_pending_ground_rechecks_source_poxue(self):
        self.check_poxue(duel=True)

    def test_failed_poxue_store_keeps_gather_until_the_debuff_commits(self):
        self.check_poxue(fail_store=True)

    def check_poxue(self, *, duel=False, fail_store=False):
        from native_taibai_player_poxue_effects import published_control_suppressed
        f, extra, first, pending = self.qisha_pending(careers=(0, 1), duel=duel)
        x = f.x
        before = x.a.state()['hp'][0]
        if fail_store:
            commit = x.a.store._commit
            failures = []
            def fail_incoming(draft):
                if draft.powers[0][0] < x.a.store.state.powers[0][0]:
                    failures.append(draft.powers[0][0])
                    raise OSError('破穴受方临时保存失败')
                return commit(draft)
            with patch.object(x.a.store, '_commit', side_effect=fail_incoming):
                x.b.dispatch(request(TAIBAI_POXUE, 1821, x.a.e.actor, actor=x.b.e.actor, direction=3.1415926))
                x.advance(.2, extra=extra)
                x.flush(4, extra=extra)
                self.assertTrue(failures)
                self.assertFalse(x.a.call(lambda: published_control_suppressed(
                    x.service.relations, x.a.c.player_combat.lease.token, x.now)))
                self.assertEqual(x.a.state()['hp'][0], before)
                self.assertEqual(x.b.call(lambda: x.b.c.player_combat.zhenwu_gather.event), pending.event)
        x.b.dispatch(request(TAIBAI_POXUE, 1821, x.a.e.actor, actor=x.b.e.actor, direction=3.1415926))
        for _ in range(6):
            x.advance(.1, extra=extra)
            x.flush(3, extra=extra)
            applied = x.a.call(lambda: published_control_suppressed(
                x.service.relations, x.a.c.player_combat.lease.token, x.now))
            if applied:
                break
        self.assertTrue(applied, (x.a.events[-12:], x.b.events[-12:]))
        self.assertLess(x.a.state()['hp'][0], before)
        self.assertLess(x.now, pending.until)
        self.answer_ground(x.b, pending)
        x.flush(3, extra=extra)
        self.assertFalse(any(name == 'player_guixuan_gather_issued' and row['source_event'] == pending.event
                             for name, row in x.b.events))
        self.assertTrue(first.target_committed and first.ack.value['hit'])

    def test_pojun_pending_ground_rechecks_poxue_and_keeps_pulse_damage(self):
        from native_taibai_player_poxue_effects import published_control_suppressed, tag
        from static.skill_semantics.test_player_combat_dafa import DafaTests
        x = session.PlayerCombatSessionTests()
        self.addCleanup(x.doCleanups)
        x.setUp(role_level=200, careers=(0, 1))
        reply = x.a.request(0x1b3b, struct.pack('>ii', 14, 0))
        merged, = [p for p in reply if int.from_bytes(p[4:8], 'big') == 0x1b3c]
        self.assertEqual(struct.unpack_from('>i', merged, 20)[0], 0)
        self.x = x
        attacker, ally = extra = DafaTests.xiaoye_enemies(self)
        x.b.x = x.a.x + 500
        attacker.x = x.a.x + 550
        ally.x = x.a.x + 1000
        def accurate():
            profile = copy.deepcopy(attacker.c.profile)
            profile['fight'][37] = 100000
            return attacker.c.sync_shenbing_profile(profile)
        for packet in attacker.call(accurate):
            attacker.send(packet)
        x.advance(.01, extra=extra)
        x.a.dispatch(request(fusion.POJUN, 1830, 0, actor=x.a.e.actor, direction=0.))
        x.advance(.31, extra=extra)
        x.flush(5, extra=extra)
        pending = x.b.call(lambda: x.b.c.player_combat.zhenwu_gather)
        self.assertIsNotNone(pending)
        self.assertIsNotNone(pending.ticket)
        attacker.x = x.a.x + 100
        attacker.call(attacker.sample)
        attacker.dispatch(request(TAIBAI_POXUE, 1831, x.a.e.actor, actor=attacker.e.actor, direction=3.1415926))
        for _ in range(7):
            x.advance(.05, extra=extra)
            x.flush(3, extra=extra)
            if x.a.call(lambda: published_control_suppressed(x.service.relations, x.a.c.player_combat.lease.token, x.now)):
                break
        leases = x.a.state()['entry']['status']['career_effect_leases']
        self.assertIn(tag(x.a.e.actor), leases, (x.a.events[-10:], attacker.events[-10:]))
        condition = leases[tag(x.a.e.actor)]
        self.assertLess(x.now, pending.until)
        self.answer_ground(x.b, pending)
        x.flush(3, extra=extra)
        self.assertFalse(any(name == 'player_pojun_gather_issued' for name, _ in x.b.events))
        hp = x.b.state()['hp'][0]
        # 破穴只禁止控制；阵法的后续伤害仍须正常提交。
        x.advance(1.05, extra=extra)
        x.flush(5, extra=extra)
        self.assertLess(x.b.state()['hp'][0], hp)
        self.assertIsNone(x.b.call(lambda: x.b.c.player_combat.zhenwu_gather))
        self.assertFalse(any(name == 'player_pojun_gather_issued' for name, _ in x.b.events))
        x.advance(condition['until'] - x.now + .01, extra=extra)
        self.assertFalse(x.a.call(lambda: published_control_suppressed(x.service.relations, x.a.c.player_combat.lease.token, x.now)))

    def test_poxue_denies_later_npc_gather_without_cancelling_guixuan_damage(self):
        from native_taibai_player_poxue_effects import published_control_suppressed
        f, extra, first, pending = self.qisha_pending(careers=(0, 1), duel=True)
        x = f.x
        x.b.dispatch(request(TAIBAI_POXUE, 1841, x.a.e.actor, actor=x.b.e.actor, direction=3.1415926))
        for _ in range(6):
            x.advance(.1)
            x.flush(3)
            if x.a.call(lambda: published_control_suppressed(x.service.relations, x.a.c.player_combat.lease.token, x.now)):
                break
        self.assertTrue(x.a.call(lambda: published_control_suppressed(x.service.relations, x.a.c.player_combat.lease.token, x.now)))
        before = len(x.a.events)
        mobs = x.a.state()['mobs']['mobs']
        for _ in range(16):
            fusion.ZhenwuFusionPlayerTests.ground(self, x.a)
            x.advance(.1)
            x.flush(2)
        hits = [row for name, row in x.a.events[before:] if name == 'world_mob_hit' and row['spell'] == guixuan.ROOT]
        self.assertTrue(hits, x.a.events[-15:])
        self.assertTrue(any(x.a.state()['mobs']['mobs'][actor]['hp'][0] < node['hp'][0] for actor, node in mobs.items()))
        moved = [row for name, row in x.a.events[before:] if name == 'career_target_motion_committed']
        self.assertTrue(moved)
        self.assertTrue(all(row['skipped'] and all(item['reason'] == 'source_control_output_suppressed'
                           for item in row['skipped']) for row in moved), moved)
        from native_career_target_motion_bridge import ATTR
        self.assertFalse(x.a.call(lambda: getattr(x.a.e, ATTR)[id(x.a.c.world_mobs)].service.active))


if __name__ == '__main__':
    unittest.main()

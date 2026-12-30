"""真实帮派每日维护与玩家突进地形等待交错，只用临时双连接存档。"""
import copy
import unittest
from unittest.mock import patch

from native_family import FamilyService
from native_shendao_mechanics import XIAO
from static.skill_semantics import test_shendao_xiao_players as xiao


class MotionMaintenanceTests(unittest.TestCase):
    def guild(self, x):
        self.maintain = FamilyService._maintain
        polling = patch.object(FamilyService, '_maintain', return_value=None)
        polling.start()
        self.addCleanup(polling.stop)
        wall = [1800000000]
        for owner in (x.a, x.b):
            owner.call(lambda: setattr(owner.store, 'wall_clock', lambda: wall[0]))
        x.a.call(lambda: x.create_league_guild(x.a))
        wall[0] += 2 * 86400
        x.flush(2)

    def start(self, *, member=False, warmup=0, wait=.7):
        self.maintain = FamilyService._maintain
        polling = patch.object(FamilyService, '_maintain', return_value=None)
        polling.start()
        self.addCleanup(polling.stop)
        fixture = xiao.XiaoPlayerTests()
        self.addCleanup(fixture.doCleanups)
        x = fixture.ready(duel=False)
        if member:
            def join():
                from types import SimpleNamespace
                from native_purchase_store import PurchaseStore
                from native_role_store import save_roles
                from native_social import NativeSocial
                from role_appearance_store import store_path
                role = dict(x.a.role, actor_id=x.b.e.actor + 1, name='维护成员')
                save_roles(x.f.root / 'offline_roles.json', [x.a.role, x.b.role, role])
                store = PurchaseStore(store_path(x.f.root, role['actor_id']), role['actor_id'],
                                      x.a.store.policies, wall_clock=x.a.store.wall_clock)
                social = NativeSocial(SimpleNamespace(store=store, actor=role['actor_id'], nonce='maintenance'),
                                      role, lambda *args, **kwargs: None)
                social.join_alliance(role['actor_id'], 5)
                social.join_family(role['actor_id'], x.a.store.state.social['family_id'], '')
                x.a.c.social.join_list(x.a.e.actor, applicant_ids=[role['actor_id']], agree=True,
                                      request_key='c' * 64)
                social.receive_reviews()
                return social
            self.member = x.a.call(join)
            x.flush(2)
        if warmup:
            x.advance(warmup)
        health = x.b.state()['hp']
        raw = fixture.cast(x)
        x.advance(wait)
        self.assertFalse(fixture.jobs(x, 6301))
        pending = x.a.call(lambda: next(iter(x.a.e._career_motion_bridge.rows.values()))['pending'])
        self.assertEqual(pending.job.authority.root, XIAO)
        self.assertEqual(x.b.state()['hp'], health)
        return fixture, x, raw, pending

    def test_daily_maintenance_during_ground_wait_keeps_save_and_hits_once(self):
        fixture, x, raw, pending = self.start()
        source = x.a.state()
        health = x.b.state()['hp']
        before = x.a.call(lambda: copy.deepcopy(x.a.store.state.social))
        maintained = x.a.call(lambda: self.maintain(x.a.c.family))
        after = x.a.call(lambda: copy.deepcopy(x.a.store.state.social))
        self.assertIsNotNone(maintained)
        self.assertGreater(after['family_economy']['day'], before['family_economy']['day'])
        self.assertLess(after['owned_family']['money'], before['owned_family']['money'])
        self.assertEqual(x.a.state()['entry'], source['entry'])
        self.assertEqual(x.a.state()['powers'], source['powers'])
        def refresh():
            with x.a.c.world_mobs.basic_attack_pose():
                return pending.bridge.service.refresh(pending.job)
        current = x.a.call(refresh)
        self.assertEqual(current.ticket, pending.job.ticket)
        self.assertEqual(current.before_store.social, after)
        self.assertEqual(current.store_base.social, after)
        job = fixture.settle(x)
        self.assertEqual(x.b.state()['hp'][0], health[0] - job.ack.value['plan']['damage'])
        self.assertEqual(x.a.call(lambda: x.a.store.state.social), after)
        self.assertFalse(x.a.call(lambda: x.a.e._career_motion_bridge.failures))
        self.assertEqual(x.a.state()['powers'][9], source['powers'][9])
        health = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['hp'], health)
        self.assertEqual(len(fixture.jobs(x, 6301)), 1)

    def test_failed_maintenance_save_records_nothing_and_can_retry(self):
        fixture, x, raw, pending = self.start()
        before = x.a.state()['file']
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('维护写盘失败')) as save:
            self.assertIsNone(x.a.call(lambda: self.maintain(x.a.c.family)))
            save.assert_called_once()
        self.assertEqual(x.a.state()['file'], before)
        self.assertFalse(x.a.call(lambda: getattr(x.a.store, '_motion_family_maintenance', ())))
        self.assertIsNotNone(x.a.call(lambda: self.maintain(x.a.c.family)))
        after = x.a.call(lambda: copy.deepcopy(x.a.store.state.social))
        self.assertIsNone(x.a.call(lambda: self.maintain(x.a.c.family)))
        self.assertEqual(len(x.a.store._motion_family_maintenance), 1)
        fixture.settle(x)
        self.assertEqual(x.a.call(lambda: x.a.store.state.social), after)

    def test_resource_tick_before_or_after_maintenance_keeps_latest_powers(self):
        for first in ('tick', 'maintenance'):
            with self.subTest(first=first):
                fixture, x, raw, pending = self.start(warmup=.5, wait=.4)
                initial = x.a.state()['powers'][4]
                x.now += .11
                x.a.call(x.a.sample)
                x.b.call(x.b.sample)
                if first == 'tick':
                    x.a.call(x.a.c.active[1].power4.poll)
                self.assertIsNotNone(x.a.call(lambda: self.maintain(x.a.c.family)))
                if first == 'maintenance':
                    x.a.call(x.a.c.active[1].power4.poll)
                latest = x.a.state()['powers'][4]
                self.assertGreater(latest[0], initial[0])
                after = x.a.call(lambda: copy.deepcopy(x.a.store.state.social))
                for owner in (x.a, x.b):
                    owner.call(owner.c.fashion_youyu.publish_current)
                fixture.settle(x)
                self.assertEqual(x.a.state()['powers'][4], latest)
                self.assertEqual(x.a.call(lambda: x.a.store.state.social), after)
            self.doCleanups()

    def test_maintenance_does_not_extend_player_snapshot_lifetime(self):
        fixture, x, raw, pending = self.start()
        self.assertIsNotNone(x.a.call(lambda: self.maintain(x.a.c.family)))
        after = x.a.call(lambda: copy.deepcopy(x.a.store.state.social))
        health = x.b.state()['hp']
        x.now = pending.job.deadline + .01
        x.a.call(x.a.sample)
        x.b.call(x.b.sample)
        for owner in (x.a, x.b):
            owner.call(owner.c.fashion_youyu.publish_current)
        def poll():
            with x.a.c.world_mobs.basic_attack_pose():
                return pending.bridge.poll_one(pending.key, pending.bridge.rows[pending.key])
        self.assertEqual(x.a.call(poll), [])
        self.assertFalse(fixture.jobs(x, 6301))
        self.assertEqual(x.b.state()['hp'], health)
        self.assertEqual(x.a.call(lambda: x.a.store.state.social), after)
        self.assertTrue(any('原玩家快照已失效' in row['error'] for row in x.a.e._career_motion_bridge.failures))

    def test_receiver_save_retry_after_maintenance_deals_damage_once(self):
        fixture, x, raw, pending = self.start()
        health = x.b.state()['hp']
        for owner in (x.a, x.b):
            self.assertIsNotNone(owner.call(lambda: self.maintain(owner.c.family)))
        after = x.a.call(lambda: copy.deepcopy(x.a.store.state.social))
        with patch.object(x.b.store, '_commit', side_effect=OSError('受方写盘失败')) as save:
            xiao.weiming.PlayerWeimingTests.ground(x)
            x.flush(3)
            save.assert_called()
            self.assertEqual(x.b.state()['hp'], health)
        x.advance(.3)
        job = fixture.settle(x)
        self.assertEqual(x.b.state()['hp'][0], health[0] - job.ack.value['plan']['damage'])
        self.assertEqual(x.a.call(lambda: x.a.store.state.social), after)
        health = x.b.state()['hp']
        x.a.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.b.state()['hp'], health)

    def test_maintenance_cannot_cover_unrelated_store_or_entry_changes(self):
        fixture, x, raw, pending = self.start()
        self.assertIsNotNone(x.a.call(lambda: self.maintain(x.a.c.family)))
        def reject_changes():
            service = pending.bridge.service
            store = copy.deepcopy(x.a.store.state)
            state = copy.deepcopy(x.a.e.state)
            for kind in ('hp', 'wallet', 'social', 'entry', 'profile', 'scope'):
                with self.subTest(kind=kind):
                    draft = copy.deepcopy(store)
                    if kind == 'hp':
                        draft.powers[0] = (draft.powers[0][0] - 1, draft.powers[0][1])
                    elif kind == 'wallet':
                        draft.wallets['silver'] += 1
                    elif kind == 'social':
                        draft.social['owned_family']['money'] -= 1
                    x.a.store._commit(draft)
                    scope = x.a.e.scope
                    fight = list(x.a.e.profile['fight'])
                    if kind == 'entry':
                        x.a.e.state['status']['foreign'] = True
                    elif kind == 'profile':
                        x.a.e.profile['fight'][37] += 1
                    elif kind == 'scope':
                        x.a.e.scope = (scope[0], scope[1] + 1, *scope[2:])
                    try:
                        with x.a.c.world_mobs.basic_attack_pose(), self.assertRaises(ValueError):
                            service.refresh(pending.job)
                    finally:
                        x.a.e.state = copy.deepcopy(state)
                        x.a.e.scope = scope
                        x.a.e.profile['fight'] = fight
                        x.a.store._commit(copy.deepcopy(store))
        x.a.call(reject_changes)
        fixture.settle(x)

    def test_changed_maintenance_record_cannot_authorize_motion(self):
        fixture, x, raw, pending = self.start()
        self.assertIsNotNone(x.a.call(lambda: self.maintain(x.a.c.family)))
        def corrupt():
            row = x.a.store._motion_family_maintenance[-1]
            row.after.social['owned_family']['money'] += 1
            with x.a.c.world_mobs.basic_attack_pose(), self.assertRaisesRegex(ValueError, '记录已改变'):
                pending.bridge.service.refresh(pending.job)
        x.a.call(corrupt)
        self.assertFalse(fixture.jobs(x, 6301))

    def test_member_maintenance_updates_online_leader_during_ground_wait(self):
        fixture, x, raw, pending = self.start(member=True)
        self.assertIsNotNone(x.a.call(lambda: self.member.maintain_family(ensure_daily=True)))
        after = x.a.call(lambda: copy.deepcopy(x.a.store.state.social))
        self.assertEqual(len(x.a.store._motion_family_maintenance), 1)
        health = x.b.state()['hp']
        job = fixture.settle(x)
        self.assertEqual(x.b.state()['hp'][0], health[0] - job.ack.value['plan']['damage'])
        self.assertEqual(x.a.call(lambda: x.a.store.state.social), after)

    def test_member_committed_journal_survives_file_install_failure(self):
        fixture, x, raw, pending = self.start(member=True)
        with patch('native_purchase_store._finish_family_save', side_effect=OSError('维护日志后安装失败')):
            with self.assertRaisesRegex(OSError, '安装失败'):
                x.a.call(lambda: self.member.maintain_family(ensure_daily=True))
        self.assertEqual(len(x.a.store._motion_family_maintenance), 1)
        after = x.a.call(lambda: copy.deepcopy(x.a.store.state.social))
        fixture.settle(x)
        self.assertEqual(x.a.call(lambda: x.a.store.state.social), after)
        self.assertIsNone(x.a.call(lambda: self.member.maintain_family(ensure_daily=True)))

    def test_weiming_second_rebind_keeps_maintenance_and_resource_tick(self):
        x = xiao.weiming.PlayerWeimingTests()
        x.setUp()
        self.addCleanup(x.doCleanups)
        self.guild(x)
        x.duel()
        x.cast(6400)
        x.settle()
        x.cast(6401)
        x.a.pump()
        original = x.a.call(lambda: next(iter(x.a.e._career_motion_bridge.service.jobs.values())))
        self.assertIsNotNone(x.a.call(lambda: self.maintain(x.a.c.family)))
        after = x.a.call(lambda: copy.deepcopy(x.a.store.state.social))
        before = x.a.state()['powers'][4][0]
        wait = x.a.call(lambda: 1 - x.a.c.active[1].power4.credit + .001)
        self.assertLess(wait, 1)
        x.advance(wait)
        self.assertGreater(x.a.state()['powers'][4][0], before)
        x.settle()
        self.assertFalse(x.a.e._career_motion_bridge.failures)
        self.assertEqual(x.a.call(lambda: x.a.store.state.social), after)
        current = x.a.e._career_motion_bridge.service.rebased[id(original)][1]
        self.assertEqual(current.commit_deadline, original.commit_deadline)
        self.assertEqual(current.store_base.social, after)

    def test_wuji_expired_knockup_rebind_keeps_maintenance_and_resource_tick(self):
        from static.skill_semantics.player_wuji_20261117 import test_main as wuji
        fixture = wuji.PlayerWujiTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        x = fixture.x
        self.guild(x)
        fixture.ready()
        fixture.cast()
        x.a.pump()
        original = x.a.call(lambda: next(iter(x.a.e._career_motion_bridge.service.jobs.values())))
        self.assertIsNotNone(x.a.call(lambda: self.maintain(x.a.c.family)))
        after = x.a.call(lambda: copy.deepcopy(x.a.store.state.social))
        before = x.a.state()['powers'][4][0]
        until = x.now + 2.01
        while x.now < until:
            x.now = min(until, x.now + .4)
            for owner in (x.a, x.b):
                owner.call(owner.sample)
                owner.call(owner.c.fashion_youyu.publish_current)
            for packet in x.a.call(x.a.c.active[1].power4.poll):
                x.a.send(packet)
        self.assertGreater(x.a.state()['powers'][4][0], before)
        job = fixture.finish()
        self.assertTrue(job.ack.accepted, job.ack)
        self.assertFalse(x.a.e._career_motion_bridge.failures)
        self.assertEqual(x.a.call(lambda: x.a.store.state.social), after)
        current = x.a.e._career_motion_bridge.service.rebased[id(original)][1]
        self.assertEqual(current.commit_deadline, original.commit_deadline)
        self.assertEqual(current.store_base.social, after)


if __name__ == '__main__':
    unittest.main()

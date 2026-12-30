"""和光破军部分真人提交后，后续目标失效不回退已提交随机数。"""
import unittest
from unittest.mock import patch

from native_player_combat_heguang_driver_area import AREA
from static.skill_semantics.test_zhenwu_heguang_pojun_driver_area import HeguangPojunDriverAreaTests


class HeguangPojunSettlementTests(unittest.TestCase):
    def setUp(self):
        self.f = HeguangPojunDriverAreaTests()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()

    def test_last_contact_leaving_visibility_preserves_committed_rng_and_yang(self):
        self.check_leaving_contacts((self.f.extra[0],))

    def test_all_contacts_leaving_visibility_keep_npc_damage_without_yang(self):
        self.check_leaving_contacts((self.f.x.b, self.f.extra[0]))

    def test_first_contact_leaving_visibility_still_settles_next_player(self):
        self.check_leaving_contacts((self.f.x.b,))

    def test_submit_wait_restores_committed_rng_then_retries_without_extra_damage(self):
        from native_career_driver_parent import _service
        from native_player_combat_transfer import TransferRejected

        f = self.f
        x = f.x
        target = f.extra[0]
        target_before = target.state()['hp']
        tx = x.a.c.player_combat.tx
        submit = tx.submit
        attempts = []

        def wait_for_incoming(key, lease, payload, *, deadline):
            if payload.get('pojun_apply') and lease.actor == target.e.actor:
                attempts.append(key)
                raise TransferRejected('先处理本owner已收到的玩家命中')
            return submit(key, lease, payload, deadline=deadline)

        with patch.object(tx, 'submit', side_effect=wait_for_incoming):
            f.wait_for(lambda: bool(attempts))
            job = x.a.call(lambda: _service(x.a.e).active['pending'])
            expected_rng = job[AREA]['rng_after_npc']
            self.assertEqual(x.a.call(lambda: x.a.c.world_mobs.rng.getstate()), expected_rng)
            self.assertEqual(len(job[AREA]['committed']), 1)
            self.assertEqual(len(f.jobs(1)), 1)
            self.assertNotIn('player_request', job)
            self.assertIsNone(tx.active)
            self.assertEqual(target.state()['hp'], target_before)
            self.assertEqual(x.a.state()['powers'][10], (0, 3))
            mobs = x.a.state()['mobs']['mobs']
            first_hp = x.b.state()['hp']

        f.wait_for(lambda: len(f.jobs(1)) == 2 and all(item.status == 'settled' for item in f.jobs(1)))
        self.assertTrue(all(item.target_committed and item.ack.accepted and item.ack.value['hit']
                            for item in f.jobs(1)))
        self.assertLess(target.state()['hp'][0], target_before[0])
        self.assertEqual(x.b.state()['hp'], first_hp)
        self.assertEqual(x.a.state()['mobs']['mobs'], mobs)
        self.assertEqual(x.a.state()['powers'][10], (1, 3))
        self.assertEqual(x.a.call(lambda: x.a.c.world_mobs.rng.getstate()), expected_rng)

    def check_leaving_contacts(self, leaving):
        from native_player_combat_driver import accept
        from native_career_driver_parent import _service

        f = self.f
        x = f.x
        targets = x.b, f.extra[0]
        before = {owner.e.actor: owner.state()['hp'] for owner in targets}
        captured = {}

        def leave(target):
            target.x += 100000
            target.sample()
            target.c.fashion_youyu.publish_current()

        def accept_then_leave(service, active, job, *, peer=None):
            target = next((owner for owner in leaving if owner.e.actor == peer.lease.actor), None)
            if job[AREA]['applying'] and target is not None:
                self.assertEqual(len(job[AREA]['committed']),
                    sum(owner.e.actor < target.e.actor and owner not in leaving for owner in targets))
                self.assertNotEqual(job[AREA]['rng_after_npc'],
                    service.manager.transfers.jobs[job[AREA]['contacts'][target.e.actor][1]].request.payload['rng'])
                captured.update(job=job, raw=job['raw'], expected_rng=job[AREA]['rng_after_npc'])
                target.call(lambda: leave(target))
            return accept(service, active, job, peer=peer)

        with patch('native_player_combat_driver.accept', side_effect=accept_then_leave):
            f.wait_for(lambda: bool(captured) and x.a.call(lambda: _service(x.a.e).active['pending'] is None))

        for owner in targets:
            if owner in leaving:
                self.assertEqual(owner.state()['hp'], before[owner.e.actor])
            else:
                self.assertLess(owner.state()['hp'][0], before[owner.e.actor][0])
        self.assertEqual(x.a.state()['powers'][10], (0, 3))
        self.assertEqual(len(f.jobs(1)), len(targets) - len(leaving))
        self.assertEqual({actor for actor, _ in captured['job'][AREA]['committed']},
                         {owner.e.actor for owner in targets if owner not in leaving})
        mobs = x.a.state()['mobs']['mobs']
        for actor in f.npc_inside:
            self.assertLess(mobs[actor]['hp'][0], f.driver_npc_hp_before[actor])
        for actor in f.npc_outside:
            self.assertEqual(mobs[actor]['hp'][0], f.driver_npc_hp_before[actor])
        self.assertEqual(x.a.call(lambda: x.a.c.world_mobs.rng.getstate()), captured['expected_rng'])

        hp_after = tuple(owner.state()['hp'] for owner in targets)
        powers_after = x.a.state()['powers']
        with patch.object(x.a.store, '_commit', side_effect=AssertionError('已结算影击不可重写存档')):
            self.assertEqual(x.a.call(lambda: x.a.c.world_mobs.accepted([captured['raw']])), [])
        self.assertEqual(tuple(owner.state()['hp'] for owner in targets), hp_after)
        self.assertEqual(x.a.state()['powers'], powers_after)
        self.assertEqual(x.a.state()['mobs']['mobs'], mobs)
        self.assertEqual(x.a.call(lambda: x.a.c.world_mobs.rng.getstate()), captured['expected_rng'])


class EmpoweredHeguangPojunSettlementTests(HeguangPojunSettlementTests):
    def setUp(self):
        self.f = HeguangPojunDriverAreaTests()
        self.addCleanup(self.f.doCleanups)
        self.f.prepare(empowered=True)


if __name__ == '__main__':
    unittest.main()

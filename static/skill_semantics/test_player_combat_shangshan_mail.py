"""枭野奖励邮件入库与上善追打地形等待交错。"""
import copy
import unittest
from unittest.mock import patch

from native_family_drunk_mail import FamilyDrunkMail
from native_player_combat_skills import SHANGSHAN
from static.skill_semantics import test_player_combat_shangshan as fixture
from static.world_mobs.test_world_mob_runtime import request


class ShangshanMailTests(unittest.TestCase):
    def setUp(self):
        self.mail_poll = FamilyDrunkMail.poll_gift_mail
        polling = patch.object(FamilyDrunkMail, 'poll_gift_mail', return_value=[])
        polling.start()
        self.addCleanup(polling.stop)
        self.fixture = fixture.XiaoyeShangshanTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.x = self.fixture.x

    def start(self):
        x = self.x
        self.fixture.attack()
        x.flush(7)
        incoming, counter = x.service.transfers.jobs.values()
        self.assertTrue(incoming.ack.accepted and counter.ack.accepted)
        x.advance(1.75)
        raw = request(SHANGSHAN, 1262, 0, actor=x.b.e.actor, direction=3.14)
        x.b.dispatch(raw)
        x.flush(3)
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']))
        pending = x.b.call(lambda: next(iter(x.b.e._career_motion_bridge.rows.values()))['pending'])
        key = f'p.{self.fixture.week}'
        self.assertNotIn(key, x.b.call(lambda: x.b.store.state.social['xiaoye_rewards']))
        return raw, pending, key

    def deliver(self):
        x = self.x
        def poll():
            mailbox = x.b.c.family_drunk.mailbox
            mailbox.next_gift_poll = 0
            return self.mail_poll(mailbox)
        return x.b.call(poll)

    def settle(self, raw, pending, key):
        x = self.x
        health = x.a.state()['hp'][0]
        rewards = x.b.call(lambda: copy.deepcopy(x.b.store.state.social['xiaoye_rewards']))
        self.assertIn(key, rewards)
        x.flush(2)
        current = x.b.call(lambda: x.b.e._career_motion_bridge.rows[pending.key]['pending'].job)
        self.assertEqual(current.ticket, pending.job.ticket)
        self.assertEqual(current.commit_deadline, pending.job.commit_deadline)
        self.assertEqual(current.store_base.social['xiaoye_rewards'], rewards)
        fixture.answer_pursuit_ground(self, x.b)
        x.flush(7)
        self.assertEqual(len(x.service.transfers.jobs), 3)
        pursuit = list(x.service.transfers.jobs.values())[-1]
        self.assertTrue(pursuit.target_committed and pursuit.ack.accepted)
        self.assertEqual(x.a.state()['hp'][0], health - pursuit.ack.value['plan']['damage'])
        self.assertEqual(x.b.call(lambda: x.b.store.state.social['xiaoye_rewards']), rewards)
        self.assertFalse(x.b.call(lambda: x.b.e._career_motion_bridge.failures))
        health = x.a.state()['hp']
        x.b.dispatch(raw)
        x.flush(3)
        self.assertEqual(x.a.state()['hp'], health)
        self.assertEqual(len(x.service.transfers.jobs), 3)

    def test_mail_delivery_during_pursuit_ground_wait_preserves_reward_and_hits_once(self):
        raw, pending, key = self.start()
        self.assertTrue(self.deliver())
        self.settle(raw, pending, key)

    def test_failed_mail_save_retries_without_repeating_reward_or_pursuit(self):
        raw, pending, key = self.start()
        x = self.x
        before = x.b.state()['file']
        records = x.b.call(lambda: len(getattr(x.b.store, '_motion_family_maintenance', ())))
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('枭野奖励写盘失败')) as save:
            self.assertEqual(self.deliver(), [])
            save.assert_called_once()
        self.assertEqual(x.b.state()['file'], before)
        self.assertEqual(x.b.call(lambda: len(getattr(x.b.store, '_motion_family_maintenance', ()))), records)
        self.assertTrue(self.deliver())
        self.assertEqual(x.b.call(lambda: len(x.b.store._motion_family_maintenance)), records + 1)
        self.assertEqual(self.deliver(), [])
        self.assertEqual(x.b.call(lambda: len(x.b.store._motion_family_maintenance)), records + 1)
        self.settle(raw, pending, key)


if __name__ == '__main__':
    unittest.main()

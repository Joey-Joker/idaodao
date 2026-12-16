"""真实会话的成功慢Store和跨断线ACK；终态历史只在无待交付时清理。"""
import unittest
from unittest.mock import patch
from static.skill_semantics import test_player_combat_session as fixture


class PlayerCombatLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.x=fixture.PlayerCombatSessionTests()
        self.x.setUp();self.addCleanup(self.x.doCleanups)

    def send_pending(self,owner):
        packets=owner.call(lambda:owner.c.player_combat.poll())
        for packet in packets:owner.send(packet)

    def test_successful_slow_receiver_store_finishes_exact_ack_without_rehit(self):
        x=self.x;x.duel();before_a=x.a.state();before_b=x.b.state()
        x.cast();x.a.pump()
        write=x.b.store._commit
        def slow_store(draft):
            write(draft)
            x.now+=1.1
        with patch.object(x.b.store,'_commit',side_effect=slow_store)as saves:
            self.send_pending(x.b)
            self.assertEqual(saves.call_count,1)
        jobs=list(x.service.transfers.jobs.values());self.assertEqual(len(jobs),1)
        job=jobs[0]
        self.assertTrue(job.target_committed);self.assertTrue(job.ack.accepted)
        self.assertEqual(job.status,'acknowledged');self.assertLess(x.b.state()['hp'][0],before_b['hp'][0])
        saved=x.b.state()['file']
        self.send_pending(x.a)
        self.assertEqual(job.status,'settled')
        settled=x.a.state()
        self.assertEqual(settled['powers'][9],(before_a['powers'][9][0]+10,before_a['powers'][9][1]))
        self.assertEqual(settled['powers'][3],(before_a['powers'][3][0]+5,before_a['powers'][3][1]))
        self.send_pending(x.a);self.send_pending(x.b)
        self.assertEqual(x.a.state()['powers'],settled['powers']);self.assertEqual(x.b.state()['file'],saved)

    def test_target_close_retains_success_ack_then_source_close_reclaims_history(self):
        x=self.x;x.duel();before_a=x.a.state();x.cast();x.a.pump();self.send_pending(x.b)
        jobs=list(x.service.transfers.jobs.values());self.assertEqual(len(jobs),1)
        job=jobs[0];token=job.request.token
        self.assertTrue(job.target_committed);self.assertTrue(job.ack.accepted)
        saved=x.b.state()['file'];path=x.b.store.path
        x.b.close()
        self.assertIs(x.service.transfers.jobs.get(token),job)
        self.assertEqual(job.status,'acknowledged')
        self.send_pending(x.a)
        self.assertEqual(job.status,'settled')
        self.assertEqual(x.a.state()['powers'][9],(before_a['powers'][9][0]+10,before_a['powers'][9][1]))
        self.assertEqual(path.read_bytes(),saved)
        x.a.close()
        self.assertEqual(x.service.transfers.bindings,{})
        self.assertEqual(list(x.service.transfers.jobs),[])
        self.assertEqual(x.service.transfers.reserved,{})

    def test_simultaneous_countercast_rejects_before_cost_and_first_hit_still_settles(self):
        x=self.x;x.duel();before_a=x.a.state();x.cast();x.a.pump()
        self.assertTrue(x.a.call(lambda:x.a.c.player_combat.blocked))
        before_b=x.b.state()
        raw=fixture.skill_request(fixture.ROOT,88,x.a.role['actor_id'],
                                  actor=x.b.role['actor_id'],direction=0.)
        replies=x.b.dispatch(raw)
        self.assertTrue(any(packet[4:8]==bytes.fromhex('0000017d')for packet in replies))
        after_b=x.b.state()
        for key in('file','hp','powers','entry','cooldowns'):
            self.assertEqual(after_b[key],before_b[key],key)
        self.assertNotIn((fixture.ROOT,88),x.b.call(lambda:dict(x.b.c.world_mobs.casts)))
        self.send_pending(x.b);self.send_pending(x.a)
        jobs=list(x.service.transfers.jobs.values());self.assertEqual(len(jobs),1)
        self.assertTrue(jobs[0].target_committed);self.assertTrue(jobs[0].ack.accepted)
        self.assertEqual(jobs[0].status,'settled')
        self.assertLess(x.b.state()['hp'][0],before_b['hp'][0])
        self.assertEqual(x.a.state()['powers'][9],(before_a['powers'][9][0]+10,before_a['powers'][9][1]))


if __name__=='__main__':unittest.main()

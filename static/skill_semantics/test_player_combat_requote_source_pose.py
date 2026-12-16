"""LOCAL：DEFAULT Request签发时锁定真实原点，重试使用受方当前位置。

源随后移动不取消此主击；不据DEFAULT包声称剑气已实际飞出。旧验证JSON
source_pose_validation和source_pose_receiver_first_validation保留原失败观察；
其中“移动应负ACK”的旧假设已由原文核对后的本地主击契约纠正，不代表生产缺陷。
"""
import copy,json,math,unittest
from unittest.mock import patch
from static.skill_semantics import test_player_combat_requote_lifetime as lifetime


class PlayerCombatRequoteSourcePoseTests(unittest.TestCase):
    setUp=lifetime.PlayerCombatRequoteLifetimeTests.setUp
    flush=lifetime.PlayerCombatRequoteLifetimeTests.flush
    advance=lifetime.PlayerCombatRequoteLifetimeTests.advance
    duel=lifetime.PlayerCombatRequoteLifetimeTests.duel
    cast=lifetime.PlayerCombatRequoteLifetimeTests.cast
    failed_first_store=lifetime.PlayerCombatRequoteLifetimeTests.failed_first_store
    assert_frozen_request=lifetime.PlayerCombatRequoteLifetimeTests.assert_frozen_request
    quotation_spy=staticmethod(lifetime.PlayerCombatRequoteLifetimeTests.quotation_spy)
    player_commits=staticmethod(lifetime.PlayerCombatRequoteLifetimeTests.player_commits)

    def _source_moves_before_retry(self,*,receiver_first,publish_source=False):
        quoted=[]
        with self.quotation_spy(quoted):
            raw,job,source,a0,b0=self.failed_first_store()
            request=job.request;observed=source.observed_at;signature=source.signature
            rng=copy.deepcopy(request.payload['rng']);position=tuple(source.context['position'])
            self.now+=.3;self.a.x+=2500
            self.a.call(self.a.sample);self.b.call(self.b.sample)
            actual=self.a.call(lambda:tuple(self.a.c.world_mobs._sample()['physical_position']))
            target=self.b.call(lambda:tuple(self.b.c.world_mobs._sample()['physical_position']))
            self.assertEqual(actual[0],position[0]+2500)
            self.assertGreater(math.dist(actual,target),2000)
            if publish_source:
                self.assertTrue(self.a.call(lambda:self.a.c.fashion_youyu.publish_current()))
                lease=self.a.call(lambda:self.a.c.player_combat.lease)
                current=self.casts.snapshots[lease.token]
                self.assertIsNot(current,source)
                self.assertEqual(tuple(current.context['position'])[:3],actual)
                grant=self.service.relations.grants[request.payload['relation']]
                self.assertIs(grant.source_snapshot,source)
                self.assertEqual(tuple(grant.source_snapshot.context['position']),position)
            with patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:
                if not receiver_first:self.a.pump()
                self.b.pump();self.a.pump()
                committed=len(self.player_commits(writer,quoted))
                after_a=self.a.state();after_b=self.b.state()
                after_rng=self.a.call(lambda:self.a.c.world_mobs.rng.getstate())
                self.assertTrue(job.target_committed);self.assertIsNotNone(job.ack)
                self.assertTrue(job.ack.accepted,job.ack.error);self.assertEqual(job.status,'settled')
                self.assertEqual(committed,1);self.assertEqual(len(quoted),2)
                self.assertEqual([q['rng']for q in quoted],[rng,rng])
                self.assertEqual(quoted[0]['value']['after_rng'],quoted[1]['value']['after_rng'])
                plan=job.ack.value['plan']
                self.assertEqual(plan['distance'],math.dist(position[:3],target))
                self.assertEqual(tuple(plan['expected_hp']),b0['hp'])
                self.assertGreater(plan['damage'],0)
                self.assertEqual(after_b['hp'],(b0['hp'][0]-plan['damage'],b0['hp'][1]))
                self.assertEqual(after_a['powers'][9],(a0['powers'][9][0]+10,a0['powers'][9][1]))
                self.assertEqual(after_a['powers'][3],(a0['powers'][3][0]+5,a0['powers'][3][1]))
                self.assertEqual(after_rng,job.ack.value['after_rng']);self.assertNotEqual(after_rng,rng)
                self.a.dispatch(raw);self.flush(2)
                self.assertEqual(len(self.player_commits(writer,quoted)),1)
                self.assertEqual(len(quoted),2)
                self.assertEqual(self.b.state()['hp'],after_b['hp'])
                self.assertEqual(self.a.state()['powers'][9],after_a['powers'][9])
                self.assertEqual(self.a.state()['powers'][3],after_a['powers'][3])
                self.assertEqual(self.a.call(lambda:self.a.c.world_mobs.rng.getstate()),after_rng)
            print(json.dumps(dict(event='retry_after_actual_source_move',receiver_first=receiver_first,
                source_published_new_snapshot=publish_source,source_position_before=position,
                source_position_now=actual,target_position=target,actual_distance=math.dist(actual,target),
                quoted_distance=plan['distance'],
                status=job.status,target_committed=job.target_committed,
                ack_accepted=None if job.ack is None else job.ack.accepted,
                ack_error=None if job.ack is None else job.ack.error,target_commits=committed,
                target_hp_before=b0['hp'],target_hp_after=after_b['hp'],
                source_yin_before=a0['powers'][9],source_yin_after=after_a['powers'][9],
                source_dp_before=a0['powers'][3],source_dp_after=after_a['powers'][3],
                source_rng_unchanged=after_rng==rng,request_age=self.now-request.created,
                request_duration=request.deadline-request.created,
                source_snapshot_unchanged=source.observed_at==observed and source.signature==signature),
                ensure_ascii=False),flush=True)
            self.assert_frozen_request(job,request,source,observed,signature,rng)

    def test_source_first_retry_uses_signed_origin_and_commits_only_once(self):
        self._source_moves_before_retry(receiver_first=False)

    def test_receiver_first_retry_uses_signed_origin_without_cross_owner_read(self):
        self._source_moves_before_retry(receiver_first=True)

    def test_new_source_view_keeps_request_original_snapshot_and_origin(self):
        self._source_moves_before_retry(receiver_first=True,publish_source=True)


if __name__=='__main__':unittest.main()

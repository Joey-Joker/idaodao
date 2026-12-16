"""真实owner重试生命周期：保留源快照，不延长原phase，不放过真实换图。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_player_combat_session as fixture
from static.skill_semantics import test_player_combat_requote_session as requote


class PlayerCombatRequoteLifetimeTests(unittest.TestCase):
    # 直接复用初始化方法，使全部线程/临时Store清理注册在当前实际运行的TestCase。
    setUp=fixture.PlayerCombatSessionTests.setUp
    flush=fixture.PlayerCombatSessionTests.flush
    advance=fixture.PlayerCombatSessionTests.advance
    duel=fixture.PlayerCombatSessionTests.duel
    cast=fixture.PlayerCombatSessionTests.cast
    quotation_spy=staticmethod(requote.PlayerCombatRequoteSessionTests.quotation_spy)
    player_commits=staticmethod(requote.PlayerCombatRequoteSessionTests.player_commits)

    def send_pending(self,owner):
        for packet in owner.call(lambda:owner.c.player_combat.poll()):owner.send(packet)

    def failed_first_store(self):
        self.duel();a0=self.a.state();b0=self.b.state();raw,_=self.cast();self.a.pump()
        jobs=list(self.service.transfers.jobs.values());self.assertEqual(len(jobs),1)
        job=jobs[0];request=job.request
        self.original_timing=(request.created,request.deadline,
            self.a.call(lambda:self.a.c.player_combat.sources[request.key].phase['expires']))
        grant=self.service.relations.grants[request.payload['relation']]
        source=grant.source_snapshot
        with patch.object(self.b.store,'_commit',side_effect=OSError('receiver first Store unavailable')):
            self.b.pump()
        self.assertEqual(job.status,'pending');self.assertIsNone(job.ack)
        self.assertFalse(job.target_committed)
        self.assertEqual(self.b.state()['file'],b0['file']);self.assertEqual(self.b.state()['hp'],b0['hp'])
        self.assertEqual(self.a.state()['powers'][9],a0['powers'][9])
        self.assertEqual(self.a.call(lambda:self.a.c.world_mobs.rng.getstate()),request.payload['rng'])
        return raw,job,source,a0,b0

    def assert_frozen_request(self,job,request,source,observed,signature,rng):
        self.assertIs(job.request,request)
        self.assertEqual((request.created,request.deadline),self.original_timing[:2])
        self.assertEqual(request.deadline,self.original_timing[2])
        self.assertEqual(request.deadline-request.created,5.)
        self.assertEqual(request.payload['rng'],rng)
        self.assertEqual(source.observed_at,observed);self.assertEqual(source.signature,signature)
        from fashion_youyu_effects import _snapshot_hash
        self.assertEqual(source.signature,_snapshot_hash(source))

    def test_retry_after_one_second_keeps_source_snapshot_deadline_rng_and_hits_once(self):
        quoted=[]
        with self.quotation_spy(quoted):
            raw,job,source,a0,b0=self.failed_first_store()
            request=job.request;observed=source.observed_at;signature=source.signature
            rng=copy.deepcopy(request.payload['rng'])
            self.assertEqual(len(quoted),1)
            self.now+=1.1
            self.a.call(self.a.sample);self.b.call(self.b.sample)
            self.a.pump()
            self.assertTrue(self.service.relations.duels,'等待ACK的源视图1秒过期不能提前撤销5秒主击')
            self.assertEqual(job.status,'pending');self.assertIsNone(job.ack)
            current=self.service.relations.grants[request.payload['relation']]
            self.assertIs(current.source_snapshot,source)
            self.assert_frozen_request(job,request,source,observed,signature,rng)
            self.assertEqual(self.a.call(lambda:self.a.c.world_mobs.rng.getstate()),rng)
            with patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:
                self.b.pump()
                self.assertTrue(job.target_committed);self.assertTrue(job.ack.accepted,job.ack.error)
                self.assertTrue(self.service.relations.duels,'成功ACK等待源owner结算时仍须保留真实切磋')
                self.assertIn(request.payload['relation'],self.service.relations.grants)
                current=self.service.relations.grants[request.payload['relation']]
                self.assertIs(current.source_snapshot,source)
                self.assert_frozen_request(job,request,source,observed,signature,rng)
                self.assertEqual(len(self.player_commits(writer,quoted)),1)
                self.send_pending(self.a)
                self.assertEqual(job.status,'settled')
                try:self.a.call(lambda:self.service.relations._pair(self.a.c.player_combat.lease,self.b.c.player_combat.lease))
                except ValueError as error:strict_pair_result=str(error)
                else:strict_pair_result='accepted'
                print('settled strict original-579 pair: '+strict_pair_result,flush=True)
                self.assertTrue(self.service.relations.duels,'源方完成一次结算不能因旧视图结束切磋；'+strict_pair_result)
                after_a=self.a.state();after_b=self.b.state()
                self.assertEqual(after_a['powers'][9],(a0['powers'][9][0]+10,a0['powers'][9][1]))
                self.assertEqual(after_a['powers'][3],(a0['powers'][3][0]+5,a0['powers'][3][1]))
                self.assertEqual(after_b['hp'][0],b0['hp'][0]-job.ack.value['plan']['damage'])
                self.assertGreater(job.ack.value['plan']['damage'],0)
                self.assertEqual(self.a.call(lambda:self.a.c.world_mobs.rng.getstate()),job.ack.value['after_rng'])
                self.a.dispatch(raw);self.flush(2)
                self.assertEqual(len(self.player_commits(writer,quoted)),1)
                self.assertEqual(self.a.state()['powers'][9],after_a['powers'][9])
                self.assertEqual(self.a.state()['powers'][3],after_a['powers'][3])
                self.assertEqual(self.b.state()['hp'],after_b['hp'])
                self.assertEqual(self.a.call(lambda:self.a.c.world_mobs.rng.getstate()),job.ack.value['after_rng'])
        self.assertEqual(len(quoted),2);self.assertEqual([q['rng']for q in quoted],[rng,rng])
        self.assertEqual(quoted[0]['value']['after_rng'],quoted[1]['value']['after_rng'])
        self.assert_frozen_request(job,request,source,observed,signature,rng)

    def test_retry_past_original_deadline_never_commits_or_grants_hit_resources(self):
        quoted=[]
        with self.quotation_spy(quoted):
            _,job,source,a0,b0=self.failed_first_store()
            request=job.request;observed=source.observed_at;signature=source.signature
            rng=copy.deepcopy(request.payload['rng'])
            self.now=request.deadline+.01
            self.a.call(self.a.sample);self.b.call(self.b.sample)
            with patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:
                self.send_pending(self.a);self.send_pending(self.b);self.send_pending(self.a)
                self.assertEqual(writer.call_count,0)
            self.assertEqual(job.status,'settled');self.assertFalse(job.target_committed)
            self.assertFalse(job.ack.accepted);self.assertIn('过期',job.ack.error)
            self.assertEqual(self.b.state()['file'],b0['file']);self.assertEqual(self.b.state()['hp'],b0['hp'])
            self.assertEqual(self.a.state()['powers'][9],a0['powers'][9])
            self.assertEqual(self.a.state()['powers'][3],a0['powers'][3])
            self.assertEqual(self.a.call(lambda:self.a.c.world_mobs.rng.getstate()),rng)
            self.assert_frozen_request(job,request,source,observed,signature,rng)
        self.assertEqual(len(quoted),1)

    def test_actual_scene_transfer_during_retry_retires_duel_without_damage_or_gain(self):
        from native_travel_catalog import route
        quoted=[]
        with self.quotation_spy(quoted):
            _,job,source,a0,b0=self.failed_first_store()
            request=job.request;observed=source.observed_at;signature=source.signature
            rng=copy.deepcopy(request.payload['rng']);self.now+=.3
            self.a.call(self.a.sample);self.b.call(self.b.sample)
            with patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:
                self.b.call(lambda:self.b.c.transfer_scene(route(39)['location'],prepare=False))
                self.send_pending(self.a);self.send_pending(self.a)
                self.assertEqual(writer.call_count,0)
            self.assertEqual(job.status,'settled');self.assertFalse(job.target_committed)
            self.assertFalse(job.ack.accepted);self.assertFalse(self.service.relations.duels)
            self.assertIsNone(self.b.call(lambda:self.b.c.player_combat))
            self.assertEqual(self.b.state()['file'],b0['file']);self.assertEqual(self.b.state()['hp'],b0['hp'])
            self.assertEqual(self.a.state()['powers'][9],a0['powers'][9])
            self.assertEqual(self.a.state()['powers'][3],a0['powers'][3])
            self.assertEqual(self.a.call(lambda:self.a.c.world_mobs.rng.getstate()),rng)
            self.assert_frozen_request(job,request,source,observed,signature,rng)
        self.assertEqual(len(quoted),1)


if __name__=='__main__':unittest.main()

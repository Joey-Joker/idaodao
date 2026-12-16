"""真实socket保留可见性：有新Terrain采样的pending源不能被583移除。"""
from contextlib import contextmanager,ExitStack
import copy,json,time,unittest
from unittest.mock import patch
from native_raid_actor_protocol import LEAVE
from static.skill_semantics import test_player_combat_requote_lifetime as lifetime
from static.skill_semantics import test_player_combat_session as session


class PlayerCombatPendingVisibilityTests(unittest.TestCase):
    setUp=lifetime.PlayerCombatRequoteLifetimeTests.setUp
    flush=lifetime.PlayerCombatRequoteLifetimeTests.flush
    advance=lifetime.PlayerCombatRequoteLifetimeTests.advance
    duel=lifetime.PlayerCombatRequoteLifetimeTests.duel
    cast=lifetime.PlayerCombatRequoteLifetimeTests.cast
    failed_first_store=lifetime.PlayerCombatRequoteLifetimeTests.failed_first_store
    assert_frozen_request=lifetime.PlayerCombatRequoteLifetimeTests.assert_frozen_request
    quotation_spy=staticmethod(lifetime.PlayerCombatRequoteLifetimeTests.quotation_spy)
    player_commits=staticmethod(lifetime.PlayerCombatRequoteLifetimeTests.player_commits)

    @contextmanager
    def publication_measurement(self):
        import fashion_youyu_cast as casts
        records=[]
        def timed(kind,actor,function):
            def invoke(*args,**kwargs):
                at=time.perf_counter()
                try:return function(*args,**kwargs)
                finally:records.append(dict(kind=kind,actor=actor(args),seconds=time.perf_counter()-at,at=self.now))
            return invoke
        with ExitStack()as stack:
            for owner in(self.a,self.b):
                current=owner.c.fashion_youyu
                stack.enter_context(patch.object(current,'publish_current',side_effect=timed('publish',
                    lambda args,actor=owner.role['actor_id']:actor,current.publish_current)))
            stack.enter_context(patch.object(casts,'capture',side_effect=timed('capture',lambda args:args[1].actor,casts.capture)))
            yield records

    def test_fresh_pending_source_stays_visible_then_retry_and_next_cast_hit_once(self):
        quoted=[]
        with self.quotation_spy(quoted):
            _,job,source,a0,b0=self.failed_first_store()
            request=job.request;observed=source.observed_at;signature=source.signature
            rng=copy.deepcopy(request.payload['rng']);sent=[]
            with self.publication_measurement()as measured:
                with patch.object(self.b.store,'_commit',side_effect=OSError('receiver Store remains unavailable')):
                    for _ in range(6):
                        self.now+=.2
                        self.a.call(self.a.sample);self.b.call(self.b.sample)
                        self.a.pump();sent.extend(self.b.pump())
            actor=self.a.role['actor_id'];leaves=[raw for raw in sent
                if int.from_bytes(raw[4:8],'big')==LEAVE and int.from_bytes(raw[12:20],'big')==actor]
            a_lease=self.a.call(lambda:self.a.c.player_combat.lease)
            b_lease=self.b.call(lambda:self.b.c.player_combat.lease)
            a_view=self.peers.views[a_lease.token][0]
            report=dict(event='pending_visibility_actual_socket',elapsed=self.now-request.created,
                wire_leave_mid=hex(LEAVE),source_leave_count=len(leaves),
                mids=[hex(int.from_bytes(raw[4:8],'big'))for raw in sent],
                source_shown_to_target=a_view.key(a_lease)in self.peers.shown.get(b_lease.token,{}),
                source_view_age=self.now-self.peers.views[a_lease.token][1],
                source_capture_count=sum(r['kind']=='capture'and r['actor']==actor for r in measured),
                source_publish_count=sum(r['kind']=='publish'and r['actor']==actor for r in measured),
                capture_seconds=sum(r['seconds']for r in measured if r['kind']=='capture'),
                publish_seconds=sum(r['seconds']for r in measured if r['kind']=='publish'),calls=measured)
            print(json.dumps(report,ensure_ascii=False),flush=True)
            self.assertEqual(job.status,'pending');self.assertIsNone(job.ack)
            self.assert_frozen_request(job,request,source,observed,signature,rng)
            self.assertEqual(self.b.state()['hp'],b0['hp'])
            self.assertEqual(self.a.state()['powers'][9],a0['powers'][9])
            self.assertEqual(leaves,[],'双方每0.2秒有真实采样，等待Store重试不能发送源玩家离场')
            self.assertTrue(report['source_shown_to_target']);self.assertTrue(self.service.relations.duels)
            self.a.call(lambda:self.service.relations._pair(a_lease,b_lease))
            with patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:
                self.advance(.3);self.flush(2)
                self.assertTrue(job.ack.accepted,job.ack.error);self.assertEqual(job.status,'settled')
                self.assertEqual(len(self.player_commits(writer,quoted)),1)
            self.assertEqual(self.b.state()['hp'][0],b0['hp'][0]-job.ack.value['plan']['damage'])
            self.assertEqual(self.a.state()['powers'][9][0],a0['powers'][9][0]+10)
            self.assertEqual(self.a.state()['powers'][3][0],a0['powers'][3][0]+5)
            self.assertEqual(self.a.call(lambda:self.a.c.world_mobs.rng.getstate()),job.ack.value['after_rng'])
            # 沿实际冷却账本推进时间；不清除或改写任何冷却。
            cooldown=self.a.call(lambda:max(self.a.c.world_mobs.cooldowns.values(),default=self.now))
            self.advance(max(0.,cooldown-self.now)+.5)
            before_a=self.a.state();before_b=self.b.state();self.cast(flow=72);self.flush(4)
            jobs=list(self.service.transfers.jobs.values());self.assertEqual(len(jobs),2)
            second=next(j for j in jobs if j is not job)
            self.assertTrue(second.ack.accepted,second.ack.error);self.assertEqual(second.status,'settled')
            self.assertEqual(self.b.state()['hp'][0],before_b['hp'][0]-second.ack.value['plan']['damage'])
            self.assertEqual(self.a.state()['powers'][9][0],before_a['powers'][9][0]+10)
            self.assertEqual(self.a.state()['powers'][3][0],before_a['powers'][3][0]+5)

    def test_pending_source_without_real_sample_is_not_kept_fresh(self):
        _,job,source,a0,b0=self.failed_first_store()
        lease=self.a.call(lambda:self.a.c.player_combat.lease)
        observed=source.observed_at;signature=source.signature
        # 不伪造player_sample返回值；停止源采样，直接让真实Terrain的一秒窗口过期。
        self.now+=1.1;self.b.call(self.b.sample)
        self.assertIsNone(self.a.call(lambda:self.a.c.world_mobs._sample()))
        with self.publication_measurement()as measured:
            self.a.pump();sent=self.b.pump();self.a.pump()
        actor=self.a.role['actor_id']
        leaves=[raw for raw in sent if int.from_bytes(raw[4:8],'big')==LEAVE
                and int.from_bytes(raw[12:20],'big')==actor]
        print(json.dumps(dict(event='pending_source_actual_sample_expired',leave_count=len(leaves),
            view_exists=lease.token in self.peers.views,source_capture_count=sum(
                r['kind']=='capture'and r['actor']==actor for r in measured),calls=measured),ensure_ascii=False),flush=True)
        self.assertNotIn(lease.token,self.peers.views)
        self.assertNotIn(lease.token,self.casts.snapshots)
        self.assertEqual(sum(r['kind']=='capture'and r['actor']==actor for r in measured),0)
        self.assertEqual(len(leaves),1)
        self.assertFalse(job.target_committed);self.assertFalse(job.ack.accepted)
        self.assertEqual(self.b.state()['hp'],b0['hp'])
        self.assertEqual(self.a.state()['powers'][9],a0['powers'][9])
        self.assertEqual(source.observed_at,observed);self.assertEqual(source.signature,signature)

    def test_player_poll_without_pending_transfer_adds_no_publish_or_capture(self):
        self.assertFalse(self.service.transfers.jobs)
        with self.publication_measurement()as measured:
            for _ in range(6):
                self.now+=.2;self.a.call(self.a.sample);self.b.call(self.b.sample)
                self.a.call(lambda:self.a.c.player_combat.poll())
                self.b.call(lambda:self.b.c.player_combat.poll())
        self.assertEqual(measured,[],'普通空player poll不能另发View或capture')
        # 真实原172解码后的非玩家目标由原NPC路径负责；player preflight不建事务。
        from skill_protocol import decode_cast_request
        target=(2<<48)+888
        raw=session.skill_request(session.ROOT,89,target,actor=self.a.role['actor_id'],direction=0.)
        request=decode_cast_request(raw)
        with self.publication_measurement()as measured:
            self.assertIsNone(self.a.call(lambda:self.a.c.player_combat.preflight(request)))
            self.a.call(lambda:self.a.c.player_combat.poll())
        print(json.dumps(dict(event='inactive_player_poll_no_added_capture',empty_polls=12,
            non_player_preflight=True,publish_capture_count=len(measured)),ensure_ascii=False),flush=True)
        self.assertEqual(measured,[])
        self.assertFalse(self.service.transfers.jobs)


if __name__=='__main__':unittest.main()

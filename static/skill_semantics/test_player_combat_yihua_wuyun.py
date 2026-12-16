"""五韵五次独立输入的双连接、受方 Store 与 ACK 回归。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_player_combat_session as session
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_skills import YIHUA_WUYUN as ROOT,YIHUA_WUYUN_LEAVES as STAGES
from native_player_combat_yihua_wuyun import MINGYU_POLICY
from native_yihua_mechanics import LOCAL_WUYUN_SUPPRESSION


class WuyunPlayerTests(unittest.TestCase):
    def setUp(self):
        initial_pools={
            'test_mingyu_local_transfer_retries_and_replays_once':(20,4),
            'test_mingyu_local_transfer_skips_empty_target_pool':(20,0),
            'test_mingyu_local_transfer_skips_full_source_pool':(100,4),
            'test_mingyu_local_transfer_records_failed_local_roll':(20,4),
        }
        self.x=session.PlayerCombatSessionTests()
        self.x.setUp(careers=(9,0),resource9=initial_pools.get(self._testMethodName))
        self.addCleanup(self.x.doCleanups);x=self.x;x.duel()
        def prepare(owner,source):
            profile=copy.deepcopy(owner.c.profile)
            profile['fight'][37]=100000 if source else profile['fight'][37]
            profile['fight'][0]=profile['powers'][0]=1000000
            packets=owner.c.sync_shenbing_profile(profile)
            draft=copy.deepcopy(owner.store.state);draft.powers[0]=(800000,1000000)
            owner.store._commit(draft);owner.effect.powers[0]=draft.powers[0]
            return packets
        for owner,source in((x.a,True),(x.b,False)):
            for packet in owner.call(lambda o=owner,s=source:prepare(o,s)):owner.send(packet)
        x.flush(2)

    def raw(self,flow):
        x=self.x
        return request(ROOT,flow,x.b.e.actor,actor=x.a.e.actor,direction=0.)

    def jobs(self,flow):
        return [j for j in self.x.service.transfers.jobs.values()
            if j.request.key.startswith(f'player:{ROOT}:{flow}:')]

    def cast(self,index):
        x=self.x;flow=9100+index;raw=self.raw(flow);before=x.b.state()['hp'][0]
        x.a.dispatch(raw)
        for _ in range(12):
            x.advance(.1);x.flush(2)
            jobs=self.jobs(flow)
            if jobs and jobs[0].status=='settled':break
        jobs=self.jobs(flow)
        self.assertEqual(len(jobs),1,(x.a.e.last_result,x.a.events[-12:],x.b.events[-12:]))
        self.assertEqual(jobs[0].status,'settled',(jobs[0],x.a.events[-12:],x.b.events[-12:]))
        self.assertTrue(jobs[0].ack.accepted,jobs[0].ack)
        self.assertEqual(jobs[0].request.payload['source']['facts']['phase'],STAGES[index])
        if index<4:
            eligible=x.a.call(lambda:__import__('native_changsheng_five_source')._rows(x.a.e)[ROOT].eligible_at)
            if x.now<eligible:x.advance(eligible-x.now)
        return raw,jobs[0],before

    def first_four(self):
        for index in range(4):
            self.cast(index);self.x.advance(.65)

    def controls(self):
        return self.x.b.state()['entry']['status'].get('player_control_layers',{})

    def mingyu_layers(self):
        return self.x.a.state()['entry'].get('career_semantics',{}).get('9',{}).get('counters',{}).get('mingyu',{}).get('layers',0)

    def test_mingyu_local_transfer_retries_and_replays_once(self):
        x=self.x;self.cast(0);x.advance(.65)
        x.a.call(lambda:x.a.c.world_mobs.rng.seed(59))
        raw=self.raw(9101);source_before=x.a.state()['powers'][9];target_before=x.b.state()['powers'][9]
        x.a.dispatch(raw)
        commit=x.b.store._commit
        attempts=[];payments=[]
        def receiver_write(draft,**kwargs):
            old=x.b.store.state.powers[0][0];new=draft.powers[0][0]
            if old!=new:
                attempts.append((old,new))
                if fail:raise OSError('mingyu receiver Store failure')
            result=commit(draft,**kwargs)
            if old!=new:payments.append((old,new))
            return result
        fail=True
        with patch.object(x.b.store,'_commit',side_effect=receiver_write):
            for _ in range(12):
                x.advance(.1);x.flush(2)
                if attempts:break
            self.assertEqual(len(attempts),1)
            job,=self.jobs(9101)
            self.assertFalse(job.target_committed)
            self.assertEqual(x.b.state()['powers'][9],target_before)
            self.assertEqual(x.a.state()['powers'][9],source_before)
            fail=False;x.advance(.26);x.flush(3)
        self.assertEqual(payments,[attempts[0]])
        self.assertEqual(attempts,payments*2)
        self.assertTrue(job.target_committed and job.ack.accepted)
        self.assertEqual(payments[0][0]-payments[0][1],job.ack.value['plan']['damage'])
        receipt=job.ack.value['mingyu_absorption']
        self.assertEqual((receipt['policy'],receipt['reason'],receipt['triggered']),
                         (MINGYU_POLICY,'triggered',True))
        self.assertLess(receipt['roll'],.2)
        self.assertGreater(job.ack.value['plan']['damage'],0)
        after_source=x.a.state()['powers'][9];after_target=x.b.state()['powers'][9]
        self.assertEqual(after_source,(source_before[0]+1,source_before[1]))
        self.assertEqual(after_target,(target_before[0]-1,target_before[1]))
        self.assertEqual(self.mingyu_layers(),1)
        x.a.dispatch(raw);x.flush(3)
        self.assertEqual(x.a.state()['powers'][9],after_source)
        self.assertEqual(x.b.state()['powers'][9],after_target)
        self.assertEqual(self.mingyu_layers(),1)
        self.assertEqual(len(self.jobs(9101)),1)

    def test_mingyu_local_transfer_skips_empty_target_pool(self):
        x=self.x;self.cast(0);x.advance(.65)
        x.a.call(lambda:x.a.c.world_mobs.rng.seed(59))
        _,empty,_=self.cast(1)
        self.assertEqual(empty.ack.value['mingyu_absorption']['reason'],'target_custom0_empty')
        self.assertEqual(x.a.state()['powers'][9],(20,100));self.assertEqual(x.b.state()['powers'][9],(0,100))

    def test_mingyu_local_transfer_skips_full_source_pool(self):
        x=self.x;self.cast(0);x.advance(.65)
        x.a.call(lambda:x.a.c.world_mobs.rng.seed(59))
        _,full,_=self.cast(1)
        self.assertEqual(full.ack.value['mingyu_absorption']['reason'],'source_custom0_full')
        self.assertEqual(x.a.state()['powers'][9],(100,100));self.assertEqual(x.b.state()['powers'][9],(4,100))

    def test_mingyu_local_transfer_records_failed_local_roll(self):
        x=self.x;self.cast(0);x.advance(.65)
        x.a.call(lambda:x.a.c.world_mobs.rng.seed(0))
        _,failed,_=self.cast(1)
        receipt=failed.ack.value['mingyu_absorption']
        self.assertEqual(receipt['reason'],'chance_failed')
        self.assertGreaterEqual(receipt['roll'],.2)
        self.assertEqual(x.a.state()['powers'][9],(20,100));self.assertEqual(x.b.state()['powers'][9],(4,100))
        self.assertEqual(self.mingyu_layers(),0)

    def test_mingyu_unavailable_pool_keeps_wuyun_player_hit(self):
        x=self.x
        x.b.call(lambda:x.b.effect.powers.pop(9))
        self.cast(0);x.advance(.65)
        x.a.call(lambda:x.a.c.world_mobs.rng.seed(59))
        _,hit,before=self.cast(1)
        self.assertGreater(hit.ack.value['plan']['damage'],0)
        self.assertLess(x.b.state()['hp'][0],before)
        self.assertNotIn('mingyu_absorption',hit.ack.value)
        self.assertNotIn(9,x.b.state()['powers'])
        self.assertEqual(self.mingyu_layers(),0)

    def test_five_real_inputs_ack_then_final_receiver_suppression(self):
        x=self.x
        for index in range(5):
            raw,job,before=self.cast(index)
            self.assertTrue(job.target_committed)
            if index==0:
                self.assertEqual(job.ack.value['damage'],0)
                self.assertEqual(x.b.state()['hp'][0],before)
            else:
                self.assertTrue(job.ack.value['hit'],job.ack.value)
                self.assertGreater(job.ack.value['plan']['damage'],0)
                self.assertLess(x.b.state()['hp'][0],before)
            controls=x.b.state()['entry']['status'].get('career_controls',{})
            if index<4:self.assertNotIn(str(x.b.e.actor),controls)
            else:
                row=controls[str(x.b.e.actor)]
                self.assertEqual(row['control'],'suppression')
                self.assertEqual(row['source'],ROOT)
                self.assertAlmostEqual(row['until'],job.ack.value['plan']['quoted_at']+1)
            x.advance(.65)

    def test_final_suppression_blocks_receiver_cast_then_expires_and_cannot_replay(self):
        from native_player_combat_control import cast_request
        x=self.x;self.first_four();raw,job,_=self.cast(4)
        row=self.controls()['suppression'];before=x.b.state()
        response=request(18101001,9200,x.a.e.actor,actor=x.b.e.actor,direction=0.)
        self.assertTrue(x.b.call(lambda:cast_request(x.b.c,0x172,response)))
        x.a.dispatch(raw);x.flush(3)
        replay=x.b.state()
        self.assertEqual((replay['file'],replay['hp']),(before['file'],before['hp']))
        self.assertEqual(self.controls()['suppression'],row)
        self.assertEqual(len(self.jobs(9104)),1)
        x.advance(max(0,row['until']-x.now)+.01)
        self.assertIsNone(x.b.call(lambda:cast_request(x.b.c,0x172,response)))

    def test_final_miss_neither_damages_nor_suppresses(self):
        x=self.x;self.first_four()
        def evade():
            e=x.b.e;scope=e.scope;state=e.fresh_state(scope)
            state['status'].setdefault('career_effect_leases',{})['test:wuyun-evasion']=dict(
                target=e.actor,scope=scope,source=ROOT,kind='stats',until=x.now+10,
                modifiers={'evasion_add':1000},generation=None)
            e.state=state;x.b.c.fashion_youyu.publish_current()
        x.b.call(evade);x.a.call(lambda:x.a.c.world_mobs.rng.seed(2))
        raw,job,before=self.cast(4)
        self.assertFalse(job.ack.value['hit'])
        self.assertEqual(job.ack.value['plan']['damage'],0)
        self.assertEqual(x.b.state()['hp'][0],before)
        self.assertNotIn('suppression',self.controls())
        x.a.dispatch(raw);x.flush(3)
        self.assertNotIn('suppression',self.controls())

    def test_final_hit_respects_receiver_control_immunity(self):
        x=self.x;self.first_four()
        def immune():
            e=x.b.e;scope=e.scope;state=e.fresh_state(scope)
            state['status'].setdefault('career_effect_leases',{})['test:wuyun-immunity']=dict(
                kind='superarmor',target=e.actor,scope=scope,until=e.clock()+30,
                modifiers={'immune_control':True})
            e.state=state;x.b.c.fashion_youyu.publish_current()
        x.b.call(immune)
        _,job,before=self.cast(4)
        self.assertTrue(job.ack.value['hit'])
        self.assertLess(x.b.state()['hp'][0],before)
        self.assertTrue(job.ack.value['target_facts']['target_control_immune'])
        self.assertNotIn('suppression',self.controls())

    def test_final_store_failure_keeps_hp_and_control_then_commits_once_on_retry(self):
        x=self.x;self.first_four();before=x.b.state();raw=self.raw(9104)
        x.a.dispatch(raw)
        with patch.object(x.b.store,'_commit',side_effect=OSError('wuyun receiver Store failure'))as writer:
            for _ in range(12):
                x.advance(.1);x.flush(2)
                if writer.call_count:break
            writer.assert_called()
        job,=self.jobs(9104)
        self.assertFalse(job.target_committed)
        self.assertEqual((x.b.state()['file'],x.b.state()['hp']),(before['file'],before['hp']))
        self.assertNotIn('suppression',self.controls())
        commit=x.b.store._commit;hp_transitions=[]
        def commit_and_track(proposed):
            old_hp=tuple(x.b.store.state.powers[0])
            result=commit(proposed)
            new_hp=tuple(x.b.store.state.powers[0])
            if old_hp!=new_hp:hp_transitions.append((old_hp,new_hp))
            return result
        with patch.object(x.b.store,'_commit',side_effect=commit_and_track):
            x.advance(.26);x.flush(3)
        self.assertTrue(job.target_committed and job.ack.accepted)
        self.assertEqual(job.status,'settled')
        committed_hp=(before['hp'][0]-job.ack.value['plan']['damage'],before['hp'][1])
        self.assertEqual(hp_transitions,[(before['hp'],committed_hp)])
        after=x.b.state();row=self.controls()['suppression']
        self.assertEqual(after['hp'][0],before['hp'][0]-job.ack.value['plan']['damage'])
        self.assertAlmostEqual(row['until'],job.ack.value['plan']['quoted_at']+LOCAL_WUYUN_SUPPRESSION)
        x.a.dispatch(raw);x.flush(3)
        self.assertEqual((x.b.state()['file'],x.b.state()['hp']),(after['file'],after['hp']))
        self.assertEqual(self.controls()['suppression'],row)
        self.assertEqual(len(self.jobs(9104)),1)


if __name__=='__main__':unittest.main(verbosity=2)

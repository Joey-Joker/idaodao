"""真人噬魂原会话事务回归；仅由主线程串行运行。"""
import copy
import unittest
from unittest.mock import patch

from static.skill_semantics import test_wudu_player_vulnerability as vulnerability
from native_player_combat_wudu import MARKS,KEY as VULNERABILITY
from native_player_combat_wudu_soul import KEY,BURST,READY,SOUL
import native_career_tick_owner as career_tick


class WuduPlayerSoulTests(unittest.TestCase):
    setUp=vulnerability.WuduPlayerVulnerabilityTests.setUp
    cast=vulnerability.WuduPlayerVulnerabilityTests.cast
    projected_factor=vulnerability.WuduPlayerVulnerabilityTests.projected_factor

    def mark(self):
        return self.b.call(lambda:copy.deepcopy(self.b.e.state['status'][MARKS][str(self.a.e.actor)]))

    def poll(self,owner):
        for packet in owner.call(lambda:owner.c.player_combat.poll()):owner.send(packet)

    def at(self,when):
        self.x.now=when
        for owner in(self.a,self.b):
            owner.call(owner.sample)
            owner.call(owner.c.fashion_youyu.publish_current)

    def souls(self):
        return [job for job in self.x.service.transfers.jobs.values()if job.request.key.startswith(KEY)]

    def source9(self):
        def read():
            powers=dict(self.a.effect.powers);powers.update(self.a.store.state.powers)
            return tuple(powers[9])
        return self.a.call(read)

    def assert_reward(self,job):
        current,maximum=job.request.payload['source']['facts']['powers'][9]
        self.assertEqual(self.source9(),(min(maximum,current+int(maximum*.30)),maximum))

    def defeat_soul_source(self,flow):
        planted=self.cast(flow);old=self.mark()
        self.assertTrue(planted.target_committed and planted.ack.accepted,planted.ack)
        self.assertAlmostEqual(self.projected_factor(),1.05)
        duel=self.a.call(lambda:self.x.service.relations.members[self.a.c.player_combat.lease.token])
        self.assertEqual(self.a.call(lambda:self.a.c.player_combat.wudu_souls[old['id']].duel),duel)
        control_until=self.b.call(lambda:self.b.e.state['status']['career_controls'][str(self.b.e.actor)]['until'])
        self.assertLess(control_until+.801,old['until'])
        self.at(max(self.x.now,control_until)+.001)
        # 仅设置临时夹具的当前 HP；败北和切磋终止必须由原和光受方事务完成。
        def low_hp():
            draft=copy.deepcopy(self.a.store.state);draft.powers[0]=(1,draft.powers[0][1])
            self.a.store._commit(draft);self.a.c.active[2]._restore()
        self.a.call(low_hp);self.at(self.x.now)
        from static.world_mobs.test_world_mob_runtime import request as skill_request
        from native_player_combat_skills import HEGUANG
        self.b.dispatch(skill_request(HEGUANG,flow+1,self.a.e.actor,actor=self.b.e.actor,direction=0.))
        self.x.advance(.8);self.x.flush(4)
        defeated=[job for job in self.x.service.transfers.jobs.values()
            if job.request.key.startswith(f'player:{HEGUANG}:{flow+1}:')]
        self.assertEqual(len(defeated),1,self.b.events[-15:])
        defeated,=defeated
        self.assertTrue(defeated.target_committed and defeated.ack.accepted,defeated.ack)
        self.assertTrue(defeated.ack.value['plan']['duel_defeat'])
        self.assertEqual(defeated.status,'settled')
        self.assertEqual(self.a.call(lambda:self.a.store.state.powers[0][0]),1)
        self.assertNotIn(duel,self.x.service.relations.duels)
        for owner in(self.a,self.b):
            self.assertNotIn(owner.c.player_combat.lease.token,self.x.service.relations.members)
        self.assertLess(self.x.now,old['until'])
        self.assertEqual(self.souls(),[])
        return old,duel

    def test_defeated_source_expiry_prunes_pending_then_same_connection_rematch_plants_without_old_reward(self):
        connections=(self.a.server,self.b.server)
        old,duel=self.defeat_soul_source(8461)
        hp=self.b.call(lambda:tuple(self.b.store.state.powers[0]));power=self.source9()
        self.at(old['until']);self.poll(self.a);self.poll(self.b);self.poll(self.a)
        self.assertEqual(self.a.call(lambda:dict(self.a.c.player_combat.wudu_souls)),{})
        self.assertEqual(self.souls(),[])
        self.assertEqual(self.b.call(lambda:tuple(self.b.store.state.powers[0])),hp)
        self.assertEqual(self.source9(),power)
        self.assertAlmostEqual(self.projected_factor(),1.)
        self.x.duel()
        current=self.a.call(lambda:self.x.service.relations.members[self.a.c.player_combat.lease.token])
        self.assertNotEqual(current,duel)
        for owner,connection,entry_id,lease in(
            (self.a,connections[0],old['source_entry_id'],old['source_lease']),
            (self.b,connections[1],old['target_entry_id'],old['target_lease'])):
            self.assertIs(owner.server,connection);self.assertFalse(owner.closed)
            self.assertEqual(owner.call(lambda owner=owner:(id(owner.c.active[0].entry_skills),
                owner.c.player_combat.lease.token)),(entry_id,lease))
        self.assertAlmostEqual(self.projected_factor(),1.)
        self.assertEqual(self.source9(),power)
        self.a.call(self.a.c.world_mobs.cooldowns.clear)
        replanted=self.cast(8463);new=self.mark()
        self.assertTrue(replanted.target_committed and replanted.ack.accepted,replanted.ack)
        self.assertEqual(replanted.status,'settled')
        self.assertNotEqual(new['id'],old['id'])
        self.assertIsNone(replanted.ack.value['wudu_soul_ready'])
        self.assertEqual(replanted.ack.value['wudu_soul_planted'],new)
        self.assertEqual(self.a.call(lambda:set(self.a.c.player_combat.wudu_souls)),{new['id']})
        self.assertEqual(self.a.call(lambda:self.a.c.player_combat.wudu_souls[new['id']].duel),current)
        self.assertEqual(self.b.call(lambda:dict(self.b.e.state['status'].get(READY,{}))),{})
        self.assertEqual(self.souls(),[])
        self.assertEqual(self.source9(),power)
        self.assertAlmostEqual(self.projected_factor(),1.05)

    def test_old_soul_vulnerability_does_not_cross_rematch_before_its_deadline(self):
        old,duel=self.defeat_soul_source(8464)
        power=self.source9();self.x.duel()
        current=self.a.call(lambda:self.x.service.relations.members[self.a.c.player_combat.lease.token])
        self.assertNotEqual(current,duel)
        self.assertLess(self.x.now+.8,old['until'])
        self.assertAlmostEqual(self.projected_factor(),1.)
        self.a.call(self.a.c.world_mobs.cooldowns.clear)
        replanted=self.cast(8466);new=self.mark()
        self.assertTrue(replanted.target_committed and replanted.ack.accepted,replanted.ack)
        self.assertEqual(replanted.status,'settled')
        self.assertNotEqual(new['id'],old['id'])
        self.assertIsNone(replanted.ack.value['wudu_soul_ready'])
        self.assertEqual(self.source9(),power)
        self.assertEqual(self.souls(),[])
        self.assertAlmostEqual(self.projected_factor(),1.05)
        hp=self.b.call(lambda:tuple(self.b.store.state.powers[0]))
        self.assertLess(old['until'],new['until'])
        self.at(old['until']);self.poll(self.a);self.poll(self.b);self.poll(self.a)
        self.assertEqual(self.a.call(lambda:set(self.a.c.player_combat.wudu_souls)),{new['id']})
        self.assertEqual(self.mark(),new)
        self.assertEqual(self.b.call(lambda:dict(self.b.e.state['status'].get(READY,{}))),{})
        self.assertEqual(self.b.call(lambda:tuple(self.b.store.state.powers[0])),hp)
        self.assertEqual(self.source9(),power)
        self.assertEqual(self.souls(),[])
        self.assertAlmostEqual(self.projected_factor(),1.05)

    def test_expiry_uses_knife4_point216_and_ack_rewards_once_under_replay(self):
        self.cast(8450);mark=self.mark()
        self.at(mark['until']-.001);self.x.flush(2)
        self.assertEqual(self.souls(),[])
        self.at(mark['until']);self.x.flush(5)
        job,=self.souls()
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        self.assertEqual(job.request.payload['source']['facts'][BURST]['cause'],'expiry')
        plan=job.ack.value['plan'];fields=plan['hits'][0]['original_fields']
        self.assertEqual(plan['original_numeric_leaf'],SOUL)
        self.assertEqual((fields['m_eLifeDamageType'],fields['m_nLifeDamageValue'],
            fields['m_fLifeDamageFactor']),(1,4,.216))
        self.assert_reward(job)
        self.assertNotIn(str(self.a.e.actor),self.b.call(lambda:copy.deepcopy(self.b.e.state['status'][MARKS])))
        self.assertNotIn(str(self.a.e.actor),self.b.call(lambda:copy.deepcopy(self.b.e.state['status'][VULNERABILITY])))
        hp=self.b.call(lambda:tuple(self.b.store.state.powers[0]));power=self.source9()
        def replay():
            service=self.a.c.player_combat
            return service.tx.submit(job.request.key,self.b.c.player_combat.lease,
                copy.deepcopy(job.request.payload),deadline=self.x.now+2.)
        with patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:
            self.assertEqual(self.a.call(replay),job.request.token)
            self.x.flush(4)
            self.assertEqual(writer.call_count,0)
        self.assertEqual(self.b.call(lambda:tuple(self.b.store.state.powers[0])),hp)
        self.assertEqual(self.source9(),power)

    def test_reimplant_explodes_old_mark_then_new_mark_expires_independently(self):
        self.cast(8451);old=self.mark()
        hold_until=self.a.call(lambda:self.a.e.pending['next_at'])
        self.assertLess(hold_until+.801,old['until'])
        self.at(hold_until+.001)
        self.a.call(self.a.c.world_mobs.cooldowns.clear)
        self.cast(8452);new=self.mark()
        self.assertNotEqual(old['id'],new['id'])
        first,=self.souls()
        self.assertTrue(first.target_committed and first.ack.accepted,first.ack)
        self.assertEqual(first.request.payload['source']['facts'][BURST]['cause'],'reimplant')
        self.assertEqual(first.ack.value['wudu_soul_consumed']['mark'],old)
        self.assertLess(first.ack.value['plan']['quoted_at'],old['until'])
        self.assertAlmostEqual(self.projected_factor(),1.05)
        self.assertEqual(self.b.call(lambda:copy.deepcopy(self.b.e.state['status'][READY])),{})
        self.at(new['until']);self.x.flush(5)
        self.assertEqual(len(self.souls()),2)
        second=self.souls()[-1]
        self.assertTrue(second.ack.accepted,second.ack)
        self.assertEqual(second.ack.value['wudu_soul_consumed']['mark'],new)
        self.assertEqual(second.ack.value['wudu_soul_consumed']['cause'],'expiry')
        self.assert_reward(second)

    def test_expiry_receiver_store_retry_retains_mark_and_source_resource(self):
        self.cast(8453);mark=self.mark();self.at(mark['until'])
        self.poll(self.a)
        before_entry=self.b.call(lambda:copy.deepcopy(self.b.e.state))
        before_store=self.b.call(lambda:copy.deepcopy(self.b.store.state));before9=self.source9()
        with patch.object(self.b.store,'_commit',side_effect=OSError('temporary Soul Gu receiver write failure'))as writer:
            self.poll(self.b)
            self.assertEqual(writer.call_count,1)
        self.assertEqual(self.b.call(lambda:copy.deepcopy(self.b.e.state)),before_entry)
        self.assertEqual(self.b.call(lambda:copy.deepcopy(self.b.store.state)),before_store)
        self.assertEqual(self.source9(),before9)
        self.at(self.x.now+.26)
        with patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer, \
             patch.object(career_tick,'commit',wraps=career_tick.commit)as ticks:
            self.poll(self.b)
            self.assertEqual(writer.call_count,1)
            job,=self.souls()
            self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
            hp=self.b.call(lambda:tuple(self.b.store.state.powers[0]))
            self.assertEqual(self.source9(),before9)
            self.x.flush(4)
            # 完整 Coordinator 轮询另有一次职业 tick；核对其准确草稿，禁止其他写入。
            receiver_ticks=[call.args[0]for call in ticks.call_args_list
                if call.args[0]is not None and call.args[0].controller is self.b.e]
            self.assertEqual(len(receiver_ticks),1)
            self.assertEqual(writer.call_count,2)
            self.assertIs(writer.call_args_list[1].args[0],receiver_ticks[0].store)
        job,=self.souls()
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        self.assertEqual(self.b.call(lambda:tuple(self.b.store.state.powers[0])),hp)
        self.assert_reward(job)

    def test_reimplant_store_failure_keeps_new_and_queued_old_marks_until_retry(self):
        self.cast(8454);old=self.mark()
        hold_until=self.a.call(lambda:self.a.e.pending['next_at'])
        self.assertLess(hold_until+.001,old['until'])
        self.at(hold_until+.001)
        self.a.call(self.a.c.world_mobs.cooldowns.clear)
        from static.world_mobs.test_world_mob_runtime import request as skill_request
        from native_player_combat_skills import WUDU_KUANGFENG
        self.a.dispatch(skill_request(WUDU_KUANGFENG,8455,self.b.e.actor,actor=self.a.e.actor,direction=0.))
        self.assertTrue(self.a.call(lambda:self.a.e.last_result.get('accepted')),
            (self.a.call(lambda:self.a.e.last_result),self.a.events[-12:]))
        self.assertEqual(self.a.call(lambda:len(self.a.e.pending['plan']['stages'])),1)
        # 单阶段最多经过 open/default 两次；只按当前已付款阶段期限推进并真实采样。
        for _ in range(2):
            phase_at=max(self.x.now,self.a.call(lambda:self.a.e.pending['next_at']))+.001
            self.assertLess(phase_at,old['until'])
            self.at(phase_at);self.a.pump()
            paid=[job for job in self.x.service.transfers.jobs.values()
                if job.request.key.startswith(f'player:{WUDU_KUANGFENG}:8455:')]
            if paid:break
        self.assertEqual(len(paid),1,self.a.events[-15:])
        paid,=paid
        self.poll(self.b)
        self.assertTrue(paid.target_committed and paid.ack.accepted and paid.ack.value['hit'],paid.ack)
        self.poll(self.a);self.poll(self.a)
        new=self.mark();self.assertNotEqual(new['id'],old['id'])
        queued=self.b.call(lambda:copy.deepcopy(self.b.e.state['status'][READY]))
        self.assertEqual(queued[old['id']]['mark'],old)
        job,=self.souls()
        self.assertEqual(job.request.payload['source']['facts'][BURST]['cause'],'reimplant')
        self.assertFalse(job.target_committed);self.assertIsNone(job.ack)
        before_entry=self.b.call(lambda:copy.deepcopy(self.b.e.state))
        before_store=self.b.call(lambda:copy.deepcopy(self.b.store.state))
        before9=self.source9()
        with patch.object(self.b.store,'_commit',side_effect=OSError('temporary reimplant explosion failure'))as writer:
            self.poll(self.b)
            self.assertEqual(writer.call_count,1)
        self.assertFalse(job.target_committed);self.assertIsNone(job.ack)
        self.assertEqual(self.b.call(lambda:copy.deepcopy(self.b.e.state)),before_entry)
        self.assertEqual(self.b.call(lambda:copy.deepcopy(self.b.store.state)),before_store)
        self.assertEqual(self.mark(),new)
        self.assertEqual(self.b.call(lambda:copy.deepcopy(self.b.e.state['status'][READY])),queued)
        self.assertEqual(self.source9(),before9)
        self.at(self.x.now+.26);self.x.flush(5)
        job,=self.souls()
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        self.assertEqual(self.mark(),new)
        self.assertEqual(self.b.call(lambda:copy.deepcopy(self.b.e.state['status'][READY])),{})
        self.assert_reward(job)

    def test_expiry_runs_original_protection_and_god_pipeline_before_duel_hp1(self):
        self.cast(8456);mark=self.mark()
        def low_hp():
            proposed=copy.deepcopy(self.b.store.state)
            proposed.powers[0]=(1,proposed.powers[0][1])
            self.b.store._commit(proposed);self.b.c.active[2]._restore()
        self.b.call(low_hp);self.at(mark['until'])
        import native_combat_effect_pipeline as pipeline
        god=self.b.c.shenbing_combat
        self.assertIsNotNone(god)
        with patch.object(pipeline,'quote',wraps=pipeline.quote)as quote, \
             patch.object(god,'quote_damage',wraps=god.quote_damage)as god_quote:
            self.x.flush(5)
        job,=self.souls()
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        self.assertTrue(job.ack.value['plan']['duel_defeat'])
        self.assertEqual(self.b.call(lambda:tuple(self.b.store.state.powers[0]))[0],1)
        self.assertTrue(quote.call_args_list)
        controllers=quote.call_args_list[-1].args[4]
        self.assertIs(controllers[0].entry,self.b.e)
        self.assertIs(controllers[1],self.b.e.bianfu_controller)
        self.assertIs(controllers[-1],self.b.c.shenbing_combat)
        self.assertEqual(god_quote.call_count,1)
        self.assertNotIn(str(self.a.e.actor),self.b.call(lambda:copy.deepcopy(self.b.e.state['status'][MARKS])))
        self.assert_reward(job)

    def test_expiry_store_commit_survives_source_view_expiry_before_ack_once(self):
        self.cast(8460);mark=self.mark();self.at(mark['until']);self.poll(self.a)
        original=self.b.store._commit
        def commit_then_expire_view(proposed):
            result=original(proposed)
            with self.x.registry.lock:
                self.x.peers.views.pop(self.a.c.player_combat.lease.token)
                self.x.service.relations._prune()
            return result
        with patch.object(self.b.store,'_commit',side_effect=commit_then_expire_view)as writer:
            self.poll(self.b)
            self.assertEqual(writer.call_count,1)
        job,=self.souls()
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        self.poll(self.a);self.x.flush(3)
        self.assert_reward(job)
        hp=self.b.call(lambda:tuple(self.b.store.state.powers[0]));power=self.source9()
        self.x.flush(3)
        self.assertEqual(len(self.souls()),1)
        self.assertEqual(self.b.call(lambda:tuple(self.b.store.state.powers[0])),hp)
        self.assertEqual(self.source9(),power)

    def test_rejected_protection_keeps_mark_then_retries_without_double_reward(self):
        self.cast(8457);mark=self.mark();self.at(mark['until']);before9=self.source9()
        from native_player_combat_incoming import Unsupported
        import native_player_combat_receiver as receiver
        with patch.object(receiver,'purepreflight',side_effect=Unsupported(('fixture active protection',))):
            self.x.flush(3)
        failed,=self.souls()
        self.assertFalse(failed.ack.accepted)
        self.assertFalse(failed.target_committed)
        self.assertEqual(self.mark(),mark);self.assertEqual(self.source9(),before9)
        self.at(self.x.now+.26);self.x.flush(5)
        self.assertEqual(len(self.souls()),2)
        retried=self.souls()[-1]
        self.assertTrue(retried.target_committed and retried.ack.accepted,retried.ack)
        self.assert_reward(retried)

    def test_source_reward_waits_for_ack_and_caps_without_source_store_write(self):
        self.cast(8459);mark=self.mark()
        def almost_full():
            _,maximum=self.a.effect.powers[9]
            self.a.effect.powers[9]=(maximum-1,maximum)
        self.a.call(almost_full);before9=self.source9();self.at(mark['until'])
        self.poll(self.a);self.poll(self.b)
        job,=self.souls()
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)
        self.assertFalse(job.ack.value['plan']['duel_defeat'])
        self.assertEqual(self.source9(),before9)
        with patch.object(self.a.store,'_commit',wraps=self.a.store._commit)as writer, \
             patch.object(career_tick,'commit',wraps=career_tick.commit)as ticks:
            self.poll(self.a)
            self.assertEqual(writer.call_count,0)
            self.assertEqual(self.source9(),(before9[1],before9[1]))
            self.x.flush(3)
            # ACK 奖励不写 Store；后续唯一写入必须来自原职业后台 tick。
            source_ticks=[call.args[0]for call in ticks.call_args_list
                if call.args[0]is not None and call.args[0].controller is self.a.e]
            self.assertEqual(len(source_ticks),1)
            self.assertEqual(writer.call_count,1)
            self.assertIs(writer.call_args.args[0],source_ticks[0].store)
        self.assertEqual(self.source9(),(before9[1],before9[1]))

    def test_target_new_cast_generation_does_not_remove_owned_soul_vulnerability(self):
        self.cast(8458);mark=self.mark()
        self.b.call(lambda:setattr(self.b.e,'generation',self.b.e.generation+1))
        self.assertAlmostEqual(self.projected_factor(),1.05)
        self.assertEqual(self.mark(),mark)
        self.at(mark['until']);self.x.flush(5)
        job,=self.souls()
        self.assertTrue(job.target_committed and job.ack.accepted,job.ack)


if __name__=='__main__':unittest.main()

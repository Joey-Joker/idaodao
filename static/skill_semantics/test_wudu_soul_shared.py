"""噬魂七杀通过真实双连接共享目标验证，存档仅使用临时夹具。"""
import copy
from unittest.mock import patch

from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase,skill_request
from static.skill_semantics.test_longshou_party_combat import ThreatProtocol


class WuduSoulSharedTests(ThreatProtocol,LongshouPartyCase):
    career_pair=(0,5)

    def ready(self,group=19004200):
        for owner in(self.a,self.b):
            def enable(owner=owner):
                profile=copy.deepcopy(owner.c.profile)
                profile['_description_semantics_enabled']=True
                owner.c.sync_shenbing_profile(profile)
            owner.call(enable)
        self.select_knack(group)
        self.enter_pair()
        def hold_boss():
            self.a.c.dungeon.boss['next_move']=float('inf')
            self.a.c.dungeon.boss['next_attack']=float('inf')
            self.a.c.shared_npc.broadcast(())
        self.a.call(hold_boss)
        boss=self.a.dungeon_state()['boss']
        x,y,_,layer=boss['physical']
        for index,owner in enumerate((self.a,self.b)):
            self.record(owner,owner.at(round(x-100-index*20),round(y),layer))
        self.flush(2)
        return boss['actor']

    def implant(self,actor,*,prepare_only=False):
        raw=skill_request(17121901,9501,actor,actor=self.b.role['actor_id'],direction=0.)
        self.record(self.b,self.b.dispatch(raw))
        for _ in range(40):
            self.now+=.05
            for owner in(self.a,self.b):owner.call(owner.sample)
            self.record(self.b,self.b.pump())
            job=self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active)
            if prepare_only and job is not None and job['status']=='prepared':return raw,job
            self.flush(2)
            if self.b.call(lambda:self.b.e.last_result.get('accepted') and self.b.e.pending is None):break
        self.assertTrue(self.b.call(lambda:self.b.e.last_result.get('accepted')),self.b.events[-15:])
        self.assertIn(actor,self.b.call(lambda:dict(__import__('native_career_wudu_tracking')._tracker(self.b.c.dungeon).marks)))
        return raw,None

    def multiplier(self,owner,actor):
        def read():
            from native_career_target_registry import bind
            from native_career_target_conditions import values
            r=owner.c.dungeon;e=owner.e
            registry=bind(r,e,dict(scope=e.scope))
            return values(e,actor,registry=registry).get('incoming_damage_multiplier',1.)
        return owner.call(read)

    def test_actual_implant_exposes_vulnerability_to_another_attacker(self):
        actor=self.ready();self.implant(actor)
        self.assertEqual(self.multiplier(self.b,actor),1.05)
        self.assertEqual(self.multiplier(self.a,actor),1.05)
        from native_dungeon_damage import quote_attack
        seen=[]
        def observe(skill,caster,target,**kwargs):
            plan=quote_attack(skill,caster,target,**kwargs)
            if caster.actor_id==self.a.role['actor_id'] and target.actor_id==actor:
                seen.append((kwargs['career_modifiers'].damage_factor,plan))
            return plan
        hp=self.a.dungeon_state()['boss']['hp'][0]
        with patch('native_dungeon_damage.quote_attack',side_effect=observe):
            raw=skill_request(18108001,9502,actor,actor=self.a.role['actor_id'],direction=0.)
            self.record(self.a,self.a.dispatch(raw));self.advance(.8);self.flush(5)
        self.assertTrue(seen,self.a.events[-15:])
        self.assertTrue(all(factor==1.05 for factor,_ in seen),seen)
        damage=sum(plan['damage']for _,plan in seen)
        self.assertGreater(damage,0)
        self.assertEqual(hp-self.a.dungeon_state()['boss']['hp'][0],damage)

    def test_target_store_failure_retries_original_lease_and_replay_does_not_renew(self):
        from native_wudu_soul_shared import KEY
        actor=self.ready();before=self.a.dungeon_state()
        with patch.object(self.a.store,'_commit',side_effect=OSError('共享噬魂受方写盘失败'))as commit:
            raw,job=self.implant(actor,prepare_only=True)
            if commit.call_count==0:
                self.assertEqual(job['status'],'prepared')
                self.record(self.a,self.a.pump())
            self.assertEqual(commit.call_count,1)
        failed=self.a.dungeon_state()
        self.assertEqual(failed['boss']['hp'],before['boss']['hp'])
        self.assertEqual(failed['file'],before['file'])
        self.assertNotIn(KEY,failed['boss'])
        self.assertEqual(self.multiplier(self.a,actor),1.)
        self.assertEqual(self.multiplier(self.b,actor),1.)
        self.now+=1.2
        for owner in(self.a,self.b):owner.call(owner.sample)
        self.flush(5)
        after=self.a.dungeon_state()
        row=after['boss'][KEY][str(self.b.role['actor_id'])]
        self.assertLess(row['until']-self.now,9.)
        self.assertEqual(self.multiplier(self.a,actor),1.05)
        self.record(self.b,self.b.dispatch(raw));self.flush(4)
        replay=self.a.dungeon_state()
        self.assertEqual(replay['boss'][KEY],after['boss'][KEY])
        self.assertEqual(replay['boss']['hp'],after['boss']['hp'])
        self.assertEqual(self.b.call(lambda:dict(__import__('native_career_wudu_tracking')._tracker(self.b.c.dungeon).marks))[actor],(row['serial'],row['until']))

    def test_expiry_revokes_vulnerability_for_both_actual_attackers(self):
        actor=self.ready();self.implant(actor)
        until=self.b.call(lambda:__import__('native_career_wudu_tracking')._tracker(self.b.c.dungeon).marks[actor][1])
        self.now=until
        for owner in(self.a,self.b):owner.call(owner.sample)
        self.flush(4)
        self.assertEqual(self.multiplier(self.a,actor),1.)
        self.assertEqual(self.multiplier(self.b,actor),1.)

    def test_actual_shenyin_consumes_shared_mark_and_revokes_other_attacker(self):
        actor=self.ready();self.implant(actor);self.advance(.8)
        hp=self.a.dungeon_state()['boss']['hp'][0]
        raw=skill_request(17112001,9503,actor,actor=self.b.role['actor_id'],direction=0.)
        self.record(self.b,self.b.dispatch(raw));self.advance(.8);self.flush(5)
        self.assertTrue(self.b.call(lambda:self.b.e.last_result.get('accepted')),self.b.events[-15:])
        self.assertNotIn(actor,self.b.call(lambda:dict(__import__('native_career_wudu_tracking')._tracker(self.b.c.dungeon).marks)))
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],hp)
        self.assertEqual(self.multiplier(self.a,actor),1.)
        self.assertEqual(self.multiplier(self.b,actor),1.)
        after=self.a.dungeon_state()['boss']['hp']
        self.record(self.b,self.b.dispatch(raw));self.flush(3)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],after)

    def test_lethal_shared_shenyin_commits_death_before_tracking_cleanup(self):
        actor=self.ready();self.implant(actor);self.advance(.8)
        def lower_hp():
            runtime=self.a.c.dungeon;maximum=runtime.boss['hp'][1]
            runtime.boss['hp']=(1,maximum)
            runtime.context['hp'][str(actor)]=[1,maximum]
            runtime.store.state.travel['instance']['hp'][str(actor)]=[1,maximum]
            self.a.c.shared_npc.broadcast(())
        self.a.call(lower_hp)
        raw=skill_request(17112001,9504,actor,actor=self.b.role['actor_id'],direction=0.)
        self.record(self.b,self.b.dispatch(raw));self.advance(.8);self.flush(5)
        self.assertTrue(self.b.call(lambda:self.b.e.last_result.get('accepted')),self.b.events[-15:])
        self.assertEqual(self.a.dungeon_state()['boss']['hp'][0],0)
        self.assertNotIn(actor,self.b.call(lambda:dict(__import__('native_career_wudu_tracking')._tracker(self.b.c.dungeon).marks)))
        self.record(self.b,self.b.dispatch(raw));self.flush(3)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'][0],0)

    def test_shared_black_mist_only_strikes_in_front(self):
        import math
        from static.skill_semantics.test_longshou_party_combat import SharedDriverTests
        actor=self.ready()
        SharedDriverTests.steady_boss(self)
        self.flush(2)
        for flow,direction,facing in ((6350,0.,False),(6351,math.pi,True)):
            before=self.a.dungeon_state()['boss']
            raw=skill_request(17105001,flow,actor,actor=self.b.role['actor_id'],direction=direction)
            self.record(self.b,self.b.dispatch(raw))
            self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),self.b.events[-8:])
            self.advance(1.2)
            self.flush(4)
            after=self.a.dungeon_state()['boss']
            self.assertEqual(after['hp'][0]<before['hp'][0],facing)
            self.assertEqual(after['dingli'][0]<before['dingli'][0],facing)
            self.assertEqual(tuple(self.b.call(lambda:self.b.c.shared_npc.target(None,actor).before['hp'])),tuple(after['hp']))
            if not facing:
                cooldown=self.b.call(lambda:self.b.c.dungeon.cooldowns[self.b.c.dungeon._cd_key(17105001)])
                self.now=max(self.now,cooldown)+.01
                for owner in (self.a,self.b):owner.call(owner.sample)
                self.flush(2)

    def test_source_tracker_cleanup_revokes_committed_target_lease(self):
        actor=self.ready();self.implant(actor)
        self.b.call(lambda:__import__('native_career_wudu_tracking')._tracker(self.b.c.dungeon).clear())
        self.assertEqual(self.multiplier(self.a,actor),1.)
        self.assertEqual(self.multiplier(self.b,actor),1.)


class WuduFeiqueSharedTests(ThreatProtocol,LongshouPartyCase):
    career_pair=(0,5)
    ready=WuduSoulSharedTests.ready

    def test_feique_pojun_shared_boss_outside_selected_ground_is_not_hit(self):
        import struct
        from static.skill_semantics.test_longshou_party_combat import SharedDriverTests
        from static.world_mobs.test_world_mob_runtime import request
        actor=self.ready(19002300)
        SharedDriverTests.steady_boss(self)
        self.flush(2)
        before=self.a.dungeon_state()['boss']
        x,y,_,layer=before['physical']
        self.record(self.b,self.b.at(round(x)-1800,round(y),layer))
        self.flush(2)
        point=struct.pack('>4i',layer,round(x)-601,round(y),32767)
        raw=request(17104404,6340,0,actor=self.b.role['actor_id'],target_type=2,target_raw=point)
        self.record(self.b,self.b.dispatch(raw))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        self.advance(1.2)
        self.flush(4)
        after=self.a.dungeon_state()['boss']
        member=self.b.call(lambda:self.b.c.shared_npc.target(None,actor).before)
        self.assertEqual((after['hp'],after['dingli']),(before['hp'],before['dingli']))
        self.assertEqual(tuple(member['hp']),tuple(before['hp']))
        self.assertLessEqual(after.get('career_control_until',0),self.now)

    def test_feique_pojun_selected_ground_stuns_shared_boss_once(self):
        import struct
        from static.skill_semantics.test_longshou_party_combat import SharedDriverTests
        from static.world_mobs.test_world_mob_runtime import request
        actor=self.ready(19002300);SharedDriverTests.steady_boss(self);self.flush(2)
        before=self.a.dungeon_state()['boss'];x,y,_,layer=before['physical']
        self.record(self.b,self.b.at(round(x)-1800,round(y),layer));self.flush(2)
        point=struct.pack('>4i',layer,round(x)-600,round(y),32767)
        raw=request(17104404,6339,0,actor=self.b.role['actor_id'],target_type=2,target_raw=point)
        self.record(self.b,self.b.dispatch(raw))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        for _ in range(24):
            self.advance(.05)
            if self.a.dungeon_state()['boss'].get('career_control_until',0)>self.now:break
        self.flush(4)
        after=self.a.dungeon_state()['boss'];member=self.b.call(lambda:self.b.c.shared_npc.target(None,actor).before)
        self.assertLess(after['hp'][0],before['hp'][0]);self.assertEqual(tuple(member['hp']),tuple(after['hp']))
        self.assertGreater(after['career_control_until'],self.now)
        self.assertEqual(member['career_control_until'],after['career_control_until'])
        self.record(self.b,self.b.dispatch(raw));self.flush(3)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],after['hp'])


if __name__=='__main__':
    import unittest
    unittest.main()

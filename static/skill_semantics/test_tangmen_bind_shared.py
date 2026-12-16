"""真实双连接困百骸七杀仅施术者增伤，不向共享谢晋或队友发布易伤。"""
import copy,struct
from unittest.mock import patch

from static.skill_semantics.test_longshou_party_combat import ThreatProtocol
from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase,skill_request,op


class TangmenBindSharedTests(ThreatProtocol,LongshouPartyCase):
    career_pair=(0,4)

    def ready(self):
        for owner in(self.a,self.b):
            def enable(owner=owner):
                profile=copy.deepcopy(owner.c.profile)
                profile['_description_semantics_enabled']=True
                owner.c.sync_shenbing_profile(profile)
            owner.call(enable)
        self.select_knack(14112200,owner=self.b)
        self.enter_pair()
        def hold_and_align():
            self.a.c.dungeon.boss['next_move']=float('inf')
            self.a.c.dungeon.boss['next_attack']=float('inf')
            self.a.c.shared_npc.broadcast(())
        self.a.call(hold_and_align)
        boss=self.a.dungeon_state()['boss']
        x,y,_,layer=boss['physical']
        for index,owner in enumerate((self.a,self.b)):
            self.record(owner,owner.at(round(x-100-index*20),round(y),layer))
        self.flush(2)
        self.place_puppet()
        self.flush(2)
        return boss['actor']

    def place_puppet(self):
        from native_entry_runtime import _snapshot
        def mode():
            c=self.b.c
            return c.puppet_runtime.augment(_snapshot(c.dungeon,
                dict(spell=0,flow=0,target=0,observe_only=True)))['puppet']['mode']
        self.assertEqual(self.b.call(mode),'following',self.b.events[-8:])
        flow=8401;x=self.b.x+500;y=self.b.y
        body=struct.pack('>IIHB',14110001,14110001,flow,2)+struct.pack('>4i',self.b.layer,x,y,-987)+struct.pack('>ffQB',0.,0.,0,0)
        self.record(self.b,self.b.request(0x172,body,flow=flow))
        for _ in range(20):
            self.b.call(self.b.sample)
            self.record(self.b,self.b.pump())
            if self.b.call(mode)=='placed':return
        self.assertEqual(self.b.call(mode),'placed',self.b.events[-8:])

    def bind(self,actor,*,flow=8410):
        raw=skill_request(14112001,flow,actor,actor=self.b.role['actor_id'],direction=0.)
        cursor=self.b.call(lambda:len(self.b.events))
        self.record(self.b,self.b.dispatch(raw))
        self.flush(2)
        events=self.b.call(lambda:copy.deepcopy(self.b.events[cursor:]))
        self.assertEqual(len([data for event,data in events if event=='career_description_cast_committed'
            and data['root']==14112001 and data['flow']==flow]),1,events)
        self.assertEqual(len([data for event,data in events if event=='career_entry_accepted'
            and data['spell']==14112001 and data['flow']==flow and data['accepted']]),1,events)
        return raw

    def binding(self):
        return self.b.call(lambda:copy.deepcopy(self.b.e.state['career_semantics']['4']['statuses']['bind']))

    def own_factor(self,owner,actor):
        def read():
            from native_career_target_registry import bind,selected
            from native_tangmen_bind_shared import own_damage_factor
            e=owner.e;registry=bind(owner.c.dungeon,e,dict(scope=e.scope));target=selected(registry,actor)
            return own_damage_factor(e.profile,e.state['career_semantics'].get('4',{}),e.scope,actor,
                target.generation,target_is_player=False,now=e.clock())
        return owner.call(read)

    def multiplier(self,owner,actor):
        def read():
            from native_career_target_registry import bind
            from native_career_target_conditions import values
            e=owner.e;registry=bind(owner.c.dungeon,e,dict(scope=e.scope))
            return values(e,actor,registry=registry).get('incoming_damage_multiplier',1.)
        return owner.call(read)

    def test_successful_qisha_never_amplifies_teammate_quote_or_actual_hp(self):
        actor=self.ready();self.bind(actor)
        npc=self.a.dungeon_state()['boss']
        self.assertNotIn('tangmen_bind_vulnerability',npc)
        self.assertEqual(self.multiplier(self.a,actor),1.)
        self.assertEqual(self.multiplier(self.b,actor),1.)
        self.assertEqual(self.own_factor(self.b,actor),1.3)
        from native_dungeon_damage import quote_attack
        seen=[]
        def observe(skill,caster,target,**kwargs):
            plan=quote_attack(skill,caster,target,**kwargs)
            if caster.actor_id==self.a.role['actor_id'] and target.actor_id==actor:
                seen.append((kwargs['career_modifiers'].damage_factor,plan))
            return plan
        hp=npc['hp'][0]
        with patch('native_dungeon_damage.quote_attack',side_effect=observe):
            raw=skill_request(18108001,8411,actor,actor=self.a.role['actor_id'],direction=0.)
            self.record(self.a,self.a.dispatch(raw));self.advance(.8);self.flush(5)
        self.assertTrue(seen,self.a.events[-15:])
        self.assertTrue(all(factor==1. for factor,_ in seen),seen)
        damage=sum(plan['damage']for _,plan in seen)
        self.assertGreater(damage,0)
        self.assertEqual(hp-self.a.dungeon_state()['boss']['hp'][0],damage)

    def test_control_immune_npc_gets_own_qisha_lease_without_shared_control(self):
        actor=self.ready()
        def immune():
            self.a.c.dungeon.boss['control_immune']=True
            self.a.c.shared_npc.broadcast(())
        self.a.call(immune);self.flush(2);self.bind(actor)
        boss=self.a.dungeon_state()['boss']
        self.assertNotIn('tangmen_bind_vulnerability',boss)
        self.assertTrue(self.binding()['qisha'])
        self.assertEqual(self.own_factor(self.b,actor),1.3)
        self.assertFalse(self.b.call(lambda:self.b.e.controlled(actor)))
        self.assertEqual(self.multiplier(self.a,actor),1.)

    def test_binding_tangmen_quote_and_actual_hp_apply_one_factor(self):
        actor=self.ready();self.bind(actor)
        self.assertEqual(self.multiplier(self.a,actor),1.)
        from native_dungeon_damage import quote_attack
        seen=[]
        def observe(skill,caster,target,**kwargs):
            plan=quote_attack(skill,caster,target,**kwargs)
            if caster.actor_id==self.b.role['actor_id'] and target.actor_id==actor:
                seen.append((kwargs['career_modifiers'].damage_factor,plan['damage']))
            return plan
        hp=self.a.dungeon_state()['boss']['hp'][0]
        with patch('native_dungeon_damage.quote_attack',side_effect=observe):
            raw=skill_request(14101001,8412,actor,actor=self.b.role['actor_id'],direction=0.)
            self.record(self.b,self.b.dispatch(raw));self.advance(.8);self.flush(5)
        self.assertTrue(seen,self.b.events[-15:])
        self.assertTrue(all(factor==1.3 for factor,_ in seen),seen)
        damage=sum(amount for _,amount in seen)
        self.assertGreater(damage,0)
        self.assertEqual(hp-self.a.dungeon_state()['boss']['hp'][0],damage)

    def test_bind_expires_at_recorded_deadline(self):
        actor=self.ready();self.bind(actor);until=self.binding()['until']
        self.assertEqual(self.own_factor(self.b,actor),1.3)
        self.now=until
        for owner in(self.a,self.b):owner.call(owner.sample)
        self.flush(3)
        self.assertEqual(self.own_factor(self.b,actor),1.)
        self.assertEqual(self.multiplier(self.a,actor),1.)

    def test_source_leaving_team_never_exposes_own_lease_to_teammate(self):
        actor=self.ready();self.bind(actor)
        self.assertEqual(self.multiplier(self.a,actor),1.)
        self.record(self.b,self.b.request(0x2338,struct.pack('>Q',self.b.role['actor_id']),flow=8420))
        self.flush(3)
        self.assertEqual(self.multiplier(self.a,actor),1.)

    def test_source_disconnect_never_exposes_own_lease_to_teammate(self):
        actor=self.ready();self.bind(actor)
        self.assertEqual(self.multiplier(self.a,actor),1.)
        self.b.close()
        self.assertEqual(self.multiplier(self.a,actor),1.)

    def test_failed_source_store_leaves_no_bonus_and_retry_replay_never_renews(self):
        actor=self.ready();before=self.b.dungeon_state()
        generation,cursor=self.b.call(lambda:(self.b.e.generation,len(self.b.events)))
        raw=skill_request(14112001,8410,actor,actor=self.b.role['actor_id'],direction=0.)
        with patch.object(self.b.store,'_commit',side_effect=OSError('困百骸施术者Store失败'))as writer:
            self.record(self.b,self.b.dispatch(raw))
            self.flush(2)
            writer.assert_called_once()
        events=self.b.call(lambda:copy.deepcopy(self.b.events[cursor:]))
        rejected=[data for event,data in events if event=='career_entry_rejected'
            and data['spell']==14112001 and data['flow']==8410]
        self.assertEqual(len(rejected),1,events)
        self.assertFalse(rejected[0]['accepted'])
        self.assertEqual(rejected[0]['reason'],'困百骸施术者Store失败')
        self.assertFalse([data for event,data in events
            if event in('career_entry_accepted','career_description_cast_committed')
            and data.get('spell',data.get('root'))==14112001 and data['flow']==8410],events)
        failed=self.b.dungeon_state()
        self.assertEqual(self.b.call(lambda:self.b.e.generation),generation)
        for key in('entry','powers','file','context'):
            self.assertEqual(failed[key],before[key],key)
        self.assertEqual(self.own_factor(self.b,actor),1.)
        self.assertEqual(self.multiplier(self.a,actor),1.)
        self.assertEqual(self.bind(actor),raw)
        binding=self.binding();self.assertEqual(self.own_factor(self.b,actor),1.3)
        hp=self.a.dungeon_state()['boss']['hp'];self.advance(.5)
        self.record(self.b,self.b.dispatch(raw));self.flush(3)
        self.assertEqual(self.binding(),binding)
        events=self.b.call(lambda:copy.deepcopy(self.b.events[cursor:]))
        self.assertEqual(len([data for event,data in events if event=='career_description_cast_committed'
            and data['root']==14112001 and data['flow']==8410]),1,events)
        self.assertEqual(self.own_factor(self.b,actor),1.3)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],hp)
        self.assertNotIn('tangmen_bind_vulnerability',self.a.dungeon_state()['boss'])

    def test_encounter_generation_change_makes_committed_lease_stale(self):
        from native_longshou_party import validate_target
        actor=self.ready();self.bind(actor);self.assertEqual(self.own_factor(self.b,actor),1.3)
        def reservations():
            member=self.a.c.shared_npc
            with member.manager.registry.lock:
                encounter=member.encounter;job=encounter.combat_active
                return(None if job is None else(job['kind'],job['status'],job['event']),
                    tuple((row['kind'],row['event'])for row in encounter.combat_queue),
                    tuple(m.combat.pending['event']for m in encounter.members.values()
                        if m.combat is not None and m.combat.pending is not None))
        # 施放已提交不等于共享阶段已结清；不推进时钟，按原协议排空预约后再换代。
        for _ in range(20):
            if self.a.call(reservations)==(None,(),()):break
            self.flush()
        self.assertEqual(self.a.call(reservations),(None,(),()))
        target=self.b.call(lambda:self.b.c.shared_npc.target(None,actor))
        self.assertTrue(self.b.call(lambda:validate_target(target)))
        binding=self.binding()
        def next_generation():
            self.assertEqual(reservations(),(None,(),()))
            self.a.c.dungeon.boss=copy.deepcopy(self.a.c.dungeon.boss)
            self.a.c.shared_npc.broadcast(())
        self.a.call(next_generation)
        self.assertEqual(self.b.call(lambda:self.b.c.shared_npc.delivered),0)
        with self.assertRaisesRegex(ValueError,'共享NPC尚未实际交付或已经失效'):
            self.b.call(lambda:validate_target(target))
        self.flush(2)
        for owner in(self.a,self.b):
            current=owner.call(lambda:owner.c.shared_npc.target(None,actor))
            self.assertEqual(current.actor,actor)
            self.assertGreater(current.before['hp'][0],0)
            self.assertTrue(owner.call(lambda:validate_target(current)))
            self.assertEqual(current.generation,target.generation+1)
            self.assertEqual(owner.call(lambda:owner.c.shared_npc.delivered),current.generation)
        with self.assertRaisesRegex(ValueError,'共享NPC代次或状态已经变化'):
            self.b.call(lambda:validate_target(target))
        self.assertEqual(self.binding(),binding)
        self.assertEqual(self.own_factor(self.b,actor),1.)
        self.assertEqual(self.multiplier(self.a,actor),1.)


if __name__=='__main__':
    import unittest
    unittest.main()

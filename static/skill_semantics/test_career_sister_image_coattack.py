"""原172/真实妹妹/源方Store验证远端姐妹主击与共击，不注入命中回执。"""
import copy,unittest
from dataclasses import replace
from unittest.mock import patch
from static.skill_semantics.test_career_sister_image import SisterImageTests,PublicSisterImageTests
from static.skill_semantics.test_career_team_effects import TeamEffectTests
import native_career_image_transfer as transfer
import native_career_tick_owner as ticks
import native_career_sister_image_coattack as coattack


class RemoteCoattackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):SisterImageTests.setUpClass();cls.profiles=SisterImageTests.profiles
    peer=SisterImageTests.peer;ready=SisterImageTests.ready;activate=SisterImageTests.activate
    packets=SisterImageTests.packets;deliver=SisterImageTests.deliver;raw=SisterImageTests.raw
    start_cast=SisterImageTests.start_cast;pending_hit=SisterImageTests.pending_hit
    receive_hit=SisterImageTests.receive_hit;summon=SisterImageTests.summon;kill_sister=SisterImageTests.kill_sister

    def pending(self,root=11141018,flow=8901,*,fusion=None):
        service=self.summon(fusion=fusion);f,w,e=self.target
        f.effect.powers[9]=(0,100);f.effect.powers[10]=(30 if root==11141026 else 0,100)
        p=self.pending_hit(root,flow);pending=transfer._all_pending(e)
        self.assertEqual(len(pending),2)
        parent,child=pending;self.assertIs(parent,p);self.assertEqual(child.offer['transfer_kind'],coattack.KIND)
        self.assertEqual(child.result['caster'],service.ledger()['entity']['actor'])
        self.assertEqual(parent.result['caster'],e.actor);self.assertNotEqual(parent.result['caster'],child.result['caster'])
        return service,parent,child

    def source_hp(self,value):
        f,w,e=self.source;draft=copy.deepcopy(w.store.state)
        draft.travel['instance']['hp'][str(w.boss['actor'])]=[value,w.boss['hp'][1]]
        w._commit(draft);w.boss['hp']=(value,w.boss['hp'][1]);w.c.team.refresh_effects()

    def test_original_basic_parent_and_child_hp_casters_resources_and_no_local_alias(self):
        service,parent,child=self.pending();f,w,e=self.target;sw=self.source[1]
        self.assertEqual(w.boss['hp'][0],700000-parent.result['damage'])
        self.assertEqual(f.effect.powers[9],(2,100));self.assertEqual(f.effect.powers[10],(0,100))
        local=copy.deepcopy(w.boss);self.receive_hit();self.assertEqual(sw.boss['hp'][0],700000-parent.result['damage'])
        f.skills.poll_replies();self.assertTrue(transfer.blocked(e));self.assertFalse(parent.phase.get('done'))
        self.assertEqual(f.effect.powers[10],(0,100))
        self.receive_hit();out=f.skills.poll_replies();self.assertFalse(transfer.blocked(e))
        self.assertEqual(sw.boss['hp'][0],700000-parent.result['damage']-child.result['damage'])
        self.assertEqual(w.boss,local);self.assertEqual(f.effect.powers[9],(2,100));self.assertEqual(f.effect.powers[10],(10,100))
        visual=next(v for v in out if v[4:8]==b'\0\0\x01_')
        self.assertEqual(int.from_bytes(visual[16:24],'big'),service.ledger()['entity']['actor'])
        before=copy.deepcopy((sw.boss,w.boss,e.state,f.effect.powers));w.accepted([parent.raw])
        self.assertEqual((sw.boss,w.boss,e.state,f.effect.powers),before)

    def test_child_is_not_received_before_original_committed_parent_even_when_queued_first(self):
        _,parent,child=self.pending(flow=8902);f,w,e=self.target
        e._remote_image_pending=child;e._remote_image_queue=(parent,)
        self.receive_hit();sf,sw,se=self.source
        self.assertIn(parent.offer['key'],se.state['status'][transfer.ACK]);self.assertNotIn(child.offer['key'],se.state['status'][transfer.ACK])
        self.assertEqual(sw.boss['hp'][0],700000-parent.result['damage'])
        self.receive_hit();out=f.skills.poll_replies()
        self.assertEqual(f.effect.powers[10],(10,100));self.assertTrue(transfer.blocked(e));self.assertFalse(parent.phase.get('done'))
        f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[10],(10,100))

    def test_receiver_store_failure_then_child_ack_store_failure_preserve_rng_and_once(self):
        _,parent,child=self.pending(flow=8903);f,w,e=self.target;sf,sw,se=self.source
        w.c.team.refresh_effects();ticks.bind(sw,se);p=ticks.prepare(se)
        before=copy.deepcopy((sw.boss,se.state,sw.store.state,sw.rng.getstate()))
        with patch.object(sw.store,'_commit',side_effect=OSError('source failed')):
            with self.assertRaises(OSError):ticks.commit(p)
        self.assertEqual((sw.boss,se.state,sw.store.state,sw.rng.getstate()),before)
        ticks.commit(p);sw.c.team.refresh_effects();f.skills.poll_replies();self.receive_hit()
        before=copy.deepcopy((w.store.state,e.state,w.rng.getstate(),f.effect.powers));hp=sw.boss['hp']
        with patch.object(w.store,'_commit',side_effect=OSError('child ACK failed')):f.skills.poll_replies()
        self.assertEqual((w.store.state,e.state,w.rng.getstate(),f.effect.powers),before);self.assertEqual(sw.boss['hp'],hp)
        f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[10],(10,100));self.assertEqual(sw.boss['hp'],hp)

    def test_sender_failed_store_publishes_neither_parent_nor_child_and_keeps_rng(self):
        self.summon();f,w,e=self.target;f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,100)
        raw=self.raw(11141018,8913);w.preflight(0x172,raw);w.accepted(f.skills.handle_request(0x172,raw)or[])
        due=[]
        for _ in range(20):
            TeamEffectTests.advance(self,.05);due=f.skills.poll_replies()
            if any((e.authorize(p)or{}).get('kind')=='default'for p in due):break
            w.accepted(due)
        before=copy.deepcopy((e.state,w.store.state,w.rng.getstate(),f.effect.powers,w.boss))
        with patch.object(w.store,'_commit',side_effect=OSError('original sender Store failed')):w.accepted(due)
        self.assertEqual((e.state,w.store.state,w.rng.getstate(),f.effect.powers,w.boss),before)
        self.assertFalse(transfer.incoming(self.source[1],self.source[2]));self.assertFalse(transfer.blocked(e))
        TeamEffectTests.advance(self,.31);w.accepted(due);self.assertEqual(len(transfer._all_pending(e)),2)

    def test_rebased_parent_lethal_cancels_child_without_repeating_reward(self):
        _,parent,child=self.pending(flow=8904);f,w,e=self.target;sw=self.source[1];self.source_hp(1);calls=[]
        sw.reward_provider=lambda *a:calls.append(a[:2])or[]
        self.receive_hit();f.skills.poll_replies()
        self.assertFalse(transfer.blocked(e));self.assertEqual(sw.boss['hp'][0],0);self.assertEqual(len(calls),1)
        self.assertEqual(f.effect.powers[10],(0,100));self.assertNotIn(child.offer['key'],e.state['status'][transfer.OUT])

    def test_child_lethal_uses_source_death_reward_once_with_current_hp_rebase(self):
        _,parent,child=self.pending(flow=8905);f,w,e=self.target;sw=self.source[1]
        self.source_hp(parent.result['damage']+1);calls=[];sw.reward_provider=lambda *a:calls.append(a[:2])or[]
        self.receive_hit();f.skills.poll_replies();self.assertEqual(sw.boss['hp'][0],1)
        self.receive_hit();f.skills.poll_replies()
        self.assertEqual(sw.boss['hp'][0],0);self.assertEqual(len(calls),1);self.assertFalse(transfer.blocked(e))
        self.assertEqual(f.effect.powers[10],(10,100));w.accepted([parent.raw]);self.assertEqual(len(calls),1)

    def test_five_chain_first_original_stage_grants_light_five_and_shadow_ten(self):
        _,parent,child=self.pending(root=11141026,flow=8906);f,w,e=self.target
        shadow=f.effect.powers[10][0];self.receive_hit();f.skills.poll_replies();self.receive_hit();f.skills.poll_replies()
        self.assertEqual(f.effect.powers[9],(5,100));self.assertEqual(f.effect.powers[10][0],shadow+10)
        self.assertFalse(transfer.blocked(e));self.assertNotEqual(child.result['caster'],parent.result['caster'])

    def test_original_jingang_replacement_never_creates_sister_remote_child(self):
        self.summon();f,w,e=self.target;sw=self.source[1];sw.boss['super_armor']=True;sw.c.team.refresh_effects()
        f.effect.powers[9]=(0,100);f.effect.powers[10]=(30,100)
        p=self.pending_hit(11141026,8907)
        self.assertTrue(all(v.offer.get('transfer_kind')!=coattack.KIND for v in transfer._all_pending(e)))
        self.receive_hit();f.skills.poll_replies();self.assertEqual(f.effect.powers[9],(20,100));self.assertEqual(f.effect.powers[10],(30,100))

    def test_same_type_plain_or_changed_numeric_cap_cannot_authorize_npc_damage(self):
        _,parent,child=self.pending(flow=8908);cap,_=coattack._source(self.target[2],child.result)
        self.assertEqual(coattack.validate_cap(cap,parent.phase['skill'],cap.caster,cap.target),'outgoing')
        with self.assertRaises(ValueError):coattack.validate_cap(replace(cap,revision=cap.revision+1),parent.phase['skill'],cap.caster,cap.target)
        from native_dungeon_damage import quote_attack,DamageRejected
        with self.assertRaises(DamageRejected):quote_attack(parent.phase['skill'],cap.caster,cap.target,policy='offline-dungeon-combat-v1')

    def test_dead_sister_after_committed_child_ack_gives_shadow_without_reviving(self):
        service,parent,child=self.pending(flow=8909);f,w,e=self.target
        self.receive_hit();f.skills.poll_replies();self.receive_hit();hp=self.source[1].boss['hp'];self.kill_sister(service)
        f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[10],(10,100))
        self.assertIsNone(service.ledger()['entity']);self.assertEqual(self.source[1].boss['hp'],hp)

    def test_sister_death_before_child_source_commit_retires_child_without_damage(self):
        service,parent,child=self.pending(flow=8914);f,w,e=self.target
        self.receive_hit();f.skills.poll_replies();self.kill_sister(service)
        hp=self.source[1].boss['hp'];self.assertFalse(transfer.incoming(self.source[1],self.source[2]))
        TeamEffectTests.advance(self,child.offer['until']-f.clock()+.01);f.skills.poll_replies()
        self.assertFalse(transfer.blocked(e));self.assertEqual(self.source[1].boss['hp'],hp);self.assertEqual(f.effect.powers[10],(0,100))

    def test_fusion_qisha_child_committed_hit_heals_wounded_actual_sister_once(self):
        service=self.summon(fusion=12);f,w,e=self.target;entity=service.ledger()['entity'];x,y,z,l=f.f.terrain.point
        f.f.terrain.point=(x+400,y,z,l);w.rng.seed(1);w._attack(f.f.terrain.point)
        injured=service.ledger()['entity']['hp'];self.assertLess(injured[0],injured[1]);f.f.terrain.point=(x,y,z,l)
        f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,100);TeamEffectTests.advance(self,.26)
        self.pending_hit(11141018,8915);parent,child=transfer._all_pending(e)
        self.assertEqual(service.ledger()['entity']['hp'],injured)
        self.receive_hit();f.skills.poll_replies();self.assertEqual(service.ledger()['entity']['hp'],injured)
        self.receive_hit();f.skills.poll_replies()
        self.assertEqual(service.ledger()['entity']['hp'][0],min(injured[1],injured[0]+max(1,injured[1]//100)))
        hp=service.ledger()['entity']['hp'];w.accepted([parent.raw]);self.assertEqual(service.ledger()['entity']['hp'],hp)

    def test_new_cast_consumes_committed_two_receipts_before_cancelling_old_phase(self):
        _,parent,child=self.pending(flow=8910);f,w,e=self.target
        self.receive_hit();self.receive_hit();hp=self.source[1].boss['hp'];raw=self.raw(11141022,8911)
        self.assertIsNone(w.preflight(0x172,raw));f.skills.handle_request(0x172,raw)
        self.assertTrue(e.last_result['accepted']);self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[10],(10,100))
        self.assertEqual(self.source[1].boss['hp'],hp)

    def test_guard_overlap_uses_sister_three_times_and_qisha_factor_with_once_gain(self):
        service,parent,child=self.pending(root=11141032,flow=8912,fusion=12);f,w,e=self.target
        self.assertEqual(child.result['caster'],service.ledger()['entity']['actor'])
        self.receive_hit();f.skills.poll_replies();self.receive_hit();f.skills.poll_replies()
        self.assertFalse(transfer.blocked(e));self.assertTrue(child.result['damage']>0)

    def test_guard_independent_sister_radius_needs_no_owner_hit_or_owner_resource(self):
        service=self.summon(fusion=12);f,w,e=self.target
        import native_career_image_remote as remote
        actor=self.owner.augment(self.context)['image']['actor'];image=remote.select(w,e,actor)
        x,y,z,l=image.offer['physical'];f.f.terrain.point=(x-700,y,z,l);w.c.team.refresh_effects()
        f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,100)
        child=self.pending_hit(11141032,8916)
        self.assertEqual(len(transfer._all_pending(e)),1);self.assertNotIn('parent_key',child.offer)
        self.assertTrue(child.result['independent_sister_guard']);self.assertEqual(child.result['caster'],service.ledger()['entity']['actor'])
        self.assertEqual(f.effect.powers[9],(0,100));before=copy.deepcopy(w.boss);shadow=f.effect.powers[10]
        self.receive_hit();f.skills.poll_replies()
        self.assertEqual(self.source[1].boss['hp'][0],700000-child.result['damage'])
        self.assertEqual(w.boss,before);self.assertEqual(f.effect.powers[9],(0,100));self.assertEqual(f.effect.powers[10],shadow)
        self.assertFalse(transfer.blocked(e))

    def test_sister_miss_does_not_overwrite_positive_owner_sequence_outcome(self):
        self.summon();f,w,e=self.target;sw=self.source[1]
        sw.boss['row']=copy.deepcopy(sw.boss['row']);sw.boss['row']['original_definition']['attributes']['nLevel']='260'
        sw.c.team.refresh_effects();w.rng.seed(57);f.effect.powers[10]=(0,100)
        parent=self.pending_hit(11141018,8917);child=transfer._all_pending(e)[1]
        self.assertGreater(parent.result['damage'],0);self.assertEqual(child.result['damage'],0)
        self.receive_hit();f.skills.poll_replies();self.receive_hit();f.skills.poll_replies()
        self.assertFalse(transfer.blocked(e));self.assertEqual(f.effect.powers[10],(0,100))
        self.assertEqual(self.source[1].boss['hp'][0],700000-parent.result['damage'])

    def test_guard_excludes_mirror_outside_real_sister_radius(self):
        from static.skill_semantics.test_career_sister_production import ProductionTests
        original=ProductionTests.route
        def relocate_before_actual_summon(test,f,e,*args):
            x,y,z,l=f.f.terrain.point;self.initial_point=(x,y,z,l);f.f.terrain.point=(x-501,y,z,l)
            return original(test,f,e,*args)
        with patch.object(ProductionTests,'route',relocate_before_actual_summon):self.summon(fusion=12)
        f,w,e=self.target;f.f.terrain.point=self.initial_point;w.c.team.refresh_effects()
        parent=self.pending_hit(11141032,8920)
        self.assertEqual(len(transfer._all_pending(e)),1);self.assertEqual(parent.result['caster'],e.actor)
        self.assertNotIn('remote_sister_coattack_token',parent.result)
        self.receive_hit();f.skills.poll_replies();self.assertFalse(transfer.blocked(e))

    def test_cancelled_original_phase_never_publishes_uncommitted_child(self):
        _,parent,child=self.pending(flow=8918);f,w,e=self.target
        self.receive_hit();f.skills.poll_replies();hp=self.source[1].boss['hp']
        e.cancel('other_accepted_cast');w.c.team.refresh_effects()
        self.assertFalse(transfer.incoming(self.source[1],self.source[2]))
        with self.assertRaisesRegex(ValueError,'cancelled'):transfer._valid(child)
        f.skills.poll_replies();self.assertFalse(transfer.blocked(e));self.assertEqual(self.source[1].boss['hp'],hp)
        self.assertEqual(f.effect.powers[10],(0,100))

    def test_dead_owner_consumes_both_already_committed_receipts_without_losing_child_feedback(self):
        service,parent,child=self.pending(flow=8919);f,w,e=self.target
        self.receive_hit();self.receive_hit();hp=self.source[1].boss['hp'];self.kill_sister(service)
        draft=copy.deepcopy(w.store.state);draft.powers[0]=(1,draft.powers[0][1]);w._commit(draft)
        f.effect.powers[0]=draft.powers[0];w.rng.seed(1);w._attack(f.f.terrain.point)
        self.assertEqual(w.store.state.powers[0][0],0)
        out=f.skills.poll_replies();self.assertTrue(transfer.blocked(e));out+=f.skills.poll_replies()
        self.assertFalse(transfer.blocked(e));self.assertEqual(self.source[1].boss['hp'],hp)
        self.assertIn(parent.offer['key'],e.state['status'][transfer.DONE]);self.assertIn(child.offer['key'],e.state['status'][transfer.DONE])
        self.assertIsNone(transfer._ack(child));self.assertEqual(sum(v[4:8]==b'\0\0\x01_'for v in out),2)


class PublicRemoteCoattackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):PublicSisterImageTests.setUpClass();cls.profiles=PublicSisterImageTests.profiles
    peer=PublicSisterImageTests.peer;ready=PublicSisterImageTests.ready;packets=PublicSisterImageTests.packets
    deliver=PublicSisterImageTests.deliver;raw=PublicSisterImageTests.raw;start_cast=PublicSisterImageTests.start_cast
    pending_hit=PublicSisterImageTests.pending_hit;receive_hit=PublicSisterImageTests.receive_hit

    def test_public_parent_and_actual_sister_coattack_source_store_ack_and_casters(self):
        from static.skill_semantics.test_career_sister_production import ProductionTests
        self.ready();f,w,e=self.target;sf,sw,se=self.source;r=w.c.sister_runtime
        ProductionTests.route(self,f,e,11141068,8930);job=e._career_sister_requests[(11141068,8930)]['job']
        z=w._sample()['physical_position'][2];wirez=w._sample()['position'][2]
        w.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**p,ok=True,physical_z=z,wire_z=wirez)for p in job.points])
        out=w.accepted(e.poll());spawn=next(v for v in out if v[4:8]==b'\0\0\x05\x8d')
        r.send_owned_response(w.c.connection,spawn);self.sockets[e.actor][1].recv(16384);ticks.commit(ticks.prepare(e))
        TeamEffectTests.advance(self,.81);f.effect.powers[9]=(0,100);f.effect.powers[10]=(0,100)
        parent=self.pending_hit(11141018,8931);child=transfer._all_pending(e)[1];local=copy.deepcopy(w.state['mobs'])
        self.assertEqual(parent.result['caster'],e.actor);self.assertEqual(child.result['caster'],r.service.ledger()['entity']['actor'])
        self.receive_hit();out=w.accepted(f.skills.poll_replies());self.assertEqual(f.effect.powers[10],(0,100))
        self.receive_hit();out+=w.accepted(f.skills.poll_replies())
        self.assertFalse(transfer.blocked(e));self.assertEqual(w.state['mobs'],local)
        self.assertEqual(sw.state['mobs'][self.subject]['hp'][0],700000-parent.result['damage']-child.result['damage'])
        self.assertEqual(f.effect.powers[9],(2,100));self.assertEqual(f.effect.powers[10],(10,100))
        casters=[int.from_bytes(v[16:24],'big')for v in out if v[4:8]==b'\0\0\x01_']
        self.assertIn(e.actor,casters);self.assertIn(child.result['caster'],casters)


if __name__=='__main__':unittest.main(verbosity=2)

"""真实已交付融合妹妹自主未满/翼杀→队友镜像本体Store→定向ACK。"""
import copy,unittest
from dataclasses import replace
from unittest.mock import patch
from static.skill_semantics import test_career_sister_image as sister_fixture
from static.skill_semantics import test_career_team_effects as team_fixture
import native_career_tick_owner as ticks
import native_career_image_transfer as transfer
import native_xueyi_autonomous as auto
import native_xueyi_autonomous_image as remote


class AutonomousImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):sister_fixture.SisterImageTests.setUpClass();cls.profiles=sister_fixture.SisterImageTests.profiles
    peer=sister_fixture.SisterImageTests.peer;ready=sister_fixture.SisterImageTests.ready;activate=sister_fixture.SisterImageTests.activate
    packets=sister_fixture.SisterImageTests.packets;deliver=sister_fixture.SisterImageTests.deliver;raw=sister_fixture.SisterImageTests.raw
    summon=sister_fixture.SisterImageTests.summon;receive_hit=sister_fixture.SisterImageTests.receive_hit

    def advance(self,seconds):
        team_fixture.TeamEffectTests.advance(self,seconds)
        if 'third'in self.__dict__:self.third[0].clock.advance(seconds);self.third[1].c.team.refresh_effects()

    def kill_sister(self,service):
        f,w,e=self.target;origin=service.ledger()['entity']['position']
        w.boss.update(physical=(origin[0]+100,*origin[1:]),wire=(origin[0]+100,origin[1],10,origin[3]))
        sister_fixture.SisterImageTests.kill_sister(self,service)
        self.assertGreater(w.store.state.powers[0][0],0)

    def wound(self,service):
        f,w,e=self.target;origin=service.ledger()['entity']['position'];position=f.f.terrain.point;boss=copy.deepcopy(w.boss)
        w.boss.update(physical=(origin[0]+100,*origin[1:]),wire=(origin[0]+100,origin[1],10,origin[3]))
        f.f.terrain.point=(origin[0]+500,*origin[1:]);w.rng.seed(1);w._attack(f.f.terrain.point)
        self.assertLess(service.ledger()['entity']['hp'][0],service.ledger()['entity']['hp'][1])
        f.f.terrain.point=position;w.boss.update(boss);return service.ledger()['entity']['hp']

    def autonomous(self,*,local=False):
        service=self.summon(fusion=12);f,w,e=self.target
        self.advance(1.01);ticks.prepare(e)
        for q in f.f.terrain.calls:
            if q['id']not in f.f.terrain.results:
                f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=1000,wire_z=10,z_factor=100)for p in q['points']])
        self.advance(.05);ticks.commit(ticks.prepare(e));self.advance(1)
        from native_career_target_motion_bridge import tick
        tick(e);self.assertNotIn('summon_pending',e.state['career_semantics']['11']['counters'])
        entity=service.ledger()['entity'];origin=entity['position'];distance=100 if local else 900
        w.boss.update(physical=(origin[0]+distance,*origin[1:]),wire=(origin[0]+distance,origin[1],10,origin[3]))
        f.effect.powers[10]=(0,100);w.c.team.refresh_effects();self.source[1].c.team.refresh_effects()
        return service

    def attack(self):
        f,w,e=self.target;p=ticks.prepare(e);self.assertIsNotNone(p)
        rows=p.action.state.get('status',{}).get(remote.KEY,{})
        self.assertTrue(rows);ticks.commit(p);w.c.team.refresh_effects()
        return p,list(rows.values())

    def settle(self):
        f,w,e=self.target;p=ticks.prepare(e)
        if p is None:self.advance(.25001);p=ticks.prepare(e)
        self.assertIsNotNone(p)
        self.assertTrue(any(a.get('kind')==remote.ACK_ACTION for a in p.action.applied))
        return ticks.commit(p)

    def test_original_tick_remote_only_actual_sister_and_three_phase_once_resources(self):
        service=self.autonomous();f,w,e=self.target;local=copy.deepcopy(w.boss);source_hp=self.source[1].boss['hp'][0]
        for n,skill in enumerate((11144073,11144073,11144074)):
            if n:self.advance(.50001)
            p,rows=self.attack();self.assertEqual(len(rows),1);row=rows[0]
            self.assertEqual(p.action.quotes,());self.assertEqual(row['skill'],skill)
            self.assertEqual(row['plan']['caster'],service.ledger()['entity']['actor']);self.assertNotEqual(row['plan']['caster'],e.actor)
            self.assertEqual(f.effect.powers[10],(10*n,100));self.assertFalse(transfer.blocked(e))
            self.receive_hit();source_hp-=row['damage'];self.assertEqual(self.source[1].boss['hp'][0],source_hp)
            out=self.settle();self.assertEqual(f.effect.powers[10],(10*(n+1),100));self.assertEqual(w.boss,local)
            visual=next(p for p in out if p[4:8]==b'\0\0\x01_');self.assertEqual(int.from_bytes(visual[16:24],'big'),row['plan']['caster'])
        self.assertEqual(e.state['status'][auto.KEY]['phase'],0)
        self.assertFalse(e.state['status'][remote.KEY]);self.assertFalse(e._autonomous_image_committed)

    def test_sender_store_failure_keeps_cycle_rng_hp_and_never_publishes(self):
        self.autonomous();f,w,e=self.target;p=ticks.prepare(e)
        before=copy.deepcopy((e.state,w.store.state,w.rng.getstate(),w.boss,f.effect.powers));disk=w.store.path.read_bytes()
        with patch.object(w.store,'_commit',side_effect=OSError('sender')):
            with self.assertRaises(OSError):ticks.commit(p)
        self.assertEqual((e.state,w.store.state,w.rng.getstate(),w.boss,f.effect.powers),before);self.assertEqual(w.store.path.read_bytes(),disk)
        self.assertFalse(transfer.incoming(self.source[1],self.source[2]));q=ticks.prepare(e)
        self.assertEqual(q.action.state['status'][remote.KEY],p.action.state['status'][remote.KEY]);ticks.commit(q)
        w.c.team.refresh_effects();self.assertTrue(transfer.incoming(self.source[1],self.source[2]))

    def test_receiver_and_ack_store_failures_keep_original_once_result(self):
        self.autonomous();_,rows=self.attack();f,w,e=self.target;sf,sw,se=self.source;ticks.bind(sw,se);p=ticks.prepare(se)
        before=copy.deepcopy((se.state,sw.store.state,sw.boss,sw.rng.getstate()))
        with patch.object(sw.store,'_commit',side_effect=OSError('receiver')):
            with self.assertRaises(OSError):ticks.commit(p)
        self.assertEqual((se.state,sw.store.state,sw.boss,sw.rng.getstate()),before);ticks.commit(p);sw.c.team.refresh_effects()
        self.advance(.25001);p=ticks.prepare(e);self.assertIsNotNone(p)
        before=copy.deepcopy((e.state,w.store.state,f.effect.powers,w.rng.getstate()));hp=sw.boss['hp']
        with patch.object(w.store,'_commit',side_effect=OSError('ack')):
            with self.assertRaises(OSError):ticks.commit(p)
        self.assertEqual((e.state,w.store.state,f.effect.powers,w.rng.getstate()),before)
        self.assertIsNotNone(remote.receipt(w,e,rows[0]));ticks.commit(p)
        self.assertEqual(sw.boss['hp'],hp);self.assertEqual(f.effect.powers[10],(10,100));self.assertFalse(e.state['status'][remote.KEY])

    def test_committed_ack_survives_source_one_second_deadline_and_image_expiry(self):
        self.autonomous();_,rows=self.attack();f,w,e=self.target;self.receive_hit();hp=self.source[1].boss['hp']
        self.advance(rows[0]['until']-f.clock()+.1)
        self.assertGreater(f.clock(),rows[0]['created']+1);self.settle()
        self.assertEqual(f.effect.powers[10],(10,100));self.assertEqual(self.source[1].boss['hp'],hp)

    def test_local_and_remote_same_source_reward_only_once(self):
        self.autonomous(local=True);p,rows=self.attack();f,w,e=self.target
        self.assertTrue(p.action.quotes);self.assertGreater(p.action.quotes[0]['damage_plan']['damage'],0)
        self.assertEqual(f.effect.powers[10],(10,100));self.receive_hit();self.settle()
        self.assertEqual(f.effect.powers[10],(10,100));self.assertEqual(e.state['status'][remote.GAIN].count(rows[0]['autonomous_source']),1)

    def test_source_hp_rebase_lethal_reward_once_without_dingli_transfer(self):
        self.autonomous();_,rows=self.attack();sf,sw,se=self.source;f,w,e=self.target
        draft=copy.deepcopy(sw.store.state);draft.travel['instance']['hp'][str(sw.boss['actor'])]=[1,700000];sw._commit(draft)
        sw.boss['hp']=(1,700000);sw.c.team.refresh_effects();calls=[];sw.reward_provider=lambda *a:calls.append(a)or[];dp=sw.boss['dingli']
        self.receive_hit();self.settle();self.assertEqual(sw.boss['hp'][0],0);self.assertEqual(len(calls),1)
        self.assertEqual(sw.boss['dingli'],dp);self.assertEqual(f.effect.powers[10],(10,100));self.assertFalse(remote.due(w,e,f.clock()))

    def test_plain_or_mutated_numeric_source_rejected(self):
        self.autonomous();f,w,e=self.target;p=ticks.prepare(e);row=next(iter(p.action.state['status'][remote.KEY].values()))
        cap,_=e._autonomous_image_quotes[row['key']]
        self.assertEqual(remote.validate_cap(cap,row['skill'],cap.caster,cap.target),'outgoing')
        with self.assertRaises(ValueError):remote.validate_cap(replace(cap,target=replace(cap.target,hp=1)),row['skill'],cap.caster,cap.target)
        from native_dungeon_damage import quote_attack,DamageRejected
        with self.assertRaises(DamageRejected):quote_attack(row['skill'],cap.caster,cap.target,policy='offline-dungeon-combat-v1')

    def test_sister_dies_before_source_commit_no_request_and_after_ack_no_revive(self):
        for committed in(False,True):
            service=self.autonomous();_,rows=self.attack();f,w,e=self.target
            if committed:self.receive_hit()
            hp=self.source[1].boss['hp'];self.kill_sister(service)
            if committed:
                self.settle();self.assertEqual(f.effect.powers[10],(10,100));self.assertIsNone(service.ledger()['entity'])
            else:
                w.c.team.refresh_effects();self.assertFalse(transfer.incoming(self.source[1],self.source[2]))
                self.advance(rows[0]['until']+5-f.clock()+.01);ticks.commit(ticks.prepare(e));self.assertEqual(f.effect.powers[10],(0,100))
            self.assertEqual(self.source[1].boss['hp'],hp);self.doCleanups()

    def test_wing_after_actual_three_swings_keeps_own_cooldown_and_fixed_numeric(self):
        service=self.autonomous();f,w,e=self.target
        for n in range(3):
            if n:self.advance(.25001)
            self.attack();self.receive_hit();self.settle()
        weiman_cd=service.ledger()['entity']['cooldowns'][auto.ROOT];self.advance(.50001)
        p,rows=self.attack();row=rows[0];self.assertEqual(row['skill'],auto.WING);self.assertEqual(row['plan']['coefficient_from_root'],auto.WING)
        self.assertEqual(service.ledger()['entity']['cooldowns'][auto.WING],row['created']+10)
        self.assertEqual(service.ledger()['entity']['cooldowns'][auto.ROOT],weiman_cd)
        self.receive_hit();self.settle();self.assertEqual(f.effect.powers[10],(40,100))

    def test_two_remote_reverse_acks_and_local_hit_share_shadow_and_heal_once(self):
        from static.skill_semantics.test_career_image_auto_area import AutomaticAreaTests
        for local in(False,True):
            service=self.autonomous(local=local);third=AutomaticAreaTests.third_source(self);injured=self.wound(service)
            f,w,e=self.target;p,rows=self.attack();self.assertEqual(len(rows),2)
            hp=min(injured[1],injured[0]+max(1,injured[1]//100))
            self.assertEqual(service.ledger()['entity']['hp'][0],hp if local else injured[0])
            for peer in(third,self.source):
                pf,pw,pe=peer;ticks.bind(pw,pe);q=ticks.prepare(pe);self.assertIsNotNone(q);ticks.commit(q);pw.c.team.refresh_effects()
                self.settle();self.assertEqual(f.effect.powers[10],(10,100));self.assertEqual(service.ledger()['entity']['hp'][0],hp)
            self.assertEqual(len(e.state['status'][remote.RECEIVED]),2);self.doCleanups();self.__dict__.pop('third',None)

    def test_dead_owner_consumes_committed_ack_through_original_poll_store_without_reward(self):
        service=self.autonomous();_,rows=self.attack();self.receive_hit();f,w,e=self.target;hp=self.source[1].boss['hp']
        self.kill_sister(service);origin=w.boss['physical'];f.f.terrain.point=origin
        draft=copy.deepcopy(w.store.state);draft.powers[0]=(1,draft.powers[0][1]);w._commit(draft)
        w.rng.seed(1);w._attack(f.f.terrain.point);self.assertEqual(w.store.state.powers[0][0],0)
        before=copy.deepcopy((e.state,w.store.state,w.rng.getstate(),f.effect.powers))
        with patch.object(w.store,'_commit',side_effect=OSError('dead ACK')):self.assertEqual(f.skills.poll_replies(),[])
        self.assertEqual((e.state,w.store.state,w.rng.getstate(),f.effect.powers),before)
        out=f.skills.poll_replies();self.assertTrue(out);self.assertFalse(e.state['status'][remote.KEY])
        self.assertEqual(f.effect.powers[10],(0,100));self.assertEqual(self.source[1].boss['hp'],hp)
        self.assertEqual(w.store.state.powers[0][0],0);self.assertFalse(f.skills.poll_replies())

    def test_source_leave_or_disconnect_after_commit_still_consumes_original_ack(self):
        for mode in('leave','disconnect','during_store'):
            self.autonomous();self.attack();self.receive_hit();f,w,e=self.target;sw=self.source[1]
            if mode=='leave':self.registry.leave(sw.c.team.lease)
            elif mode=='disconnect':sw.c.team.detach()
            team_fixture.TeamEffectTests.advance(self,.25001,publish=False);w.c.team.refresh_effects()
            p=ticks.prepare(e);self.assertIsNotNone(p)
            original=w.store._commit
            def store(draft):
                original(draft)
                if mode=='during_store':sw.c.team.detach()
            with patch.object(w.store,'_commit',side_effect=store):out=ticks.commit(p)
            self.assertTrue(out);self.assertEqual(f.effect.powers[10],(10,100));self.assertFalse(e.state['status'][remote.KEY]);self.doCleanups()

    def test_uncommitted_source_departure_rejects_receiver_before_hp_store(self):
        self.autonomous();self.attack();sf,sw,se=self.source;f,w,e=self.target;ticks.bind(sw,se);p=ticks.prepare(se)
        self.assertIsNotNone(p);before=copy.deepcopy((sw.boss,sw.store.state,se.state,sw.rng.getstate()))
        self.registry.leave(w.c.team.lease)
        with self.assertRaises(ValueError):ticks.commit(p)
        self.assertEqual((sw.boss,sw.store.state,se.state,sw.rng.getstate()),before)

    def test_actual_miss_has_no_shadow_or_heal_after_ack(self):
        service=self.autonomous();injured=self.wound(service);f,w,e=self.target;sw=self.source[1]
        sw.boss['row']=copy.deepcopy(sw.boss['row']);sw.boss['row']['original_definition']['attributes']['nLevel']=200
        sw.c.team.refresh_effects();w.rng.seed(2);_,rows=self.attack();self.assertEqual(rows[0]['damage'],0)
        self.receive_hit();self.settle();self.assertEqual(f.effect.powers[10],(0,100));self.assertEqual(service.ledger()['entity']['hp'],injured)

    def test_prepared_source_revalidation_and_failed_quote_cache_expiry(self):
        self.autonomous();f,w,e=self.target;p=ticks.prepare(e);first=next(iter(p.action.state['status'][remote.KEY]))
        self.advance(1.01)
        with self.assertRaises(ValueError):ticks.commit(p)
        q=ticks.prepare(e);self.assertNotIn(first,e._autonomous_image_quotes);ticks.commit(q)
        w.c.team.refresh_effects();self.assertEqual(len(e._autonomous_image_committed),1);self.assertFalse(e._autonomous_image_quotes)

    def test_same_tick_real_sacrifice_and_ack_preserves_proposal_without_healing_dead_sister(self):
        service=self.autonomous();self.attack();self.receive_hit();f,w,e=self.target;entity=service.ledger()['entity'];maximum=w.store.state.powers[0][1]
        draft=copy.deepcopy(w.store.state);draft.powers[0]=(maximum//20,maximum);w._commit(draft);self.advance(.25001)
        p=ticks.prepare(e);self.assertIsNotNone(p.sister);self.assertTrue(any(a.get('kind')=='sacrifice_owned_sister'for a in p.sister.applied))
        self.assertTrue(any(a.get('kind')==remote.ACK_ACTION for a in p.action.applied));ticks.commit(p)
        self.assertIsNone(service.ledger()['entity']);self.assertEqual(f.effect.powers[10],(10,100))
        self.assertEqual(w.store.state.powers[0][0],min(maximum,maximum//20+min(entity['hp'][0],entity['hp'][1]//2)+maximum*5//100))
        self.assertEqual(e.state['career_semantics']['11']['counters']['rebirth_ready_at'],f.clock()+180)

    def test_late_delivered_new_mirror_cannot_join_remaining_locked_swings(self):
        from static.skill_semantics.test_career_image_auto_area import AutomaticAreaTests
        self.autonomous();_,first=self.attack();third=AutomaticAreaTests.third_source(self)
        self.receive_hit();self.settle();self.advance(.25001);_,second=self.attack()
        self.assertEqual([r['image']for r in second],[first[0]['image']]);self.assertEqual(third[1].boss['hp'][0],700000)

    def test_actual_coordinator_sends_committed_sister_visual_once(self):
        import socket
        from static.test_career_session_integration import CareerSessionTests,CANDIDATE
        from native_local_server import ReplaySession,wire
        from native_career_team_effects import snapshot
        self.autonomous();self.attack();self.receive_hit();f,w,e=self.target;case=CareerSessionTests();case.setUp();self.addCleanup(case.tearDown)
        c=case.session;c.__dict__.update(vars(w.c));w.c=c;f.c=c;f.f.c=c;c.team.c=c;c.sister_runtime.c=c
        c.team.effects=lambda:snapshot(c,f.f.terrain)
        out=w.accepted(self.settle());packet=next(p for p in out if p[4:8]==b'\0\0\x01_')
        self.assertEqual(w.accepted([packet]),[])
        session=ReplaySession(CANDIDATE,[c])
        self.assertTrue(session.send_owned_response(c.connection,packet));self.assertEqual(self.sockets[e.actor][1].recv(8192),wire(packet))
        self.assertTrue(session.send_owned_response(c.connection,packet))
        with self.assertRaises(socket.timeout):self.sockets[e.actor][1].recv(8192)

    def test_recipient_detach_after_ack_store_does_not_fail_installed_consumption(self):
        self.autonomous();self.attack();self.receive_hit();self.advance(.25001);f,w,e=self.target;p=ticks.prepare(e)
        original=w.store._commit
        def store(draft):original(draft);w.c.team.detach()
        with patch.object(w.store,'_commit',side_effect=store):out=ticks.commit(p)
        self.assertTrue(out);self.assertFalse(e.state['status'][remote.KEY]);self.assertFalse(e._autonomous_image_committed)
        self.assertEqual(f.effect.powers[10],(10,100));self.assertNotIn(w.c.team.lease.token,self.registry.peers)

    def test_new_actual_summon_cannot_receive_prior_sister_ack_heal_or_threshold_bonus(self):
        from static.skill_semantics.test_career_sister_production import ProductionTests
        service=self.autonomous();_,rows=self.attack();self.receive_hit();f,w,e=self.target;runtime=w.c.sister_runtime
        self.kill_sister(service)
        for packet in service.pending_outbox():
            receipt=service.send_packet(w.c.connection,packet);self.sockets[e.actor][1].recv(16384)
            proposal=service.prepare_transport(receipt);service.validate(proposal);w._commit(proposal.after_store_state)
            runtime.installed(proposal,committed_store=w.store.state)
        origin=f.f.terrain.point;w.boss['row']=copy.deepcopy(w.boss['row'])
        for key in('nWAIGONG_ATK_MIN','nWAIGONG_ATK_MAX','nNEIGONG_ATK_MIN','nNEIGONG_ATK_MAX'):w.boss['row']['original_definition']['attributes'][key]=1
        f.effect.powers[10]=(90,100)
        ProductionTests.route(self,f,e,11144068,9612);self.assertTrue(e.last_result.get('pending_ground'),e.last_result)
        job=e._career_sister_requests[(11144068,9612)]['job']
        w.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**p,ok=True,physical_z=1000,wire_z=10)for p in job.points])
        out=w.accepted(e.poll());spawn=next(p for p in out if p[4:8]==b'\0\0\x05\x8d')
        receipt=service.send_packet(w.c.connection,spawn);self.sockets[e.actor][1].recv(16384)
        proposal=service.prepare_transport(receipt);service.validate(proposal);w._commit(proposal.after_store_state)
        runtime.installed(proposal,committed_store=w.store.state)
        entity=service.ledger()['entity'];self.assertNotEqual(auto._life(entity),rows[0]['sister_life']);hp=entity['hp']
        self.advance(.25001);self.assertIsNone(ticks.prepare(e))
        for q in f.f.terrain.calls:
            if q['id']not in f.f.terrain.results:
                f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**p,ok=True,physical_z=1000,wire_z=10,z_factor=100)for p in q['points']])
        self.assertEqual(f.effect.powers[10],(90,100));self.assertIn(rows[0]['key'],e.state['status'][remote.KEY])
        self.settle();self.assertEqual(service.ledger()['entity']['hp'],hp);self.assertEqual(f.effect.powers[10],(100,100))
        self.assertNotIn('owner_defense10',e.state['career_semantics']['11']['statuses'])

    def test_real_profile_update_with_uncommitted_outbox_revokes_broadcast_and_allows_new_tick(self):
        self.autonomous();_,rows=self.attack();f,w,e=self.target;sf,sw,se=self.source
        ticks.bind(sw,se);pending=ticks.prepare(se);self.assertIsNotNone(pending)
        hp=sw.boss['hp'];state=w.store.state;profile=copy.deepcopy(e.profile);profile['_knack_deco_groups']=[11241023]
        w.c.profile=profile
        with patch.object(w.store,'_commit',side_effect=AssertionError('profile boundary must not write Store')):f.skills.update_profile(profile)
        self.assertIs(w.store.state,state);self.assertNotIn(remote.KEY,e.state['status']);self.assertFalse(e._autonomous_image_committed)
        self.assertFalse(transfer.incoming(sw,se));self.assertEqual(sw.boss['hp'],hp);self.assertEqual(f.effect.powers[10],(0,100))
        with self.assertRaises(ValueError):ticks.commit(pending)
        w.c.sister_runtime.ensure();w.c.team.refresh_effects();self.assertIsNotNone(ticks.prepare(e))
        self.assertNotIn(rows[0]['key'],self.registry._peer(w.c.team.lease,owner=True).image_receipts)

    def test_real_profile_update_consumes_committed_ack_feedback_once_without_new_profile_rewards(self):
        self.autonomous();_,rows=self.attack();self.receive_hit();f,w,e=self.target;sw=self.source[1]
        hp=sw.boss['hp'];state=w.store.state;profile=copy.deepcopy(e.profile);profile['_knack_deco_groups']=[11241023]
        w.c.profile=profile
        with patch.object(w.store,'_commit',side_effect=AssertionError('profile boundary must not write Store')):f.skills.update_profile(profile)
        self.assertIs(w.store.state,state);self.assertNotIn(remote.KEY,e.state['status']);self.assertFalse(e._autonomous_image_committed)
        self.assertEqual(sw.boss['hp'],hp);self.assertEqual(f.effect.powers[10],(0,100));self.assertIn(rows[0]['key'],e.state['status'][transfer.DONE])
        self.assertNotIn(rows[0]['key'],self.registry._peer(w.c.team.lease,owner=True).image_receipts)
        packets=w.accepted(e.poll());visual=next(p for p in packets if p[4:8]==b'\0\0\x01_')
        self.assertEqual(int.from_bytes(visual[16:24],'big'),rows[0]['sister_life'][0]);self.assertEqual(w.accepted([visual]),[])
        self.assertTrue(transfer.send_owned_response(w.c,w.c.connection,visual));received=self.sockets[e.actor][1].recv(16384)
        from native_local_server import wire
        self.assertEqual(received,wire(visual));self.assertTrue(transfer.send_owned_response(w.c,w.c.connection,visual))
        import socket
        with self.assertRaises(socket.timeout):self.sockets[e.actor][1].recv(16384)
        self.assertFalse(any(p[4:8]==b'\0\0\x01_'for p in w.accepted(e.poll())))
        w.c.sister_runtime.ensure();self.advance(1.01);self.assertIsNotNone(ticks.prepare(e));self.assertEqual(sw.boss['hp'],hp)


class PublicAutonomousImageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):sister_fixture.PublicSisterImageTests.setUpClass();cls.profiles=sister_fixture.PublicSisterImageTests.profiles
    peer=sister_fixture.PublicSisterImageTests.peer;ready=sister_fixture.PublicSisterImageTests.ready
    packets=sister_fixture.PublicSisterImageTests.packets;deliver=sister_fixture.PublicSisterImageTests.deliver
    advance=AutonomousImageTests.advance;attack=AutonomousImageTests.attack;settle=AutonomousImageTests.settle
    receive_hit=sister_fixture.PublicSisterImageTests.receive_hit

    def test_public_remote_only_original_subject_hp_respawn_and_caster(self):
        from native_fusion import quote
        from native_career_sister_runtime import SisterRuntime
        from static.skill_semantics.test_career_sister_production import ProductionTests
        from native_career_target_motion_bridge import tick
        self.ready();f,w,e=self.target;sf,sw,se=self.source
        profile=quote(dict(actor_id=e.actor,career=11,level=200),e.profile,{},dict(action='merge',serial=12,op=0))['prepared_profile']
        w.c.profile=profile;f.skills.update_profile(profile);w.c.sister_runtime.close()
        runtime=SisterRuntime(w.c,w.c.connection,w.emit);w.c.sister_runtime=runtime;runtime.scene_loaded(w.map_id)
        ProductionTests.route(self,f,e,11144068,9601);job=e._career_sister_requests[(11144068,9601)]['job']
        z=w._sample()['physical_position'][2];wirez=w._sample()['position'][2]
        w.terrain.results[job.ticket]=dict(scene=job.scope[2],points=[dict(**p,ok=True,physical_z=z,wire_z=wirez)for p in job.points])
        out=w.accepted(e.poll());spawn=next(p for p in out if p[4:8]==b'\0\0\x05\x8d')
        runtime.send_owned_response(w.c.connection,spawn);self.sockets[e.actor][1].recv(16384);ticks.commit(ticks.prepare(e))
        self.advance(1.01);ticks.prepare(e)
        for key,scene,points in w.terrain.calls:
            if key not in w.terrain.results:w.terrain.results[key]=dict(scene=scene,points=[dict(**p,ok=True,physical_z=z,wire_z=wirez)for p in points])
        self.advance(.05);ticks.commit(ticks.prepare(e));self.advance(1);tick(e)
        service=runtime.service;origin=service.ledger()['entity']['position']
        for node in w.state['mobs'].values():node.update(physical_position=(origin[0]+900,*origin[1:]),wire_position=(origin[0]+900,origin[1],wirez,origin[3]))
        f.effect.powers[10]=(0,100);w.c.team.refresh_effects();sw.c.team.refresh_effects()
        local=copy.deepcopy(w.state['mobs']);p,rows=self.attack();self.assertEqual(p.action.quotes,());self.assertEqual(len(rows),1)
        subject=sw.state['mobs'][self.subject];subject['hp']=(1,subject['hp'][1]);sw.entries[subject['point_id']]['hp']=subject['hp'];sw.c.team.refresh_effects()
        before_deaths=len(sw.state['deaths']);self.receive_hit();out=self.settle()
        self.assertEqual(sw.state['mobs'][self.subject]['hp'][0],0);self.assertEqual(len(sw.state['deaths']),before_deaths+1)
        self.assertIsNotNone(sw.entries[subject['point_id']]['respawn_at']);self.assertEqual(w.state['mobs'],local)
        self.assertEqual(f.effect.powers[10],(10,100));self.assertTrue(any(int.from_bytes(p[16:24],'big')==service.ledger()['entity']['actor']for p in out if p[4:8]==b'\0\0\x01_'))


if __name__=='__main__':unittest.main()

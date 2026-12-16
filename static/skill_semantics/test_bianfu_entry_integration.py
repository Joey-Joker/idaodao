"""Real public routing into Bianfu; isolated existing WorldEntry fixture only.

Import the fixture module, not its TestCase into this module's namespace;
the runner therefore executes only the tests defined here, without rerunning
the imported world suite. All Store writes target its TemporaryDirectory.
"""
from pathlib import Path
import copy
import json
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.combat import test_entry_world as world_fixture
from static.world_mobs import test_world_mob_runtime as mob_fixture
from static.combat import test_entry_owned_authority as owned_fixture
from static.combat import audit_normal_skill_routes as private_fixture
from cooldown_protocol import decode_cooldown
from native_skill_cooldowns import binding
from native_wudu_bianfu import ENTRY,CANCEL,SHIELD,WUQU,QISHA,POJUN


def opcode(packet):return int.from_bytes(packet[4:8],'big')


class BianfuPublicEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):world_fixture.WorldEntryTests.setUpClass()

    def setUp(self):
        world_fixture.WorldEntryTests.setUp(self)
        self.entry=self.skills.entry_skills;self.shield=self.entry.bianfu_controller
        self.effect.powers[9]=(200,1000)
        self.scope=(mob_fixture.ACTOR,self.w.map_id,self.w.scene,0)
        self.cdkey=binding(ENTRY)['cd_id']

    def route(self,sid,flow):return world_fixture.WorldEntryTests.route(self,sid,flow)
    def drain(self,seconds=1):return world_fixture.WorldEntryTests.drain(self,seconds)

    def select(self,variant=0):
        from native_knack_effects import expand_groups
        profile=copy.deepcopy(self.c.profile)
        old=set(expand_groups(profile.get('_knack_deco_groups',())))
        groups=[variant]if variant else[]
        profile['_knack_deco_groups']=groups
        profile['deco_ids']=sorted((set(profile.get('deco_ids',()))-old)|set(expand_groups(groups)))
        self.c.profile=profile;self.skills.update_profile(profile)

    def opened(self,flow=101,variant=0):
        self.select(variant)
        packets=self.route(ENTRY,flow)
        self.assertTrue(self.entry.last_result['accepted'],self.entry.last_result)
        self.assertTrue(self.shield.can_cancel(self.scope))
        return packets

    def assert_cd(self,packets,remaining,total):
        rows=[r for p in packets if opcode(p)==0x4269 for r in decode_cooldown(p)[1]
              if r.id==self.cdkey and r.type==1]
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0].total,total)
        # Native millisecond display rounds a float monotonic deadline up;
        # the finite representation of .1 may add at most one display ms.
        self.assertLessEqual(abs(rows[0].left-remaining),1)

    def test_public_open_creates_owned_shield_and_preserves_server_cd(self):
        original=copy.deepcopy(self.w.state)
        packets=self.opened()
        self.assertEqual([opcode(p)for p in packets].count(0x161),1)
        self.assertEqual(self.shield.state.until,115)
        self.assertEqual(self.w.cooldowns[self.cdkey],123)
        self.assert_cd(packets,0,0)
        self.drain()
        self.assertEqual(self.effect.powers[9],(200,1000))
        self.assertEqual({a:r['hp']for a,r in self.w.state['mobs'].items()},
                         {a:r['hp']for a,r in original['mobs'].items()})
        self.assertFalse(any(e=='world_mob_hit'for e,_ in self.events))

    def test_replay_session_delivers_open_cancel_using_real_localserver_logger(self):
        from native_local_server import LocalServer,ReplaySession,wire
        server=LocalServer(world_fixture.CORE/'player_speed_candidate.dat',Path(self.f.tmp.name)/'actual_server_emit.jsonl')
        self.addCleanup(server.close)
        self.skills.emit=server.emit;self.entry.emit=server.emit;self.w.emit=server.emit
        outer=self
        class Handler:
            def handle_request(self,mid,inner):
                pre=outer.w.preflight(mid,inner)
                if pre is not None:return pre
                return outer.w.accepted(outer.skills.handle_request(mid,inner)or[])
        session=ReplaySession(world_fixture.CORE/'player_speed_candidate.dat',[Handler()])
        self.select(WUQU)
        start=session.respond(mob_fixture.request(ENTRY,701,self.f.target()))
        self.assertTrue(any(opcode(p)==0x161 for p in start))
        self.f.clock.now=100.1
        end=session.respond(mob_fixture.request(ENTRY,702,self.f.target()))
        self.assertTrue(any(opcode(p)==0x162 for p in end))
        self.assertEqual(self.effect.powers[9],(550,1000))
        self.assertFalse(self.shield.can_cancel(self.scope))
        for packet in start+end:self.assertTrue(wire(packet))
        events=[json.loads(line)for line in server.log_path.read_text(encoding='utf8').splitlines()]
        committed=[e for e in events if e['kind']=='bianfu_shield_committed']
        self.assertEqual([e['transition']for e in committed],['open','cancel'])

    def test_second_typed_root_request_inside_cd_cancels_without_restarting_cd(self):
        self.opened();self.f.clock.now=100.1
        packets=self.route(ENTRY,102)
        self.assertTrue(self.entry.last_result['accepted'],self.entry.last_result)
        self.assertFalse(self.shield.can_cancel(self.scope))
        self.assertEqual(self.w.cooldowns[self.cdkey],123)
        self.assertEqual([opcode(p)for p in packets].count(0x162),1)
        self.assert_cd(packets,22900,23000)
        ack=next(p for p in packets if opcode(p)==0x15f)
        self.assertEqual(int.from_bytes(ack[12:16],'big'),CANCEL)
        phase=self.entry.authorize(ack)
        self.assertEqual((phase['root'],phase['flow']),(ENTRY,102))
        self.assertTrue(self.w.casts[(ENTRY,102)]['charged'])
        self.drain()
        phases=[r for e,r in self.events if e=='career_world_entry_phase_committed'and r['flow']==102]
        self.assertTrue(phases,self.events[-6:])
        self.assertEqual({r['skill']for r in phases},{CANCEL})
        before=self.f.store.path.read_bytes();self.assertEqual(self.route(ENTRY,102),[])
        self.assertEqual(self.f.store.path.read_bytes(),before)

    def test_only_selected_wuqu_active_cancel_refunds_35pct_once(self):
        self.opened(variant=WUQU);self.f.clock.now=100.1
        self.route(ENTRY,102);self.assertEqual(self.effect.powers[9],(550,1000))
        self.assertEqual(self.route(ENTRY,102),[]);self.assertEqual(self.effect.powers[9],(550,1000))
        kinds=[r['transition']for e,r in self.events if e=='bianfu_shield_committed']
        self.assertEqual(kinds,['open','cancel'])
        self.assertFalse(any(e=='world_mob_hit'for e,_ in self.events))

    def test_base_cancel_does_not_refund_and_third_cast_still_has_cooldown(self):
        self.opened();self.f.clock.now=100.1;self.route(ENTRY,102)
        self.assertEqual(self.effect.powers[9],(200,1000))
        before=self.f.store.path.read_bytes();packets=self.route(ENTRY,103)
        self.assertFalse(self.entry.last_result['accepted'])
        self.assertIn(self.entry.last_result['reason'], ('bianfu_cooldown', '时装动作尚在公共或共享冷却'))
        self.assertEqual([opcode(p)for p in packets],[0x17d])
        self.assertEqual(self.f.store.path.read_bytes(),before)

    def test_expiry_removes_shield_without_wuqu_refund_or_control(self):
        self.opened(variant=WUQU);self.drain();self.f.clock.now=115
        packets=self.w.accepted(self.skills.poll_replies())
        self.assertFalse(self.shield.can_cancel(self.scope));self.assertEqual(self.effect.powers[9],(200,1000))
        self.assertEqual([opcode(p)for p in packets].count(0x162),1)
        self.assert_cd(packets,8000,23000)
        self.assertEqual([r['transition']for e,r in self.events if e=='bianfu_shield_committed'],['open'])

    def test_open_store_failure_preserves_everything_and_same_flow_retries(self):
        self.select(WUQU);original=self.shield.state;old=self.f.store.path.read_bytes()
        powers=copy.deepcopy(self.effect.powers)
        with patch.object(self.f.store,'_commit',side_effect=OSError('opening store unavailable')):
            packets=self.route(ENTRY,101)
        self.assertEqual([opcode(p)for p in packets],[0x17d]);self.assertFalse(self.entry.last_result['accepted'])
        self.assertEqual(self.shield.state,original);self.assertEqual(self.effect.powers,powers)
        self.assertEqual(self.f.store.path.read_bytes(),old);self.assertNotIn(self.cdkey,self.w.cooldowns)
        packets=self.route(ENTRY,101)
        self.assertTrue(self.entry.last_result['accepted'],self.entry.last_result)
        self.assertTrue(self.shield.can_cancel(self.scope));self.assertEqual([opcode(p)for p in packets].count(0x161),1)

    def test_cancel_store_failure_keeps_original_shield_and_no_refund_then_same_flow_retry(self):
        self.opened(variant=WUQU);self.f.clock.now=100.1
        original=self.shield.state;old=self.f.store.path.read_bytes();powers=copy.deepcopy(self.effect.powers)
        with patch.object(self.f.store,'_commit',side_effect=OSError('cancel store unavailable')):
            packets=self.route(ENTRY,102)
        self.assertEqual([opcode(p)for p in packets],[0x17d]);self.assertFalse(self.entry.last_result['accepted'])
        self.assertEqual(self.shield.state,original);self.assertEqual(self.effect.powers,powers)
        self.assertEqual(self.f.store.path.read_bytes(),old);self.assertEqual(self.w.cooldowns[self.cdkey],123)
        packets=self.route(ENTRY,102)
        self.assertTrue(self.entry.last_result['accepted'],self.entry.last_result)
        self.assertFalse(self.shield.can_cancel(self.scope));self.assertEqual(self.effect.powers[9],(550,1000))
        self.assertEqual([opcode(p)for p in packets].count(0x162),1)

    def test_hidden_cancel_c2s_is_never_a_learned_or_standalone_authority(self):
        self.opened(variant=WUQU);self.f.clock.now=100.1;original=self.shield.state
        self.assertNotIn(CANCEL,self.skills.spells);self.assertFalse(self.entry.handles(CANCEL))
        packets=self.route(CANCEL,102)
        self.assertEqual([opcode(p)for p in packets],[0x17d])
        self.assertEqual(self.shield.state,original);self.assertEqual(self.effect.powers[9],(200,1000))

    def test_scene_reset_clears_owned_buff_without_refund(self):
        self.opened(variant=WUQU);old_instance=self.shield.state.instance
        self.entry.reset();self.c.npcs.scene='scene-B'
        packets=self.entry.poll()
        self.assertFalse(self.shield.can_cancel(self.scope));self.assertEqual(self.effect.powers[9],(200,1000))
        removes=[p for p in packets if opcode(p)==0x162]
        self.assertEqual(len(removes),1)
        self.assertEqual(int.from_bytes(removes[0][24:28],'big'),old_instance)
        self.assertFalse(any(e=='world_mob_hit'for e,_ in self.events))

    def test_same_profile_refresh_preserves_shield_but_knack_switch_clears_without_refund(self):
        self.opened(variant=WUQU);old=self.shield.state
        for _ in range(5):self.skills.update_profile(copy.deepcopy(self.c.profile))
        self.assertEqual(self.shield.state,old);self.assertEqual(self.effect.powers[9],(200,1000))
        self.select(QISHA)
        self.assertFalse(self.shield.can_cancel(self.scope));self.assertEqual(self.effect.powers[9],(200,1000))
        packets=self.entry.poll();self.assertEqual([opcode(p)for p in packets].count(0x162),1)

    def test_qisha_threat_reaches_twenty_metres_and_excludes_the_next_centimetre(self):
        from native_entry_world import snapshot
        origin=snapshot(self.w,dict(spell=ENTRY,flow=999,target=0))['position']
        actors=sorted(self.w.visible);self.assertEqual(len(actors),2)
        for actor,distance in zip(actors,(2000,2001)):
            node=self.w.state['mobs'][actor];x=origin[0]+distance
            node['physical_position']=(x,*origin[1:])
            node['wire_position']=(x,origin[1],*node['wire_position'][2:])
            node['bianfu_threat']={str(self.entry.actor):12}
        self.opened(9901,QISHA)
        self.assertEqual([self.w.state['mobs'][a]['bianfu_threat'][str(self.entry.actor)] for a in actors],[6,12])
        self.drain(.4)
        self.assertEqual([self.w.state['mobs'][a]['bianfu_threat'][str(self.entry.actor)] for a in actors],[6,12])

    def test_source_control_unknown_never_invents_qisha_cooldown_reduction(self):
        self.opened(variant=QISHA)
        self.assertEqual(self.w.cooldowns[self.cdkey],123)
        self.assertEqual(self.shield.state.cooldown_ms,23000)

    def test_actual_pojun_poll_debits_once_and_failed_store_is_retryable(self):
        self.effect.powers[9]=(1000,1000)
        hp_max=self.effect.powers[0][1]
        state=copy.deepcopy(self.f.store.state);state.powers[0]=(hp_max//2,hp_max)
        self.f.store._commit(state);self.effect.powers[0]=state.powers[0]
        self.opened(variant=POJUN)
        self.assertIn('171091',self.entry.state['buffs'][str(self.entry.actor)])
        self.f.clock.now=101
        before=(copy.deepcopy(self.entry.state),self.shield.state,copy.deepcopy(self.effect.powers),self.f.store.path.read_bytes())
        with patch.object(self.f.store,'_commit',side_effect=OSError('periodic writer failed')):
            self.entry.poll()
        self.assertEqual((self.entry.state,self.shield.state,self.effect.powers,self.f.store.path.read_bytes()),before)
        packets=self.entry.poll()
        self.assertEqual(self.effect.powers[9],(980,1000))
        self.assertIn(0xda3,[opcode(p)for p in packets])
        self.entry.poll();self.assertEqual(self.effect.powers[9],(980,1000))
        for second in (102,103,104):
            self.f.clock.now=second
            self.entry.poll()
        self.assertEqual(self.effect.powers[9],(920,1000))
        self.f.clock.now=105
        before_fifth=(copy.deepcopy(self.entry.state),self.shield.state,
                      copy.deepcopy(self.effect.powers),self.f.store.path.read_bytes())
        with patch.object(self.f.store,'_commit',side_effect=OSError('fifth tick writer failed')):
            self.entry.poll()
        self.assertEqual((self.entry.state,self.shield.state,self.effect.powers,self.f.store.path.read_bytes()),before_fifth)
        self.entry.poll()
        self.assertEqual(self.effect.powers[9],(900,1000))
        self.assertEqual(self.effect.powers[0],(hp_max//2+hp_max*2//100,hp_max))
        self.entry.poll();self.assertEqual(self.effect.powers[9],(900,1000))
        self.f.clock.now=115;self.entry.poll()
        self.assertNotIn('171091',self.entry.state.get('buffs',{}).get(str(self.entry.actor),{}))

    def test_actual_qisha_cancel_controls_and_profile_change_removes_remaining_speed(self):
        self.opened(variant=QISHA);self.f.clock.now=100.1
        self.assertIn('171214',self.entry.state['buffs'][str(self.entry.actor)])
        self.assertTrue(all(mob['bianfu_threat'][str(self.entry.actor)]==.5
                            for mob in self.w.state['mobs'].values()))
        self.route(ENTRY,102)
        self.assertTrue(all(self.entry.controlled(a)for a in self.w.state['mobs']))
        self.select(WUQU)
        self.assertNotIn('171214',self.entry.state.get('buffs',{}).get(str(self.entry.actor),{}))
        self.assertEqual([opcode(p)for p in self.entry.poll()].count(0x162),1)

    def test_incoming_quote_hp_cas_and_damage_are_compatible_with_actual_public_scope(self):
        self.opened(variant=WUQU)
        powers=copy.deepcopy(self.effect.powers);powers.update(self.f.store.state.powers)
        hp=powers[0];quote=self.shield.quote_damage(self.scope,'public-enemy:1',70,powers,expected_hp=hp)
        self.assertEqual((quote.absorbed,quote.damage_remaining),(70,0));self.assertEqual(quote.expected_hp,hp)
        self.shield.validate(quote,powers)
        changed=copy.deepcopy(powers);changed[0]=(hp[0]-1,hp[1])
        with self.assertRaisesRegex(ValueError,'power_changed'):self.shield.validate(quote,changed)

    def test_reset_entry_new_scope_reuses_flow_without_reopening_old_scope(self):
        self.opened();old_instance=self.shield.state.instance
        self.entry.reset();self.f.clock.now=124
        self.c.npcs.scene='scene-B';self.f.spawn()
        new_scope=(mob_fixture.ACTOR,self.w.map_id,self.w.scene,0)
        # Entry's real lifecycle clears its flow cache. Invoke that same
        # owner entry after actual new-scope world preflight; Skills' separate
        # old request-cache policy is outside this focused reset regression.
        raw=mob_fixture.request(ENTRY,101,self.f.target())
        self.assertIsNone(self.w.preflight(0x172,raw))
        out=self.w.accepted(self.entry.handle_entry(ENTRY,101,0,self.f.target()))
        self.assertTrue(self.entry.last_result['accepted'],self.entry.last_result)
        self.assertTrue(self.shield.can_cancel(new_scope));self.assertFalse(self.shield.can_cancel(self.scope))
        self.assertGreater(self.shield.state.instance,old_instance)
        self.assertIn(0x161,[opcode(p)for p in out])


class BianfuOwnedLeaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):owned_fixture.OwnedEntryTests.setUpClass()

    def emit(self,event,**kw):owned_fixture.OwnedEntryTests.emit(self,event,**kw)

    def setUp(self):
        owned_fixture.OwnedEntryTests.setUp(self)
        from housing_furniture import HousingFurniture,SUMERU_ROOM_MAP
        self.c.housing=HousingFurniture(self.c.active[2],self.c.session_nonce,self.emit,
            is_sumeru=lambda:self.c.travel.location['map_id']==SUMERU_ROOM_MAP)
        from native_achievements import Achievements
        from achievement_entities import ExplorationEntities
        self.c.npcs.clock=self.f.clock
        self.c.achievements=Achievements(self.c,self.emit)
        self.c.achievements.entities=ExplorationEntities(self.c,self.emit)
        self.entry=self.skills.entry_skills;self.shield=self.entry.bianfu_controller
        self.effect=self.f.effect;self.effect.powers[9]=(200,1000)
        self.select(WUQU);self.scope=(mob_fixture.ACTOR,self.w.map_id,self.w.scene,0)

    def select(self,variant):BianfuPublicEntryTests.select(self,variant)

    def route(self,flow):
        raw=owned_fixture.fixture.cast(ENTRY,flow,self.target)
        return self.c.handle_request(0x172,raw)

    def test_root_lease_cost_commits_once_before_outer_ack_without_outer_persist(self):
        original=self.f.store._commit
        with (patch.object(self.f.store,'_commit',wraps=original)as store_write,
                patch.object(self.owner,'_persist_combat',side_effect=OSError('must not persist mere ack'))as outer_write):
            packets=self.route(201)
        self.assertTrue(self.entry.last_result['accepted'],self.entry.last_result)
        self.assertEqual(store_write.call_count,1);outer_write.assert_not_called()
        self.assertTrue(self.shield.can_cancel(self.scope));self.assertIn(0x161,[opcode(p)for p in packets])

    def test_post_cost_packet_error_keeps_committed_shield_and_refund(self):
        self.route(201);self.f.clock.now+=.1
        original=self.w.accepted
        def accepted_then_error(packets):
            original(packets)
            raise ValueError('owned packet postprocessing failed')
        with patch.object(self.w,'accepted',side_effect=accepted_then_error):
            with self.assertRaisesRegex(ValueError,'postprocessing'):self.route(202)
        self.assertFalse(self.shield.can_cancel(self.scope))
        self.assertEqual(self.effect.powers[9],(550,1000))
        self.assertTrue(self.w.casts[(ENTRY,202)]['charged'])
        self.assertEqual(self.route(202),[]);self.assertEqual(self.effect.powers[9],(550,1000))

    def test_later_owned_phase_outer_io_failure_does_not_undo_earlier_durable_shield(self):
        self.route(201);committed_shield=self.shield.state
        committed_file=self.f.path.read_bytes();old_registry=copy.deepcopy(self.w.state)
        raw=self.skills.poll_replies();self.assertTrue(any(opcode(p)==0x15f for p in raw))
        with patch('native_purchase_store.os.replace',side_effect=OSError('owned phase disk unavailable')):
            with self.assertRaisesRegex(OSError,'disk unavailable'):self.c.accepted_combat(raw)
        self.assertEqual(self.f.path.read_bytes(),committed_file)
        self.assertEqual(self.shield.state,committed_shield);self.assertEqual(self.effect.powers[9],(200,1000))
        self.assertEqual(self.w.state,old_registry)
        self.c.accepted_combat(raw)
        self.assertTrue(self.shield.can_cancel(self.scope))
        self.assertTrue(any(e=='career_world_entry_phase_committed'for e,_ in self.f.events))


class BianfuPrivateEntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private_fixture.fixture.RuntimeTests.setUpClass()
        cls.profile=private_fixture.load_profiles(130)[5]

    def setUp(self):
        self.case=private_fixture.RouteCase(type(self).profile);self.addCleanup(self.case.close)
        self.c=self.case.c;self.skills=self.case.skills;self.effect=self.case.effect
        self.r=self.case.r;self.store=self.case.store;self.entry=self.skills.entry_skills
        self.shield=self.entry.bianfu_controller;self.effect.powers[9]=(200,1000)
        self.case.f.mall._restore=lambda:self.effect.powers.update(self.store.state.powers)
        self.scope=(private_fixture.ACTOR,self.r.context['map_id'],self.c.npcs.scene,self.r.context['id'])
        self.cdkey=self.r._cd_key(ENTRY)
        BianfuPublicEntryTests.select(self,WUQU)

    def open(self,flow=301):
        packets=self.case.route(ENTRY,flow)
        self.assertTrue(self.entry.last_result['accepted'],self.entry.last_result)
        self.assertTrue(self.shield.can_cancel(self.scope));return packets

    def test_private_typed_root_and_cancel_keep_cd_and_owned_hidden_ack(self):
        self.open();old_cd=self.r.cooldowns[self.cdkey];self.case.clock.advance(.1)
        packets=self.case.route(ENTRY,302)
        self.assertTrue(self.entry.last_result['accepted'],self.entry.last_result)
        self.assertEqual(self.effect.powers[9],(550,1000));self.assertFalse(self.shield.can_cancel(self.scope))
        self.assertEqual(self.r.cooldowns[self.cdkey],old_cd)
        ack=next(p for p in packets if opcode(p)==0x15f)
        self.assertEqual(int.from_bytes(ack[12:16],'big'),CANCEL)
        self.case.drain()
        commits=[v for e,v in self.case.events if e=='career_entry_phase_committed'and v['flow']==302]
        self.assertTrue(commits,self.case.events[-5:]);self.assertEqual({c['skill']for c in commits},{CANCEL})

    def test_private_cancel_io_failure_same_flow_is_retryable(self):
        self.open();old=self.shield.state;disk=self.store.path.read_bytes();self.case.clock.advance(.1)
        with patch.object(self.store,'_commit',side_effect=OSError('private cancel disk unavailable')):
            self.case.route(ENTRY,302)
        self.assertFalse(self.entry.last_result['accepted']);self.assertEqual(self.shield.state,old)
        self.assertEqual(self.store.path.read_bytes(),disk);self.assertEqual(self.effect.powers[9],(200,1000))
        self.case.route(ENTRY,302)
        self.assertTrue(self.entry.last_result['accepted'],self.entry.last_result)
        self.assertEqual(self.effect.powers[9],(550,1000))

    def capture_npc_quote(self,captured):
        import native_dungeon_runtime
        original=native_dungeon_runtime.quote_npc_attack
        def capture(*args,**kw):
            plan=original(*args,**kw)
            if not plan['non_damaging']:captured.append(copy.deepcopy(plan))
            return plan
        return patch('native_dungeon_runtime.quote_npc_attack',side_effect=capture)

    def test_real_root_then_original_boss_attack_debits_hp_and_custom0_in_one_store(self):
        # Explicit depleted test-only pool and deterministic RNG: the original
        # NPC coefficients/hit calculator are untouched, and a real hit leaves
        # positive damage after exhausting this small shield.
        self.effect.powers[9]=(10,1000);self.r.rng.seed(1)
        self.open();before_hp=self.store.state.powers[0];before_power=self.effect.powers[9]
        captured=[];original=self.store._commit
        with self.capture_npc_quote(captured),patch.object(self.store,'_commit',wraps=original)as write:
            packets=self.r._attack(self.case.f.terrain.point)
        self.assertTrue(captured);damage=captured[-1]['damage'];self.assertGreater(damage,0)
        self.assertEqual(write.call_count,1)
        absorbed=min(damage,before_power[0]*7//10)
        self.assertEqual(self.store.state.powers[0],(max(0,before_hp[0]-(damage-absorbed)),before_hp[1]))
        self.assertLess(self.effect.powers[9][0],before_power[0])
        self.assertTrue(packets);self.assertEqual(self.effect.powers[0],self.store.state.powers[0])
        self.assertTrue(self.entry.controlled(self.r.boss['actor']))
        self.assertGreaterEqual(self.r.boss['next_attack'],self.r.boss['bianfu_control_until'])

    def test_real_root_then_boss_attack_io_failure_changes_no_hp_resource_or_shield(self):
        self.effect.powers[9]=(10,1000);self.r.rng.seed(1)
        self.open();before_hp=self.store.state.powers[0];before_effect=copy.deepcopy(self.effect.powers)
        old=self.shield.state;disk=self.store.path.read_bytes();captured=[]
        with self.capture_npc_quote(captured),patch('native_purchase_store.os.replace',side_effect=OSError('boss disk unavailable')):
            with self.assertRaisesRegex(OSError,'boss disk unavailable'):self.r._attack(self.case.f.terrain.point)
        self.assertTrue(captured);self.assertGreater(captured[-1]['damage'],0)
        self.assertEqual(self.store.state.powers[0],before_hp);self.assertEqual(self.effect.powers,before_effect)
        self.assertEqual(self.shield.state,old);self.assertEqual(self.store.path.read_bytes(),disk)
        self.r.rng.seed(1);self.r._attack(self.case.f.terrain.point)
        self.assertLess(self.effect.powers[9][0],before_effect[9][0])


if __name__=='__main__':unittest.main(verbosity=2)

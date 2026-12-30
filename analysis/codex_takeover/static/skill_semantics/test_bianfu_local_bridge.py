"""Unloaded candidate against existing real world/private owner fixtures.

No frozen file is edited or production import enabled. Every Store belongs
to the fixture TemporaryDirectory. The candidate's future owner call points
are invoked explicitly around that real single durable transaction.
"""
from pathlib import Path
import copy
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from static.combat import test_entry_world as world_fixture
from static.combat import audit_normal_skill_routes as private_fixture
from native_entry_world import snapshot
from native_wudu_bianfu import ENTRY,WUQU,QISHA,POJUN
from native_knack_effects import expand_groups
import native_bianfu_local_bridge as bridge


def opcode(packet):return int.from_bytes(packet[4:8],'big')


class LocalBridgeWorldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):world_fixture.WorldEntryTests.setUpClass()

    def setUp(self):
        world_fixture.WorldEntryTests.setUp(self)
        self.e=self.skills.entry_skills;self.shield=self.e.bianfu_controller
        self.effect.powers[9]=(1000,1000);self.store=self.f.store

    def select(self,variant):
        p=copy.deepcopy(self.c.profile);p['_knack_deco_groups']=[variant]
        p['deco_ids']=sorted(set(p.get('deco_ids',()))|set(expand_groups([variant])))
        self.c.profile=p;self.skills.update_profile(p)

    def context(self):return snapshot(self.w,dict(spell=ENTRY,flow=999,target=0))

    def opened(self,variant=POJUN):
        self.select(variant);ctx=self.context()
        quote=self.shield.quote_open(ctx['scope'],501,self.c.profile,ctx['powers'],controlled=True)
        registry=bridge.world_registry(self.w,self.e,ctx)
        result=bridge.prepare(self.e,quote,ctx,registry=registry)
        self.apply(result);return result

    def apply(self,proposal):
        current=self.context()['powers'];bridge.validate(proposal,current)
        state=copy.deepcopy(self.store.state)
        for index,pair in proposal.power_changes().items():
            if index in(0,1,4):state.powers[index]=pair
        self.store._commit(state)
        self.effect.powers.update(bridge.committed(proposal,current,commit_shield=True))

    def test_qisha_preparation_clones_original_buff_allocator_and_never_double_multiplies_speed(self):
        self.select(QISHA);ctx=self.context();state=copy.deepcopy(self.e.state);serial=self.e.serial
        targets=copy.deepcopy(self.w.state);powers=copy.deepcopy(self.effect.powers)
        quote=self.shield.quote_open(ctx['scope'],501,self.c.profile,ctx['powers'],controlled=True)
        proposal=bridge.prepare(self.e,quote,ctx,registry=bridge.world_registry(self.w,self.e,ctx))
        self.assertEqual(self.e.serial,serial);self.assertEqual(self.e.state,state)
        self.assertEqual(self.w.state,targets);self.assertEqual(self.effect.powers,powers)
        row=proposal.state_after['buffs'][str(self.e.actor)]['171214']
        self.assertTrue(row['native']);self.assertEqual(row['bianfu_source'],ENTRY)
        self.assertGreater(row['serial'],serial);self.assertEqual(row['until'],105)
        speed=proposal.state_after['status']['bianfu_native_speed']
        self.assertEqual(speed['native_multiplier'],1.5);self.assertFalse(speed['apply_extra_multiplier'])
        self.assertEqual([opcode(p)for p in proposal.packets],[0x161])

    def test_qisha_real_store_failure_installs_no_buff_threat_serial_or_duplicate_reward(self):
        self.select(QISHA);ctx=self.context();serial=self.e.serial;old=copy.deepcopy(self.w.state)
        quote=self.shield.quote_open(ctx['scope'],501,self.c.profile,ctx['powers'],controlled=True)
        proposal=bridge.prepare(self.e,quote,ctx,registry=bridge.world_registry(self.w,self.e,ctx))
        disk=self.store.path.read_bytes();old_shield=self.shield.state
        # Transient-only commits still validate the saved bytes, but do not replace them.
        with patch('native_purchase_store._read_purchase_bytes',side_effect=OSError('real qisha Store read failure')):
            with self.assertRaises(OSError):self.apply(proposal)
        self.assertEqual(self.e.serial,serial);self.assertEqual(self.w.state,old)
        self.assertEqual(self.store.path.read_bytes(),disk);self.assertEqual(self.shield.state,old_shield)
        self.apply(proposal)
        for mob in self.w.state['mobs'].values():self.assertEqual(mob['bianfu_threat'][str(self.e.actor)],.5)
        with self.assertRaises(ValueError):bridge.committed(proposal,ctx['powers'],commit_shield=True)
        for mob in self.w.state['mobs'].values():self.assertEqual(mob['bianfu_threat'][str(self.e.actor)],.5)

    def test_pojun_first_tick_at_one_second_and_elapsed_gap_cannot_burst(self):
        self.opened();self.assertIn('171091',self.e.state['buffs'][str(self.e.actor)])
        self.assertIsNone(bridge.prepare_periodic(self.e,self.context()))
        self.f.clock.now=100.999;self.assertIsNone(bridge.prepare_periodic(self.e,self.context()))
        self.f.clock.now=101;proposal=bridge.prepare_periodic(self.e,self.context());self.apply(proposal)
        self.assertEqual(self.effect.powers[9],(980,1000))
        self.f.clock.now=114.5;proposal=bridge.prepare_periodic(self.e,self.context());self.apply(proposal)
        self.assertEqual(self.effect.powers[9],(960,1000))
        self.assertIsNone(bridge.prepare_periodic(self.e,self.context()))

    def test_bound_poll_uses_committed_real_owner_without_client_target_selection(self):
        self.opened();self.assertIs(self.e._bianfu_local_owner,self.w)
        self.f.clock.now=101
        proposal=bridge.prepare_bound_poll(self.e)
        self.assertIs(proposal.registry.owner,self.w);self.assertEqual(proposal.power_changes()[9],(980,1000))
        before=copy.deepcopy(self.effect.powers);self.assertEqual(self.effect.powers,before)

    def test_bound_dead_cleanup_does_not_require_a_live_cast_snapshot_or_revive(self):
        self.opened();state=copy.deepcopy(self.store.state)
        state.powers[0]=(0,state.powers[0][1]);self.store._commit(state)
        self.effect.powers[0]=state.powers[0]
        proposal=bridge.prepare_bound_poll(self.e)
        self.assertEqual(proposal.transition.kind,'dead');self.assertEqual(proposal.power_changes(),{})
        self.assertNotIn('171091',proposal.state_after.get('buffs',{}).get(str(self.e.actor),{}))
        bridge.validate(proposal,proposal.before_powers);self.store._commit(copy.deepcopy(self.store.state))
        bridge.committed(proposal,proposal.before_powers,commit_shield=True)
        self.assertEqual(self.store.state.powers[0][0],0);self.assertEqual(self.effect.powers[9],(1000,1000))

    def test_fifth_tick_real_io_failure_preserves_hp_resource_due_and_retry_once(self):
        state=copy.deepcopy(self.store.state);maximum=state.powers[0][1]
        state.powers[0]=(maximum//2,maximum);self.store._commit(state);self.effect.powers.update(state.powers)
        self.opened()
        for i in range(1,5):
            self.f.clock.now=100+i;self.apply(bridge.prepare_periodic(self.e,self.context()))
        self.f.clock.now=105;proposal=bridge.prepare_periodic(self.e,self.context())
        self.assertEqual(proposal.power_changes()[0],(maximum//2+maximum*2//100,maximum))
        old_shield=self.shield.state;old_effect=copy.deepcopy(self.effect.powers);old_entry=copy.deepcopy(self.e.state)
        disk=self.store.path.read_bytes();serial=self.e.serial
        with patch('native_purchase_store.os.replace',side_effect=OSError('real periodic Store failure')):
            with self.assertRaises(OSError):self.apply(proposal)
        self.assertEqual(self.shield.state,old_shield);self.assertEqual(self.effect.powers,old_effect)
        self.assertEqual(self.e.state,old_entry);self.assertEqual(self.e.serial,serial)
        self.assertEqual(self.store.path.read_bytes(),disk)
        self.apply(proposal);self.assertEqual(self.effect.powers[9],(900,1000))
        self.assertEqual(self.store.state.powers[0],proposal.power_changes()[0])
        self.assertIsNone(bridge.prepare_periodic(self.e,self.context()))

    def test_cancel_cleans_recovery_buff_and_controls_actual_nearby_mobs_only_after_store(self):
        self.opened();self.f.clock.now=101;ctx=self.context()
        quote=self.shield.quote_cancel(ctx['scope'],502,ctx['powers'])
        old=copy.deepcopy(self.w.state)
        proposal=bridge.prepare(self.e,quote,ctx,registry=bridge.world_registry(self.w,self.e,ctx))
        self.assertEqual(self.w.state,old)
        self.assertNotIn('171091',proposal.state_after.get('buffs',{}).get(str(self.e.actor),{}))
        self.assertEqual([opcode(p)for p in proposal.packets].count(0x162),1)
        self.assertEqual([opcode(p)for p in proposal.packets].count(7),2)
        self.apply(proposal)
        for actor,mob in self.w.state['mobs'].items():
            self.assertEqual(mob['bianfu_control_until'],103)
            self.assertTrue(bridge.controlled(self.e,actor))
            self.assertFalse(mob['bianfu_control']['native_animation_verified'])
        self.f.clock.now=103
        self.assertFalse(any(bridge.controlled(self.e,a)for a in self.w.state['mobs']))

    def test_expiry_removes_owned_recovery_without_controls_or_refund(self):
        self.opened();self.f.clock.now=115;ctx=self.context()
        proposal=bridge.prepare_owner_poll(self.e,ctx)
        self.assertEqual([opcode(p)for p in proposal.packets],[0x162])
        self.assertEqual(proposal.targets,());self.apply(proposal)
        self.assertEqual(self.effect.powers[9],(1000,1000))
        self.assertNotIn('171091',self.e.state.get('buffs',{}).get(str(self.e.actor),{}))

    def test_cancel_store_failure_keeps_recovery_buff_and_never_stops_or_controls_targets(self):
        self.opened();self.f.clock.now=101;ctx=self.context()
        proposal=bridge.prepare(self.e,self.shield.quote_cancel(ctx['scope'],502,ctx['powers']),ctx,
            registry=bridge.world_registry(self.w,self.e,ctx))
        before=copy.deepcopy(self.w.state);ledger=copy.deepcopy(self.e.state);shield=self.shield.state
        disk=self.store.path.read_bytes()
        with patch('native_purchase_store._read_purchase_bytes',side_effect=OSError('control cancel Store read failure')):
            with self.assertRaises(OSError):self.apply(proposal)
        self.assertEqual(self.w.state,before);self.assertEqual(self.e.state,ledger)
        self.assertEqual(self.shield.state,shield);self.assertEqual(self.store.path.read_bytes(),disk)
        self.apply(proposal)
        untils={a:m['bianfu_control_until']for a,m in self.w.state['mobs'].items()}
        self.f.clock.now=102
        with self.assertRaises(ValueError):bridge.committed(proposal,ctx['powers'],commit_shield=True)
        self.assertEqual({a:m['bianfu_control_until']for a,m in self.w.state['mobs'].items()},untils)

    def test_real_registry_filter_excludes_service_dead_hidden_foreign_layer_and_radius(self):
        self.opened(WUQU);self.f.clock.now=101;ctx=self.context()
        base=next(iter(self.w.state['mobs'].values()));origin=ctx['position']
        invalid=[dict(service=True),dict(enemy=False),dict(visible=False),dict(alive=False),
                 dict(hp=(0,112)),dict(scene='foreign'),dict(map_id=10002),
                 dict(physical_position=(*origin[:3],1)),
                 dict(physical_position=(origin[0],origin[1],origin[2]+501,origin[3]))]
        for index,updates in enumerate(invalid,1):
            actor=(2<<48)+10000+index;node=copy.deepcopy(base);node.update(updates,actor=actor)
            self.w.state['mobs'][actor]=node;self.w.visible.add(actor)
        service=(2<<48)+11000;node=copy.deepcopy(base);node['actor']=service
        self.w.state['mobs'][service]=node;self.w.visible.add(service);self.c.npcs.by_actor[service]={}
        quote=self.shield.quote_cancel(ctx['scope'],502,ctx['powers'])
        proposal=bridge.prepare(self.e,quote,ctx,registry=bridge.world_registry(self.w,self.e,ctx))
        self.assertEqual({r.actor for r in proposal.targets},set(self.f.rt.visible)-
                         {((2<<48)+10000+i)for i in range(1,len(invalid)+1)}-{service})
        self.assertEqual(len(proposal.targets),2)

    def test_target_generation_or_position_race_fails_before_store(self):
        self.opened(WUQU);self.f.clock.now=101;ctx=self.context()
        quote=self.shield.quote_cancel(ctx['scope'],502,ctx['powers'])
        proposal=bridge.prepare(self.e,quote,ctx,registry=bridge.world_registry(self.w,self.e,ctx))
        node=proposal.targets[0].node;old=node['generation'];node['generation']=old+1
        with self.assertRaisesRegex(ValueError,'target_generation'):bridge.validate(proposal,ctx['powers'])
        node['generation']=old;position=node['physical_position'];node['physical_position']=(9999,*position[1:])
        with self.assertRaisesRegex(ValueError,'target_generation'):bridge.validate(proposal,ctx['powers'])

    def test_service_registration_or_visibility_change_invalidates_prepared_control(self):
        self.opened(WUQU);self.f.clock.now=101;ctx=self.context()
        proposal=bridge.prepare(self.e,self.shield.quote_cancel(ctx['scope'],502,ctx['powers']),ctx,
            registry=bridge.world_registry(self.w,self.e,ctx))
        target=proposal.targets[0].actor;self.c.npcs.by_actor[target]={}
        with self.assertRaisesRegex(ValueError,'service_registry'):bridge.validate(proposal,ctx['powers'])
        del self.c.npcs.by_actor[target];self.w.visible.remove(target)
        with self.assertRaisesRegex(ValueError,'visibility'):bridge.validate(proposal,ctx['powers'])

    def test_foreign_native_buff_is_not_overwritten_or_removed(self):
        self.select(QISHA);ctx=self.context()
        self.e.state=self.e.fresh_state(ctx['scope']);self.e.scope=ctx['scope']
        self.e.state['buffs'][str(self.e.actor)]={'171214':dict(id=171214,native=True,serial=999,source=self.e.actor+1,until=105)}
        quote=self.shield.quote_open(ctx['scope'],501,self.c.profile,ctx['powers'],controlled=True)
        before=copy.deepcopy(self.e.state);serial=self.e.serial
        with self.assertRaisesRegex(ValueError,'collision'):
            bridge.prepare(self.e,quote,ctx,registry=bridge.world_registry(self.w,self.e,ctx))
        self.assertEqual(self.e.state,before);self.assertEqual(self.e.serial,serial)
        self.assertIsNone(bridge.prepare_cleanup(self.e,ctx,'knack_changed'))

    def test_cleanup_after_cancel_removes_only_own_native_speed_source(self):
        self.opened(QISHA);self.f.clock.now=101;ctx=self.context()
        quote=self.shield.quote_cancel(ctx['scope'],502,ctx['powers'])
        self.apply(bridge.prepare(self.e,quote,ctx,registry=bridge.world_registry(self.w,self.e,ctx)))
        self.assertIn('171214',self.e.state['buffs'][str(self.e.actor)])
        cleanup=bridge.prepare_cleanup(self.e,self.context(),'knack_changed');self.apply(cleanup)
        self.assertNotIn('171214',self.e.state.get('buffs',{}).get(str(self.e.actor),{}))
        self.assertNotIn('bianfu_native_speed',self.e.state['status'])

    def test_explicit_empty_owner_allows_self_support_without_invented_service_targets(self):
        self.select(QISHA);self.w.state['mobs']={};self.w.visible.clear();ctx=self.context()
        quote=self.shield.quote_open(ctx['scope'],501,self.c.profile,ctx['powers'],controlled=True)
        registry=bridge.empty_registry(self.w,self.e,ctx)
        proposal=bridge.prepare(self.e,quote,ctx,registry=registry)
        self.assertEqual(proposal.targets,());self.apply(proposal)
        self.assertIn('171214',self.e.state['buffs'][str(self.e.actor)])


class LocalBridgePrivateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private_fixture.fixture.RuntimeTests.setUpClass();cls.profile=private_fixture.load_profiles(130)[5]

    def test_real_private_boss_gets_two_second_server_action_lock_and_stop_proposal(self):
        case=private_fixture.RouteCase(type(self).profile);self.addCleanup(case.close)
        e=case.skills.entry_skills;shield=e.bianfu_controller
        from native_entry_runtime import _snapshot
        context=_snapshot(case.r,dict(spell=ENTRY,flow=701,target=0))
        quote=shield.quote_open(context['scope'],701,e.profile,context['powers'],controlled=True)
        initial=bridge.prepare(e,quote,context)
        state=copy.deepcopy(case.store.state);bridge.validate(initial,context['powers'])
        case.store._commit(state);bridge.committed(initial,context['powers'],commit_shield=True)
        case.clock.advance(.1);context=_snapshot(case.r,dict(spell=ENTRY,flow=702,target=0))
        quote=shield.quote_cancel(context['scope'],702,context['powers'])
        proposal=bridge.prepare(e,quote,context,registry=bridge.private_registry(case.r,e,context))
        self.assertEqual([r.actor for r in proposal.targets],[case.r.boss['actor']])
        self.assertEqual([opcode(p)for p in proposal.packets],[7])
        old=copy.deepcopy(case.r.boss);self.assertEqual(case.r.boss,old)
        bridge.validate(proposal,context['powers']);case.store._commit(copy.deepcopy(case.store.state))
        bridge.committed(proposal,context['powers'],commit_shield=True)
        self.assertTrue(bridge.controlled(e,case.r.boss['actor']))
        self.assertGreaterEqual(case.r.boss['next_attack'],case.clock()+2)
        self.assertIsNone(case.r.boss['step'])
        self.assertFalse(case.r.boss['bianfu_control']['native_animation_verified'])


if __name__=='__main__':unittest.main(verbosity=2)

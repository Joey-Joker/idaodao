"""Real normal Skills/Entry/Runtime with isolated Store; no live input."""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
import audit_normal_skill_routes as audit
from native_offline_learning import decorate_profile
import native_common_skills as common


class CommonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        audit.fixture.RuntimeTests.setUpClass();cls.profiles=audit.load_profiles(130)
    def case(self,career=5,*,extra=None):
        c=audit.RouteCase(decorate_profile(self.profiles[career]));self.addCleanup(c.close)
        e=c.skills.entry_skills;original=e.authority
        def authority(action,proposal):
            result=original(action,proposal)
            if action=='snapshot'and extra:result.update(copy.deepcopy(extra))
            return result
        e.bind_authority(authority);return c
    def test_source107_bounded_provider_not_all_career_or_hidden_learned(self):
        for career in range(14):
            p=decorate_profile(self.profiles[career]);out=common.common_entry_resources(p)
            self.assertEqual(len(out['entries']),31)
            self.assertTrue(out['entries'][1108002]['mount_replacement'])
            self.assertFalse(out['entries'][1108002].get('intrinsic'))
            self.assertNotIn(1108002,p['skills']);self.assertNotIn(1108002,p.get('script_casts',()))
            self.assertTrue(out['entries'][20182906]['intrinsic'])
            self.assertNotIn(20182906,p['skills']);self.assertNotIn(20182906,p.get('script_casts',()))
            for jump in (1101091,1101291,1101391):
                self.assertTrue(out['entries'][jump]['native_prediction_ack_only'])
                self.assertNotIn(jump,p['skills'])
            self.assertTrue(out['entries'][1105002]['native_prediction_ack_only'])
            self.assertNotIn(1105002,p['skills']);self.assertNotIn(1105002,p.get('script_casts',()))
            self.assertTrue(all(r['career']==career for r in out['entries'].values()))
            self.assertFalse(common.NATIVE_ONLY&set(out['entries']))
            self.assertFalse({13117001,17150001,11160301}&set(out['rows']))
            self.assertNotIn(1101721,out['entries']);self.assertNotIn(1101721,p['skills'])
            self.assertTrue(out['rows'][1101721]['functions']['LogicFunc']['frames'])
            self.assertEqual(len(common.material()['deferred_outgoing']),35)
    def test_water_condition_reads_actual_known_false_true_and_rejects_unknown_or_foreign(self):
        c=self.case();e=c.skills.entry_skills
        context=e.authority('snapshot',dict(spell=1107005,flow=1,target=0));state=e.fresh_state(context['scope'])
        cell=dict(operation_name='IsInStatus',arguments=[dict(value='EventSource'),dict(value='StatusWater')])
        for value in(False,True):
            context['native_status']={'water':{'known':True,'value':value}}
            self.assertEqual(e.condition([cell],state,context),value)
        context['native_status']={'water':{'known':False,'value':None}}
        with self.assertRaises(ValueError):e.condition([cell],state,context)
        cell['arguments'][0]['value']='EventTarget';context['native_status']={'water':{'known':True,'value':True}}
        with self.assertRaises(ValueError):e.condition([cell],state,context)
    def test_actual_native_accumulate_sequence_selects_only_own_declared_charge_child(self):
        for sequence,expected in((1101751,1101751),(1101721,1101721),(17104301,None)):
            c=self.case(extra={'native_grounded':True});e=c.skills.entry_skills
            packet=bytearray(audit.fixture.request(1101700,2,c.r.boss['actor']));struct.pack_into('>I',packet,28,sequence);packet=bytes(packet)
            disk=c.store.path.read_bytes();pre=c.r.preflight(0x172,packet)
            if pre is None:c.r.accepted(c.skills.handle_request(0x172,packet)or[])
            if expected:
                self.assertTrue(e.last_result['accepted'],e.last_result);self.assertEqual(e.pending['plan']['stages'][0]['skill'],expected)
            else:
                self.assertFalse(e.last_result['accepted']);self.assertEqual(c.store.path.read_bytes(),disk)
    def test_four_original_roll_clips_exact_cost70_once_and_delay(self):
        for sid,bid in((1107005,11061),(1107006,11060),(1107007,11062),(1107008,11063)):
            c=self.case();e=c.skills.entry_skills;before=c.store.state.powers[1][0]
            packets=c.route(sid,2);self.assertTrue(e.last_result['accepted'],e.last_result)
            self.assertEqual(before-c.store.state.powers[1][0],70)
            self.assertEqual(e.pending['plan']['stages'][0]['behavior'],bid)
            self.assertEqual(e.state['status']['mana_restore_at'],c.clock()+1)
            disk=c.store.path.read_bytes();self.assertEqual(c.route(sid,2),[]);self.assertEqual(c.store.path.read_bytes(),disk)
            c.drain();self.assertEqual(before-c.store.state.powers[1][0],70)
    def test_failed_durable_roll_does_not_publish_cost_buff_or_restore_deadline(self):
        c=self.case();e=c.skills.entry_skills;disk=c.store.path.read_bytes();powers=copy.deepcopy(c.effect.powers)
        with patch.object(c.store,'_commit',side_effect=OSError('isolated write failure')):packets=c.route(1107005,2)
        self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.state);self.assertIsNone(e.pending)
        self.assertEqual(c.store.path.read_bytes(),disk);self.assertEqual(c.effect.powers,powers)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')in(0x15f,0x161,0xda3)for p in packets))
    def test_meditation_toggle_real161_scene_lease_no_healing_and_reset(self):
        c=self.case();e=c.skills.entry_skills;hp=c.store.state.powers[0];boss=c.r.boss['hp']
        packets=c.route(2104001,2);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertTrue(e.members(e.state,e.actor,'Group',1102,c.clock()))
        buff=e.state['buffs'][str(e.actor)]['1102'];self.assertEqual(buff['until'],float('inf'))
        self.assertEqual(buff['original_lifetime_literal'],0)
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x161 for p in packets));c.drain()
        self.assertEqual(c.store.state.powers[0],hp);self.assertEqual(c.r.boss['hp'],boss)
        c.clock.advance(1);c.route(2104001,3)
        self.assertFalse(e.members(e.state,e.actor,'Group',1102,c.clock()))
        e.clear();self.assertIsNone(e.state)
    def test_original_pvp_and_no_mount_are_conditions_not_fake_success(self):
        c=self.case(extra={'equipment':{'kinds':(),'categories':{}}});e=c.skills.entry_skills
        proposal=copy.deepcopy(c.store.state);proposal.powers[4]=(1000,1000);c.store._commit(proposal);c.effect.powers[4]=(1000,1000)
        for sid in(1108001,2101001,2110001):
            disk=c.store.path.read_bytes();c.route(sid,sid%65535)
            self.assertFalse(e.last_result['accepted']);self.assertEqual(c.store.path.read_bytes(),disk)
            self.assertNotIn('unimplemented',e.last_result['reason'].lower())
    def test_mount_original_toggle_and_instant_dismount_original_precall(self):
        c=self.case(extra={'equipment':{'kinds':('SurfaceMount',),'categories':{'SurfaceMount':()}}});e=c.skills.entry_skills
        root=c.route(1108001,2);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertFalse(e.members(e.state,e.actor,'ID',11017,c.clock()));self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 for p in root))
        self.assertEqual(e.pending['plan']['stages'][0]['delay'],1200)
        chant=c.r.accepted(c.skills.poll_replies());self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 for p in chant))
        c.clock.advance(1.19);self.assertEqual(c.r.accepted(c.skills.poll_replies()),[]);self.assertFalse(e.members(e.state,e.actor,'ID',11017,c.clock()))
        c.clock.advance(.02);done=c.r.accepted(c.skills.poll_replies());self.assertTrue(e.members(e.state,e.actor,'ID',11017,c.clock()))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x161 for p in done))
        c.drain();c.clock.advance(1);c.route(1108001,3)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertTrue(e.members(e.state,e.actor,'ID',11017,c.clock()))
        stage=e.pending['plan']['stages'][0];self.assertEqual((stage['override'],stage['strike_type'],stage['delay']),(7001,0,0))
        down=c.r.accepted(c.skills.poll_replies());self.assertFalse(e.members(e.state,e.actor,'ID',11017,c.clock()))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x162 for p in down))
    def test_cancelled_mount_chant_does_not_toggle_or_publish_ride_buff(self):
        c=self.case(extra={'equipment':{'kinds':('SurfaceMount',),'categories':{'SurfaceMount':()}}});e=c.skills.entry_skills
        c.route(1108001,2);default=e.pending['plan']['stages'][0]['default'];c.r.accepted(c.skills.poll_replies());e.cancel('observed_cast_cancel')
        c.clock.advance(1.3);out=c.r.accepted(c.skills.poll_replies());out+=c.r.accepted([default])
        self.assertFalse(e.members(e.state,e.actor,'ID',11017,c.clock()));self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 for p in out))
    def test_mount_default_failed_durable_phase_keeps_toggle_unpublished_and_retry_is_once(self):
        c=self.case(extra={'equipment':{'kinds':('SurfaceMount',),'categories':{'SurfaceMount':()}}});e=c.skills.entry_skills
        c.route(1108001,2);c.r.accepted(c.skills.poll_replies());c.clock.advance(1.21);default=c.skills.poll_replies()
        state=copy.deepcopy(e.state);disk=c.store.path.read_bytes();powers=copy.deepcopy(c.store.state.powers)
        with patch.object(c.store,'_commit',side_effect=OSError('mount phase write failed')):
            with self.assertRaises(OSError):c.r.accepted(default)
        self.assertEqual(e.state,state);self.assertEqual(c.store.path.read_bytes(),disk);self.assertEqual(c.store.state.powers,powers)
        self.assertFalse(e.members(e.state,e.actor,'ID',11017,c.clock()))
        done=c.r.accepted(default);self.assertTrue(e.members(e.state,e.actor,'ID',11017,c.clock()))
        self.assertEqual(sum(int.from_bytes(p[4:8],'big')==0x161 for p in done),1);self.assertEqual(c.r.accepted(default),[])
    def test_suicide_chant_three_seconds_then_durable_zero_no_boss_damage(self):
        c=self.case();e=c.skills.entry_skills;boss=c.r.boss['hp'];hp=c.store.state.powers[0]
        packets=c.route(2102001,2);self.assertTrue(e.last_result['accepted'],e.last_result)
        stage=e.pending['plan']['stages'][0];self.assertEqual((stage['delay'],stage['open_routine']),(3000,3))
        self.assertEqual(c.store.state.powers[0],hp);c.r.accepted(c.skills.poll_replies())
        c.clock.advance(2.99);c.r.accepted(c.skills.poll_replies());self.assertEqual(c.store.state.powers[0],hp)
        c.clock.advance(.02);out=c.r.accepted(c.skills.poll_replies())
        self.assertEqual(c.store.state.powers[0],(0,hp[1]));self.assertEqual(c.r.boss['hp'],boss)
        self.assertEqual(sum(int.from_bytes(p[4:8],'big')==0x533 for p in out),1)
    def test_delayed_suicide_failed_phase_write_keeps_hp_and_can_commit_same_token_once(self):
        c=self.case();e=c.skills.entry_skills;c.route(2102001,2);c.r.accepted(c.skills.poll_replies());c.clock.advance(3.01)
        phase=c.skills.poll_replies();disk=c.store.path.read_bytes();state=copy.deepcopy(e.state);hp=c.effect.powers[0]
        with patch.object(c.store,'_commit',side_effect=OSError('isolated phase write failure')):
            with self.assertRaises(OSError):c.r.accepted(phase)
        self.assertEqual(c.store.path.read_bytes(),disk);self.assertEqual(c.effect.powers[0],hp);self.assertEqual(e.state,state)
        out=c.r.accepted(phase);self.assertEqual(c.store.state.powers[0],(0,hp[1]))
        self.assertEqual(sum(int.from_bytes(p[4:8],'big')==0x533 for p in out),1)
        self.assertEqual(c.r.accepted(phase),[])
    def test_accumulate_ground_readiness_one_segment_not_all_five(self):
        c=self.case(extra={'native_grounded':True});e=c.skills.entry_skills
        c.route(1101700,2);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[1101711])
        self.assertTrue(e.members(e.state,e.actor,'ID',11007,c.clock()))
        c.drain();c.clock.advance(.01);c.route(1101700,3)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual([s['skill']for s in e.pending['plan']['stages']],[1101721])
        ops=e.pending['plan']['common_motion_operations'];self.assertTrue(any(o['operation']=='Soar'for o in ops))
        self.assertTrue(all(o['units_proved']is False for o in ops))
    def test_unproved_ground_and_rollback_readiness_never_grant_native_marker(self):
        c=self.case();e=c.skills.entry_skills;c.route(1101700,2)
        self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.state)
        c=self.case(extra={'native_grounded':True});e=c.skills.entry_skills
        with patch.object(c.store,'_commit',side_effect=OSError('isolated write failure')):out=c.route(1101700,2)
        self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.state)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 for p in out))
    def test_real_persist_mana_blocker_and_pure_stop_cancel_no_resource_restore(self):
        c=self.case();e=c.skills.entry_skills;context=e.authority('snapshot',dict(spell=1107005,flow=1,target=c.r.boss['actor']))
        state=e.fresh_state(context['scope']);e.add_buff(state,e.actor,11028,0,[],lifetime='scene')
        e.state=state;e.scope=context['scope'];before=copy.deepcopy(state);powers=copy.deepcopy(context['powers'])
        self.assertTrue(common.mana_restore_blocked(e,state,context))
        proposal=common.proposed_stop(e,e.scope)
        self.assertEqual(e.state,before);self.assertEqual(context['powers'],powers)
        self.assertFalse(common.mana_restore_blocked(e,proposal['state'],context))
        proposal['state']['status']['mana_restore_at']=c.clock()+1
        self.assertTrue(common.mana_restore_blocked(e,proposal['state'],context))
    def test_original_skillout_only_after_accepted_cost_and_does_not_break_toggle(self):
        c=self.case();e=c.skills.entry_skills;c.route(2104001,2);c.drain()
        self.assertTrue(e.members(e.state,e.actor,'ID',1102,c.clock()))
        with patch.object(c.store,'_commit',side_effect=OSError('isolated disk failure')):out=c.route(1107005,3)
        self.assertFalse(e.last_result['accepted']);self.assertTrue(e.members(e.state,e.actor,'ID',1102,c.clock()))
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x162 for p in out))
        out=c.route(1107005,4);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertFalse(e.members(e.state,e.actor,'ID',1102,c.clock()))
        self.assertNotIn('3000',e.state['buffs'].get(str(e.actor),{}))
        self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x162 for p in out))
    def test_native_prediction_exact_observed33_has_one_default_cost_and_no_second_path(self):
        import json
        c=self.case();e=c.skills.entry_skills;before=c.store.state.powers[1][0]
        raw=bytes.fromhex(json.loads((CORE/'static/movement/jump_requests.json').read_bytes())['1105013'])
        raw=bytearray(raw);raw[16:24]=e.actor.to_bytes(8,'big');raw=bytes(raw)
        pre=c.r.preflight(0x172,raw);out=pre if pre is not None else c.r.accepted(c.skills.handle_request(0x172,raw)or[])
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(before-c.store.state.powers[1][0],10)
        visual=[p for p in out if int.from_bytes(p[4:8],'big')==0x15f]
        self.assertEqual(len(visual),1);self.assertEqual(int.from_bytes(visual[0][35:37],'big'),0x101)
        self.assertEqual(visual[0][37],1);self.assertIsNone(e.pending)
        self.assertTrue(e.members(e.state,e.actor,'ID',11028,c.clock()))
        self.assertEqual(c.r.accepted(c.skills.poll_replies()),[])
        self.assertEqual(before-c.store.state.powers[1][0],10)
    def test_equipment_actual_native_slots_owned_outfit_expiry_and_no_grants(self):
        from native_items import EquipmentItem
        from fashion_protocol import build_set_wire
        c=self.case();state=copy.deepcopy(c.store.state);before=copy.deepcopy(state)
        initial=common.equipment_snapshot(state,now=100);self.assertNotIn('SurfaceMount',initial['kinds'])
        self.assertEqual(state,before)
        state.equipped=[i for i in state.equipped if i.position!=2]+[EquipmentItem(4029011,100,2,100,container=1)]
        ids=[0]*35;ids[13]=2573;state.fashion_sets={1:build_set_wire(ids).hex()};state.fashion_active=1;state.fashion_owned={2573:200}
        original=copy.deepcopy(state);out=common.equipment_snapshot(state,now=100,category_provider=lambda tid:[2040101]if tid==4013001 else[])
        self.assertEqual(set(out['kinds']),{'SecretWeapon','SurfaceMount'});self.assertEqual(out['categories']['SurfaceMount'],(2040101,))
        self.assertEqual(out['items']['SurfaceMount'],(4013001,));self.assertEqual(state,original)
        state.fashion_owned={2573:99}
        self.assertNotIn('SurfaceMount',common.equipment_snapshot(state,now=100)['kinds'])
        self.assertEqual(state.fashion_owned,{2573:99})
        state.fashion_owned={}
        with self.assertRaisesRegex(ValueError,'not owned'):common.equipment_snapshot(state,now=100)
    def test_air_recovery_original_category1_clear_preserves_other_owned_categories(self):
        c=self.case();e=c.skills.entry_skills;context=e.authority('snapshot',dict(spell=1114001,flow=1,target=c.r.boss['actor']))
        state=e.fresh_state(context['scope'])
        for bid in(1004,11014,11028):e.add_buff(state,e.actor,bid,5000,[])
        e.state=state;e.scope=context['scope']
        self.assertTrue(e.members(state,e.actor,'Category1',1,c.clock()))
        self.assertFalse(e.members(state,e.actor,'Category1',13,c.clock()))
        self.assertTrue(e.members(state,e.actor,'Category2',13,c.clock()))
        c.route(1114001,2);self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertFalse(e.members(e.state,e.actor,'Category1',1,c.clock()))
        self.assertTrue(e.members(e.state,e.actor,'ID',11028,c.clock()))
        self.assertTrue(e.members(e.state,e.actor,'ID',11004,c.clock()))


if __name__=='__main__':unittest.main()

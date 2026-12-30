from pathlib import Path
import copy,struct,sys,unittest
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'static/combat')]
from career_profiles import load_profiles
from native_entry_skills import EntrySkills
from native_zhenwu_shadow import CareerPuppet,shadow_actor_id
from native_movement_state import MovementState
import native_career_sequence as sequence

class VisualChainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile=load_profiles(150)[0]
        from audit_normal_skill_routes import fixture
        fixture.RuntimeTests.setUpClass()
    def setUp(self):
        p=copy.deepcopy(self.profile);p['_description_semantics_enabled']=True
        self.now=[100.];self.e=EntrySkills(99,p,lambda:self.now[0])
        self.ctx=dict(scope=(99,10352,'a'*32,1),powers={i:(v,v)for i,v in enumerate(p['powers'])if i in(0,1,3,4,9,10)},
            position=(0,0,1000,0),target=None,battle=False,private=True,native_grounded=True,
            presentation_puppets={i:shadow_actor_id(99,i)for i in(0,1,3,4)})
    def test_original_followup_retains_root_once_without_learning_hidden_skill(self):
        before=copy.deepcopy((self.e.state,self.e.serial,self.e.generation))
        plan=sequence.base_plan(self.e,18106001,1,0,self.ctx)
        self.assertEqual([s['skill']for s in plan['stages']],[18106001,18107001])
        self.assertEqual(plan['stages'][0]['hold'],0)
        self.assertIn(18107001,sequence._closure(self.e,18106001))
        self.assertFalse(self.e.handles(18107001))
        self.assertEqual((self.e.state,self.e.serial,self.e.generation),before)
    def test_shield_targets_slot4_and_return_marker_has_puppet_source(self):
        state=self.e.fresh_state(self.ctx['scope']);packets=[]
        self.e.operations(self.e.row(18107001),'LogicFunc',state,self.ctx,packets)
        decoded=[(int.from_bytes(p[12:20],'big'),*struct.unpack_from('>IQIBI',p,24))for p in packets]
        shadow=self.ctx['presentation_puppets'][4]
        self.assertEqual([(a,b,s,ms)for a,b,s,serial,forever,ms in decoded],
            [(shadow,181070,99,4000),(99,181073,99,4000),(shadow,181079,99,4200),(99,181071,shadow,500)])
        self.assertEqual(state['buffs'][str(shadow)]['181070']['until'],104.)
        self.assertEqual(state['buffs']['99']['181071']['source'],shadow)
        self.assertNotIn('181070',state['buffs']['99'])
    def test_missing_shadow_does_not_retarget_player(self):
        ctx=dict(self.ctx,presentation_puppets={});state=self.e.fresh_state(ctx['scope']);packets=[]
        with self.assertRaisesRegex(ValueError,'EventPuppet binding'):
            self.e.operations(self.e.row(18107001),'LogicFunc',state,ctx,packets)
        self.assertEqual(packets,[]);self.assertFalse(state['buffs'])
    def case(self):
        from audit_normal_skill_routes import RouteCase
        p=copy.deepcopy(self.profile);p['_description_semantics_enabled']=True
        c=RouteCase(p);self.addCleanup(c.close)
        s=CareerPuppet(dict(actor_id=c.skills.actor,career=0,model='00000000'),lambda *a,**kw:None)
        s.on_ground_sample(c.movement);c.c.shadow=s
        return c
    def test_actual_route_emits_child_shield_once_and_expires(self):
        c=self.case();c.route(18106001,41);c.drain()
        additions=[p for p in c.outputs if int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[24:28],'big')==181070]
        self.assertEqual(len(additions),1,c.events[-8:])
        self.assertEqual(int.from_bytes(additions[0][12:20],'big'),shadow_actor_id(c.skills.actor,4))
        self.assertFalse(c.skills.entry_skills.handles(18107001))
    def test_store_failure_does_not_install_or_emit_shield(self):
        c=self.case();e=c.skills.entry_skills;before=copy.deepcopy((e.state,e.serial,e.generation))
        with patch.object(c.store,'_commit',side_effect=OSError('visual test store failure')):
            c.route(18106001,42)
        self.assertEqual((e.state,e.serial,e.generation),before)
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0x161 for p in c.outputs))
        self.assertFalse(any(int.from_bytes(p[4:8],'big')==0xda3 for p in c.outputs))

    def test_cast_moves_existing_slot_to_fresh_sample_before_visual(self):
        from native_entry_runtime import _snapshot
        c=self.case();c.movement.position=(1,2,3,0)
        expected=_snapshot(c.r,dict(spell=18106001,flow=43,target=0))['wire_position']
        c.route(18106001,43);c.drain()
        updates=[p for p in c.outputs if int.from_bytes(p[4:8],'big')==0xda3]
        self.assertEqual(len(updates),1)
        state=struct.unpack_from('>QQIBBBiiiB',updates[0],24)
        self.assertEqual(state[0],shadow_actor_id(c.skills.actor,4))
        self.assertEqual(tuple(state[6:]),expected)
        self.assertNotEqual(tuple(state[6:]),(1,2,3,0))

    def test_shouzhong_and_guixuan_emit_original_puppet_effects(self):
        for root,buff,index in ((18109501,181504,3),(18112101,181125,1)):
            with self.subTest(root=root):
                c=self.case();c.route(root,44);c.drain()
                additions=[p for p in c.outputs if int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[24:28],'big')==buff]
                self.assertEqual(len(additions),1,c.events[-12:])
                self.assertEqual(int.from_bytes(additions[0][12:20],'big'),shadow_actor_id(c.skills.actor,index))
                place=next(p for p in c.outputs if int.from_bytes(p[4:8],'big')==0xda3)
                self.assertLess(c.outputs.index(place),c.outputs.index(additions[0]))

    def test_array_ready_and_claim_replace_then_remove_original_effects(self):
        from native_zhenwu_visual_resources import SHOUZHONG_CHARGE_BUFF,SHOUZHONG_READY_BUFF,materialize
        e=self.e;state=e.fresh_state(self.ctx['scope']);packets=[];actor=self.ctx['presentation_puppets'][3]
        ctx=dict(self.ctx,now=self.now[0])
        statuses={'shouzhong_array':dict(ready_at=110.,until=130.,cast_key='18109501:1:1')}
        state['career_semantics']={'0':{'statuses':statuses}}
        make=lambda kind,**values:dict(kind=kind,source_root=18109501,**values)
        materialize(e,make('area_marker',feature='shouzhong.array'),state,ctx,packets)
        self.assertIn('181504',state['buffs'][str(actor)])
        ctx['now']=self.now[0]=110.
        materialize(e,make('zhenwu_array_ready',seconds=20),state,ctx,packets)
        self.assertNotIn('181504',state['buffs'][str(actor)])
        self.assertIn('181505',state['buffs'][str(actor)])
        del statuses['shouzhong_array']
        materialize(e,make('remove_area_marker',feature='shouzhong.claim'),state,ctx,packets)
        self.assertEqual(state['buffs'][str(actor)],{})
        self.assertEqual(state['buffs'][str(e.actor)],{})
        self.assertEqual([(op,int.from_bytes(p[12:20],'big'),struct.unpack_from('>I',p,24 if op==0x161 else 28)[0])
            for p in packets for op in [int.from_bytes(p[4:8],'big')]],
            [(0x161,e.actor,SHOUZHONG_CHARGE_BUFF),(0x161,actor,181504),
             (0x162,e.actor,SHOUZHONG_CHARGE_BUFF),(0x161,e.actor,SHOUZHONG_READY_BUFF),
             (0x162,actor,181504),(0x161,actor,181505),
             (0x162,e.actor,SHOUZHONG_READY_BUFF),(0x162,actor,181505)])

    def test_scene_reset_rebuilds_shadow_and_all_three_visual_casts(self):
        for root,buff in ((18106001,181070),(18109501,181504),(18112101,181125)):
            with self.subTest(root=root):
                c=self.case();c.route(root,45);c.drain();e=c.skills.entry_skills
                e.clear();c.c.shadow.reset();c.c.npcs.scene='b'*32
                c.r.scene_loaded(c.r.context['map_id'])
                c.r._spawn(c.r.rows[0],dict(wire_z=10,physical_z=1000))
                c.c.shadow.on_ground_sample(c.movement);c.clock.advance(121)
                c.outputs.clear();c.events.clear();c.route(root,46);c.drain()
                additions=[p for p in c.outputs if int.from_bytes(p[4:8],'big')==0x161 and int.from_bytes(p[24:28],'big')==buff]
                self.assertEqual(len(additions),1,c.events[-8:])
                self.assertEqual(e.scope[2],'b'*32)
                self.assertFalse(any(k=='career_entry_rejected' for k,v in c.events))
                self.doCleanups()

if __name__=='__main__':unittest.main()

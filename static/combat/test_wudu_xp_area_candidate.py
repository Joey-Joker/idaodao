"""Detached fixture coverage; never touches real role data or live client."""
from pathlib import Path
import copy, math, sys, unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat import test_entry_world as entry_fixture
from static.combat import wudu_xp_area_candidate as a
from static.world_mobs import test_world_mob_runtime as fixture
from skill_protocol import build_cast_visual_probe
from native_entry_world import snapshot

class AreaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):entry_fixture.WorldEntryTests.setUpClass()
    def setUp(self):
        self.f=entry_fixture.WorldEntryTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.w=self.f.w;self.e=self.f.skills.entry_skills
        raw=fixture.request(a.ROOT,91,0)
        self.w.preflight(0x172,raw)
        self.cast=self.w.casts[(a.ROOT,91)]
        self.ctx=snapshot(self.w,dict(spell=a.ROOT,flow=91,target=0))
        self.row=self.e.stage_row(a.ROOT,17120201)
        self.packet=build_cast_visual_probe(self.row['id'],self.e.actor,91,routine=0x101)
    def select(self,row=None):return a.select_targets(self.w,self.e,self.cast,row or self.row,self.ctx)['targets']
    def quote(self,row=None,receipt='phase:1'):
        row=row or self.row
        return a.quote_phase(self.w,self.e,self.cast,row,self.ctx,receipt,
            build_cast_visual_probe(row['id'],self.e.actor,91,routine=0x101))
    def test_unselected_multiple_enemies_hit_once_each_and_no_store_mutation(self):
        before=copy.deepcopy(self.w.state);disk=self.f.f.store.path.read_bytes()
        new,quotes,feedback=self.quote()
        self.assertEqual(len(quotes),2);self.assertTrue(all(q['damage_plan']['damage']>0 for q in quotes))
        self.assertEqual(self.w.state,before);self.assertEqual(self.f.f.store.path.read_bytes(),disk)
        self.assertEqual(len([r for r in new['receipts']if r=='phase:1']),1)
        self.w.state=new
        with self.assertRaisesRegex(ValueError,'duplicate_phase'):self.quote()
    def test_outside_range_layer_height_and_invisible_excluded(self):
        actors=sorted(self.w.state['mobs']);mob=self.w.state['mobs'][actors[0]]
        for position in [(1801,1000,1000,0),(1200,1000,1000,1),(1200,1000,1301,0)]:
            mob['physical_position']=position;self.assertNotIn(actors[0],self.select())
        mob['physical_position']=(1200,1000,1000,0);self.w.visible.remove(actors[0]);self.assertNotIn(actors[0],self.select())
    def test_service_dead_hostile_visibility_and_generation_all_retained(self):
        actor=sorted(self.w.state['mobs'])[0];mob=self.w.state['mobs'][actor]
        for key,value in [('service',True),('enemy',False),('visible',False),('alive',False),('hp',(0,112)),('generation',2)]:
            old=mob[key];mob[key]=value;self.assertNotIn(actor,self.select(),key);mob[key]=old
        self.cast['generation_map'].pop(actor);self.assertNotIn(actor,self.select())
    def test_selected_service_or_other_enemy_does_not_redirect_area(self):
        expected=self.select();self.cast['request']['selected_target_id']=fixture.SERVICE
        self.assertEqual(self.select(),expected)
    def test_zero_damage_stages_record_receipt_without_damage_or_new_pools(self):
        for sid in (17120101,17120701):
            row=self.e.stage_row(a.ROOT,sid);new,quotes,feedback=self.quote(row,str(sid))
            self.assertFalse(quotes);self.assertEqual(len(feedback),1)
            self.assertEqual(new['mobs'],self.w.state['mobs']);self.assertIn(str(sid),new['receipts'])
    def test_last_round_center_uses_camera_offset_even_with_angle180(self):
        actor=sorted(self.w.state['mobs'])[0];mob=self.w.state['mobs'][actor]
        row=self.e.stage_row(a.ROOT,17120801)
        mob['physical_position']=(400,1000,1000,0)
        self.assertIn(actor,self.select(self.row));self.assertNotIn(actor,self.select(row))
        self.cast['request']['caster_direction']=math.pi
        self.assertIn(actor,self.select(row))
        self.assertEqual(a.geometry(row)['angle'],180.)
    def test_each_damage_leaf_preserves_original_coefficient_and_one_leaf_quote(self):
        for sid in (17120201,17120301,17120401,17120501,17120601,17120801):
            row=self.e.stage_row(a.ROOT,sid);_,quotes,_=self.quote(row,str(sid))
            self.assertTrue(quotes)
            for q in quotes:
                hits=q['damage_plan']['hits'];self.assertEqual(len(hits),1)
                self.assertEqual(hits[0]['skill_id'],sid)
                self.assertEqual(hits[0]['original_fields']['m_fLifeDamageFactor'],a._raw_node(row)['fields']['m_fLifeDamageFactor'])
    def test_encode_failure_and_second_target_cas_failure_leave_all_inputs_untouched(self):
        before=copy.deepcopy(self.w.state)
        with patch.object(a,'append_damage_feedback',side_effect=ValueError('encode')):
            with self.assertRaisesRegex(ValueError,'encode'):self.quote()
        self.assertEqual(self.w.state,before)
        real=a.apply_quote;counter=[0]
        def fail(state,q):
            counter[0]+=1
            if counter[0]==2:raise ValueError('second_cas')
            return real(state,q)
        with patch.object(a,'apply_quote',side_effect=fail):
            with self.assertRaisesRegex(ValueError,'second_cas'):self.quote()
        self.assertEqual(self.w.state,before)
    def test_unknown_geometry_nonfinite_camera_wrong_career_and_missing_sample_reject(self):
        row=copy.deepcopy(self.row);raw=bytearray.fromhex(row['raw_hex']);raw[0xc0]=3;row['raw_hex']=raw.hex()
        with self.assertRaisesRegex(ValueError,'geometry_changed'):self.select(row)
        self.cast['request']['caster_direction']=float('nan')
        with self.assertRaises(ValueError):self.select()
        self.cast['request']['caster_direction']=0
        original=self.e.profile['id'];self.e.profile['id']=1
        self.assertFalse(a.handles(self.e,a.ROOT));self.e.profile['id']=original
        self.f.f.terrain.have_sample=False
        with self.assertRaisesRegex(ValueError,'position_unavailable'):self.quote()

if __name__=='__main__':unittest.main()

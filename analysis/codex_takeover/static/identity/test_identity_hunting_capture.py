import sys,copy,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_hunting_capture as h
from identity_core import initial_core,quote

class Capture(unittest.TestCase):
    def setUp(self):
        role=dict(level=130,gender='SEX_MALE');core=initial_core(130,'SEX_MALE',1000)
        core=quote(role,core,dict(action='change',identity_id=7,identity_index=1),1000)['progress']
        self.ctx=dict(actor=123456,scene='owned-scene',map_id=10011,dead=False,instance_id=0,native_sample_verified=True,level=130,core=core,
            position=[100,200,500,0],physical_position=[100,200,1000,0])
        self.item=dict(container=2,slot=0,uid=1234,template_id=30102001,amount=5,flags=1)
        # Synthetic current-table-shaped row tests the engine, NOT proof that
        # the retained current table actually maps this item ID. Live disabled
        # until root performs that exact current AnimalTrapTable read.
        self.definition=dict(native_verified=True,dwAnimalTrapID=30102001,nEffectTimeSec=300,nEffectRange=50,nCaptureRate1=100,nCaptureRate2=0,
            nCaptureRateRare=0,nCaptureRatePreyer=0,nCaptureRateReptile=0,nCaptureLvLowerLimit=0,nCaptureLvUpperLimit=31)
        d=h.catalog.capture_animal(30101001)
        self.target=dict(resource_verified=True,owner=self.ctx['actor'],scene=self.ctx['scene'],map_id=10011,alive=True,
            animal_id=30101001,template_id=30101001,original_definition=d['original_definition'],rare=False,rid=987654321,generation=1,
            position=list(self.ctx['physical_position']))
    def place(self,token='fixture1',state=None,now=1000):
        return h.place(state or h.initial_state(),self.ctx,self.item,self.definition,now,token=token,policy=h.POLICY)
    def test_exact_original_scripts_and_source_exclusions(self):
        c=h.catalog.coverage();self.assertEqual((c['trap_items'],c['cage_items'],c['ordinary_capture_animals']),(8,90,109))
        with self.assertRaises(ValueError):h.catalog.capture_animal(2400015)
        self.assertEqual(h.catalog.cage(30101001)['pet_id'],30101001)
    def test_original_once_material_place_original_ttl_and_not_instant(self):
        q=self.place();self.assertEqual(q['consumes'][0]['amount'],1);self.assertEqual(q['consumes'][0]['expected_amount'],5)
        self.assertEqual(q['after']['traps']['fixture1']['expires'],1300)
        self.assertIsNone(h.poll(q['after'],self.ctx,[self.target],1000,policy=h.POLICY))
        self.assertFalse(q['grants']);self.assertFalse(q['official_capture_formula_recovered'])
    def test_no_old_name_order_mapping_no_wrong_role_or_level(self):
        bad=dict(self.definition,dwAnimalTrapID=3005)
        with self.assertRaises(ValueError):h.place(h.initial_state(),self.ctx,self.item,bad,1000,token='s',policy=h.POLICY)
        ctx=copy.deepcopy(self.ctx);ctx['core']['identities']=[]
        with self.assertRaises(ValueError):h.place(h.initial_state(),ctx,self.item,self.definition,1000,token='s',policy=h.POLICY)
    def test_original_base_two_cap_and_scope_reconcile_required(self):
        state=self.place()['after']
        with self.assertRaises(ValueError):self.place('too_fast',state)
        state=self.place('fixture2',state,1001)['after']
        with self.assertRaises(ValueError):self.place('fixture3',state,1002)
        closed=h.revoke(state,1001);self.assertEqual(closed['after']['traps'],{});self.assertFalse(closed['grants'])
    def test_local_roll_frozen_once_cage_exact_and_replay_no_grant(self):
        success=None
        for i in range(30):
            state=self.place('fixture'+str(i))['after'];q=h.poll(state,self.ctx,[self.target],1001,policy=h.POLICY)
            self.assertEqual(q,h.poll(state,self.ctx,[self.target],1001,policy=h.POLICY))
            if q['grants']:success=q;break
        self.assertIsNotNone(success)
        self.assertEqual(success['grants'],[dict(template_id=30101001,amount=1,flags=1)])
        self.assertEqual(success['after']['traps'],{})
        self.assertIsNone(h.poll(success['after'],self.ctx,[self.target],1002,policy=h.POLICY))
    def test_geometry_owner_layer_live_rarity_and_original_identity(self):
        state=self.place()['after']
        for changes in(dict(owner=9),dict(alive=False),dict(rare=None),dict(position=[1000,200,1000,0]),dict(position=[100,200,1000,1]),dict(animal_id=30101002)):
            target=copy.deepcopy(self.target);target.update(changes)
            self.assertIsNone(h.poll(state,self.ctx,[target],1001,policy=h.POLICY))
    def test_expire_cancel_and_clock_rollback_never_rewards(self):
        state=self.place()['after'];self.assertIsNone(h.poll(state,self.ctx,[self.target],999,policy=h.POLICY))
        q=h.poll(state,self.ctx,[self.target],1300,policy=h.POLICY)
        self.assertEqual(q['after']['traps'],{});self.assertFalse(q['grants']);self.assertEqual(q['after']['receipts']['fixture1']['outcome'],'expired')

if __name__=='__main__':unittest.main()

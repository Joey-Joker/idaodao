from pathlib import Path
import copy,json,struct,sys,tempfile,unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_member_benefits as rules
import member_multiple_protocol as wire
import cash_dart_protocol as cash_wire
from identity_state import default_progress,validate_progress

ACTOR=0x10000034fa033
def request(mid,body):return struct.pack('>IIIIQI',28+len(body),mid,0,1,ACTOR,mid)+body

class MemberBenefitsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config=json.loads((Path(__file__).parent/'25051243a1b0468d81948f9f9adbfe31_membership_resources.json').read_bytes())['configs'][0]
    def test_original_grade_limits_and_nonmember(self):
        for experience,maximum in ((0,1),(49999,1),(50000,2),(200000,3),(450000,4),(800000,5),(2000000,10)):
            for multiple in rules.MULTIPLES:
                if multiple<=maximum:self.assertEqual(rules.select(self.config,experience,2,multiple),multiple)
                else:
                    with self.assertRaises(ValueError):rules.select(self.config,experience,2,multiple)
        for module in(-1,5,True):
            with self.assertRaises(ValueError):rules.select(self.config,2000000,module,1)
    def test_cash_chance_and_original_coupon_reward(self):
        rng=Mock();self.assertFalse(rules.cash_upgrade(0,rng));rng.randrange.assert_not_called()
        for level in range(1,6):
            rng.randrange.return_value=9;self.assertTrue(rules.cash_upgrade(level,rng))
            rng.randrange.return_value=10;self.assertFalse(rules.cash_upgrade(level,rng))
        row=rules.cash_configuration();self.assertEqual((row['upgrade_id'],row['coupons'],row['head_behavior']),(1,10,9782))
        self.assertEqual(row['probability_percent'],10)
    def test_durable_identity_section_is_validated_and_copied(self):
        identity=default_progress();self.assertEqual(rules.state(identity),rules.initial())
        identity['activities']['member_benefits']=dict(multipliers=[2,3,4,5,10],cash_coupons=10)
        validate_progress(identity);copy=rules.state(identity);copy['cash_coupons']=20
        self.assertEqual(identity['activities']['member_benefits']['cash_coupons'],10)
        identity['activities']['member_benefits']['multipliers'][0]=11
        with self.assertRaises(ValueError):validate_progress(identity)
    def test_native_select_and_team_query_layouts(self):
        packet=request(wire.SELECT_REQ,struct.pack('>iBiQB',2,3,1,99,0))
        self.assertEqual(wire.decode(wire.SELECT_REQ,packet,ACTOR),dict(module=2,multiple=3,selected=1,team=99,use_extra=0))
        body=struct.pack('>iB',1,2)+bytes(40)+b'\x01'+struct.pack('>Q',ACTOR)+b'\0'
        self.assertEqual(wire.decode(wire.ASK_REQ,request(wire.ASK_REQ,body),ACTOR)['members'],[ACTOR])
        self.assertEqual(wire.sync(2,ACTOR,3,1,0)[12:],struct.pack('>iQBiB',2,ACTOR,3,1,0))
        self.assertEqual(len(wire.notify(1,99,[ACTOR],ACTOR,2,0)),12+63+8)
        for bad in(packet[:-1],packet+b'\0'):
            with self.assertRaises(ValueError):wire.decode(wire.SELECT_REQ,bad,ACTOR)
        with self.assertRaises(ValueError):wire.decode(wire.SELECT_REQ,packet,ACTOR+1)
    def test_responses_are_accepted_by_original_client_decoders(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
        from emulate_empty_actor import CPU,OUTPUT
        for count in(0,1,5):
            members=[ACTOR+i for i in range(count)]
            body=wire.notify(0,99,members,ACTOR,2,0)[12:];cpu=CPU(body)
            self.assertEqual(cpu.run(0x3cc5190),(0,len(body)))
            self.assertEqual(cpu.read(OUTPUT+12,1),count)
            for index,actor in enumerate(members):self.assertEqual(cpu.read(OUTPUT+13+8*index,8),actor)
        body=wire.sync(1,ACTOR,3,1,0)[12:];cpu=CPU(body)
        self.assertEqual(cpu.run(0x3cc5900),(0,len(body)))
        self.assertEqual((cpu.read(OUTPUT,4),cpu.read(OUTPUT+4,8),cpu.read(OUTPUT+12,1),cpu.read(OUTPUT+13,4)),(1,ACTOR,3,1))
    def test_cash_query_and_original_client_decoders(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
        from emulate_empty_actor import CPU,OUTPUT
        self.assertEqual(cash_wire.decode(cash_wire.QUERY,request(cash_wire.QUERY,bytes(4)),ACTOR),{})
        with self.assertRaises(ValueError):cash_wire.decode(cash_wire.QUERY,request(cash_wire.QUERY,b'\0'),ACTOR)
        with self.assertRaises(ValueError):cash_wire.decode(cash_wire.QUERY,request(cash_wire.QUERY,bytes(4)),ACTOR+1)
        for amount in(0,30,2**40):
            body=cash_wire.balance(amount)[12:];cpu=CPU(body)
            self.assertEqual(cpu.run(0x3a28910),(0,len(body)))
            self.assertEqual([cpu.read(OUTPUT+off,8)for off in(4,12,20,28)],[0,0,amount,0])
        body=cash_wire.option_result(ACTOR,1)[12:];cpu=CPU(body)
        self.assertEqual(cpu.run(0x3a474c0),(0,len(body)))
        self.assertEqual((cpu.read(OUTPUT,4),cpu.read(OUTPUT+4,1),cpu.read(OUTPUT+5,8)),(0,1,ACTOR))

class MemberMultipleServiceTests(unittest.TestCase):
    def setUp(self):
        from native_purchase_store import PurchaseStore,Offer
        from native_mall_catalog import MallCatalog
        from native_membership import Membership
        from test_membership_monthly import Mall
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'role.json'
        self.policies=MallCatalog().policies
        self.store=PurchaseStore(self.path,ACTOR,self.policies,initial_wallets={'points':300000})
        self.store.purchase(Offer('member.test',1002371,1,'points',200000,flags=1),1,'spend')
        self.service=Membership(Mall(self.store),'multiple-test',lambda*a,**k:None,clock=lambda:1794440000)
    def select(self,multiple,selected=1,team=0):
        return self.service.handle_request(wire.SELECT_REQ,request(wire.SELECT_REQ,struct.pack('>iBiQB',1,multiple,selected,team,0)))
    def test_selection_persists_syncs_replays_and_cancel_keeps_preference(self):
        from native_purchase_store import PurchaseStore
        packets=self.select(3);self.assertEqual(packets[0],wire.sync(1,ACTOR,3,1,0))
        self.assertEqual(list(packets[1][-6:-1]),[1,3,1,1,1])
        before=self.path.read_bytes();self.select(3);self.assertEqual(self.path.read_bytes(),before)
        self.select(2,selected=0);self.assertEqual(self.service.multiple(1),3)
        loaded=PurchaseStore(self.path,ACTOR,self.policies)
        self.assertEqual(rules.state(loaded.state.identity)['multipliers'],[1,3,1,1,1])
    def test_invalid_grade_team_and_disk_failure_do_not_change_preference(self):
        before=self.path.read_bytes();state=copy.deepcopy(self.store.state)
        for multiple,team in((10,0),(3,99)):
            packets=self.select(multiple,team=team)
            self.assertEqual(packets[0],wire.sync(1,ACTOR,1,0,0));self.assertEqual(self.path.read_bytes(),before)
        with patch.object(self.store,'_commit',side_effect=OSError('disk failed')):
            self.assertEqual(self.select(3)[0],wire.sync(1,ACTOR,1,0,0))
        self.assertEqual(self.store.state,state);self.assertEqual(self.path.read_bytes(),before)
    def test_cash_query_uses_saved_balance_without_writing(self):
        progress=rules.state(self.store.state.identity);progress['cash_coupons']=30
        proposed=copy.deepcopy(self.store.state);proposed.identity['activities']['member_benefits']=progress;self.store._commit(proposed)
        before=self.path.read_bytes()
        self.assertEqual(self.service.handle_request(cash_wire.QUERY,request(cash_wire.QUERY,bytes(4))),[cash_wire.balance(30)])
        self.assertEqual(self.path.read_bytes(),before)

if __name__=='__main__':unittest.main()

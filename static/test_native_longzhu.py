"""Heart initialization, shared-slot preservation and atomic switch replay."""
from pathlib import Path
import copy,struct,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import native_longzhu as n
import longzhu_protocol as p
from native_cultivation import Cultivation
import test_gm_tool as fixtures

def request(mid,body,actor=fixtures.ROLE['actor_id'],sequence=1):
    return struct.pack('>IIIIQI',28+len(body),mid,0,sequence,actor,mid)+body

class LongzhuTests(unittest.TestCase):
    def test_all_careers_default_to_original_unactivated_hearts(self):
        for career in range(14):
            with self.subTest(career=career):
                value=n.normalize({},career)
                self.assertEqual(len(value['slots']),13)
                self.assertEqual(len(n.records(value,career)),8)
                self.assertEqual(n.catalog().effects(n.records(value,career),career),[])
                self.assertEqual(n.normalize(value,career),value)
                packet=next(p for p in n.initial(1,value,career=career)if int.from_bytes(p[4:8],'big')==0x1998)
                self.assertEqual(p.read_slot_info(packet[12:])['slots'],value['slots'])
    def test_nonheart_shared_data_and_flags_survive_heart_state_switch(self):
        value=n.normalize({},5)
        value['slots'][0].update(zhuomo_level=3,zhuomo_exp=11,jinggong_level=4,jinggong_exp=13,
            langwen=[[7,8]],fumo=[[dict(level=1,sets=[[2,3,4,5,6]],spares=[[7,8]])]])
        value['jinggong_cd']=17;value['zhuomo_cd']=19;value['cur_fumo_plan']=1
        plan=n.quote(dict(fixtures.ROLE,career=5),value,dict(action='switch_effect',state=1),0)
        self.assertEqual(plan['progress']['slots'],value['slots'])
        self.assertEqual(plan['progress']['jinggong_cd'],17)
        self.assertEqual(plan['progress']['cur_fumo_plan'],1)
    def test_query_readonly_switch_replay_and_failed_save(self):
        case=fixtures.GMTests();case.setUp()
        try:
            role=dict(fixtures.ROLE,career=5)
            engine=Cultivation(case.mall,role,'longzhu-test',lambda *a,**kw:None,adapters={'longzhu':n.adapter(role)})
            case.mall.store._commit(copy.deepcopy(case.mall.store.state))
            old=copy.deepcopy(case.mall.store.state);before=case.mall.store.path.read_bytes()
            info=request(0x1997,struct.pack('>i',0))
            result=engine.handle_request(0x1997,info)
            self.assertEqual(int.from_bytes(result[0][4:8],'big'),0x4354)
            self.assertEqual(case.mall.store.path.read_bytes(),before)
            switch=request(0x4348,b'\x01',sequence=2)
            with patch('native_purchase_store.os.replace',side_effect=OSError('disk blocked')):
                with self.assertRaises(OSError):engine.handle_request(0x4348,switch)
            self.assertEqual(case.mall.store.path.read_bytes(),before)
            engine.handle_request(0x4348,switch)
            saved=case.mall.store.path.read_bytes()
            engine.handle_request(0x4348,switch)
            self.assertEqual(case.mall.store.path.read_bytes(),saved)
            state=case.make_mall().store.state
            self.assertEqual(state.cultivation['longzhu']['switch_state'],1)
            for key in ('items','wallets','travel','equipped','shenbing'):
                self.assertEqual(getattr(state,key),getattr(old,key))
            for system in ('xinfa','jingmai','jingwei','lingshi'):
                self.assertEqual(state.cultivation[system],old.cultivation[system])
        finally:case.tearDown()
    def test_foreign_actor_and_invalid_heart_are_rejected(self):
        with self.assertRaises(ValueError):p.decode_request(0x4348,request(0x4348,b'\0',actor=123),456)
        value=n.normalize({},5);value['slots'][3]['teji_id']=21101
        with self.assertRaises(ValueError):n.normalize(value,5)
    def test_only_owned_activated_heart_ids_enter_native_effect_sync(self):
        value=n.normalize({},5)
        value['slots'][3]['teji_id']=27401
        packets=n.initial(123,value,career=5)
        self.assertEqual([int.from_bytes(q[4:8],'big')for q in packets],[0x4354,0x1998,0xda3,0x4349,0x8ac2])
        self.assertIn((27401).to_bytes(2,'big'),packets[2])
        # No other merely available level1 heart may be granted or decorated.
        self.assertNotIn((27101).to_bytes(2,'big'),packets[2])
    def test_activation_cost_exact_stack_retry_and_relogin(self):
        from native_items import NormalItem
        from native_purchase_store import PurchaseError
        case=fixtures.GMTests();case.setUp()
        try:
            role=dict(fixtures.ROLE,career=5,level=130)
            case.catalog.policies=dict(case.catalog.policies)
            case.catalog.policies[180904]=fixtures.ItemPolicy('normal',9999,allowed_flags=(0,1))
            case.mall=case.make_mall()
            old=copy.deepcopy(case.mall.store.state)
            old.items=[NormalItem(180904,88,99,17),NormalItem(180904,99,99,18)]
            old.wallets['bound_silver']=200000000;old.wallets['silver']=1000
            case.mall.store._commit(old);case.mall._restore()
            engine=Cultivation(case.mall,role,'activate-test',lambda *a,**kw:None,adapters={'longzhu':n.adapter(role)})
            need=n.catalog().upgrade_requirements(27100)
            raw=request(0x433a,struct.pack('>IHBH',4,need['count'],2,17),sequence=22)
            result=engine.handle_request(0x433a,raw)
            self.assertEqual(result[-1],p.upgrade_response(4))
            after=case.mall.store.state
            self.assertEqual(next(i.count for i in after.items if i.guid==88),99-need['count'])
            self.assertEqual(next(i.count for i in after.items if i.guid==99),99)
            self.assertEqual(after.wallets['bound_silver'],200000000-need['current']['iCost_money'])
            saved=case.mall.store.path.read_bytes();engine.handle_request(0x433a,raw)
            self.assertEqual(case.mall.store.path.read_bytes(),saved)
            loaded=case.make_mall().store.state
            self.assertEqual(loaded.cultivation['longzhu']['slots'][4]['teji_id'],27101)
            self.assertEqual(n.initial(role['actor_id'],loaded.cultivation['longzhu'],career=5),n.initial(role['actor_id'],after.cultivation['longzhu'],career=5))
        finally:case.tearDown()

if __name__=='__main__':unittest.main()

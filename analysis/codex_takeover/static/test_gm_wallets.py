"""GM 专用货币遵守原容量并保留完整 6CD 及业务存档。"""
from pathlib import Path
from dataclasses import asdict
from unittest.mock import patch
import copy,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_gm_tool as fixtures
from fashion_protocol import build_set_wire
from gm_core import execute,WALLETS,WALLET_LIMITS
from money_protocol import build_money_sync
from native_purchase_store import PurchaseError


class GMWalletTests(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.GMTests();self.case.setUp();self.addCleanup(self.case.tearDown)
        self.mall=self.case.mall
        state=copy.deepcopy(self.mall.store.state)
        state.wallets.update(qingmei_tokens=123,langwen_smelt_points=777,shenbing_soul=555)
        state.fashion_owned={42:0};state.fashion_sets={1:build_set_wire(name='钱包测试').hex()};state.fashion_active=1
        state.shenbing['rows']={1:dict(level=2,zhiliao={1:dict(level=1,timestamp=123)},zhuhun=1)}
        state.fitting_lottery['pools']={'1':dict(count=7,guarantee=[0,1,2,3,4],groups={'1':[2,3]},special=1,extra=2)}
        self.mall.store._commit(state);self.mall._restore()
        self.mall.money_template=build_money_sync(fixtures.ACTOR,range(100,138),negative=range(38),
            weekly=[(i,i+1,i+2,i+3,i+4,i+5)for i in range(38)],
            accumulated=[(i,i+10,i+20,i+30,i+40)for i in range(38)])

    def test_native_caps_slots_metadata_cold_retry_and_unrelated_progress(self):
        for index,(currency,label,maximum,slot) in enumerate((
                ('qingmei_tokens','青梅令',1000000,15),
                ('langwen_smelt_points','琅纹熔炼值',10000000,19))):
            with self.subTest(currency=currency):
                self.assertEqual(WALLETS[currency],label);self.assertEqual(WALLET_LIMITS[currency],maximum)
                before=copy.deepcopy(self.mall.store.state);before_wire=self.mall.money()
                command=dict(action='wallet',currency=currency,amount=maximum-before.wallets[currency])
                request_id=f'{index+1:032x}'
                result,packets=execute(self.mall,command,request_id)
                self.assertEqual(result['after'],str(maximum))
                self.assertEqual(self.mall.store.state.wallets[currency],maximum)
                wire=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x6cd)
                expected=bytearray(before_wire);struct.pack_into('>Q',expected,20+slot*8,maximum)
                self.assertEqual(wire,bytes(expected))
                for key,value in asdict(before).items():
                    if key not in ('wallets','gm_history'):self.assertEqual(asdict(self.mall.store.state)[key],value,key)
                self.assertEqual({k:v for k,v in self.mall.store.state.wallets.items()if k!=currency},
                                 {k:v for k,v in before.wallets.items()if k!=currency})
                cold=self.case.make_mall();saved=cold.store.path.read_bytes();state=copy.deepcopy(cold.store.state)
                execute(cold,command,request_id)
                self.assertEqual(cold.store.path.read_bytes(),saved);self.assertEqual(cold.store.state,state)
                with patch.object(self.mall.store,'_commit',wraps=self.mall.store._commit) as commit:
                    with self.assertRaises(PurchaseError):execute(self.mall,dict(command,amount=1),f'{index+10:032x}')
                    commit.assert_not_called()
                self.assertEqual(self.mall.store.path.read_bytes(),saved);self.assertEqual(self.mall.store.state,state)


if __name__=='__main__':unittest.main()

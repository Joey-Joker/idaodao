"""GM soul credits use native slot13 and preserve all unrelated progress."""
from pathlib import Path
import copy,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_gm_tool as fixtures
from gm_core import execute,WALLETS

class GMSoulTests(unittest.TestCase):
    def test_credit_native_sync_retry_and_progress_preservation(self):
        case=fixtures.GMTests();case.setUp()
        try:
            mall=case.mall;before=copy.deepcopy(mall.store.state)
            command=dict(action='wallet',currency='shenbing_soul',amount=15)
            result,packets=execute(mall,command,'b35a9bfe517b4f6da57bc899cb7bbdf1')
            self.assertEqual(WALLETS['shenbing_soul'],'神魄')
            self.assertEqual(mall.store.state.wallets['shenbing_soul'],15)
            packet=next(p for p in packets if int.from_bytes(p[4:8],'big')==0x6cd)
            self.assertEqual(struct.unpack_from('>Q',packet,20+13*8)[0],15)
            for name in ('items','equipped','powers','receipts','fashion_owned','shenbing','shenbing_history'):
                self.assertEqual(getattr(mall.store.state,name),getattr(before,name))
            reloaded=case.make_mall();execute(reloaded,command,'b35a9bfe517b4f6da57bc899cb7bbdf1')
            self.assertEqual(reloaded.store.state.wallets['shenbing_soul'],15)
        finally:case.tearDown()

if __name__=='__main__':unittest.main()

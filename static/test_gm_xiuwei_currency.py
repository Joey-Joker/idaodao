"""Shared cultivation experience projects through D39, never money slots."""
from pathlib import Path
import sys,struct,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import test_gm_tool as fixtures
from gm_core import execute
class XiuweiTests(unittest.TestCase):
    def test_native_shared_balance_atomic_retry(self):
        case=fixtures.GMTests();case.setUp()
        try:
            command=dict(action='wallet',currency='xiuwei',amount=4000)
            _,packets=execute(case.mall,command,'abbdca85711d4f20bf391837a875d480')
            self.assertEqual(len(packets),1);self.assertEqual(int.from_bytes(packets[0][4:8],'big'),0xd39)
            self.assertEqual(struct.unpack_from('>Q',packets[0],12)[0],4000)
            execute(case.mall,command,'abbdca85711d4f20bf391837a875d480')
            self.assertEqual(case.mall.store.state.wallets['xiuwei'],4000)
        finally:case.tearDown()
if __name__=='__main__':unittest.main()

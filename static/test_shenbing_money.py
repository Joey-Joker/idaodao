"""Shenbing soul is native money index13, without changing other currencies."""
import struct,sys,types,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_mall import Mall
from money_protocol import build_money_sync

class SoulMoneyTests(unittest.TestCase):
    def test_soul_index_and_existing_wallets_preserve_other_snapshot_fields(self):
        mall=Mall.__new__(Mall);original=build_money_sync(0x10000034fa033,list(range(38)))
        mall.money_template=original
        mall.store=types.SimpleNamespace(state=types.SimpleNamespace(wallets=dict(
            points=100,bound_points=200,score=300,silver=400,bound_silver=500,tiankui=600,shenbing_soul=700)))
        packet=mall.money();values=struct.unpack_from('>38Q',packet,20)
        expected=list(range(38));expected[0]=400;expected[1]=500;expected[2]=200;expected[3]=300;expected[9]=600;expected[13]=700
        self.assertEqual(values,tuple(expected));self.assertEqual(packet[20+38*8:],original[20+38*8:])
        self.assertEqual(mall.money_template,original)
    def test_no_soul_wallet_preserves_existing_native_soul(self):
        mall=Mall.__new__(Mall);mall.money_template=build_money_sync(0x10000034fa033,list(range(38)))
        mall.store=types.SimpleNamespace(state=types.SimpleNamespace(wallets=dict(bound_points=200,score=300)))
        self.assertEqual(struct.unpack_from('>Q',mall.money(),20+13*8)[0],13)

if __name__=='__main__':unittest.main()

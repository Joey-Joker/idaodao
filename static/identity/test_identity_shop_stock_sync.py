"""Original action9 decoder and exact owner/scope; no native calls/live state."""
import struct,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
from emulate_empty_actor import CPU,OUTPUT,STREAM
from npc_protocol import NpcShopStock,build_npc_shop_stock_sync,decode_npc_shop_stock_request
from static.identity.test_native_identity import request,ACTOR

class ShopStockSyncTests(unittest.TestCase):
 def test_original_rsp_wrapper_action9_decodes_same_shop_union_and_consumes_every_byte(self):
  npc=683156460339609;stock=NpcShopStock(2225,limited=1,stock_mode=1,current_stock=10,price=(5000,0,0),original_price=(5000,0,0))
  for count in(0,1,5):
   packet=build_npc_shop_stock_sync([dict(npc=npc,shop_id=3023+i,stocks=[stock])for i in range(count)])
   cpu=CPU(packet[12:]);cpu.reg.update(rdx=0x37dd,r8=STREAM)
   self.assertEqual(cpu.run(0x3a66cf0),(0,len(packet)-12))
   self.assertEqual(cpu.read(OUTPUT,1),9);self.assertEqual(cpu.read(OUTPUT+1,4),0);self.assertEqual(cpu.read(OUTPUT+5,4),count)
   if count:self.assertEqual(cpu.read(OUTPUT+9,8),npc);self.assertEqual(cpu.read(OUTPUT+17,4),3023)
 def test_actual_periodic_request_and_decoder_sized_bounds(self):
  actual=bytes.fromhex('00000025000037de0000000000016e1400010000034fa033000037de090000000100000bcf')
  self.assertEqual(decode_npc_shop_stock_request(actual,ACTOR),[3023])
  cpu=CPU(actual[28:]);cpu.reg.update(rdx=0x37de,r8=STREAM)
  self.assertEqual(cpu.run(0x3a66cf0),(0,9))
  for body in(b'\x09',b'\x09'+struct.pack('>i',6),b'\x09'+struct.pack('>iI',2,3023),b'\x09'+struct.pack('>iII',2,3023,3023)):
   with self.assertRaises(ValueError):decode_npc_shop_stock_request(request(0x37de,body),ACTOR)
  with self.assertRaises(ValueError):decode_npc_shop_stock_request(actual,ACTOR+1)
 def test_failed_and_duplicate_sync_cannot_insert_rows(self):
  row=dict(npc=683156460339609,shop_id=3023,stocks=[])
  for rows,error in(([row,row],0),([row]*6,0),([row],-1)):
   with self.assertRaises(ValueError):build_npc_shop_stock_sync(rows,error=error)

if __name__=='__main__':unittest.main()

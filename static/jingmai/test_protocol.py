from pathlib import Path
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from jingmai_protocol import *

def req(mid,body,actor=17):return struct.pack('>IIQQI',28+len(body),mid,0,actor,mid)+body
class CodecTests(unittest.TestCase):
 def test_empty_offline_condition_state_uses_original_five_zero_fields(self):
  self.assertEqual(build_empty_offline_condition_state(),struct.pack('>III',32,0x1d6b,0x1d6b)+bytes(20))
 def test_complete_info_rechecks_original_level_condition_after_loading(self):
  packets=initial(17,{'unlocked_locks':[200]})
  self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x4589,0x1d79])
  self.assertEqual(packets[1],struct.pack('>IIIiI',20,0x1d79,0x1d79,1,1))
 def test_gem_cultivation_counts_bounds_and_items(self):
  body=struct.pack('>HHHHHH',7,0,1,9,2,0)[:-2]
  self.assertEqual(decode_request(0x45a7,req(0x45a7,body),17),dict(action='gem_upgrade',position=7,gems=[],items=[dict(slot=9,count=2)]))
  self.assertEqual(build_gem_upgrade()[12:],bytes(4))
  duplicate=struct.pack('>HHHHHHH',7,0,2,9,1,9,1)
  with self.assertRaises(ValueError):decode_request(0x45a7,req(0x45a7,duplicate),17)
 def test_page_type_is_distinct_from_page(self):
  self.assertEqual(decode_request(0x4592,req(0x4592,bytes([1,4])),17),dict(action='page_switch',type=1,page=4))
  body=bytes([0,3])+name_bytes('甲')
  self.assertEqual(decode_request(0x45a9,req(0x45a9,body),17),dict(action='page_name',type=0,page=3,name='甲'))
  self.assertEqual(build_page_switch(1,4)[12:],struct.pack('>BBi',1,4,0))
  self.assertEqual(build_page_name(0,3,'甲')[12:],body+bytes(4))
 def test_gem_row_and_attachment_wire(self):
  g=dict(position=19,group=10101,level=2,exp=51,trade_forbid=0,attachments=[[3,1]]+[[0,0]]*9)
  expected=struct.pack('>H',19)+bytes([3,1])+bytes(18)+struct.pack('>HBii',10101,2,51,0)
  self.assertEqual(len(expected),33);self.assertEqual(gem_bytes(g),expected)
  self.assertEqual(build_gem_update(g,1)[12:],expected+struct.pack('>i',1))
  request=decode_request(0x458e,req(0x458e,struct.pack('>BHBB',9,19,3,1)),17)
  self.assertEqual(request,dict(action='gem_place',bag=9,bag_position=19,channel=3,position=1))
  self.assertEqual(build_gem_attachment(request,10102)[12:],struct.pack('>iBBi',0,3,1,10102))
  raw=build_info(dict(gems=[g],selections=[[dict(channel=3,position=1,group=10101)]]))
  self.assertTrue(raw.endswith(bytes([1,3,1])+struct.pack('>H',10101)+struct.pack('>i',1)+expected+bytes(1)))
 def test_xiuwei_is_own_actor_full_u64_sync(self):
  packet=build_xiuwei_sync(2**40+1)
  self.assertEqual(packet,struct.pack('>IIIQ',20,0xd39,0xd39,2**40+1))
  with self.assertRaises(ValueError):build_xiuwei_sync(-1)
 def test_own_requests_and_foreign_rejection(self):
  self.assertEqual(decode_request(0x4588,req(0x4588,bytes(4)),17),{'action':'info','value':0})
  raw=req(0x458c,struct.pack('>BBBBH',0,3,0,2,7))
  decoded=decode_request(0x458c,raw,17)
  self.assertEqual(decoded,dict(action='upgrade',type=0,channel=3,position=0,cost_bag=2,cost_position=7))
  with self.assertRaises(ValueError):decode_request(0x458c,raw,18)
 def test_info_complete_empty_and_node_fields(self):
  raw=build_info(dict(pages=['A'],nodes=[dict(channel=3,position=0,level=1)]))
  self.assertEqual(struct.unpack_from('>III',raw),(len(raw),0x4589,0x4589))
  body=raw[12:];self.assertEqual(body[:7],bytes(5)+bytes([0,1]))
  offset=7+4+2+4+16+160
  self.assertEqual(struct.unpack_from('>iiBi',body,offset),(0,0,0,1))
  self.assertEqual(body[offset+13:],bytes([3,0,1,0])+bytes(5))
 def test_response_preserves_request_fields_and_bounds(self):
  r=dict(type=0,channel=3,position=0,cost_bag=2,cost_position=7)
  raw=build_upgrade(r,error=0,node_id=123,point_left=4)
  self.assertEqual(struct.unpack('>iBBBBHiiiQ',raw[12:]),(0,0,3,0,2,7,123,4,0,0))
  with self.assertRaises(ValueError):build_info(dict(nodes=[dict(channel=640,position=0,level=1)]))
  with self.assertRaises(ValueError):build_info(dict(pages=['x'*36]))
 def test_batch_upgrade_codec(self):
  body=bytes([2])+struct.pack('>BBBBH',1,38,0,0,0)+struct.pack('>BBBBH',1,38,3,0,0)
  decoded=decode_request(0x4566,req(0x4566,body),17)
  self.assertEqual(decoded['action'],'batch_upgrade')
  self.assertEqual(decoded['type'],1)
  self.assertEqual(len(decoded['items']),2)
  self.assertEqual(decoded['items'][1],dict(action='upgrade',type=1,channel=38,position=3,cost_bag=0,cost_position=0))
  self.assertEqual(build_batch_upgrade(0),struct.pack('>IIIi',16,0x4567,0x4567,0))
  with self.assertRaises(ValueError):decode_request(0x4566,req(0x4566,bytes([2])+struct.pack('>BBBBH',1,38,0,0,0)+struct.pack('>BBBBH',0,3,0,0,0)),17)
if __name__=='__main__':unittest.main()

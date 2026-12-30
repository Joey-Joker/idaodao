from pathlib import Path
import copy,sys,unittest,struct
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_ui_compat_policy import *
from identity_ui_compat_clock import game_hour,read_world_clock
from identity_performance_atlas import catalog as atlas_catalog

class UiScopeTests(unittest.TestCase):
 def test_nine_original_scripts_only_with_owned_scope(self):
  for tid in(9554016,9554017,9554018,9554019,9554020,9554021,9554052,9554057,9554070):
   source=Catalog().row(tid)['use_condition'].encode()
   self.assertIsNone(medicine_source_replacement(tid,source,compiler_return=0x21080cd))
   self.assertEqual(medicine_source_replacement(tid,source,compiler_return=0x21080cd,verified_item_scope=True),b'return ActorCanAddVitality()')
 def test_other_caller_source_or_item_unchanged(self):
  source=Catalog().row(9554016)['use_condition'].encode()
  for tid,src,ra in((9554017,source,0x21080cd),(9554016,source+b' ',0x21080cd),(9554016,source,0x379d18a),(2002018,source,0x21080cd)):
   self.assertIsNone(medicine_source_replacement(tid,src,compiler_return=ra,verified_item_scope=True))
 def example(self,condition_type):
  rows=json.loads((HERE/'activity_resources_20261101_084232.json').read_text(encoding='utf-8'))['snapshot']['atlas_conditions']['rows']
  ids={r['id']for r in rows if r['condition_type']==condition_type}
  for a in atlas_catalog()['rows'].values():
   for c in a['conditions']:
    if c['id']in ids:return a,c,rows
  raise AssertionError('original scoped fixture missing')
 def decision(self,kind,**change):
  a,c,rows=self.example(kind);kw=dict(atlas_caller_return=0x2f08488,condition_caller_return=0x1e167da,current_map_id=a['map_id'],resource_pairs=[(r['id'],r['param'])for r in a['conditions']],condition_rows=rows);kw.update(change)
  return atlas_condition_override(a['atlas_id'],c['id'],c['param'],kind,**kw)
 def test_only_three_authorized_leaf_kinds(self):
  for kind in(14,54,56):self.assertIs(self.decision(kind),True)
  self.assertIsNone(self.decision(57))
 def test_nested_wrong_caller_and_map_and_modified_resources_close(self):
  for change in(dict(atlas_caller_return=0x2f0739e),dict(condition_caller_return=0x1f0c9a0),dict(current_map_id=1),dict(resource_pairs=[]),dict(condition_rows=[])):
   self.assertIsNone(self.decision(14,**change))

class WorldClockTests(unittest.TestCase):
 def snapshot(self,**values):
  result=dict(schema='original-atlas-world-clock-rpm-v1',read_only=True,period_minutes=20,duration_seconds=1200.0,segment_weights=[4]*20+[5]*4,server_offset_seconds=0);result.update(values);return result
 def test_native_cycle_starts_at_noon_and_is_not_wall_hour(self):
  self.assertEqual(game_hour(self.snapshot(),0),12.0)
  self.assertEqual(game_hour(self.snapshot(),60),13.25)
  self.assertEqual(game_hour(self.snapshot(),1200),12.0)
 def test_original_connection_offset_is_used(self):
  self.assertEqual(game_hour(self.snapshot(server_offset_seconds=60),0),game_hour(self.snapshot(),60))
 def test_asymmetric_weights_change_game_speed(self):
  self.assertNotEqual(game_hour(self.snapshot(segment_weights=[1]*23+[77]),60),game_hour(self.snapshot(),60))
 def test_snapshot_is_pure_and_unknown_clock_rejected(self):
  source=self.snapshot();before=copy.deepcopy(source);game_hour(source,60);self.assertEqual(source,before)
  for invalid in(self.snapshot(duration_seconds=0),self.snapshot(segment_weights=[4]*24),self.snapshot(read_only=False)):
   with self.assertRaises(ValueError):game_hour(invalid,60)
class WorldClockReaderTests(unittest.TestCase):
 def memory(self):
  world,network,clock,table,row,weights=range(0x20000000,0x20060000,0x10000);data={}
  def put(p,b):data[p]=b
  for p,q in((0x6ee5058,world),(0x67efa28,network),(0x67f06a8,clock),(world+0x838,table),(table+0x20,row)):put(p,struct.pack('<Q',q))
  header=bytearray(0x20);struct.pack_into('<i',header,4,20);struct.pack_into('<QQQ',header,8,weights,weights+96,weights+96)
  put(row,header);put(weights,struct.pack('<24i',*([4]*20+[5]*4)));put(clock+0x94,struct.pack('<f',1200));put(network+0xf8,struct.pack('<q',60))
  def rd(p,n):
   for begin,b in data.items():
    if begin<=p and p+n<=begin+len(b):return bytes(b[p-begin:p-begin+n])
   raise ValueError('unmapped fake read')
  return data,rd,world
 def test_exact_native_layout_and_host_epoch_mirror(self):
  data,rd,world=self.memory();out=read_world_clock(rd,0x400000)
  self.assertEqual(out['period_minutes'],20);self.assertEqual(out['server_offset_seconds'],60);self.assertEqual(game_hour(out,0),13.25)
  self.assertLess(out['bytes_read'],1024)
 def test_owner_swap_and_short_reads_rejected(self):
  data,original,world=self.memory();hits=0
  def changed(p,n):
   nonlocal hits
   if p==0x67f06a8:
    hits+=1
    if hits>1:return struct.pack('<Q',0x30000000)
   return original(p,n)
  with self.assertRaisesRegex(ValueError,'owners changed'):read_world_clock(changed,0x400000)
  with self.assertRaises(ValueError):read_world_clock(lambda p,n:b'',0x400000)
if __name__=='__main__':unittest.main()

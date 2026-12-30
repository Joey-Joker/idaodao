from pathlib import Path
import copy,sys,unittest,json,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_music as music
import identity_performance as performance
import identity_performance_protocol as wire
import test_identity_performance_adapter as old

class Tests(unittest.TestCase):
 def fixture(self,identity=1):
  ctx,_=old.FreePerformanceAdapterTests().context(identity)
  rows=performance.owned_music(ctx['core'],[])['rows'];sid=rows[0]['id']
  masks=music.prelude_masks(performance.original_song(sid))
  return ctx,rows,dict(action='music_prelude',count=len(masks),inputs=masks+bytes(16-len(masks)))
 def test_native_bitmask_enum_and_actual_qin_xiao_scores(self):
  for iid,sid in((1,6),(2,7)):
   ctx,rows,cmd=self.fixture(iid);q=music.quote_start(ctx,rows,cmd,100)
   self.assertEqual(int(q['song']['ID']),sid);self.assertFalse(q['buff_is_applied'])
   self.assertEqual(wire.decode_snapshot(q['packets'][1])['music_id'],sid)
   self.assertEqual(wire.decode_snapshot(q['packets'][0])['members'],[(iid,ctx['actor'])])
  self.assertEqual(music.prelude_masks(performance.original_song(13)),bytes((1,2,4)))
  self.assertEqual(music.prelude_masks(performance.original_song(6)),bytes((32,4,2,16,4)))
 def test_complete_ten_real_sessions_earns_original_auto_gate(self):
  ctx,rows,cmd=self.fixture()
  with self.assertRaisesRegex(ValueError,'proficiency gate'):music.quote_start(ctx,rows,dict(action='music_play',music_id=6),100)
  for i in range(10):
   q=music.quote_start(ctx,rows,cmd,100+i*11)
   self.assertEqual(q['row']['proficiency'],i*100)
   q2=music.quote_complete(ctx,q['rows_after'],q,110+i*11,10);rows=q2['rows_after']
  self.assertEqual(rows[0]['proficiency'],1000)
  self.assertEqual(music.quote_start(ctx,rows,dict(action='music_play',music_id=6),220)['song']['ID'],'6')
  q=music.quote_start(ctx,rows,cmd,220);done=music.quote_complete(ctx,q['rows_after'],q,230,10)
  self.assertEqual(done['proficiency_gain'],0)
 def test_unlearned_wrong_notes_and_wrong_instrument_rejected(self):
  ctx,rows,cmd=self.fixture()
  for sid in(7,1,999):
   with self.assertRaises(ValueError):music.quote_start(ctx,rows,dict(action='music_play',music_id=sid),100)
  bad=dict(cmd,inputs=b'\5'+cmd['inputs'][1:])
  with self.assertRaisesRegex(ValueError,'uniquely match'):music.quote_start(ctx,rows,bad,100)
  ctx['tool']=self.fixture(2)[0]['tool']
  with self.assertRaises(ValueError):music.quote_start(ctx,rows,cmd,100)
 def test_completion_scope_live_talent_tool_and_monotonic_gate(self):
  ctx,rows,cmd=self.fixture();q=music.quote_start(ctx,rows,cmd,100)
  for changed in(dict(ctx,dead=True),dict(ctx,scene='b'),dict(ctx,party_members=[ctx['actor'],123])):
   with self.assertRaises(ValueError):music.quote_complete(changed,q['rows_after'],q,110,10)
  for elapsed in(9.999,float('inf'),True,-1):
   with self.assertRaises(ValueError):music.quote_complete(ctx,q['rows_after'],q,110,elapsed)
  with self.assertRaises(ValueError):music.quote_complete(ctx,q['rows_after'],q,99,10)
  changed=copy.deepcopy(ctx);changed['core']['identities'][0]['talents']=[]
  with self.assertRaises(ValueError):music.quote_complete(changed,q['rows_after'],q,110,10)
 def test_progress_compare_and_swap_and_original_cooldown(self):
  ctx,rows,cmd=self.fixture();before=copy.deepcopy((ctx,rows,cmd));q=music.quote_start(ctx,rows,cmd,100)
  self.assertEqual((ctx,rows,cmd),before)
  changed=copy.deepcopy(q['rows_after']);changed[0]['proficiency']=100
  with self.assertRaisesRegex(ValueError,'changed while playing'):music.quote_complete(ctx,changed,q,110,10)
  rows[0]['next_play_time']=100
  with self.assertRaisesRegex(ValueError,'cooldown'):music.quote_start(ctx,rows,cmd,100)
  music.quote_start(ctx,rows,cmd,101)
 def test_only_count_prefix_in_fixed_scratch_array(self):
  ctx,rows,cmd=self.fixture();tail=16-cmd['count'];cmd['inputs']=cmd['inputs'][:cmd['count']]+bytes([255])*tail
  self.assertEqual(music.quote_start(ctx,rows,cmd,100)['duration_sec'],10)
 def test_original_registered_values_current_saved_native(self):
  sys.path.insert(0,str(Path(__file__).resolve().parents[1]));import current_listen_static as n
  self.assertEqual(n.rd(0x4b18b5c,5),bytes.fromhex('ba05000000'))
  self.assertEqual(n.rd(0x24c4d36,9),bytes.fromhex('ffc9b801000000d2e0'))
 def test_native_group_decoder_actual_packed_row(self):
  sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'mall'))
  from emulate_empty_actor import CPU,OUTPUT
  actor=0x10000034fa033;packet=wire.group_sync(actor,6,[(1,actor)])
  cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x39391b0),(0,22))
  self.assertEqual(cpu.read(OUTPUT,8),actor);self.assertEqual(cpu.read(OUTPUT+8,4),6)
  self.assertEqual(cpu.read(OUTPUT+12,1),1);self.assertEqual(cpu.read(OUTPUT+13,1),1)
  self.assertEqual(cpu.read(OUTPUT+14,8),actor)
  self.assertEqual(wire.decode_snapshot(wire.group_remove(actor)),{'group_id':actor})
 def test_original_learning_manifest_thirteen_not_seventeen_free_scores(self):
  root=Path(__file__).resolve().parents[2]
  manifest=json.loads((Path(__file__).with_name('music_learned_sources.json')).read_text(encoding='utf8'))
  self.assertEqual(len(manifest['permissions']),13)
  self.assertEqual(manifest['table_songs_without_proven_learning_source'],[13,14,15,16])
  self.assertEqual({r['song_id']for r in manifest['permissions']if r['identity_id']==1},{1,3,6,8,9,11})
  self.assertEqual({r['song_id']for r in manifest['permissions']if r['identity_id']==2},{2,4,5,7,10,12,17})
  for source in manifest['sources']:
   self.assertEqual(hashlib.sha256((root/source['file']).read_bytes()).hexdigest(),source['sha256'])
if __name__=='__main__':unittest.main()

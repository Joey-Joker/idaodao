"""Synthetic allocations only; no game, process, resource loader or network."""
from pathlib import Path
import json,struct,sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;sys.path[:0]=[str(HERE),str(HERE.parents[1])]
from test_gaibang_skill_condition_reader import Memory
from static.combat import basic_attack_motion_reader as p
import read_basic_attack_motion_resources as owned

def vec(raw,off,ptr,length):struct.pack_into('<QQQ',raw,off,ptr,ptr+length,ptr+length)

def fixture(batch='later_basic_motion'):
 m=Memory();base=0x10000000;world=0x20000000;sm=0x30000000;bm=0x30010000;sb=0x40000000;bb=0x41000000;count=65521
 m.put(base+0x6ae5058,struct.pack('<Q',world));m.put(world+0x190,struct.pack('<Q',sm));m.put(world+0x1a0,struct.pack('<Q',bm))
 m.put(sm+0x98,struct.pack('<QI',sb,count));m.put(bm+0xa0,struct.pack('<QI',bb,count))
 def rtti(va,index,name):
  vt=base+va-0x400000;col=base+0x6000000+index*0x100;td=base+0x6100000+index*0x100
  m.put(vt-8,struct.pack('<Q',col));m.put(col,struct.pack('<6I',1,0,0,td-base,0,col-base));m.put(td,b'\0'*16+name.encode()+b'\0')
  return vt
 movevt=rtti(0x537fa20,1,'.?AUstMoveBehavior@@');adjustvt=rtti(0x537f708,2,'.?AUstAdjustMoveBehavior@@')
 keyframe=batch in p.KEYFRAME_BATCHES
 unknownvt=rtti(0x537f840 if keyframe else 0x5382220,3,'.?AUstKeyEventBehavior@@'if keyframe else'.?AUstUnknownTransitionBehavior@@')
 buffvt=rtti(0x537f990,4,'.?AUstBuffBehavior@@')if batch==p.BUFF_BATCH else None
 refs=[]
 for i,(sid,bid)in enumerate(p.PAIRS[batch]):
  raw=bytearray(0x238);struct.pack_into('<I',raw,0,sid);struct.pack_into('<i',raw,0x78,7);struct.pack_into('<iif',raw,0x98,131180,i+1,1000.)
  struct.pack_into('<If',raw,0xc8,2,0.);struct.pack_into('<I',raw,0x1a0,bid);definition=m.allocate(raw)
  snode=m.allocate(struct.pack('<I4xQQ',sid,definition,0));head=sb+(sid%count)*8;m.put(head,struct.pack('<Q',snode))
  move=bytearray(24);struct.pack_into('<QHBBfff',move,0,movevt,1,1,0,0.,.2,82.25);mp=m.allocate(move)
  adjust=bytearray(24);struct.pack_into('<QHBBfff',adjust,0,adjustvt,2,1,0,.2,0.,-82.25);ap=m.allocate(adjust)
  up=m.allocate(struct.pack('<QHBBf',unknownvt,7,1,0,.375)if keyframe else struct.pack('<Q',unknownvt))
  # Old batches keep exact8B unknown objects; new batches prove exact16B KeyEvent.
  event_pointers=[mp,ap,up];descriptors=struct.pack('<BBHBBHBBH',3,0,1,80,0,1,49,0,1);buffptr=None
  if buffvt:
   buff=bytearray(28);struct.pack_into('<Q',buff,0,buffvt);struct.pack_into('<i',buff,0x14,1002+i);buff[0x18]=1
   buffptr=m.allocate(buff);event_pointers.append(buffptr);descriptors+=struct.pack('<BBH',2,0,1)
  ptrs=m.allocate(struct.pack('<'+'Q'*len(event_pointers),*event_pointers));desc=m.allocate(descriptors)
  member=m.allocate(struct.pack('<Q',mp));mg=bytearray(0x20);struct.pack_into('<If',mg,0,0,82.25);vec(mg,8,member,8);mg=m.allocate(mg)
  case=bytearray(0x58);vec(case,0x10,ptrs,len(event_pointers)*8);vec(case,0x28,desc,len(descriptors));vec(case,0x40,mg,0x20);cs=m.allocate(case)
  strike=bytearray(0x60);struct.pack_into('<fI',strike,0,2.,0);vec(strike,0x48,cs,0x58);st=m.allocate(strike)
  element=bytearray(0x68);struct.pack_into('<II',element,0,1,3);vec(element,8,st,0x60);el=m.allocate(element)
  behavior=bytearray(0x80);struct.pack_into('<I',behavior,0x20,bid);vec(behavior,0x60,el,0x68);bp=m.allocate(behavior)
  bn=m.allocate(struct.pack('<I4xQQ',bid,bp,0));bh=bb+(bid%count)*8;m.put(bh,struct.pack('<Q',bn))
  refs.append(dict(skill=definition,skill_node=snode,skill_head=head,behavior=bp,behavior_node=bn,behavior_head=bh,
   move=mp,adjust=ap,unknown=up,buff=buffptr,descriptor=desc,case=cs,mgroup=mg,member=member))
 return m,base,refs

class BasicMotionReaderTests(unittest.TestCase):
 def test_both_exact_batches_group_sn_param_and_signed_default_motion(self):
  for batch in p.BATCHES:
   m,base,refs=fixture(batch);before=dict(m.blocks);d=p.read_basic_motion(m.rd,base,batch)
   self.assertEqual(m.blocks,before);self.assertEqual(d['requested_skills'],[s for s,b in p.PAIRS[batch]])
   self.assertEqual(d['missing_skills'],[]);self.assertEqual(d['missing_behaviors'],[]);self.assertTrue(d['stable']);self.assertFalse(d['native_calls'])
   self.assertEqual(d['read_bytes'],sum(n for a,n in m.reads));self.assertLess(d['read_bytes'],65536)
   for i,r in enumerate(d['rows']):
    self.assertEqual(r['group']['sequence_number'],i+1);self.assertEqual(r['group']['parameter'],1000.)
    c=r['elements'][0]['groups'][0]['strikes'][0]['cases'][0];self.assertTrue(c['is_default'])
    self.assertEqual([e['type']for e in c['events']],[3,80,49,2]if batch==p.BUFF_BATCH else[3,80,49]);self.assertEqual(c['events'][0]['signed_length'],82.25)
    self.assertEqual(c['events'][1]['signed_length'],-82.25);self.assertEqual(c['movement_groups'][0]['members'],[hex(refs[i]['move'])])
    if batch in p.KEYFRAME_BATCHES:
     self.assertEqual(c['events'][2]['rtti']['rtti_name'],'.?AUstKeyEventBehavior@@');self.assertEqual(c['events'][2]['raw_size'],16)
     self.assertEqual(c['events'][2]['left_time'],.375);self.assertEqual(c['events'][2]['signature'],7)
     self.assertNotIn('duration',c['events'][2]);self.assertTrue(all(n in(8,16)for a,n in m.reads if a==refs[i]['unknown']))
    else:
     self.assertEqual(c['events'][2]['rtti']['rtti_name'],'.?AUstUnknownTransitionBehavior@@');self.assertEqual(c['events'][2]['raw_size'],8)
     self.assertTrue(all(n==8 for a,n in m.reads if a==refs[i]['unknown']))
 def test_exact_bucket_reads_only_and_explicit_missing_not_zero(self):
  m,base,refs=fixture();m.put(refs[-1]['behavior_head'],b'\0'*8);d=p.read_basic_motion(m.rd,base,p.BATCHES[0])
  self.assertEqual(d['missing_behaviors'],[p.PAIRS[p.BATCHES[0]][-1][1]])
  self.assertEqual(d['rows'][-1]['motion_status'],'UNKNOWN_CACHED_BEHAVIOR_MISSING')
  self.assertTrue(all(n==8 for a,n in m.reads if 0x41000000<=a<0x41000000+65521*8))
 def test_mutation_key_mapping_cycle_counts_and_typed_vtable_reject(self):
  for change in('mapping','cycle','counts','typed','nonfinite','rtti','mgroup'):
   m,base,refs=fixture();r=refs[0]
   if change=='mapping':raw=bytearray(m.blocks[r['skill']]);struct.pack_into('<I',raw,0x1a0,0);m.put(r['skill'],raw)
   elif change=='cycle':m.put(r['behavior_node'],struct.pack('<I4xQQ',1,r['behavior'],r['behavior_node']))
   elif change=='counts':m.put(r['descriptor'],struct.pack('<BBHBBHBBH',3,0,9,80,0,1,49,0,1))
   elif change=='typed':raw=bytearray(m.blocks[r['move']]);struct.pack_into('<Q',raw,0,struct.unpack('<Q',m.blocks[r['unknown']])[0]);m.put(r['move'],raw)
   elif change=='nonfinite':raw=bytearray(m.blocks[r['move']]);struct.pack_into('<f',raw,0x14,float('nan'));m.put(r['move'],raw)
   elif change=='rtti':m.put(base+0x6000100,struct.pack('<6I',0,0,0,0x6100100,0,0x6000100))
   else:raw=bytearray(m.blocks[r['mgroup']]);struct.pack_into('<Q',raw,16,1);m.put(r['mgroup'],raw)
   with self.subTest(change=change),self.assertRaises(ValueError):p.read_basic_motion(m.rd,base,p.BATCHES[0])
 def test_every_source_class_rechecked_including_rtti_and_movement_member(self):
  for key in('skill','behavior','move','unknown','descriptor','member'):
   m,base,refs=fixture();target=refs[0][key];visits=[0]
   def rd(a,n):
    raw=m.rd(a,n)
    if a==target:
     visits[0]+=1
     # Event vtable first8 then typedbody second; alter eventual recheck.
     if visits[0]==(3 if key=='move'else 2):return bytes([raw[0]^1])+raw[1:]
    return raw
   with self.subTest(key=key),self.assertRaises(ValueError):p.read_basic_motion(rd,base,p.BATCHES[0])
 def test_deadline_byte_short_read_and_arbitrary_ids_reject(self):
  m,base,refs=fixture()
  with patch.object(p,'READ_LIMIT',128),self.assertRaises(ValueError):p.read_basic_motion(m.rd,base,p.BATCHES[0])
  self.assertLessEqual(sum(n for a,n in m.reads),128)
  with self.assertRaises(ValueError):p.read_basic_motion(lambda a,n:b'',base,p.BATCHES[0])
  with self.assertRaises(ValueError):p.read_basic_motion(m.rd,base,'arbitrary')
  now=[0]
  def clock():now[0]+=.2;return now[0]
  with self.assertRaises(ValueError):p.read_basic_motion(m.rd,base,p.BATCHES[0],max_seconds=.1,clock=clock)
 def test_owned_capture_real_17_plus3_guards_and_aggregate_budget(self):
  m,base,refs=fixture();proof=json.loads((HERE/'gaibang_skill_lookup_native.json').read_text());bp=json.loads((HERE/'gaibang_behavior_lookup_native.json').read_text())
  for row in proof['guards']+bp['guards']:m.put(base+int(row['va'],16)-0x400000,bytes.fromhex(row['expected_hex']))
  rd=owned.BoundedRead(m.rd);d=owned.capture(rd,base,proof,bp,proof['original_exe_sha256'],p.BATCHES[0])
  self.assertEqual(len(d['native_lookup_code_guards']),17);self.assertEqual(len(d['native_behavior_code_guards']),3)
  self.assertEqual(rd.bytes_read,d['resources']['read_bytes']+2*(108+20));self.assertLess(rd.bytes_read,1048576)
  first=proof['guards'][0];m.put(base+int(first['va'],16)-0x400000,b'\0'*first['size'])
  with self.assertRaises(ValueError):owned.capture(owned.BoundedRead(m.rd),base,proof,bp,proof['original_exe_sha256'],p.BATCHES[0])
 def test_fixed_output_paths_reject_traversal_and_unknown_batch(self):
  out,error=owned.output_paths('a'*32,p.BATCHES[0]);self.assertEqual(out.parent,HERE);self.assertIn(p.BATCHES[0],out.name)
  for token,batch in(('../x',p.BATCHES[0]),('a'*32,'any')):
   with self.assertRaises(ValueError):owned.output_paths(token,batch)
 def test_new_fixed_batches_exact_keyevent16_and_seven_extra_layout_guards(self):
  self.assertEqual(p.PAIRS['shaolin_basic_damage_sources'],((11001101,11001101),(11001201,11001201),(11001301,11001301)))
  self.assertEqual(p.PAIRS['gaibang_keyframes'],((13118101,131181),(13118201,131182),(13118301,131183)))
  proof=json.loads((HERE/'gaibang_skill_lookup_native.json').read_text());bp=json.loads((HERE/'gaibang_behavior_lookup_native.json').read_text())
  for batch in p.KEYFRAME_BATCHES:
   m,base,refs=fixture(batch)
   for row in proof['guards']+bp['guards']:m.put(base+int(row['va'],16)-0x400000,bytes.fromhex(row['expected_hex']))
   for va,raw in owned.KEY_GUARDS:m.put(base+va-0x400000,bytes.fromhex(raw))
   rd=owned.BoundedRead(m.rd);d=owned.capture(rd,base,proof,bp,proof['original_exe_sha256'],batch)
   self.assertEqual(len(d['native_keyevent_layout_guards']),7)
   self.assertEqual(rd.bytes_read,d['resources']['read_bytes']+2*(108+20+sum(len(raw)//2 for va,raw in owned.KEY_GUARDS)))
   va,raw=owned.KEY_GUARDS[0];m.put(base+va-0x400000,b'\0'*(len(raw)//2))
   with self.assertRaises(ValueError):owned.capture(owned.BoundedRead(m.rd),base,proof,bp,proof['original_exe_sha256'],batch)
 def test_new_keyevent_wrong_rtti_vtable_and_nonfinite_time_reject(self):
  for change in('vtable','time'):
   m,base,refs=fixture('gaibang_keyframes');at=refs[0]['unknown'];raw=bytearray(m.blocks[at])
   if change=='vtable':struct.pack_into('<Q',raw,0,struct.unpack_from('<Q',m.blocks[refs[0]['move']])[0])
   else:struct.pack_into('<f',raw,12,float('nan'))
   m.put(at,raw)
   with self.subTest(change=change),self.assertRaises(ValueError):p.read_basic_motion(m.rd,base,'gaibang_keyframes')
 def test_shaolin_buff_only_fixed_batch_reads_exact28_signed_id_no_guessed_timing(self):
  self.assertEqual(p.PAIRS[p.BUFF_BATCH],((11001101,11001101),(11001201,11001201),(11001301,11001301)))
  m,base,refs=fixture(p.BUFF_BATCH);raw=bytearray(m.blocks[refs[0]['buff']]);struct.pack_into('<i',raw,0x14,-17);m.put(refs[0]['buff'],raw)
  d=p.read_basic_motion(m.rd,base,p.BUFF_BATCH)
  for i,r in enumerate(d['rows']):
   event=r['elements'][0]['groups'][0]['strikes'][0]['cases'][0]['events'][-1]
   self.assertEqual(event['raw_size'],28);self.assertEqual(event['type'],2);self.assertEqual(event['typed_buff_id'],-17 if i==0 else 1002+i)
   self.assertEqual(event['penetration'],1);self.assertNotIn('duration',event);self.assertNotIn('left_time',event)
   self.assertTrue(all(n in(8,28)for a,n in m.reads if a==refs[i]['buff']))
 def test_owned_buff_batch_six_exact_layout_guards_and_original_virtual_getter(self):
  m,base,refs=fixture(p.BUFF_BATCH)
  proof=json.loads((HERE/'gaibang_skill_lookup_native.json').read_text());bp=json.loads((HERE/'gaibang_behavior_lookup_native.json').read_text())
  buff=json.loads((HERE/'shaolin_buff_behavior_layout_20261102.json').read_text())
  for row in proof['guards']+bp['guards']:m.put(base+int(row['va'],16)-0x400000,bytes.fromhex(row['expected_hex']))
  for row in buff['guards'].values():m.put(base+int(row['va'],16)-0x400000,bytes.fromhex(row['hex']))
  m.put(base+0x537f990-0x400000+8,struct.pack('<Q',base+0x84f680-0x400000))
  rd=owned.BoundedRead(m.rd);d=owned.capture(rd,base,proof,bp,proof['original_exe_sha256'],p.BUFF_BATCH)
  self.assertEqual(len(d['native_buff_layout_guards']),6);self.assertEqual(d['native_keyevent_layout_guards'],[])
  self.assertEqual(rd.bytes_read,d['resources']['read_bytes']+2*(108+20+sum(r['bytes']for r in buff['guards'].values())+8))
  m.put(base+0x537f990-0x400000+8,b'\0'*8)
  with self.assertRaises(ValueError):owned.capture(owned.BoundedRead(m.rd),base,proof,bp,proof['original_exe_sha256'],p.BUFF_BATCH)
 def test_buff_typed_mismatch_and_body_mutation_reject(self):
  for change in('vtable','mutation'):
   m,base,refs=fixture(p.BUFF_BATCH);at=refs[0]['buff']
   if change=='vtable':
    raw=bytearray(m.blocks[at]);struct.pack_into('<Q',raw,0,struct.unpack_from('<Q',m.blocks[refs[0]['move']])[0]);m.put(at,raw)
   visits=[0]
   def rd(a,n):
    raw=m.rd(a,n)
    if change=='mutation'and a==at and n==28:
     visits[0]+=1
     if visits[0]==2:return raw[:20]+bytes([raw[20]^1])+raw[21:]
    return raw
   with self.subTest(change=change),self.assertRaises(ValueError):p.read_basic_motion(rd,base,p.BUFF_BATCH)

if __name__=='__main__':unittest.main()

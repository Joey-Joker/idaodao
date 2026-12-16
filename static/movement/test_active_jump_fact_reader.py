"""Only synthetic fixed659 memory; no real process or gameplay operations."""
from pathlib import Path
import copy,json,struct,sys,tempfile,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(Path(__file__).parent)]
import active_jump_fact_reader as r
import read_active_jump_facts as w
from static.combat.test_gaibang_skill_condition_reader import Memory


def fixture(ids=(11007,11010,11012),*,other_hash_node=False):
    m=Memory();base=0x10000000;world=0x20000000;player=0x28000000;maps=0x30000000;table=0x31000000;buckets=0x40000000;cache=0x50000000;active=0x60000000
    request=r.load_request();m.put(base+0x6EE5058-0x400000,struct.pack('<Q',world));m.put(world+0x130,struct.pack('<Q',player))
    m.put(player,struct.pack('<Q',base+0x54AEE18-0x400000));m.put(player+0x508,struct.pack('<Q',r.ACTOR))
    m.put(base+0x64396A0-0x400000+8,struct.pack('<Q',maps));m.put(maps+8,struct.pack('<Q',table));m.put(table+0x10,struct.pack('<QI',buckets,65521))
    node=m.allocate(struct.pack('<QQQ',r.ACTOR,cache,0));head=node
    if other_hash_node:head=m.allocate(struct.pack('<QQQ',r.ACTOR+1,0x700000001000,node))
    m.put(buckets+65521*8,struct.pack('<Q',0));m.put(buckets+r.ACTOR%65521*8,struct.pack('<Q',head))
    m.put(cache+0x3B8,struct.pack('<QQ',active if ids else 0,active+len(ids)*0xB0 if ids else 0))
    for i,sid in enumerate(ids):
        raw=bytearray(0x18);struct.pack_into('<IQI',raw,0,sid,r.ACTOR,0x700+i);raw[0x10]=i%2
        struct.pack_into('<I',raw,0x11,0xABC000+i);struct.pack_into('<H',raw,0x15,i+1);m.put(active+i*0xB0,raw)
    proof=json.loads(w.owner.PROOF.read_bytes())
    for g in proof['guards']:m.put(base+int(g['va'],16)-0x400000,bytes.fromhex(g['expected_hex']))
    for g in request['guards']:m.put(base+int(g['va'],16)-0x400000,bytes.fromhex(g['bytes']))
    return m,base,player,cache,active,buckets,head,proof


class ActiveFactsTests(unittest.TestCase):
    def test_fixed659_active_headers_only_exact_fields_pending_unknown_and_timestamps(self):
        m,base,player,cache,active,buckets,head,proof=fixture(other_hash_node=True);before=copy.deepcopy(m.blocks)
        d=r.read_active_jump_facts(m.rd,base,'first_jump',clock=lambda:10.,wall=lambda:1700000000.)
        self.assertTrue(d['capture_complete']);self.assertTrue(d['active_absence_known']);self.assertFalse(d['pending_examined']);self.assertFalse(d['pending_state_known'])
        self.assertEqual(d['present_ids'],[11010,11012]);self.assertEqual(d['absent_ids'],[11013,19050]);self.assertEqual(d['active_headers_scanned'],3)
        self.assertEqual([(v['buff'],v['source'],v['instance'],v['stack'],v['forever_raw'],v['expiry_raw'])for v in d['rows']],
            [(11010,r.ACTOR,0x701,2,1,0xABC001),(11012,r.ACTOR,0x702,3,0,0xABC002)])
        self.assertTrue(all(v['group']is None and not v['group_read']for v in d['rows']));self.assertEqual(m.blocks,before)
        self.assertEqual(d['observation']['wall_start'],1700000000.);self.assertEqual(d['observation']['monotonic_start'],10.)
        self.assertFalse(any(p==cache+0x3A0 for p,n in m.reads));self.assertFalse(any(p==0x700000001000 for p,n in m.reads))
        self.assertEqual([(p,n)for p,n in m.reads if active<=p<active+3*0xB0],[(active+i*0xB0,24)for i in range(3)]*2)
        self.assertNotIn('11007',json.dumps(d['rows']));self.assertLess(d['bytes_read'],4096)

    def test_empty_active_vector_is_known_absence_but_missing_cache_is_unknown(self):
        m,base,player,cache,active,buckets,head,proof=fixture(ids=())
        d=r.read_active_jump_facts(m.rd,base,'after_land');self.assertTrue(d['active_absence_known']);self.assertEqual(d['absent_ids'],list(r.BUFF_IDS));self.assertEqual(d['unknown_ids'],[])
        m.put(buckets+r.ACTOR%65521*8,bytes(8));d=r.read_active_jump_facts(m.rd,base,'pre_jump')
        self.assertFalse(d['capture_complete']);self.assertFalse(d['active_absence_known']);self.assertEqual(d['absent_ids'],[]);self.assertEqual(d['unknown_ids'],list(r.BUFF_IDS))

    def test128_headers_are_bounded_complete_and_duplicate_instances_retained(self):
        m,base,player,cache,active,buckets,head,proof=fixture(ids=(11010,)*128)
        d=r.read_active_jump_facts(m.rd,base,'second_jump');self.assertEqual(len(d['rows']),128);self.assertTrue(d['active_absence_known'])
        self.assertLess(d['bytes_read'],128*1024)
        m.put(cache+0x3B8,struct.pack('<QQ',active,active+129*0xB0))
        with self.assertRaisesRegex(ValueError,'128'):r.read_active_jump_facts(m.rd,base,'first_jump')

    def test_actor_code_vector_header_and_hash_node_changes_fail_closed(self):
        for mode in('actor','vector','header','hash'):
            m,base,player,cache,active,buckets,head,proof=fixture();hits={}
            chosen=(player+0x508,8)if mode=='actor'else(cache+0x3B8,16)if mode=='vector'else(active,24)if mode=='header'else(head,24)
            def changed(p,n):
                raw=m.rd(p,n);hits[p,n]=hits.get((p,n),0)+1
                return bytes([raw[0]^1])+raw[1:]if(p,n)==chosen and hits[p,n]>1 else raw
            with self.subTest(mode=mode),self.assertRaisesRegex(ValueError,'changed'):r.read_active_jump_facts(changed,base,'pre_jump')
        m,base,player,cache,active,buckets,head,proof=fixture();m.put(player+0x508,struct.pack('<Q',r.ACTOR+1))
        with self.assertRaisesRegex(ValueError,'659'):r.read_active_jump_facts(m.rd,base,'pre_jump')
        request=r.load_request();m.put(base+int(request['guards'][0]['va'],16)-0x400000,b'\0'*request['guards'][0]['size'])
        with self.assertRaisesRegex(ValueError,'code changed'):r.read_active_jump_facts(m.rd,base,'pre_jump')

    def test_chain_cycle_short_deadline_and128k_outer_budget(self):
        m,base,player,cache,active,buckets,head,proof=fixture();m.put(head,struct.pack('<QQQ',1,0x700000001000,head))
        with self.assertRaisesRegex(ValueError,'cycle'):r.read_active_jump_facts(m.rd,base,'pre_jump')
        with self.assertRaisesRegex(ValueError,'Partial'):r.read_active_jump_facts(lambda *a:b'',base,'pre_jump')
        ticks=[0]
        def clock():ticks[0]+=1;return ticks[0]
        with self.assertRaises(ValueError):r.read_active_jump_facts(m.rd,base,'pre_jump',clock=clock)
        rd=w.BoundedRead(lambda p,n:b'\0'*n,clock=lambda:0);rd(0x10000,128*1024)
        with self.assertRaisesRegex(ValueError,'128KiB'):rd(0x10000,1)

    def test_wrapper_guarded_capture_and_closed_exclusive_phase_cli(self):
        m,base,player,cache,active,buckets,head,proof=fixture();rd=w.BoundedRead(m.rd,clock=lambda:0)
        d=w.capture(rd,base,proof,proof['original_exe_sha256'],'pre_jump')['conditions'];self.assertTrue(d['capture_complete'])
        token='7'*32
        for option in('--actor','--pid','--address','--ids','--output','--execute'):
            with self.assertRaises(SystemExit),patch('sys.stderr'):w.main(['--session',token,'--phase','pre_jump',option,'1'])
        with self.assertRaises(SystemExit),patch('sys.stderr'):w.main(['--session',token,'--phase','made_up'])
        with tempfile.TemporaryDirectory()as folder,patch.object(w,'CORE',Path(folder)),patch.object(w,'run',return_value={'read_only':True})as run:
            (Path(folder)/'static/movement').mkdir(parents=True);w.main(['--session',token,'--phase','pre_jump']);self.assertEqual(run.call_count,1)
            with self.assertRaises(FileExistsError):w.main(['--session',token,'--phase','pre_jump'])
            self.assertEqual(run.call_count,1)
        with tempfile.TemporaryDirectory()as folder,patch.object(w,'CORE',Path(folder)),patch.object(w,'run',side_effect=OSError('synthetic')):
            (Path(folder)/'static/movement').mkdir(parents=True)
            with self.assertRaises(OSError):w.main(['--session',token,'--phase','first_jump'])
            self.assertTrue(w.output_paths(token,'first_jump')[1].exists())
            with self.assertRaises(FileExistsError):w.main(['--session',token,'--phase','first_jump'])


if __name__=='__main__':unittest.main()

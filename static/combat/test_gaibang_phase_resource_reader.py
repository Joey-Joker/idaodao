"""Detached synthetic memory only. Contains no process/Portal/live accesses."""
from pathlib import Path
import copy,json,struct,sys,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE.parents[1]))
from test_gaibang_skill_condition_reader import fixture as condition_fixture
from static.combat import gaibang_phase_resource_reader as p


def put_vector(raw,off,begin,size):struct.pack_into('<QQQ',raw,off,begin,begin+size,begin+size)

def fixture():
    m,base,defs,expression=condition_fixture();world=0x20000000;manager=0x90000000;bucket=0x90010000;count=65521
    m.put(world+0x1a0,struct.pack('<Q',manager));m.put(manager+0xa0,struct.pack('<QI',bucket,count))
    for i,sid in enumerate(p.SKILL_IDS):
        s=bytearray(16)
        if i==0:s[:8]=b'return 1'
        if i==1:struct.pack_into('<Q',s,0,m.text('never_execute_this()'));struct.pack_into('<I',s,12,0x80000000)
        m.put(defs[sid]+0x21c,struct.pack('<I',i%3)+s)
    resources={};events=[]
    for i,bid in enumerate(p.BEHAVIOR_IDS):
        event=bytearray(20);struct.pack_into('<Q',event,0,0x5380140);struct.pack_into('<H',event,8,7)
        event[10]=1;struct.pack_into('<ff',event,12,.25,1.+i*.125);animation=m.allocate(event)
        unknown=m.allocate(struct.pack('<Q',0x77777777)) # exactly8B;20B would be an overread
        pointers=m.allocate(struct.pack('<QQ',animation,unknown));desc=m.allocate(struct.pack('<BBHBBH',0,0,1,49,0,1))
        case=bytearray(0x58);case[4:7]=b'\1\1\1';put_vector(case,0x10,pointers,16);put_vector(case,0x28,desc,8);case=m.allocate(case)
        strike=bytearray(0x60);struct.pack_into('<fI',strike,0,1.5,0);put_vector(strike,0x48,case,0x58);strike=m.allocate(strike)
        element=bytearray(0x68);struct.pack_into('<II',element,0,1,0);put_vector(element,8,strike,0x60);element=m.allocate(element)
        raw=bytearray(0x80);struct.pack_into('<Q',raw,0,0x539ea20);struct.pack_into('<I',raw,0x20,bid);put_vector(raw,0x60,element,0x68);definition=m.allocate(raw)
        node=0x91000000+i*0x100;m.put(node,struct.pack('<I4xQQ',bid,definition,0));m.put(bucket+(bid%count)*8,struct.pack('<Q',node))
        resources[bid]=dict(definition=definition,node=node,case=case,desc=desc,strike=strike,element=element,head=bucket+(bid%count)*8)
        events.append(dict(animation=animation,unknown=unknown))
    return m,base,defs,resources,events


class GaibangPhaseReaderTests(unittest.TestCase):
    def test_retained_complete_raw_synthetic_fixture_replays_without_game_resources(self):
        raw=json.loads((HERE/'gaibang_phase_synthetic_fixture.json').read_text(encoding='utf8'))
        self.assertTrue(raw['synthetic_only']);self.assertTrue(raw['not_an_original_game_capture'])
        blocks={int(r['address'],16):bytes.fromhex(r['raw_hex'])for r in raw['memory_blocks']}
        def rd(address,size):
            for p,data in blocks.items():
                if p<=address and address+size<=p+len(data):return data[address-p:address-p+size]
            raise ValueError('Read exceeded retained synthetic allocation')
        result=p.read_gaibang_phases(rd,int(raw['base'],16))
        self.assertEqual(result,raw['expected_snapshot'])

    def test_fixed_six_behaviors_eleven_tails_original_selection_needs_and_timing(self):
        m,base,defs,resources,events=fixture();before=dict(m.blocks)
        with patch('builtins.eval',side_effect=AssertionError('never evaluate client source')):
            d=p.read_gaibang_phases(m.rd,base)
        self.assertEqual(before,m.blocks);self.assertTrue(d['stable']);self.assertFalse(d['truncated'])
        self.assertEqual(d['requested_behaviors'],list(p.BEHAVIOR_IDS));self.assertEqual(d['missing_behaviors'],[])
        self.assertEqual(d['requested_skills'],list(p.SKILL_IDS));self.assertEqual(len(d['skill_tails']),11)
        self.assertEqual(d['skill_tails'][0]['client_lua']['value'],'return 1')
        self.assertEqual(d['skill_tails'][1]['client_lua']['value'],'never_execute_this()')
        self.assertEqual(d['skill_tails'][1]['client_lua']['storage'],'indirect')
        self.assertEqual(d['skill_tails'][1]['client_lua_stage'],1)
        self.assertEqual(d['skill_tails'][0]['functions']['NeedsStatusFunc']['frames'][0]['conditions'][0]['operation_name'],'MatchRes')
        self.assertIn('selection',d['skill_tails'][0]);self.assertFalse(d['client_lua_evaluated'])
        self.assertEqual(d['summary'],dict(events=12,type0_animations=6,unknown_events=6))
        animation=d['behaviors']['rows'][0]['elements'][0]['groups'][0]['strikes'][0]['compact_cases'][0]['events'][0]
        self.assertEqual(animation['left_time'],.25);self.assertEqual(animation['time'],1.)
        self.assertEqual(animation['signature'],7);self.assertEqual(animation['enabled'],1)
        self.assertEqual(d['read_bytes'],sum(n for _,n in m.reads));self.assertLess(d['read_bytes'],96*1024)

    def test_unknown_type49_has_only_vtable_no_guessed20byte_header_or_timing(self):
        m,base,defs,resources,events=fixture();d=p.read_gaibang_phases(m.rd,base)
        for r,e in zip(d['behaviors']['rows'],events):
            unknown=r['elements'][0]['groups'][0]['strikes'][0]['compact_cases'][0]['events'][1]
            self.assertEqual(unknown['raw_size'],8);self.assertEqual(unknown['type'],49)
            self.assertNotIn('time',unknown);self.assertNotIn('left_time',unknown);self.assertNotIn('enabled',unknown)
            self.assertTrue(all(n==8 for address,n in m.reads if address==e['unknown']))

    def test_exact_large_behavior_hash_reads_six_heads_not_whole_table(self):
        m,base,defs,resources,events=fixture();d=p.read_gaibang_phases(m.rd,base)
        reads=[(a,n)for a,n in m.reads if 0x90010000<=a<0x90010000+65521*8]
        self.assertEqual(len(reads),12);self.assertTrue(all(n==8 for _,n in reads))
        self.assertEqual(d['behaviors']['scanned_nodes'],6)
        self.assertEqual({x['bucket_index']for x in d['behaviors']['lookup']},{i%65521 for i in p.BEHAVIOR_IDS})

    def test_missing_cached_behavior_is_explicit_without_resource_load(self):
        m,base,defs,resources,events=fixture();m.put(resources[p.BEHAVIOR_IDS[-1]]['head'],b'\0'*8)
        d=p.read_gaibang_phases(m.rd,base)
        self.assertEqual(d['missing_behaviors'],[p.BEHAVIOR_IDS[-1]]);self.assertEqual(len(d['behaviors']['rows']),5)

    def test_bad_vectors_counts_cycles_nonfinite_and_wrong_needs_vtable_reject(self):
        for change in ('vector','descriptor','cycle','time','needs'):
            m,base,defs,resources,events=fixture();r=resources[p.BEHAVIOR_IDS[0]]
            if change=='vector':
                raw=bytearray(m.blocks[r['definition']]);struct.pack_into('<Q',raw,0x68,1);m.put(r['definition'],raw)
            elif change=='descriptor':m.put(r['desc'],struct.pack('<BBHBBH',0,0,5,49,0,1))
            elif change=='cycle':m.put(r['node'],struct.pack('<I4xQQ',1,r['definition'],r['node']))
            elif change=='time':
                raw=bytearray(m.blocks[events[0]['animation']]);struct.pack_into('<f',raw,12,float('nan'));m.put(events[0]['animation'],raw)
            else:
                expression=struct.unpack_from('<Q',m.blocks[defs[p.SKILL_IDS[0]]],0x118)[0]
                raw=bytearray(m.blocks[expression]);struct.pack_into('<Q',raw,0,1);m.put(expression,raw)
            with self.subTest(change=change),self.assertRaises(ValueError):p.read_gaibang_phases(m.rd,base)

    def test_metadata_tail_and_unknown_event_mutation_after_first_read_reject(self):
        for address_kind in ('tail','event','behavior'):
            m,base,defs,resources,events=fixture()
            address=defs[p.SKILL_IDS[0]]+0x21c if address_kind=='tail' else events[0]['unknown'] if address_kind=='event' else resources[p.BEHAVIOR_IDS[0]]['definition']
            visits=[0]
            def changed(a,n):
                raw=m.rd(a,n)
                if a==address:
                    visits[0]+=1
                    if visits[0]==2:return bytes([raw[0]^1])+raw[1:]
                return raw
            with self.subTest(kind=address_kind),self.assertRaises(ValueError):p.read_gaibang_phases(changed,base)

    def test_hard_byte_deadline_and_short_reads_fail_without_further_access(self):
        m,base,defs,resources,events=fixture()
        with patch.object(p,'READ_LIMIT',128):
            with self.assertRaises(ValueError):p.read_gaibang_phases(m.rd,base)
        self.assertLessEqual(sum(n for _,n in m.reads),128)
        now=[0]
        def clock():now[0]+=.2;return now[0]
        with self.assertRaises(ValueError):p.read_gaibang_phases(m.rd,base,max_seconds=.1,clock=clock)
        with self.assertRaises(ValueError):p.read_gaibang_phases(lambda a,n:b'',base)


if __name__=='__main__':unittest.main()

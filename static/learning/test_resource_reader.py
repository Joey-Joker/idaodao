"""Synthetic owned-resource capture tests: no process access or saved roles."""
from pathlib import Path
import copy,json,struct,sys,tempfile,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import read_learning_skill_resources as wrapper
from read_tiger_tail_skill_conditions import BoundedRead
from static.learning.resource_reader import FIXED_IDS,validate_request,read_learning_resources
from static.combat.test_gaibang_skill_condition_reader import Memory


def fixture():
    m=Memory();base=0x10000000;world=0x20000000;manager=0x30000000;table=0x31000000;buckets=0x40000000;count=65521
    m.put(base+0x6ae5058,struct.pack('<Q',world));m.put(world+0x190,struct.pack('<Q',manager));m.put(world+0x1a8,struct.pack('<Q',table))
    m.put(manager+0x98,struct.pack('<QI',buckets,count));defs={};nodes={}
    for index,sid in enumerate(FIXED_IDS):
        raw=bytearray(0x238);struct.pack_into('<III',raw,0,sid,0,sid);raw[0x28]=1;raw[0x46]=1
        struct.pack_into('<I',raw,0x1a0,11061);struct.pack_into('<I',raw,0x230,2000010)
        defs[sid]=m.allocate(raw);node=m.allocate(struct.pack('<I4xQQ',sid,defs[sid],0));nodes[sid]=node
        m.put(buckets+(sid%count)*8,struct.pack('<Q',node))
    ui=bytearray(256);struct.pack_into('<I',ui,0,FIXED_IDS[0]);ui[8:14]='测试'.encode()
    vector=m.allocate(ui);m.put(table+0x78,struct.pack('<QQ',vector,vector+256))
    proof=json.loads((CORE/'static/combat/gaibang_skill_lookup_native.json').read_text())
    for guard in proof['guards']:m.put(base+int(guard['va'],16)-0x400000,bytes.fromhex(guard['expected_hex']))
    request=json.loads(wrapper.REQUEST.read_text())
    return m,base,defs,nodes,proof,request


class ResourceReaderTests(unittest.TestCase):
    def test_exact_fixed45_buckets_codeguards_and_no_mainplayer_required(self):
        m,base,defs,nodes,proof,request=fixture();before=dict(m.blocks);rd=BoundedRead(m.rd,clock=lambda:0)
        out=wrapper.capture(rd,base,proof,proof['original_exe_sha256'],request);data=out['resources']
        self.assertEqual(m.blocks,before);self.assertEqual(data['missing'],[]);self.assertEqual(data['requested'],list(FIXED_IDS))
        self.assertEqual([r['id']for r in data['rows']],list(FIXED_IDS));self.assertEqual(data['ui'][0]['name'],'测试')
        self.assertEqual(data['rows'][0]['learning_fields']['category_id'],2000010);self.assertEqual(len(out['native_lookup_code_guards']),17)
        self.assertLess(rd.bytes_read,128*1024);self.assertEqual(rd.bytes_read,sum(n for _,n in m.reads))
        bucket_reads=[(p,n)for p,n in m.reads if 0x40000000<=p<0x40000000+65521*8]
        self.assertEqual(len(bucket_reads),90);self.assertTrue(all(n==8 for _,n in bucket_reads))
        self.assertNotIn((0x20000000+0x130,8),m.reads)

    def test_request_cannot_extend_ids_sources_or_hashes(self):
        m,base,defs,nodes,proof,request=fixture()
        for transform in(lambda r:r['skill_ids'].append(123),lambda r:r['sources'].reverse(),lambda r:r['sources'][0].update(sha256='0'*64)):
            changed=copy.deepcopy(request);transform(changed)
            with self.assertRaises(ValueError):validate_request(changed)

    def test_cycles_bad_vector_and_native_guard_reject(self):
        m,base,defs,nodes,proof,request=fixture();sid=FIXED_IDS[0];node=nodes[sid]
        m.put(node,struct.pack('<I4xQQ',1,defs[sid],node))
        with self.assertRaisesRegex(ValueError,'cycle'):read_learning_resources(m.rd,base,request)
        m,base,defs,nodes,proof,request=fixture();raw=bytearray(m.blocks[defs[sid]]);struct.pack_into('<QQQ',raw,0x80,0x70000,0x70005,0x70005);m.put(defs[sid],raw)
        with self.assertRaisesRegex(ValueError,'vector'):read_learning_resources(m.rd,base,request)
        m,base,defs,nodes,proof,request=fixture();guard=proof['guards'][0];m.put(base+int(guard['va'],16)-0x400000,b'X'*guard['size'])
        with self.assertRaisesRegex(ValueError,'code guard'):wrapper.capture(m.rd,base,proof,proof['original_exe_sha256'],request)

    def test_each_immutable_definition_node_client_and_context_change_fails(self):
        for which in('definition','node','client','context'):
            with self.subTest(which=which):
                m,base,defs,nodes,proof,request=fixture();sid=FIXED_IDS[0]
                target={'definition':defs[sid],'node':nodes[sid],'client':struct.unpack('<Q',m.blocks[0x31000000+0x78][:8])[0],'context':base+0x6ae5058}[which]
                reads=[0]
                def changing(p,n):
                    raw=m.rd(p,n)
                    if p==target:
                        reads[0]+=1
                        if reads[0]>=2:return bytes([raw[0]^1])+raw[1:]
                    return raw
                with self.assertRaises(ValueError):read_learning_resources(changing,base,request)

    def test_budget_deadline_partial_and_final_record_changes_fail_closed(self):
        m,base,defs,nodes,proof,request=fixture()
        rd=BoundedRead(lambda p,n:b'')
        with self.assertRaisesRegex(ValueError,'Partial'):read_learning_resources(rd,base,request)
        ticks=[0]
        def clock():ticks[0]+=1;return ticks[0]*.5
        with self.assertRaisesRegex(ValueError,'deadline|10second'):read_learning_resources(BoundedRead(m.rd,clock=clock),base,request)
        rd=BoundedRead(lambda p,n:b'\0'*n,clock=lambda:0)
        with self.assertRaises(ValueError):rd(0x10000,1024*1024+1)
        record=dict(state='running',token='a'*32,owner={'pid':1},game={'pid':2},root='x',game_sha256='y')
        wrapper.verify_record_unchanged(record,copy.deepcopy(record))
        for key in('state','token','owner','game','root','game_sha256'):
            changed=copy.deepcopy(record);changed[key]=None
            with self.assertRaises(ValueError):wrapper.verify_record_unchanged(record,changed)

    def test_only_session_cli_and_exclusive_output_or_error(self):
        for option in('--pid','--ids','--address','--execute','--output','--wait'):
            with self.assertRaises(SystemExit),patch('sys.stderr'):wrapper.main(['--session','a'*32,option,'1'])
        for token in('../x','A'*32,'a'*31):
            with self.assertRaises(ValueError):wrapper.output_paths(token)
        with tempfile.TemporaryDirectory()as folder,patch.object(wrapper,'HERE',Path(folder)),patch.object(wrapper,'run',return_value={'read_only':True})as run:
            (Path(folder)/'static/learning').mkdir(parents=True)
            wrapper.main(['--session','a'*32]);out,error=wrapper.output_paths('a'*32);saved=out.read_bytes()
            with self.assertRaises(FileExistsError):wrapper.main(['--session','a'*32])
            self.assertEqual(run.call_count,1);self.assertEqual(out.read_bytes(),saved);self.assertFalse(error.exists())
            run.side_effect=OSError('synthetic')
            with self.assertRaises(OSError):wrapper.main(['--session','b'*32])
            out,error=wrapper.output_paths('b'*32);self.assertFalse(out.exists());self.assertTrue(error.exists())
            with self.assertRaises(FileExistsError):wrapper.main(['--session','b'*32])


if __name__=='__main__':unittest.main()

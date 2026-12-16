"""Fixed joint supplied-memory/owned-wrapper tests; no process operations."""
from pathlib import Path
import copy,json,struct,sys,tempfile,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import read_joint_skill_conditions as wrapper
from static.learning import joint_condition_reader as reader
from static.learning.audit_joint_conditions import normalize
from read_tiger_tail_skill_conditions import BoundedRead
from static.combat.test_gaibang_skill_condition_reader import Memory
from static.learning.historical_reader_fixture import joint_manifest,REAL_JOINT_LOAD


def fixture():
    manifest=reader.load_manifest();m=Memory();base=0x10000000;world=0x20000000;manager=0x30000000;table=0x31000000;buckets=0x40000000;count=65521
    m.put(base+0x6ae5058,struct.pack('<Q',world));m.put(world+0x190,struct.pack('<Q',manager));m.put(world+0x1a8,struct.pack('<Q',table));m.put(manager+0x98,struct.pack('<QI',buckets,count))
    ui=m.allocate(bytes(256));m.put(table+0x78,struct.pack('<QQ',ui,ui+256));heads={};defs={};nodes={}
    for sid_s,expected in manifest['definitions'].items():
        sid=int(sid_s);raw=bytearray(0x238);struct.pack_into('<III',raw,0,sid,0,expected['group_at8']);raw[0x28]=expected['rank_byte'];struct.pack_into('<I',raw,0x1a0,expected['behavior_id'])
        child=expected['declared_children']
        if child:
            vector=m.allocate(struct.pack('<'+str(len(child))+'i',*child));struct.pack_into('<QQQ',raw,0x80,vector,vector+4*len(child),vector+4*len(child))
        defs[sid]=m.allocate(raw);index=sid%count;node=m.allocate(struct.pack('<I4xQQ',sid,defs[sid],heads.get(index,0)));nodes[sid]=node;heads[index]=node
    for index,node in heads.items():m.put(buckets+index*8,struct.pack('<Q',node))
    args=m.allocate(b''.join(struct.pack('<QQ',1,m.text(v))for v in('EventSource','EventTarget','123','5000')))
    cell=bytearray(0x28);struct.pack_into('<Q',cell,0,m.text('AddBuff'));struct.pack_into('<QQQ',cell,0x10,args,args+64,args+64);cells=m.allocate(cell)
    frame=bytearray(0x30);struct.pack_into('<QQQ',frame,0x18,cells,cells+0x28,cells+0x28);frames=m.allocate(frame)
    expr=bytearray(0x68);struct.pack_into('<Q',expr,0,base+0x556fbf8-0x400000);struct.pack_into('<QQQ',expr,0x50,frames,frames+0x30,frames+0x30);expression=m.allocate(expr)
    raw=bytearray(m.blocks[defs[2104001]])
    for offset in reader.FUNCTION_OFFSETS.values():struct.pack_into('<Q',raw,offset,expression)
    source=m.text('qs.SyntheticOnlyNeverEvaluate()');struct.pack_into('<I',raw,0x21c,2);struct.pack_into('<Q',raw,0x220,source);struct.pack_into('<I',raw,0x22c,0x80000000);m.put(defs[2104001],raw)
    proof=json.loads(wrapper.PROOF.read_text())
    for guard in proof['guards']:m.put(base+int(guard['va'],16)-0x400000,bytes.fromhex(guard['expected_hex']))
    return m,base,defs,nodes,proof,manifest,expression,cells,source,ui


class JointTests(unittest.TestCase):
    def setUp(self):
        self.lease=patch.object(reader,'load_manifest',side_effect=joint_manifest);self.lease.start();self.addCleanup(self.lease.stop)
    def test_production_historical_lease_rejects_current_changed_fusion_source(self):
        with self.assertRaisesRegex(ValueError,'Joint source changed:static/learning/fusion_catalog.json'):REAL_JOINT_LOAD()
    def test_normalization_keeps_original_atoms_and_requires_same_owned_context(self):
        m,base,defs,nodes,proof,manifest,*_=fixture();docs=[]
        for batch in reader.BATCHES:
            result=wrapper.capture(BoundedRead(m.rd,clock=lambda:0),base,proof,proof['original_exe_sha256'],manifest,batch)
            docs.append(dict(schema='owned-joint-static-skill-conditions-v1',read_only=True,batch=batch,capture_complete=True,method='ReadProcessMemory',
                process_writes=False,native_calls=False,role_store_read=False,bytes_read=123456,rpm_elapsed_seconds=.1,
                session='a'*32,game={'pid':2,'created':3},owner={'pid':1,'created':2},module_base=hex(base),exe_sha256=proof['original_exe_sha256'],
                sources=wrapper.source_hashes(manifest),**result))
        out=normalize(docs,manifest);self.assertEqual(len(out['rows']),83);self.assertEqual(out['summary']['operation_names']['AddBuff'],8)
        self.assertFalse(out['client_lua_evaluated']);self.assertTrue(out['no_process_operations'])
        for key in('game','native_before','capture_complete','process_writes'):
            bad=copy.deepcopy(docs);bad[1][key]=None
            with self.assertRaises(ValueError):normalize(bad,manifest)
        bad=copy.deepcopy(docs);bad[0]['conditions']['rows'][0]['words'][0]+=1
        with self.assertRaises(ValueError):normalize(bad,manifest)

    def test_fixed_two_batches_83original_ids_and_all8slots_plus_tail_no_ui_scan(self):
        m,base,defs,nodes,proof,manifest,expression,cells,source,ui=fixture();before=dict(m.blocks)
        for batch in reader.BATCHES:
            m.reads=[];rd=BoundedRead(m.rd,clock=lambda:0);out=wrapper.capture(rd,base,proof,proof['original_exe_sha256'],manifest,batch)
            data=out['conditions'];expected=next(b['skill_ids']for b in manifest['batches']if b['name']==batch)
            self.assertEqual(data['requested'],expected);self.assertEqual(len(data['rows']),len(expected));self.assertFalse(data['missing']);self.assertFalse(data['expression_errors'])
            self.assertEqual(m.blocks,before);self.assertLess(rd.bytes_read,256*1024);self.assertNotIn((ui,4),m.reads);self.assertNotIn((world:=0x20000000+0x130,8),m.reads)
            for row in data['rows']:self.assertEqual(set(row['functions']),set(reader.FUNCTION_OFFSETS));self.assertEqual(row['raw_size'],0x238)
            if batch=='learning':
                row=next(r for r in data['rows']if r['id']==2104001);self.assertEqual(row['client_lua_stage'],2);self.assertFalse(row['client_lua_evaluated'])
                self.assertEqual(row['client_lua']['value'],'qs.SyntheticOnlyNeverEvaluate()')
                for f in row['functions'].values():self.assertEqual(f['frames'][0]['operations'][0]['operation_name'],'AddBuff')

    def test_cell_and_client_source_mutation_bad_vtable_and_membership_reject(self):
        for which in('cell','source','vtable','membership'):
            with self.subTest(which=which):
                m,base,defs,nodes,proof,manifest,expression,cells,source,ui=fixture()
                if which=='vtable':raw=bytearray(m.blocks[expression]);struct.pack_into('<Q',raw,0,0);m.put(expression,raw)
                if which=='membership':raw=bytearray(m.blocks[defs[1101000]]);struct.pack_into('<I',raw,8,1);m.put(defs[1101000],raw)
                target=cells if which=='cell'else source;hits=[0]
                def rd(p,n):
                    raw=m.rd(p,n)
                    if which in('cell','source')and p==target:
                        hits[0]+=1
                        if hits[0]>=2:return bytes([raw[0]^1])+raw[1:]
                    return raw
                with self.assertRaises(ValueError):reader.read_joint_conditions(rd,base,'learning')

    def test_unknown_batches_fixed_manifest_hash_and_hard_budget_fail_closed(self):
        for batch in('all','../x',list(reader.BATCHES),None):
            with self.assertRaises(ValueError):reader.read_joint_conditions(lambda *a:b'',0x10000000,batch)
        m,base,defs,nodes,proof,manifest,*_=fixture()
        with tempfile.TemporaryDirectory()as folder,patch.object(reader,'HERE',Path(folder)):
            (Path(folder)/'joint_condition_manifest.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'SHA'):reader.load_manifest()
        count=[0]
        def clock():count[0]+=1;return count[0]
        with self.assertRaises(ValueError):reader.read_joint_conditions(BoundedRead(m.rd,clock=clock),base,'learning')
        with self.assertRaisesRegex(ValueError,'short|Partial'):reader.read_joint_conditions(lambda p,n:b'',base,'learning')

    def test_fixed_cli_exclusive_success_error_and_batch_isolation(self):
        for option in('--ids','--pid','--address','--output','--execute'):
            with self.assertRaises(SystemExit),patch('sys.stderr'):wrapper.main(['--session','a'*32,'--batch','learning',option,'1'])
        with tempfile.TemporaryDirectory()as folder,patch.object(wrapper,'HERE',Path(folder)),patch.object(wrapper,'run',return_value={'read_only':True})as run:
            (Path(folder)/'static/learning').mkdir(parents=True)
            wrapper.main(['--session','a'*32,'--batch','learning']);wrapper.main(['--session','a'*32,'--batch','fusion_motion'])
            self.assertEqual(run.call_count,2)
            with self.assertRaises(FileExistsError):wrapper.main(['--session','a'*32,'--batch','learning'])
            run.side_effect=ValueError('synthetic guard')
            with self.assertRaises(ValueError):wrapper.main(['--session','b'*32,'--batch','learning'])
            with self.assertRaises(FileExistsError):wrapper.main(['--session','b'*32,'--batch','learning'])


if __name__=='__main__':unittest.main()

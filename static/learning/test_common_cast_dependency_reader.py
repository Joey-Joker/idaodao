"""Fixed source recovery boundaries with supplied synthetic bytes only."""
from pathlib import Path
import copy,json,struct,sys,tempfile,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
import read_common_cast_dependencies as wrapper
from static.learning import common_cast_dependency_reader as reader
from static.combat.test_gaibang_skill_condition_reader import Memory
from read_tiger_tail_skill_conditions import BoundedRead
from static.learning.historical_reader_fixture import common_request,REAL_COMMON_LOAD


def fixture():
    request,source=reader.load_request();ctx=source['native_before'];base=int(source['module_base'],16);m=Memory();defs={};nodes={};heads={};count=ctx['bucket_count'];bucket=ctx['buckets']
    m.put(base+0x6ae5058,struct.pack('<Q',ctx['world']));m.put(ctx['world']+0x190,struct.pack('<Q',ctx['manager']));m.put(ctx['world']+0x1a8,struct.pack('<Q',ctx['client_table']))
    m.put(ctx['manager']+0x98,struct.pack('<QI',bucket,count));m.put(ctx['client_table']+0x78,struct.pack('<QQ',ctx['client_begin'],ctx['client_end']))
    def add(sid,children=()):
        raw=bytearray(0x238);struct.pack_into('<III',raw,0,sid,0,sid);raw[0x28]=1;struct.pack_into('<I',raw,0x1a0,123)
        if children:
            p=m.allocate(struct.pack('<'+str(len(children))+'i',*children));struct.pack_into('<QQQ',raw,0x80,p,p+4*len(children),p+4*len(children))
        defs[sid]=m.allocate(raw);idx=sid%count;node=m.allocate(struct.pack('<I4xQQ',sid,defs[sid],heads.get(idx,0)));nodes[sid]=node;heads[idx]=node;m.put(bucket+idx*8,struct.pack('<Q',node))
    for sid in reader.ROOTS:add(sid)
    proof=json.loads(wrapper.PROOF.read_text())
    for row in proof['guards']:m.put(base+int(row['va'],16)-0x400000,bytes.fromhex(row['expected_hex']))
    return m,base,defs,nodes,request,source,proof,add


def cast_expression(m,base,target):
    values=('EventSource','EventSource',str(target),'0','0');args=m.allocate(b''.join(struct.pack('<QQ',1,m.text(s))for s in values))
    cell=bytearray(0x28);struct.pack_into('<Q',cell,0,m.text('CastSkill'));struct.pack_into('<QQQ',cell,0x10,args,args+80,args+80);at=m.allocate(cell)
    fr=bytearray(0x30);struct.pack_into('<QQQ',fr,0x18,at,at+0x28,at+0x28);f=m.allocate(fr)
    raw=bytearray(0x68);struct.pack_into('<Q',raw,0,base+0x556fbf8-0x400000);struct.pack_into('<QQQ',raw,0x50,f,f+0x30,f+0x30)
    return m.allocate(raw),at


class DependencyTests(unittest.TestCase):
    def setUp(self):
        for module in(reader,wrapper):
            lease=patch.object(module,'load_request',side_effect=common_request);lease.start();self.addCleanup(lease.stop)
    def test_production_historical_lease_rejects_current_changed_fusion_source(self):
        with self.assertRaisesRegex(ValueError,'Frozen common source producer changed:static/learning/fusion_catalog.json'):REAL_COMMON_LOAD()
    def test_fixed18_source_producer_and_two_parts_all8slots_no_ui_or_player(self):
        m,base,defs,nodes,request,source,proof,add=fixture();before=dict(m.blocks)
        for part,number in zip(reader.PARTS,(4,14)):
            m.reads=[];rd=BoundedRead(m.rd,clock=lambda:0);out=wrapper.capture(rd,base,proof,proof['original_exe_sha256'],request,part)
            d=out['conditions'];self.assertEqual(len(d['rows']),number);self.assertEqual(d['missing'],[]);self.assertTrue(d['stable']);self.assertFalse(d['client_lua_evaluated'])
            self.assertEqual(m.blocks,before);self.assertLess(rd.bytes_read,128*1024)
            self.assertNotIn((source['native_before']['world']+0x130,8),m.reads);self.assertNotIn((source['native_before']['client_begin'],4),m.reads)
            for row in d['rows']:self.assertEqual(set(row['functions']),set(reader.FUNCTION_OFFSETS));self.assertEqual(row['raw_size'],0x238)

    def test_only_declared_child_and_exact_castskill_literal_close_graph(self):
        m,base,defs,nodes,request,source,proof,add=fixture();add(12345678,[12345679]);add(12345679)
        expression,cell=cast_expression(m,base,12345678);raw=bytearray(m.blocks[defs[61038]]);struct.pack_into('<Q',raw,0x190,expression);m.put(defs[61038],raw)
        d=reader.read_common_casts(m.rd,base,'server');self.assertEqual(len(d['rows']),6)
        self.assertTrue({12345678,12345679}<=set(d['requested']));self.assertEqual({e['kind']for e in d['edges']},{'CastSkill:LogicFunc','declared_child'})
        m,base,defs,nodes,request,source,proof,add=fixture();expression,cell=cast_expression(m,base,'NotALiteral');raw=bytearray(m.blocks[defs[61038]]);struct.pack_into('<Q',raw,0x190,expression);m.put(defs[61038],raw)
        d=reader.read_common_casts(m.rd,base,'server');self.assertEqual(len(d['rows']),4);self.assertEqual(len(d['unresolved_symbolic_targets']),1)

    def test_reuses_known61_only_after_exact_native_raw_recheck(self):
        m,base,defs,nodes,request,source,proof,add=fixture();old=source['conditions']['rows'][0];m.put(int(old['definition'],16),bytes.fromhex(old['raw_hex']));add(61038,[old['id']])
        d=reader.read_common_casts(m.rd,base,'server');self.assertEqual(d['source_reused_ids'],[old['id']]);self.assertEqual(len(d['rows']),4)
        p=int(old['definition'],16);raw=bytearray(m.blocks[p]);raw[0]^=1;m.put(p,raw)
        with self.assertRaisesRegex(ValueError,'source-reused'):reader.read_common_casts(m.rd,base,'server')

    def test_depth128_missing_cycle_and_immutable_mutation_are_not_success(self):
        m,base,defs,nodes,request,source,proof,add=fixture()
        for i in range(10):add(4000000+i,[4000001+i]if i<9 else[])
        add(61038,[4000000])
        with self.assertRaisesRegex(ValueError,'depth8'):reader.read_common_casts(m.rd,base,'server')
        m,base,defs,nodes,request,source,proof,add=fixture();add(61038,list(range(5000000,5000130)))
        with self.assertRaisesRegex(ValueError,'128'):reader.read_common_casts(m.rd,base,'server')
        m,base,defs,nodes,request,source,proof,add=fixture();node=nodes[61038];m.put(node,struct.pack('<I4xQQ',1,defs[61038],node))
        with self.assertRaisesRegex(ValueError,'cycle'):reader.read_common_casts(m.rd,base,'server')
        m,base,defs,nodes,request,source,proof,add=fixture();m.put(source['native_before']['buckets']+(61038%source['native_before']['bucket_count'])*8,bytes(8))
        d=reader.read_common_casts(m.rd,base,'server');self.assertIn(61038,d['missing'])
        m,base,defs,nodes,request,source,proof,add=fixture();hits=[0]
        def changed(p,n):
            raw=m.rd(p,n)
            if p==defs[61038]:
                hits[0]+=1
                if hits[0]>=2:return bytes([raw[0]^1])+raw[1:]
            return raw
        with self.assertRaisesRegex(ValueError,'Immutable'):reader.read_common_casts(changed,base,'server')

    def test_wrong_session_context_module_budget_deadline_and_cli_closed(self):
        for token in('a'*32,'../x',True):
            with self.assertRaises(ValueError):wrapper.run(token)
        for part in('all',None,[]):
            with self.assertRaises(ValueError):reader.read_common_casts(lambda *a:b'',0x400000,part)
        m,base,defs,nodes,request,source,proof,add=fixture()
        with self.assertRaises(ValueError):wrapper.capture(m.rd,base+0x1000,proof,proof['original_exe_sha256'],request,'server')
        with self.assertRaisesRegex(ValueError,'Partial'):reader.read_common_casts(lambda *a:b'',base,'server')
        tick=[0]
        def clock():tick[0]+=1;return tick[0]
        with self.assertRaises(ValueError):reader.read_common_casts(m.rd,base,'server',clock=clock)
        for option in('--part','--ids','--pid','--address','--output','--execute'):
            with self.assertRaises(SystemExit),patch('sys.stderr'):wrapper.main(['--session',reader.SOURCE_SESSION,option,'1'])

    def test_both_part_outputs_exclusive_and_failure_retains_prior_success(self):
        with tempfile.TemporaryDirectory()as folder,patch.object(wrapper,'HERE',Path(folder)),patch.object(wrapper,'run_part',return_value={'read_only':True})as run:
            (Path(folder)/'static/learning').mkdir(parents=True);wrapper.main(['--session',reader.SOURCE_SESSION]);self.assertEqual(run.call_count,2)
            with self.assertRaises(FileExistsError):wrapper.main(['--session',reader.SOURCE_SESSION])
        with tempfile.TemporaryDirectory()as folder,patch.object(wrapper,'HERE',Path(folder)),patch.object(wrapper,'run_part',side_effect=[{'read_only':True},OSError('synthetic')]):
            (Path(folder)/'static/learning').mkdir(parents=True)
            with self.assertRaises(OSError):wrapper.main(['--session',reader.SOURCE_SESSION])
            self.assertTrue(wrapper.output_paths(reader.SOURCE_SESSION,'server')[0].exists());self.assertTrue(wrapper.output_paths(reader.SOURCE_SESSION,'client_prediction')[1].exists())


if __name__=='__main__':unittest.main()

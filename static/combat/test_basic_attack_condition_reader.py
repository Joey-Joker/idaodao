"""Synthetic supplied-memory tests only; never opens or operates a game."""
from pathlib import Path
import copy,json,struct,sys,tempfile,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE))
from static.combat import basic_attack_condition_reader as reader
from static.combat.test_gaibang_skill_condition_reader import Memory
from read_tiger_tail_skill_conditions import BoundedRead
import read_basic_attack_conditions as wrapper

def fixture():
    manifest=reader.load_manifest();m=Memory();base=0x10000000;world=0x20000000;manager=0x30000000;table=0x31000000;buckets=0x40000000;count=65521
    m.put(base+0x6ae5058,struct.pack('<Q',world));m.put(world+0x190,struct.pack('<Q',manager));m.put(world+0x1a8,struct.pack('<Q',table))
    m.put(manager+0x98,struct.pack('<QI',buckets,count));m.put(table+0x78,struct.pack('<QQ',0x60000000,0x60000100))
    args=[('EventSource',1),('ID',1),('171110',0),('Stack',1),('1',0),('Source',1),('All',1),('>=',1),('0',0),('True',1)]
    atoms=[m.text(text)for text,_ in args]
    payload=m.allocate(b''.join(struct.pack('<QQ',flag,p)for p,(_,flag)in zip(atoms,args)))
    cell=bytearray(0x28);struct.pack_into('<Q',cell,0,m.text('IsHaveBuff'));struct.pack_into('<QQQ',cell,0x10,payload,payload+160,payload+160);conditions=m.allocate(cell)
    op=bytearray(0x28);struct.pack_into('<Q',op,0,m.text('highlight'));operations=m.allocate(op)
    frames=m.allocate(struct.pack('<6Q',conditions,conditions+0x28,conditions+0x28,operations,operations+0x28,operations+0x28))
    expr=bytearray(0x68);struct.pack_into('<Q',expr,0,base+0x556fbf8-0x400000);struct.pack_into('<QQQ',expr,0x50,frames,frames+0x30,frames+0x30);expression=m.allocate(expr)
    definitions={};nodes={};heads={}
    for sid,meta in manifest['definitions'].items():
        sid=int(sid);raw=bytearray(0x238);struct.pack_into('<III',raw,0,sid,0,meta['group_at8']);raw[0x28]=meta['rank_byte']
        struct.pack_into('<I',raw,0x1a0,meta['behavior_id']);struct.pack_into('<I',raw,0x78,meta['cast_group_type'])
        children=meta['declared_children']
        if children:
            p=m.allocate(struct.pack('<'+str(len(children))+'i',*children));struct.pack_into('<QQQ',raw,0x80,p,p+len(children)*4,p+len(children)*4)
        struct.pack_into('<Q',raw,0x188,expression)
        p=m.allocate(raw);definitions[sid]=p;index=sid%count;node=m.allocate(struct.pack('<I4xQQ',sid,p,heads.get(index,0)));heads[index]=node;nodes[sid]=node
    for index,node in heads.items():m.put(buckets+index*8,struct.pack('<Q',node))
    proof=json.loads((CORE/'static/combat/gaibang_skill_lookup_native.json').read_bytes())
    for guard in proof['guards']:m.put(base+int(guard['va'],16)-0x400000,bytes.fromhex(guard['expected_hex']))
    return m,base,definitions,nodes,proof,manifest,expression,conditions,atoms[0]

class BasicReaderTests(unittest.TestCase):
    def test_both_exact_batches_all_slots_full_typed_arguments_and_no_player_reads(self):
        m,base,defs,nodes,proof,manifest,*_=fixture();before=dict(m.blocks)
        for batch in reader.BATCHES:
            m.reads=[];rd=BoundedRead(m.rd,clock=lambda:0)
            out=wrapper.capture(rd,base,proof,proof['original_exe_sha256'],manifest,batch)
            data=out['conditions'];expected=next(b['skill_ids']for b in manifest['batches']if b['name']==batch)
            self.assertEqual(data['requested'],expected);self.assertEqual(len(data['rows']),len(expected));self.assertTrue(data['stable'])
            self.assertFalse(data['missing']);self.assertFalse(data['expression_errors']);self.assertEqual(m.blocks,before)
            self.assertLess(rd.bytes_read,256*1024);self.assertNotIn((0x20000000+0x130,8),m.reads)
            for row in data['rows']:
                self.assertEqual(row['raw_size'],0x238);self.assertEqual(set(row['functions']),set(reader.FUNCTION_OFFSETS))
                self.assertTrue(row['functions']['LogicFunc']['null']);self.assertFalse(row['functions']['PreCastFunc']['null'])
                args=row['functions']['PreCastFunc']['frames'][0]['conditions'][0]['arguments']
                self.assertEqual(len(args),10);self.assertEqual([a['value']for a in args],['EventSource','ID','171110','Stack','1','Source','All','>=','0','True'])
                self.assertFalse(row['client_lua_evaluated'])

    def test_wrong_rank_behavior_cast_type_logic_pointer_or_children_fail_closed(self):
        for field in('rank','behavior','type','logic','children'):
            with self.subTest(field=field):
                m,base,defs,*_=fixture();p=defs[18101001];raw=bytearray(m.blocks[p])
                if field=='rank':raw[0x28]+=1
                if field=='behavior':struct.pack_into('<I',raw,0x1a0,999)
                if field=='type':struct.pack_into('<I',raw,0x78,999)
                if field=='logic':struct.pack_into('<Q',raw,0x190,0x12345678)
                if field=='children':struct.pack_into('<QQQ',raw,0x80,0,0,0)
                m.put(p,raw)
                with self.assertRaises(ValueError):reader.read_basic_conditions(m.rd,base,'legacy_basics')

    def test_missing_definition_is_reported_and_wrapper_rejects_partial_capture(self):
        m,base,defs,nodes,proof,manifest,*_=fixture()
        m.put(0x40000000+(17100001%65521)*8,struct.pack('<Q',0))
        data=reader.read_basic_conditions(m.rd,base,'wudu_precast')
        self.assertEqual(data['missing'],[17100001]);self.assertEqual(data['rows'],[])
        with self.assertRaisesRegex(ValueError,'17100001'):
            wrapper.capture(BoundedRead(m.rd,clock=lambda:0),base,proof,proof['original_exe_sha256'],manifest,'wudu_precast')

    def test_full_row_tail_cell_and_source_atom_rechecked(self):
        for which in('tail','cell','atom'):
            with self.subTest(which=which):
                m,base,defs,nodes,proof,manifest,expression,cell,atom=fixture();target=defs[18101001]if which=='tail'else cell if which=='cell'else atom;hits=[0]
                def rd(p,n):
                    raw=m.rd(p,n)
                    if p==target:
                        hits[0]+=1
                        if hits[0]>=2:
                            raw=bytearray(raw);raw[-1 if which=='tail'else 0]^=1;raw=bytes(raw)
                    return raw
                with self.assertRaises(ValueError):reader.read_basic_conditions(rd,base,'legacy_basics')

    def test_bad_expression_vtable_code_guard_and_scope_change_reject(self):
        m,base,defs,nodes,proof,manifest,expression,*_=fixture();raw=bytearray(m.blocks[expression]);struct.pack_into('<Q',raw,0,0);m.put(expression,raw)
        with self.assertRaises(ValueError):reader.read_basic_conditions(m.rd,base,'legacy_basics')
        m,base,defs,nodes,proof,manifest,*_=fixture();guard=proof['guards'][0];m.put(base+int(guard['va'],16)-0x400000,bytes(guard['size']))
        with self.assertRaises(ValueError):wrapper.capture(BoundedRead(m.rd,clock=lambda:0),base,proof,proof['original_exe_sha256'],manifest,'legacy_basics')
        m,base,defs,nodes,proof,manifest,*_=fixture();target=base+0x6ae5058;hits=[0]
        def changed(p,n):
            raw=m.rd(p,n)
            if p==target:
                hits[0]+=1
                if hits[0]>=2:return struct.pack('<Q',0)
            return raw
        with self.assertRaises(ValueError):wrapper.capture(BoundedRead(changed,clock=lambda:0),base,proof,proof['original_exe_sha256'],manifest,'legacy_basics')

    def test_fixed_batch_manifest_hash_byte_time_and_short_read_bounds(self):
        for batch in('all','../x','learning',None,[] ):
            with self.assertRaises(ValueError):reader.read_basic_conditions(lambda *a:b'',0x10000000,batch)
        with tempfile.TemporaryDirectory()as folder,patch.object(reader,'HERE',Path(folder)):
            (Path(folder)/'basic_attack_condition_manifest.json').write_text('{}')
            with self.assertRaises(ValueError):reader.load_manifest()
        m,base,*_=fixture();ticks=[0]
        def clock():ticks[0]+=1;return ticks[0]
        with self.assertRaises(ValueError):reader.read_basic_conditions(BoundedRead(m.rd,clock=clock),base,'legacy_basics')
        with self.assertRaises(ValueError):reader.read_basic_conditions(lambda p,n:b'',base,'legacy_basics')
        with self.assertRaises(ValueError):BoundedRead(m.rd,clock=lambda:0)(0x10000,1024*1024+1)

    def test_cli_fixed_only_exclusive_outputs_error_and_claim(self):
        for option in('--ids','--pid','--address','--output','--execute'):
            with self.assertRaises(SystemExit),patch('sys.stderr'):wrapper.main(['--session','a'*32,'--batch','legacy_basics',option,'1'])
        with tempfile.TemporaryDirectory()as folder,patch.object(wrapper,'HERE',Path(folder)),patch.object(wrapper,'run',return_value={'read_only':True})as run:
            (Path(folder)/'static/combat').mkdir(parents=True)
            wrapper.main(['--session','a'*32,'--batch','legacy_basics']);wrapper.main(['--session','a'*32,'--batch','wudu_precast'])
            self.assertEqual(run.call_count,2)
            with self.assertRaises(FileExistsError):wrapper.main(['--session','a'*32,'--batch','legacy_basics'])
            run.side_effect=ValueError('synthetic guard')
            with self.assertRaises(ValueError):wrapper.main(['--session','b'*32,'--batch','legacy_basics'])
            with self.assertRaises(FileExistsError):wrapper.main(['--session','b'*32,'--batch','legacy_basics'])
            claim=Path(folder)/'static/combat'/('c'*32+'_basic_legacy_basics.claim.json');claim.write_text('{}')
            with self.assertRaises(FileExistsError):wrapper.main(['--session','c'*32,'--batch','legacy_basics'])

    def test_process_record_changes_cannot_be_accepted(self):
        record=dict(state='running',token='a'*32,owner={'pid':1},game={'pid':2},root='synthetic',game_sha256='b'*64)
        wrapper.verify_record_unchanged(record,copy.deepcopy(record))
        for key in('state','token','owner','game','root','game_sha256'):
            bad=copy.deepcopy(record);bad[key]=None
            with self.assertRaises(ValueError):wrapper.verify_record_unchanged(record,bad)

if __name__=='__main__':unittest.main()

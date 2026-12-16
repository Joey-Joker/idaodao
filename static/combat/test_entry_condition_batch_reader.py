"""Synthetic fixed-manifest source joins and bounded reads;no game access."""
from pathlib import Path
import hashlib,json,struct,sys,tempfile,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent;sys.path[:0]=[str(HERE),str(HERE.parents[1])]
from test_gaibang_skill_condition_reader import Memory
from static.combat import entry_condition_batch_reader as p


def fixture(batch='batch1',*,unknown_expression=False):
    manifest=p.load_manifest();selected=next(b for b in manifest['batches']if b['name']==batch)
    m=Memory();base=0x10000000;world=0x20000000;manager=0x30000000;bucket=0x40000000;count=131071
    m.put(base+0x6ae5058,struct.pack('<Q',world));m.put(world+0x190,struct.pack('<Q',manager));m.put(manager+0x98,struct.pack('<QI',bucket,count))
    args=m.allocate(b''.join(struct.pack('<QQ',flag,m.text(value))for flag,value in [(1,'EventSource'),(1,'Add'),(1,'XP'),(0,'500')]))
    cell=bytearray(0x28);struct.pack_into('<Q',cell,0,m.text('cost'));struct.pack_into('<QQQ',cell,0x10,args,args+64,args+64);cell=m.allocate(cell)
    frame=bytearray(0x30);struct.pack_into('<QQQ',frame,0x18,cell,cell+0x28,cell+0x28);frame=m.allocate(frame)
    expr=bytearray(0x68);struct.pack_into('<Q',expr,0,1 if unknown_expression else base+0x556fbf8-0x400000);struct.pack_into('<QQQ',expr,0x50,frame,frame+0x30,frame+0x30);expr=m.allocate(expr)
    defs={};nodes={};buckets={}
    for i,sid in enumerate(selected['skill_ids']):
        original=manifest['definitions'][str(sid)];raw=bytearray(0x1a4)
        struct.pack_into('<III',raw,0,sid,0,original['group_at8']);raw[0x28]=original['rank_byte'];struct.pack_into('<I',raw,0x1a0,original['behavior_id'])
        children=original['declared_children']
        if children:
            childraw=struct.pack('<'+str(len(children))+'i',*children);subs=m.allocate(childraw);struct.pack_into('<QQQ',raw,0x80,subs,subs+len(childraw),subs+len(childraw))
        if i==0:struct.pack_into('<Q',raw,0xf8,expr)
        defs[sid]=m.allocate(raw);nodes[sid]=0x50000000+i*0x100
        index=sid%count;buckets.setdefault(index,[]).append(sid)
    for index,ids in buckets.items():
        m.put(bucket+index*8,struct.pack('<Q',nodes[ids[0]]))
        for i,sid in enumerate(ids):m.put(nodes[sid],struct.pack('<I4xQQ',sid,defs[sid],nodes[ids[i+1]]if i+1<len(ids)else 0))
    return m,base,selected,defs,nodes


class EntryConditionBatchReaderTests(unittest.TestCase):
    def test_frozen_manifest_79_325_disjoint_six_batches_source_hash_and_profile_ids(self):
        d=p.load_manifest();self.assertEqual(d['summary']['roots'],79);self.assertEqual(len(d['definitions']),325)
        self.assertEqual([b['name']for b in d['batches']],list(p.BATCH_NAMES));self.assertEqual(d['summary']['largest_batch'],58)
        ids=[sid for b in d['batches']for sid in b['skill_ids']];self.assertEqual(len(ids),len(set(ids)))
        self.assertEqual(set(ids),{int(k)for k in d['definitions']});self.assertTrue(set(ids)<=set(d['allowed_profile_ids']))
        for s in d['sources']:self.assertEqual(hashlib.sha256((p.CORE/s['path']).read_bytes()).hexdigest(),s['sha256'])

    def test_all_six_original_id_batches_return_eight_typed_functions_without_mutations(self):
        for batch in p.BATCH_NAMES:
            m,base,selected,defs,nodes=fixture(batch);before=dict(m.blocks)
            data=p.read_entry_conditions(m.rd,base,batch)
            self.assertEqual(m.blocks,before);self.assertTrue(data['stable']);self.assertFalse(data['truncated'])
            self.assertEqual(data['requested'],selected['skill_ids']);self.assertEqual(data['missing'],[]);self.assertEqual(data['expression_errors'],[])
            self.assertEqual(data['manifest_sha256'],p.MANIFEST_SHA256);self.assertEqual(len(data['rows']),selected['record_count'])
            self.assertTrue(all(set(r['functions'])==set(p.FUNCTION_OFFSETS)for r in data['rows']))
            root=data['rows'][0]['functions']['CostExtraFunc']
            self.assertEqual(root['frames'][0]['operations'][0]['operation_name'],'cost')
            self.assertEqual([a['value']for a in root['frames'][0]['operations'][0]['arguments']],['EventSource','Add','XP','500'])
            self.assertLess(data['read_bytes'],160*1024);self.assertEqual(data['read_bytes'],sum(n for _,n in m.reads))

    def test_unknown_nonnull_expression_remains_error_not_null_and_no_evaluation(self):
        m,base,selected,defs,nodes=fixture(unknown_expression=True)
        data=p.read_entry_conditions(m.rd,base,'batch1')
        f=data['rows'][0]['functions']['CostExtraFunc'];self.assertNotEqual(f['pointer'],'0x0')
        self.assertIn('vtable mismatch',f['error']);self.assertNotIn('null',f);self.assertEqual(len(data['expression_errors']),1)

    def test_original_membership_and_base_reference_changes_reject_not_expand_ids(self):
        for key in ('behavior','group','rank'):
            m,base,selected,defs,nodes=fixture();sid=selected['skill_ids'][0];raw=bytearray(m.blocks[defs[sid]])
            off={'behavior':0x1a0,'group':8,'rank':0x28}[key];raw[off]^=1;m.put(defs[sid],raw)
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,'manifest skill'):p.read_entry_conditions(m.rd,base,'batch1')

    def test_no_arbitrary_batch_or_manifest_substitution_and_no_rpm_before_rejection(self):
        reads=[]
        for batch in ('batch7',1,None,'13101001'):
            with self.assertRaises(ValueError):p.read_entry_conditions(lambda a,n:reads.append((a,n)),0x400000,batch)
        self.assertEqual(reads,[])
        with tempfile.TemporaryDirectory()as t:
            folder=Path(t);(folder/'entry_condition_manifest.json').write_text('{"skill_ids":[1]}')
            with patch.object(p,'HERE',folder),self.assertRaisesRegex(ValueError,'SHA mismatch'):p.load_manifest()

    def test_exact_bucket_stability_short_reads_and_deadline_fail_closed(self):
        m,base,selected,defs,nodes=fixture();sid=selected['skill_ids'][0];visits=[0]
        def changed(address,size):
            raw=m.rd(address,size)
            if address==nodes[sid]:
                visits[0]+=1
                if visits[0]==2:return bytes([raw[0]^1])+raw[1:]
            return raw
        with self.assertRaises(ValueError):p.read_entry_conditions(changed,base,'batch1')
        with self.assertRaises(ValueError):p.read_entry_conditions(lambda a,n:b'',base,'batch1')
        time=[0.]
        def clock():time[0]+=.2;return time[0]
        with self.assertRaises(ValueError):p.read_entry_conditions(m.rd,base,'batch1',max_seconds=.1,clock=clock)

    def test_behavior_coverage_keeps_partial_and_unknown_separate(self):
        d=json.loads((HERE/'entry_behavior_coverage.json').read_text());self.assertEqual(len(d['roots']),79)
        self.assertEqual(len(d['all_behavior_ids']),229);self.assertEqual(len(d['missing_behavior_ids']),221)
        self.assertEqual(len(d['missing_full_compact_behavior_ids']),223)
        self.assertTrue(set(d['missing_behavior_ids'])<=set(d['missing_full_compact_behavior_ids']))
        gaibang=next(r for r in d['roots']if r['root']==13400001)
        self.assertEqual(gaibang['missing_full_compact_structure'],[])


if __name__=='__main__':unittest.main()

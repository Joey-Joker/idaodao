"""Synthetic bytes only, no process operations or production resources changed."""
from pathlib import Path
import struct,sys,unittest
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parents[1]))
from static.combat.gaibang_skill_condition_reader import read_gaibang_conditions,SKILL_IDS,FUNCTION_OFFSETS


class Memory:
    def __init__(self):self.blocks={};self.next=0x70000000;self.reads=[]
    def put(self,p,raw):self.blocks[p]=bytes(raw)
    def allocate(self,raw):
        p=self.next;self.next+=max(0x1000,(len(raw)+0xfff)&~0xfff);self.put(p,raw);return p
    def text(self,s):return self.allocate(s.encode()+b'\0'*512)
    def rd(self,p,n):
        self.reads.append((p,n))
        for begin,raw in self.blocks.items():
            if begin<=p and p+n<=begin+len(raw):return raw[p-begin:p-begin+n]
        raise ValueError('unmapped synthetic read')


def fixture():
    m=Memory();base=0x10000000;world=0x20000000;manager=0x30000000;bucket=0x40000000
    m.put(base+0x6ae5058,struct.pack('<Q',world));m.put(world+0x190,struct.pack('<Q',manager))
    m.put(manager+0x98,struct.pack('<QI',bucket,1))
    params=[('EventSource',1),('Custom0',1),('>=',1),('500',0),('Value',1)]
    args=m.allocate(b''.join(struct.pack('<QQ',flag,m.text(text)) for text,flag in params))
    cell=bytearray(0x28);struct.pack_into('<Q',cell,0,m.text('MatchRes'));struct.pack_into('<QQQ',cell,0x10,args,args+len(params)*16,args+len(params)*16)
    condition=m.allocate(cell)
    operation=bytearray(0x28);struct.pack_into('<Q',operation,0,m.text('BlockEvent'));ops=m.allocate(operation)
    frame=struct.pack('<QQQQQQ',condition,condition+0x28,condition+0x28,ops,ops+0x28,ops+0x28);frames=m.allocate(frame)
    expr=bytearray(0x68);struct.pack_into('<Q',expr,0,base+0x556fbf8-0x400000);struct.pack_into('<QQQ',expr,0x50,frames,frames+0x30,frames+0x30)
    expression=m.allocate(expr)
    defs={};nodes={sid:0x50000000+i*0x100 for i,sid in enumerate(SKILL_IDS)}
    subs=m.allocate(struct.pack('<10i',*SKILL_IDS[1:]))
    for i,sid in enumerate(SKILL_IDS):
        raw=bytearray(0x1a4);struct.pack_into('<III',raw,0,sid,0,sid)
        if i==0:struct.pack_into('<QQQ',raw,0x80,subs,subs+40,subs+40)
        if i in(0,1):struct.pack_into('<Q',raw,0x118,expression)
        defs[sid]=m.allocate(raw)
        m.put(nodes[sid],struct.pack('<I4xQQ',sid,defs[sid],nodes[SKILL_IDS[i+1]] if i+1<len(SKILL_IDS) else 0))
    m.put(bucket,struct.pack('<Q',nodes[SKILL_IDS[0]]))
    return m,base,defs,expression


class GaibangConditionReaderTests(unittest.TestCase):
    def test_exact_eleven_raw_rows_eight_functions_and_typed_original_atoms(self):
        m,base,defs,expression=fixture();before=dict(m.blocks)
        data=read_gaibang_conditions(m.rd,base)
        self.assertEqual(m.blocks,before);self.assertTrue(data['read_only']);self.assertTrue(data['stable'])
        self.assertEqual(data['missing'],[]);self.assertEqual(data['expression_errors'],[])
        self.assertEqual([r['id'] for r in data['rows']],list(SKILL_IDS))
        self.assertEqual(data['rows'][0]['subSkills']['values'],list(SKILL_IDS[1:]))
        self.assertTrue(all(set(r['functions'])==set(FUNCTION_OFFSETS) for r in data['rows']))
        gate=data['rows'][1]['functions']['NeedsStatusFunc']
        self.assertEqual(gate['pointer'],hex(expression));self.assertEqual(gate['frames'][0]['conditions'][0]['operation_name'],'MatchRes')
        self.assertEqual([a['value'] for a in gate['frames'][0]['conditions'][0]['arguments']],['EventSource','Custom0','>=','500','Value'])
        self.assertEqual(gate['frames'][0]['conditions'][0]['arguments'][3]['flag'],0)
        self.assertEqual(gate['frames'][0]['operations'][0]['operation_name'],'BlockEvent')
        self.assertIs(data['rows'][2]['functions']['NeedsStatusFunc']['null'],True)
        self.assertLess(data['read_bytes'],64*1024)
        self.assertEqual(data['read_bytes'],sum(n for _,n in m.reads))

    def test_native_identity_hash_modulo_reads_only_eleven_buckets_not_large_array(self):
        m,base,defs,p=fixture();bucket=0x40000000;count=65521
        m.put(0x30000000+0x98,struct.pack('<QI',bucket,count));m.blocks.pop(bucket)
        for i,sid in enumerate(SKILL_IDS):
            node=0x50000000+i*0x100
            m.put(bucket+(sid%count)*8,struct.pack('<Q',node))
            m.put(node,struct.pack('<I4xQQ',sid,defs[sid],0))
        data=read_gaibang_conditions(m.rd,base)
        self.assertEqual(data['missing'],[]);self.assertEqual(data['scanned'],11)
        bucket_reads=[(p,n)for p,n in m.reads if bucket<=p<bucket+count*8]
        self.assertEqual(len(bucket_reads),22);self.assertTrue(all(n==8 for _,n in bucket_reads))
        self.assertEqual({(p-bucket)//8 for p,n in bucket_reads},{sid%count for sid in SKILL_IDS})
        self.assertLess(data['read_bytes'],64*1024)

    def test_cyclic_exact_chain_and_changed_key_reject_without_scanning_other_buckets(self):
        m,base,defs,p=fixture();m.put(0x50000000,struct.pack('<I4xQQ',1,defs[SKILL_IDS[0]],0x50000000))
        with self.assertRaisesRegex(ValueError,'cyclic'):read_gaibang_conditions(m.rd,base)
        m,base,defs,p=fixture();raw=bytearray(m.blocks[defs[SKILL_IDS[0]]]);struct.pack_into('<I',raw,0,1);m.put(defs[SKILL_IDS[0]],raw)
        with self.assertRaisesRegex(ValueError,'key/record'):read_gaibang_conditions(m.rd,base)

    def test_unverified_vtable_rejects_typed_gate_without_pretending_null(self):
        m,base,defs,p=fixture();raw=bytearray(m.blocks[p]);struct.pack_into('<Q',raw,0,123);m.put(p,raw)
        data=read_gaibang_conditions(m.rd,base)
        self.assertEqual(len(data['expression_errors']),2)
        self.assertIn('vtable mismatch',data['rows'][0]['functions']['NeedsStatusFunc']['error'])
        self.assertNotIn('null',data['rows'][0]['functions']['NeedsStatusFunc'])

    def test_changed_child_vector_and_bad_expression_bounds_fail_closed(self):
        m,base,defs,p=fixture();raw=bytearray(m.blocks[defs[SKILL_IDS[0]]]);struct.pack_into('<Q',raw,0x88,struct.unpack_from('<Q',raw,0x80)[0]+36);m.put(defs[SKILL_IDS[0]],raw)
        with self.assertRaises(ValueError):read_gaibang_conditions(m.rd,base)
        m,base,defs,p=fixture();raw=bytearray(m.blocks[p]);struct.pack_into('<Q',raw,0x58,1);m.put(p,raw)
        data=read_gaibang_conditions(m.rd,base)
        self.assertEqual(len(data['expression_errors']),2);self.assertIn('vector bounds',data['expression_errors'][0]['error'])

    def test_deadline_short_reads_and_row_mutation_do_not_return_success(self):
        m,base,defs,p=fixture()
        with self.assertRaises(ValueError):read_gaibang_conditions(lambda p,n:b'',base)
        count=[0]
        def clock():count[0]+=1;return count[0]*.2
        with self.assertRaises(ValueError):read_gaibang_conditions(m.rd,base,max_seconds=.1,clock=clock)
        hits=[0]
        def changed(address,size):
            raw=m.rd(address,size)
            if address==defs[SKILL_IDS[0]] and size==0x1a4:
                hits[0]+=1
                if hits[0]==2:return bytes([raw[0]^1])+raw[1:]
            return raw
        with self.assertRaises(ValueError):read_gaibang_conditions(changed,base)


if __name__=='__main__':unittest.main()

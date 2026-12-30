import sys,struct,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from skill_effect_reader import read_identity_skills


class Memory:
    def __init__(self):self.data={};self.next=0x20000000
    def put(self,p,data):self.data.update({p+i:b for i,b in enumerate(data)})
    def alloc(self,data):
        p=self.next;self.next+=max(0x100,len(data)+0x40);self.put(p,data);return p
    def read(self,p,n):return bytes(self.data.get(p+i,0) for i in range(n))
    def text(self,value):return self.alloc(value.encode()+b'\0'+bytes(16))


def sample():
    m=Memory();base=0x400000;world=m.alloc(bytes(0x200));manager=m.alloc(bytes(0xb0));m.put(0x6ee5058,struct.pack('<Q',world));m.put(world+0x190,struct.pack('<Q',manager))
    arguments=b''.join(struct.pack('<QQ',flag,m.text(value)) for flag,value in [(1,'GenGu'),(1,'Add'),(0,'8')]);ap=m.alloc(arguments)
    term=struct.pack('<QIIQQQ',m.text('ModifyPrimeProperty'),0,0,ap,ap+len(arguments),ap+len(arguments));tp=m.alloc(term)
    pair=bytes(24)+struct.pack('<QQQ',tp,tp+40,tp+40);fp=m.alloc(pair)
    expr=bytearray(0x68);struct.pack_into('<Q',expr,0,0x556fbf8);struct.pack_into('<QQQ',expr,0x50,fp,fp+48,fp+48);ep=m.alloc(expr)
    def node(sid,group,rank,add=0,next_node=0):
        raw=bytearray(0x1a4);struct.pack_into('<I',raw,0,sid);struct.pack_into('<I',raw,8,group);struct.pack_into('<I',raw,0x28,rank);struct.pack_into('<Q',raw,0x180,add)
        dp=m.alloc(raw);np=m.alloc(struct.pack('<I4xQQ',sid,dp,next_node));return np,dp
    n3,d3=node(999,888,1);n2,d2=node(92710102,927101,2,ep,n3);n1,d1=node(927101,9271,1,ep,n2)
    buckets=m.alloc(struct.pack('<QQ',n1,0));m.put(manager+0x98,struct.pack('<QI',buckets,2))
    return m,base,ep,fp,tp,ap,d1


class SkillEffectReaderTests(unittest.TestCase):
    def test_exact_id_and_group_mapping_no_derived_id(self):
        m,base,*_=sample();out=read_identity_skills(m.read,base,[927101])
        self.assertEqual(out['literal_to_rows']['927101'],[927101,92710102])
        self.assertEqual(out['scanned_nodes'],3);self.assertEqual(out['missing'],[])
        first=out['rows'][0];self.assertTrue(first['literal_match']);self.assertFalse(first['group_match'])
        second=out['rows'][1];self.assertFalse(second['literal_match']);self.assertTrue(second['group_match'])
        self.assertEqual(second['rank'],2)
        self.assertEqual(first['functions']['Add']['header'].__len__(),0x68*2)
        node=first['functions']['Add']['frames'][0]['operations'][0]
        self.assertEqual([a['value'] for a in node['arguments']],['GenGu','Add','8'])
        self.assertEqual([a['offset'] for a in node['operand_strings']],[8,24,40])
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'shenbing'))
        from build_effects import normalize_row
        normalized=normalize_row(first)
        self.assertEqual(normalized['unsupported'],[])
        self.assertEqual((normalized['ops'][0]['family'],normalized['ops'][0]['primary_index'],normalized['ops'][0]['exact_value']),('primary',1,'8'))
    def test_metadata_only_does_not_read_expressions(self):
        m,base,ep,*_=sample();m.put(ep,bytes(8))
        out=read_identity_skills(m.read,base,[927101],full_ids=())
        self.assertNotIn('functions',out['rows'][0]);self.assertEqual(out['expression_errors'],[])
    def test_unverified_vtable_and_vector_bounds_are_reported_not_called(self):
        m,base,ep,fp,tp,ap,_=sample();m.put(ep,struct.pack('<Q',12345))
        out=read_identity_skills(m.read,base,[927101]);self.assertTrue(out['expression_errors'])
        self.assertIn('vtable',out['rows'][0]['functions']['Add']['error'])
        m,base,ep,fp,tp,ap,_=sample();m.put(ep+0x58,struct.pack('<Q',fp-1))
        out=read_identity_skills(m.read,base,[927101]);self.assertTrue(out['expression_errors'])
    def test_budget_scan_and_request_guards(self):
        m,base,*_=sample()
        with self.assertRaises(ValueError):read_identity_skills(m.read,base,[927101],byte_limit=16)
        with self.assertRaises(ValueError):read_identity_skills(m.read,base,[927101],node_limit=1)
        with self.assertRaises(ValueError):read_identity_skills(m.read,base,[927101],row_limit=1)
        with self.assertRaises(ValueError):read_identity_skills(m.read,base,[927101,927101])
        with self.assertRaises(ValueError):read_identity_skills(m.read,base,[927101],full_ids=(123,))

if __name__=='__main__':unittest.main()

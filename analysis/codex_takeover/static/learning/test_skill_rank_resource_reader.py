import copy
import struct
import unittest
from static.learning import skill_rank_resource_reader as reader
from static.learning import martial_rank_protocol as protocol
from static.skill_semantics.audit_native_animation_identity import saved


class Memory:
    def __init__(self):self.pages={};self.calls=0
    def put(self,p,b):
        for i,v in enumerate(b):
            a=p+i;self.pages.setdefault(a&~4095,bytearray(4096))[a&4095]=v
    def read(self,p,n):
        self.calls+=1
        return bytes(self.pages[(p+i)&~4095][(p+i)&4095]for i in range(n))
    def q(self,p,v):self.put(p,struct.pack('<Q',v))


def fixture(request,*,omit_rule=None):
    m=Memory();world=0x70000000;table=0x71000000;manager=0x72000000;buckets=0x73000000
    vec=0x74000000;node0=0x75000000;def0=0x76000000;count=1021;heads={};rules=[]
    for va,data in reader.GUARDS.values():m.put(va,bytes.fromhex(data))
    m.q(0x6ee5058,world);m.put(world,bytes(0x200));m.q(world+0x1a8,table);m.q(world+0x190,manager)
    m.put(table,bytes(0x100));m.q(table,0x56e50b8);m.put(manager,bytes(0x200));m.q(manager+0x98,buckets)
    m.put(manager+0xa0,struct.pack('<I',count));m.put(buckets,bytes(count*8))
    for i,meta in enumerate(request['ids']):
        sid=meta['id'];idx=sid%count;node=node0+i*32;definition=def0+i*4096
        m.put(node,struct.pack('<I4xQQ',sid,definition,heads.get(idx,0)));heads[idx]=node
        raw=bytearray(0x238);struct.pack_into('<I',raw,0,sid);struct.pack_into('<I',raw,8,meta['level_group']);struct.pack_into('<I',raw,0x28,meta['rank']);m.put(definition,raw)
        if sid!=omit_rule:
            raw=bytearray(256);struct.pack_into('<I',raw,0,sid)
            for off,v in ((0x38,50),(0x3c,123),(0x40,456),(0x44,789),(0x48,1),(0x4c,100),(0x50,0),(0x9c,17)):
                struct.pack_into('<i',raw,off,v)
            struct.pack_into('<q',raw,0xa0,2**33+91);rules.append(raw)
    for idx,head in heads.items():m.q(buckets+idx*8,head)
    raw=b''.join(rules);m.put(vec,raw);m.put(table+0x78,struct.pack('<QQQ',vec,vec+len(raw),vec+len(raw)))
    return m,vec


class RankReadOnlyResourcesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.request=reader.manifest()
    def capture(self,m):return reader.capture(m.read,0x400000,self.request,exe_sha256=reader.EXE_SHA256)

    def test_original_cost_metadata_and_both_codecs_have_exact_saved_byte_guards(self):
        for name,(va,h)in {**reader.GUARDS,**protocol.GUARDS}.items():
            self.assertEqual(saved.rd(va,len(bytes.fromhex(h))).hex(),h,name)
        self.assertEqual(len(self.request['ids']),548)
        self.assertEqual(len({r['level_group']for r in self.request['ids']}),208)

    def test_all_exact_source_rows_capture_stably_and_preserve_unknowns_two_xiuwei(self):
        m,_=fixture(self.request);p=self.capture(m)
        self.assertTrue(p['stable']);self.assertFalse(p['enabled']);self.assertEqual(p['missing_learning_rules'],[])
        self.assertEqual(len(p['rows']),548);self.assertLess(p['bytes_read'],reader.MAX_BYTES)
        bound=reader.BoundResources(p,self.request,expected_snapshot_sha256=reader.digest(p))
        row=bound.row(19170202)
        self.assertEqual((row['level_group'],row['rank']),(19170201,2))
        self.assertEqual(row['learn']['nNeedXiuwei'],789);self.assertEqual(row['learn']['nXiuwei'],2**33+91)
        self.assertEqual(row['learn']['nNeedExpr'],456);self.assertEqual(row['learn']['nBanggong'],17)
        self.assertTrue(row['learn']['unknown_prerequisites_preserved'])
        self.assertFalse(row['learn']['eligibility_or_cost_quote_complete']);self.assertFalse(bound.authorizes_upgrade)
        row['learn']['nNeedXiuwei']=0
        self.assertEqual(bound.row(19170202)['learn']['nNeedXiuwei'],789)

    def test_missing_cost_row_is_none_never_fabricated_free(self):
        m,_=fixture(self.request,omit_rule=19170202);p=self.capture(m)
        self.assertIn(19170202,p['missing_learning_rules'])
        b=reader.BoundResources(p,self.request,expected_snapshot_sha256=reader.digest(p))
        self.assertIsNone(b.row(19170202)['learn']);self.assertFalse(b.authorizes_upgrade)

    def test_wrong_executable_manifest_or_code_guard_fails_closed(self):
        m,_=fixture(self.request)
        with self.assertRaises(ValueError):reader.capture(m.read,0x400000,self.request,exe_sha256='0'*64)
        self.assertEqual(m.calls,0)
        bad=copy.deepcopy(self.request);bad['ids'][0]['rank']+=1
        with self.assertRaises(ValueError):reader.capture(m.read,0x400000,bad,exe_sha256=reader.EXE_SHA256)
        self.assertEqual(m.calls,0)
        va,_=next(iter(reader.GUARDS.values()));m.put(va,b'\0')
        with self.assertRaises(ValueError):self.capture(m)

    def test_vector_change_and_truncation_are_not_silently_accepted(self):
        m,vec=fixture(self.request);original=m.read;reads=0
        def changed(p,n):
            nonlocal reads
            if p==vec:
                reads+=1
                if reads==2:m.put(vec+0x44,struct.pack('<i',0))
            return original(p,n)
        with self.assertRaises(ValueError):reader.capture(changed,0x400000,self.request,exe_sha256=reader.EXE_SHA256)
        with self.assertRaises(ValueError):reader.capture(lambda p,n:bytes(max(0,n-1)),0x400000,self.request,exe_sha256=reader.EXE_SHA256)

    def test_bound_source_and_raw_field_tampering_cannot_change_costs(self):
        m,_=fixture(self.request);p=self.capture(m)
        with self.assertRaises(ValueError):reader.BoundResources(p,self.request,expected_snapshot_sha256='0'*64)
        altered=copy.deepcopy(p);altered['rows'][0]['learn']['nXiuwei']=0
        with self.assertRaises(ValueError):reader.BoundResources(altered,self.request,expected_snapshot_sha256=reader.digest(altered))
        altered=copy.deepcopy(p);altered['rows'][0]['learn']['eligibility_or_cost_quote_complete']=True
        with self.assertRaises(ValueError):reader.BoundResources(altered,self.request,expected_snapshot_sha256=reader.digest(altered))


class RankProtocolSourceTests(unittest.TestCase):
    def test_type_one_network_is_eight_bytes_and_next_id_is_not_group_or_rank(self):
        actor=0x10000000000ab;body=struct.pack('>II',1,19170202)
        inner=struct.pack('>II',28+len(body),protocol.REQUEST)+bytes(8)+struct.pack('>Q',actor)+struct.pack('>I',protocol.REQUEST)+body
        self.assertEqual(protocol.decode_self_upgrade(inner,actor),dict(learn_type=1,next_fullskill_id=19170202))
        for raw in (inner+bytes(12),inner[:-1]):
            with self.assertRaises(ValueError):protocol.decode_self_upgrade(raw,actor)
        with self.assertRaises(ValueError):protocol.decode_self_upgrade(inner,actor+1)

    def test_original10d1_contains_actor_and_fullskill_only_not_separate_rank(self):
        actor=0x10000000000ab;p=protocol.build_learn_notify(actor,19170202)
        self.assertEqual(len(p),24);self.assertEqual(protocol.decode_learn_notify(p),(actor,19170202))
        self.assertEqual(p[12:],struct.pack('>QI',actor,19170202))
        with self.assertRaises(ValueError):protocol.decode_learn_notify(p+bytes(4))


if __name__=='__main__':unittest.main(verbosity=2)

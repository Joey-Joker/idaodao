import copy,hashlib,json,struct,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/mall'),str(CORE/'static')]
from static.combat import extra_buff_category_reader as r
import read_extra_buff_categories as wrapper
import emulate_empty_actor as em
from native_buff_extra_categories import ExtraCategories
import native_shared_buff_resources as shared

class Memory:
    def __init__(self):
        self.mem={};self.counts={};self.base=0x400000;self.world=0x10000000;self.manager=0x11000000;self.buckets=0x12000000
        self.put(self.base+0x6AE5058,struct.pack('<Q',self.world));self.put(self.world+0x2F0,struct.pack('<Q',self.manager));self.put(self.manager+0x98,struct.pack('<QI',self.buckets,30727))
        self.source=r.load_source();self.ids=sorted(int(s)for s in self.source['definitions']);self.defs={};heads={};self.vec=0x50000000
        for i,sid in enumerate(self.ids):
            p=0x20000000+i*0x1000;node=0x30000000+i*0x40;raw=bytearray(bytes.fromhex(self.source['definitions'][str(sid)]['raw_hex']))
            struct.pack_into('<QQQ',raw,0x90,0,0,0)
            if sid==121180:struct.pack_into('<QQQ',raw,0x90,self.vec,self.vec+8,self.vec+8);self.put(self.vec,struct.pack('<2i',17,91))
            self.put(p,raw);index=sid%30727;self.put(node,struct.pack('<I4xQQ',sid,p,heads.get(index,0)));heads[index]=node;self.defs[sid]=p
        for index,head in heads.items():self.put(self.buckets+index*8,struct.pack('<Q',head))
        self.mutate=None
    def put(self,p,data):
        for i,b in enumerate(data):self.mem[p+i]=b
    def rd(self,p,n):
        self.counts[p,n]=self.counts.get((p,n),0)+1;data=bytes(self.mem.get(p+i,0)for i in range(n))
        return self.mutate(p,n,self.counts[p,n],data)if self.mutate else data

class ExtraCategoryTests(unittest.TestCase):
    def test_historical_overlay_and_expanded_live_definitions_coexist(self):
        original=r.load_source();current=shared.resources()
        self.assertEqual(215,len(original['definitions']))
        self.assertTrue(set(original['definitions'])<set(current['definitions']))
        overlay=ExtraCategories(CORE/'static/combat/extra_buff_categories_bound.json')
        with patch.object(shared,'_extra_overlay',None):
            shared.bind_extra_categories(overlay)
            self.assertIn(35,shared.definition(1004)['all_categories'])
            for sid in set(current['definitions'])-set(original['definitions']):
                self.assertIsNone(overlay.categories(int(sid)))
                self.assertEqual(current['definitions'][sid],shared.definition(int(sid)))

    def test_fixed_snapshot_corruption_is_still_rejected(self):
        with tempfile.TemporaryDirectory()as tmp:
            source=Path(tmp)/'source.json';source.write_bytes(r.SOURCE.read_bytes()+b' ')
            with patch.object(r,'SOURCE',source):
                with self.assertRaisesRegex(ValueError,'original Buff source changed'):r.load_source()

    def test_fixed215_exact_lookup_and_actual_vector_distinct_from_four_fields(self):
        m=Memory();d=r.read_extra_categories(m.rd,m.base);self.assertTrue(d['capture_complete']);self.assertEqual(215,len(d['rows']));self.assertLess(d['read_bytes'],512*1024)
        row=next(x for x in d['rows']if x['id']==121180);self.assertEqual([0]*4,row['fixed_categories']);self.assertEqual([17,91],row['extra_categories'])
        self.assertEqual([0,17,91],row['all_categories']);self.assertEqual(8,len(bytes.fromhex(row['vector']['raw_hex'])))
    def test_vector_mutation_cannot_be_marked_stable(self):
        m=Memory();m.mutate=lambda p,n,c,b:struct.pack('<2i',9,91)if p==m.vec and n==8 and c==2 else b
        with self.assertRaisesRegex(ValueError,'CategoryArray source changed'):r.read_extra_categories(m.rd,m.base)
    def test_vector_node_group_and_deadline_bounds(self):
        m=Memory();m.put(m.defs[121180]+0x98,struct.pack('<Q',m.vec+260))
        with self.assertRaisesRegex(ValueError,'64 bounds'):r.read_extra_categories(m.rd,m.base)
        m=Memory();m.put(m.defs[121180]+0x70,struct.pack('<i',999))
        with self.assertRaisesRegex(ValueError,'group'):r.read_extra_categories(m.rd,m.base)
        ticks=iter([0,11]);m=Memory()
        with self.assertRaises(ValueError):r.read_extra_categories(m.rd,m.base,clock=lambda:next(ticks))
    def test_wrapper_budget_and_no_arbitrary_output(self):
        rd=wrapper.BoundedRead(lambda a,n:b'\0'*n,clock=lambda:0)
        rd(0x10000,512*1024)
        with self.assertRaisesRegex(ValueError,'512KiB'):rd(0x10000,1)
        with self.assertRaises(ValueError):wrapper.output_paths('../x')
    def test_original_cpu_category_consumer_reads_extra_vector_not_only_fixed(self):
        for fixed,extra,query,expected in [([0]*4,[],17,False),([0]*4,[17,91],17,True),([0]*4,[17,91],9,False),([9,0,0,0],[],9,True)]:
            cpu=em.CPU(b'');p=em.OUTPUT;v=p+0x10000;cpu.reg.update(rcx=p,rdx=query)
            for i,c in enumerate(fixed):cpu.write(p+0x7C+i*4,c,4)
            cpu.write(p+0x90,v,8);cpu.write(p+0x98,v+len(extra)*4,8);cpu.write(p+0xA0,v+len(extra)*4,8)
            for i,c in enumerate(extra):cpu.write(v+i*4,c,4)
            cpu.run(0x2CBA120);self.assertEqual(bool(cpu.get('al')),expected)
    def test_startup_overlay_strict_complete_and_no_hot_reload(self):
        m=Memory();c=r.read_extra_categories(m.rd,m.base);d=dict(schema='owned-fixed215-extra-buff-categories-v1',read_only=True,capture_complete=True,
            native_calls=False,process_writes=False,max_rpm_bytes=512*1024,max_rpm_seconds=10,bytes_read=c['read_bytes'],conditions=c)
        with tempfile.TemporaryDirectory()as tmp:
            p=Path(tmp)/'synthetic.json';p.write_text(json.dumps(d));overlay=ExtraCategories(p)
            base=m.source['definitions']['121180'];out=overlay.augment(base)
            self.assertEqual([0]*4,out['categories']);self.assertIn(17,out['extra_categories']);self.assertIn(17,out['all_categories']);self.assertTrue(out['extra_categories_captured']);self.assertEqual([0]*4,base['categories'])
            self.assertIsNone(overlay.categories(2147483647));self.assertIsNone(overlay.augment(None))
            p.write_text('{}');self.assertIn(17,overlay.categories(121180))
            with self.assertRaises(ValueError):ExtraCategories(p)
    def test_explicit_shared_binding_reaches_real_entry_members_and_preserves_native_template(self):
        from native_entry_skills import EntrySkills
        from career_profiles import load_profiles
        from native_career_enhancements import buff_material
        m=Memory();c=r.read_extra_categories(m.rd,m.base);d=dict(schema='owned-fixed215-extra-buff-categories-v1',read_only=True,capture_complete=True,
            native_calls=False,process_writes=False,max_rpm_bytes=512*1024,max_rpm_seconds=10,bytes_read=c['read_bytes'],conditions=c)
        with tempfile.TemporaryDirectory()as tmp,patch.object(shared,'_extra_overlay',None):
            p=Path(tmp)/'explicit.json';p.write_text(json.dumps(d));overlay=ExtraCategories(p)
            entry=EntrySkills(1,load_profiles(200)[7],clock=lambda:0);state=entry.fresh_state('fixture');packets=[]
            entry.add_buff(state,1,121180,5000,packets)
            self.assertFalse(entry.members(state,1,'Category',17,0))
            first=shared.bind_extra_categories(overlay);self.assertEqual(first,shared.bind_extra_categories(ExtraCategories(p)))
            state=entry.fresh_state('fixture');packets=[];entry.add_buff(state,1,121180,5000,packets)
            self.assertTrue(entry.members(state,1,'Category',17,0));self.assertTrue(entry.members(state,1,'Group',121180,0))
            definition=buff_material(121180)['definition'];self.assertEqual([0]*4,definition['categories']);self.assertEqual([17,91],definition['extra_categories'])
            self.assertEqual(0x161,int.from_bytes(packets[-1][4:8],'big'));self.assertEqual(121180,int.from_bytes(packets[-1][24:28],'big'))
            self.assertTrue(shared.source_check())
            other=Path(tmp)/'other.json';other.write_text(json.dumps(d))
            with self.assertRaisesRegex(ValueError,'already bound'):shared.bind_extra_categories(ExtraCategories(other))
            p.write_text('{}')
            with self.assertRaises(ValueError):shared.source_check()
            self.assertIn(17,shared.definition(121180)['all_categories'])
            d['conditions']['missing']=[121180];p.write_text(json.dumps(d))
            with self.assertRaises(ValueError):ExtraCategories(p)

if __name__=='__main__':unittest.main()

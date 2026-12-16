"""Pure fake-memory tests: real QS shape, no process or user-save access."""
from pathlib import Path
import importlib.util,struct,unittest
from unittest.mock import patch
PATH=Path(__file__).with_name('active_resource_reader.py')
spec=importlib.util.spec_from_file_location('shenbing_active_reader',PATH)
reader=importlib.util.module_from_spec(spec);spec.loader.exec_module(reader)
BASE=0x140000000

class Memory:
    def __init__(self):self.blocks={};self.next=0x50000000;self.changed=False;self.reads=[]
    def at(self,p,blob):self.blocks[p]=bytearray(blob);return p
    def alloc(self,blob):
        p=self.next;self.next+=(len(blob)+0xff)&~0xff
        return self.at(p,blob)
    def read(self,p,n):
        self.reads.append((p,n))
        for base,blob in self.blocks.items():
            if base<=p and p+n<=base+len(blob):return bytes(blob[p-base:p-base+n])
        raise AssertionError(f'unmapped fake source read {p:x}/{n:x}')
    def text(self,s):return self.alloc(s.encode()+bytes(512-len(s.encode())))
    def cell(self,name,values):
        args=b''.join(struct.pack('<QQ',int(not value.isdigit()),self.text(value))for value in values)
        ap=self.alloc(args)if args else 0;raw=bytearray(0x28)
        struct.pack_into('<Q',raw,0,self.text(name));struct.pack_into('<QQQ',raw,0x10,ap,ap+len(args)if ap else 0,ap+len(args)if ap else 0)
        return bytes(raw)
    def vector(self,raw,offset,blob):
        p=self.alloc(blob);struct.pack_into('<QQQ',raw,offset,p,p+len(blob),p+len(blob));return p
    def expression(self,*,bad_vtable=False):
        fr=bytearray(0x30);self.vector(fr,0,self.cell('None',[]))
        self.vector(fr,0x18,self.cell('CastSkill',['EventSource','EventTarget','200','0','1']))
        raw=bytearray(0x68);struct.pack_into('<Q',raw,0,123 if bad_vtable else BASE+0x556fbf8-0x400000)
        self.vector(raw,0x50,fr);return self.alloc(raw)
    def skill(self,sid,logic=0):
        raw=bytearray(0x238);struct.pack_into('<III',raw,0,sid,0,sid)
        struct.pack_into('<I',raw,0x28,1);struct.pack_into('<Q',raw,0x190,logic)
        return self.alloc(raw)
    def world(self,*,bad_vtable=False,missing_child=False):
        ptrs={100:self.skill(100,self.expression(bad_vtable=bad_vtable))}
        if not missing_child:ptrs[200]=self.skill(200)
        heads=bytearray(101*8)
        for sid,p in ptrs.items():struct.pack_into('<Q',heads,sid%101*8,self.alloc(struct.pack('<I4xQQ',sid,p,0)))
        manager=bytearray(0xa8);struct.pack_into('<QI',manager,0x98,self.alloc(heads),101)
        world=bytearray(0x198);struct.pack_into('<Q',world,0x190,self.alloc(manager));wp=self.alloc(world)
        self.at(BASE+0x6ae5058,struct.pack('<Q',wp));return self

class ReaderTests(unittest.TestCase):
    def capture(self,memory):
        with patch.object(reader,'load_request',return_value=dict(skill_ids=[100],source={'name':'fixture'})):
            return reader.read_active_resources(memory.read,BASE,clock=lambda:0)
    def test_complete_arguments_and_recursive_dependency(self):
        data=self.capture(Memory().world());self.assertTrue(data['capture_complete'])
        self.assertEqual([r['id']for r in data['rows']],[100,200]);row=data['rows'][0]
        self.assertEqual(set(row['functions']),set(reader.FUNCTION_OFFSETS))
        args=row['functions']['LogicFunc']['frames'][0]['operations'][0]['arguments']
        self.assertEqual([a['value']for a in args],['EventSource','EventTarget','200','0','1'])
        self.assertEqual(data['edges'],[dict(parent=100,child=200,relation='LogicFunc:CastSkill')])
        self.assertEqual(row['raw_size'],0x238);self.assertLess(data['read_bytes'],reader.MAX_BYTES)
    def test_missing_dependency_is_explicit_not_fake_null(self):
        data=self.capture(Memory().world(missing_child=True));self.assertFalse(data['capture_complete'])
        self.assertEqual(data['missing'],[200]);self.assertEqual(data['expression_errors'],[])
    def test_wrong_expression_type_cannot_be_interpreted(self):
        data=self.capture(Memory().world(bad_vtable=True));self.assertFalse(data['capture_complete'])
        self.assertEqual(data['expression_errors'][0]['function'],'LogicFunc')
    def test_deadline_and_module_validation(self):
        with self.assertRaises(ValueError):reader.read_active_resources(lambda *_:b'',0)
        with self.assertRaises(ValueError):reader.read_active_resources(lambda *_:b'',BASE,max_seconds=30)
    def test_fixed_original_request_catalog_binding(self):
        request=reader.load_request();self.assertEqual(len(request['skill_ids']),53)
        self.assertIn(202663011,request['skill_ids']);self.assertIn(202207021,request['skill_ids'])
        self.assertEqual(request['optional_skill_ids'],[2500600,2500700,2500800])

if __name__=='__main__':unittest.main()

from pathlib import Path
import importlib.util,struct,unittest

SPEC=importlib.util.spec_from_file_location('advanced_deco_reader',Path(__file__).with_name('advanced_effect_reader.py'))
R=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(R)

class Memory:
    def __init__(self):self.blocks={};self.next=0x100000
    def alloc(self,data):
        p=self.next;self.next+=len(data)+32;self.blocks[p]=bytearray(data);return p
    def read(self,p,n):
        for address,data in self.blocks.items():
            if address<=p and p+n<=address+len(data):return bytes(data[p-address:p-address+n])
        raise ValueError('invalid synthetic memory address')
    def text(self,s):return self.alloc(s.encode()+bytes(32))
    def vector(self,raw,offset,data,stride):
        p=self.alloc(data);struct.pack_into('<QQQ',raw,offset,p,p+len(data),p+len(data))
    def setup(self,rows):
        base=0x400000;row_ptr=self.alloc(b''.join(rows));table=bytearray(0x90)
        struct.pack_into('<QQQ',table,0x78,row_ptr,row_ptr+len(rows)*0x158,row_ptr+len(rows)*0x158)
        table_ptr=self.alloc(table);world=bytearray(0x200);struct.pack_into('<Q',world,0x198,table_ptr)
        world_ptr=self.alloc(world);self.blocks[base+0x6ae5058]=bytearray(struct.pack('<Q',world_ptr));return base,row_ptr

class ReaderTests(unittest.TestCase):
    def test_scope_categories_and_append_payload_are_distinct(self):
        memory=Memory();row=bytearray(0x158);struct.pack_into('<ii',row,0,251023017,251023017)
        struct.pack_into('<ii',row,0x40,3,1)
        name=bytearray(16);name[:2]=b'37';name[15]=13;memory.vector(row,0x48,bytes(name),16)
        memory.vector(row,0x140,struct.pack('<i',37),4)
        base,_=memory.setup([row]);result=R.read_advanced_decos(memory.read,base,clock=lambda:0)
        captured=result['rows'][0]
        self.assertEqual(captured['level_group_ids'],['37'])
        self.assertEqual(captured['skill_categories'],[])
        self.assertEqual(captured['appended_categories'],[37])
        self.assertTrue(result['stable']);self.assertEqual(result['expression_errors'],[])
    def test_full_typed_precast_statement_and_float_scalar(self):
        memory=Memory();row=bytearray(0x158);struct.pack_into('<ii',row,0,251021111,251021111)
        struct.pack_into('<f',row,0x94,1.1)
        operation=bytearray(0x28);struct.pack_into('<Q',operation,0,memory.text('AddBuff'))
        args=b''.join(struct.pack('<QQ',i,memory.text(v))for i,v in enumerate(['EventSource','EventTarget','123','20','1']))
        memory.vector(operation,0x10,args,16);frame=bytearray(0x30);memory.vector(frame,0x18,operation,0x28)
        expression=bytearray(0x68);struct.pack_into('<Q',expression,0,0x556fbf8);memory.vector(expression,0x50,frame,0x30)
        struct.pack_into('<Q',row,0x120,memory.alloc(expression));base,_=memory.setup([row])
        result=R.read_advanced_decos(memory.read,base,clock=lambda:0);captured=result['rows'][0]
        self.assertAlmostEqual(captured['life_damage_value'],1.1,places=6)
        op=captured['functions']['PreCast']['frames'][0]['operations'][0]
        self.assertEqual(op['operation_name'],'AddBuff')
        self.assertEqual([a['value']for a in op['arguments']],['EventSource','EventTarget','123','20','1'])
    def test_changed_row_and_unrecognised_statement_are_not_silently_accepted(self):
        memory=Memory();row=bytearray(0x158);struct.pack_into('<ii',row,0,251021111,251021111)
        struct.pack_into('<Q',row,0x120,memory.alloc(bytes(0x68)));base,rowp=memory.setup([row])
        result=R.read_advanced_decos(memory.read,base,clock=lambda:0)
        self.assertIn('vtable mismatch',result['expression_errors'][0]['error'])
        count=0
        def changing(p,n):
            nonlocal count
            if p==rowp and n==0x158:
                count+=1
                if count>1:memory.blocks[rowp][4]=0
            return memory.read(p,n)
        with self.assertRaisesRegex(ValueError,'row changed'):R.read_advanced_decos(changing,base,clock=lambda:0)

if __name__=='__main__':unittest.main()

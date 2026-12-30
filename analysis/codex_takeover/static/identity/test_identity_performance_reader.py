import struct
import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_performance_reader import read_atlas_conditions,CONDITION_IDS,WORLD_VA


class Memory:
    def __init__(self):
        self.data={};self.reads=0;self.base=0x400000;self.world=0x10000000;self.table=0x11000000
        self.put(WORLD_VA,struct.pack('<Q',self.world))
        self.put(self.world+0x7B8,struct.pack('<Q',self.table))
        keys=sorted(CONDITION_IDS)
        self.nodes={};self.rows={}
        def tree(ids):
            if not ids:return 0
            mid=len(ids)//2;k=ids[mid];node=0x20000000+k*0x100;row=node+0x80
            raw=bytearray(0x30)
            struct.pack_into('<QQ',raw,0,tree(ids[mid+1:]),tree(ids[:mid]))
            struct.pack_into('<i',raw,0x20,k)
            struct.pack_into('<Q',raw,0x28,row)
            prefix=bytearray(0x1c);struct.pack_into('<i',prefix,0,k)
            struct.pack_into('<4i',prefix,0xc,k%4,k+1,-1,0)
            self.put(node,raw);self.put(row,prefix);self.nodes[k]=node;self.rows[k]=row
            return node
        self.root=tree(keys);self.put(self.table+0xc8,struct.pack('<Q',self.root))
    def put(self,p,b):
        for i,v in enumerate(b):self.data[p+i]=v
    def read(self,p,n):
        self.reads+=1
        return bytes(self.data[p+i]for i in range(n))


class ReaderTests(unittest.TestCase):
    def test_original_reversed_tree_branches(self):
        m=Memory();r=read_atlas_conditions(m.read,m.base)
        self.assertEqual(r['missing'],[])
        self.assertEqual([x['id']for x in r['rows']],list(CONDITION_IDS))
        self.assertEqual(r['rows'][0]['parameters'],[10,-1,0])
        self.assertLess(r['bytes_read'],10000)
    def test_empty(self):
        m=Memory();m.put(m.table+0xc8,b'\0'*8)
        self.assertEqual(read_atlas_conditions(m.read,m.base)['missing'],list(CONDITION_IDS))
    def test_id_mismatch(self):
        m=Memory();m.put(m.rows[9],struct.pack('<i',8))
        with self.assertRaisesRegex(ValueError,'ID mismatch'):read_atlas_conditions(m.read,m.base)
    def test_cycle(self):
        m=Memory();m.put(m.root+8,struct.pack('<Q',m.root))
        with self.assertRaisesRegex(ValueError,'cycle'):read_atlas_conditions(m.read,m.base)
    def test_budget(self):
        m=Memory()
        with self.assertRaisesRegex(ValueError,'bounds'):read_atlas_conditions(m.read,m.base,byte_limit=24)
    def test_changed_root(self):
        m=Memory();count=0
        def rd(p,n):
            nonlocal count
            if p==m.table+0xc8:
                count+=1
                if count==2:return struct.pack('<Q',m.root+0x100)
            return m.read(p,n)
        with self.assertRaisesRegex(ValueError,'changed'):read_atlas_conditions(rd,m.base)
    def test_short_and_null(self):
        with self.assertRaisesRegex(ValueError,'Short'):read_atlas_conditions(lambda p,n:b'',0x400000)
        with self.assertRaisesRegex(ValueError,'world unavailable'):read_atlas_conditions(lambda p,n:b'\0'*n,0x400000)

if __name__=='__main__':unittest.main()

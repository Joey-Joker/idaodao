from pathlib import Path
import hashlib,json,struct,sys,tempfile,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(Path(__file__).parent)]
import read_mount_equipment_resources as reader


class MountReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=CORE/'tmp');self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'fashion.json'
        self.path.write_text(json.dumps({'fashions':{'1':dict(item_id=4013001,allowed_set_slots=[13]),
            '2':dict(item_id=4014001,allowed_set_slots=[14]),'3':dict(item_id=9,allowed_set_slots=[0])}}))
        self.memory={};self.base=0x400000;self.world=0x10000000;self.table=0x10001000;self.begin=0x20000000
        self.put(self.base+0x6ae5058,struct.pack('<Q',self.world));self.put(self.world+0x298,struct.pack('<Q',self.table))
        self.header=struct.pack('<QQ',self.begin,self.begin+2*0x6e8);self.put(self.table+0x78,self.header)
        for index,(tid,pos,attr)in enumerate(((4013001,29,100001),(4014001,30,100011))):
            row=bytearray(0x6e8);struct.pack_into('<I',row,0,tid)
            vector=0x30000000+index*32;self.put(vector,struct.pack('<i',pos))
            struct.pack_into('<QQQ',row,0x2a8,vector,vector+4,vector+4)
            struct.pack_into('<i',row,0x3c8,attr);self.put(self.begin+index*0x6e8,bytes(row))
    def put(self,address,raw):
        for index,value in enumerate(raw):self.memory[address+index]=value
    def read(self,address,size):return bytes(self.memory[address+i]for i in range(size))
    def capture(self,read=None):
        with patch.object(reader,'CATALOG',self.path):return reader.capture(read or self.read,self.base,{},'',{})['conditions']
    def test_reads_original_mount_and_tack_only_with_exact_raw_identity(self):
        out=self.capture();self.assertEqual(out['requested_ids'],[4013001,4014001])
        self.assertEqual(out['items']['4013001']['properties'],[100001,0,0])
        self.assertEqual(out['items']['4014001']['positions'],[30])
        for row in out['items'].values():self.assertEqual(hashlib.sha256(bytes.fromhex(row['raw_hex'])).hexdigest(),row['raw_sha256'])
    def test_missing_item_and_wrong_slot_rejected(self):
        self.put(self.begin+0x6e8,struct.pack('<I',1))
        with self.assertRaisesRegex(ValueError,'不完整'):self.capture()
        self.put(self.begin+0x6e8,struct.pack('<I',4014001));self.put(0x30000020,struct.pack('<i',31))
        with self.assertRaisesRegex(ValueError,'不匹配'):self.capture()
    def test_changed_resource_table_during_capture_rejected(self):
        calls=0
        def read(address,size):
            nonlocal calls
            if address==self.table+0x78:
                calls+=1
                if calls==2:return self.header[:8]+bytes(8)
            return self.read(address,size)
        with self.assertRaisesRegex(ValueError,'发生变化'):self.capture(read)


if __name__=='__main__':unittest.main()

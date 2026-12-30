from pathlib import Path
import hashlib,struct,sys,unittest
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from dungeon_skill_reader import read_dungeon_skills


class FakeMemory:
    def __init__(self):
        self.parts=[];self.reads=[]
    def put(self,addr,data):self.parts.append((addr,bytes(data)))
    def rd(self,addr,size):
        self.reads.append((addr,size))
        for start,data in reversed(self.parts):
            if start<=addr and addr+size<=start+len(data):
                return data[addr-start:addr-start+size]
        raise ValueError(('unmapped test read',addr,size))


def fixture():
    m=FakeMemory();base=0x400000
    m.put(base+0x6ae5058,struct.pack('<Q',0x100000))
    m.put(0x100190,struct.pack('<Q',0x110000))
    m.put(0x110098,struct.pack('<QI',0x120000,1))
    m.put(0x120000,struct.pack('<Q',0x130000))
    m.put(0x130000,struct.pack('<IIQQ',101,0,0x140000,0x130020))
    m.put(0x130020,struct.pack('<IIQQ',102,0,0x141000,0))
    raw=bytearray(0x1a4)
    struct.pack_into('<I',raw,0,101);struct.pack_into('<I',raw,8,101)
    raw[0x28]=1
    struct.pack_into('<iifff',raw,0x60,1,5,1.25,.5,0)
    struct.pack_into('<QQ',raw,0x80,0x150000,0x150004)
    struct.pack_into('<f',raw,0xd0,320)
    struct.pack_into('<i',raw,0xf4,12)
    struct.pack_into('<iif',raw,0x128,2,0,1500.0) # overwrite known fields below
    struct.pack_into('<f',raw,0x12c,1500.0)
    struct.pack_into('<I',raw,0x1a0,24010)
    m.put(0x140000,raw);m.put(0x150000,struct.pack('<i',102))
    child=bytearray(raw);struct.pack_into('<I',child,0,102)
    struct.pack_into('<QQ',child,0x80,0,0)
    m.put(0x141000,child)
    return m,base


class SkillReaderTests(unittest.TestCase):
    def test_exact_rows_declared_closure_and_missing(self):
        m,base=fixture();result=read_dungeon_skills(m.rd,base,[101,103])
        self.assertFalse(result['truncated']);self.assertEqual(result['missing'],[103])
        self.assertEqual([r['id'] for r in result['rows']],[101,102])
        row=result['rows'][0]
        self.assertEqual(row['words'][0],101)
        self.assertEqual(row['subSkills']['values'],[102])
        self.assertEqual(row['behaviorID'],24010)
        self.assertEqual(row['costMP'],12)
        self.assertEqual(row['cdLength'],1500)
        self.assertEqual(row['selection']['range'],320)
        self.assertEqual(row['byte_at28'],1)
        self.assertLess(len(m.reads),30)

    def test_stale_id_bad_vector_and_hash_bound_reject(self):
        m,b=fixture();m.put(0x140000,struct.pack('<I',999)+bytes(0x1a0))
        with self.assertRaisesRegex(ValueError,'ID mismatch'):read_dungeon_skills(m.rd,b,[101])
        m,b=fixture();raw=bytearray(m.rd(0x140000,0x1a4));struct.pack_into('<QQ',raw,0x80,5,2);m.put(0x140000,raw)
        with self.assertRaisesRegex(ValueError,'vector bounds'):read_dungeon_skills(m.rd,b,[101])
        m,b=fixture();m.put(0x1100a0,struct.pack('<I',1000001))
        with self.assertRaisesRegex(ValueError,'hash bounds'):read_dungeon_skills(m.rd,b,[101])

    def test_resource_context_change_rejects(self):
        m,b=fixture();world_reads=0
        def rd(addr,size):
            nonlocal world_reads
            if addr==b+0x6ae5058:
                world_reads+=1
                if world_reads>1:return struct.pack('<Q',0x990000)
            return m.rd(addr,size)
        with self.assertRaisesRegex(ValueError,'changed'):read_dungeon_skills(rd,b,[101])

    def test_all_request_mode_is_explicit_and_bounded(self):
        m,b=fixture();requested=list(range(101,615))
        with self.assertRaisesRegex(ValueError,'bounded exact'):read_dungeon_skills(m.rd,b,requested)
        result=read_dungeon_skills(m.rd,b,requested,max_requested=4096)
        self.assertEqual(len(result['requested']),514)
        self.assertEqual(len(result['rows']),2)
        self.assertEqual(len(result['missing']),512)
        with self.assertRaisesRegex(ValueError,'capacity'):read_dungeon_skills(m.rd,b,[101],max_requested=4097)

    def test_raw_full_definition_and_hash_are_exact(self):
        m,b=fixture();result=read_dungeon_skills(m.rd,b,[101],retain_raw=True)
        raw=m.rd(0x140000,0x1a4);row=result['rows'][0]
        self.assertEqual(bytes.fromhex(row['raw_hex']),raw)
        self.assertEqual(row['raw_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertEqual(row['raw_size'],0x1a4)

    def test_budget_and_hash_header_changes_reject(self):
        m,b=fixture();times=iter([0,1])
        with self.assertRaisesRegex(ValueError,'deadline exceeded'):
            read_dungeon_skills(m.rd,b,[101],max_seconds=.1,clock=lambda:next(times))
        with self.assertRaisesRegex(ValueError,'deadline bound'):read_dungeon_skills(m.rd,b,[101],max_seconds=21)
        m,b=fixture();reads=0
        def rd(addr,size):
            nonlocal reads
            if addr==0x110098:
                reads+=1
                if reads>1:return struct.pack('<Q',0x199000)
            return m.rd(addr,size)
        with self.assertRaisesRegex(ValueError,'hash header changed'):read_dungeon_skills(rd,b,[101])


if __name__=='__main__':unittest.main()

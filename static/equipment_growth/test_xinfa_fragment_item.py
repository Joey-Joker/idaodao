"""原残篇 codec 的字节测试和保留客户端解码器解释执行；不访问进程。"""
import copy,struct,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'static/mall'))
import xinfa_fragment_item as fragment
from emulate_empty_actor import CPU,OUTPUT


class FragmentCodecTests(unittest.TestCase):
    def row(self):
        return dict(exp=123,prime_attr_id=456,sub_attr_ids=[789,890,901,12],teji_attr_ids=[34,56])

    def test_round_trip_and_original_payload_decoder(self):
        for row in (self.row(),dict(exp=0,prime_attr_id=456,sub_attr_ids=[],teji_attr_ids=[])):
            with self.subTest(row=row):
                raw=fragment.encode(row);self.assertEqual(fragment.decode(raw),row)
                cpu=CPU(raw);self.assertEqual(cpu.run(0x392a210),(0,len(raw)))
                self.assertEqual(cpu.read(OUTPUT,4),row['exp'])
                self.assertEqual(cpu.read(OUTPUT+4,4),row['prime_attr_id'])
                self.assertEqual(cpu.read(OUTPUT+8,1),len(row['sub_attr_ids']))
                self.assertEqual([cpu.read(OUTPUT+9+i*4,4)for i in range(len(row['sub_attr_ids']))],row['sub_attr_ids'])
                self.assertEqual(cpu.read(OUTPUT+25,1),len(row['teji_attr_ids']))
                self.assertEqual([cpu.read(OUTPUT+26+i*4,4)for i in range(len(row['teji_attr_ids']))],row['teji_attr_ids'])

    def test_normal_selector13_appends_after_common24_bytes(self):
        row=self.row();prefix=struct.pack('>HBQiBii',1,13,1111,2222,3,4444,5555)
        raw=prefix+fragment.encode(row);cpu=CPU(raw)
        self.assertEqual(cpu.run(0x392b0e0),(0,len(raw)))
        self.assertEqual(cpu.read(OUTPUT+2,1),13)
        self.assertEqual(cpu.read(OUTPUT+20,4),5555)
        self.assertEqual(cpu.read(OUTPUT+24,4),123)
        self.assertEqual(cpu.read(OUTPUT+28,4),456)
        self.assertEqual(cpu.read(OUTPUT+32,1),4)
        self.assertEqual(cpu.read(OUTPUT+49,1),2)

    def test_template_ext27_is_not_wire_selector13(self):
        prefix=struct.pack('>HBQiBii',1,27,0,0,0,0,0)
        cpu=CPU(prefix+fragment.encode(self.row()))
        self.assertEqual(cpu.run(0x392b0e0),(0,24))

    def test_no_defaults_or_implicit_coercion(self):
        row=self.row();saved=copy.deepcopy(row);out=fragment.validate(row)
        out['sub_attr_ids'].clear();self.assertEqual(row,saved)
        for key,bad in (('exp',True),('exp',2**31),('prime_attr_id',1.5),('sub_attr_ids',[1]*5),('teji_attr_ids',[1]*3),('sub_attr_ids',(1,))):
            value=self.row();value[key]=bad
            with self.subTest(key=key,bad=bad),self.assertRaises(ValueError):fragment.encode(value)
        with self.assertRaises(ValueError):fragment.encode({})
        value=self.row();value['unexpected']=0
        with self.assertRaises(ValueError):fragment.encode(value)

    def test_original_codec_signed_i32_preserved(self):
        row=dict(exp=-2**31,prime_attr_id=2**31-1,sub_attr_ids=[-1],teji_attr_ids=[-2])
        self.assertEqual(fragment.decode(fragment.encode(row)),row)

    def test_truncation_trailing_and_count_limits(self):
        raw=fragment.encode(self.row())
        for bad in (b'',raw[:-1],raw+b'\0',bytearray(raw),struct.pack('>iiB',0,1,5)+bytes(21),struct.pack('>iiBB',0,1,0,3)+bytes(12)):
            with self.subTest(raw=bad),self.assertRaises(ValueError):fragment.decode(bad)

    def test_eighteen_new_items_follow_exact_original_level_one_rows(self):
        rows=fragment.resources()['tables']['XinfaCanpianPrimeAttrTable']['rows']
        expected={int(r['nItemID']):int(r['nAttrID'])for r in rows if r['nLevel']=='1'}
        self.assertEqual(len(expected),18)
        for tid,prime in expected.items():
            with self.subTest(template=tid):
                row=fragment.initial(tid)
                self.assertEqual(row,dict(exp=0,prime_attr_id=prime,sub_attr_ids=[],teji_attr_ids=[]))
                self.assertEqual(fragment.validate_item(tid,row),row)
        self.assertEqual(fragment.initial(450023001)['prime_attr_id'],0)
        with self.assertRaises(ValueError):fragment.initial(450051001)
        self.assertEqual(len(fragment.source_files()),11)

    def test_saved_fragment_rejects_foreign_prime_and_negative_game_exp(self):
        row=fragment.initial(450023001)
        with self.assertRaises(ValueError):fragment.validate_item(450023002,row)
        row['exp']=-1
        with self.assertRaises(ValueError):fragment.validate_item(450023001,row)

    def test_original_sub_and_teji_unlocks_template_and_slot(self):
        tables=fragment.resources()['tables'];tid=450023001
        def prime(level):
            return int(next(r['nAttrID']for r in tables['XinfaCanpianPrimeAttrTable']['rows']if int(r['nItemID'])==tid and int(r['nLevel'])==level))
        def attr(table,position):
            return int(next(r['nAttrID']for r in tables[table]['rows']if int(r['nAttrPos'])==position and any(int(v['v'])==tid for v in r['arrays']['nItemIDArray'])))
        sub=attr('XinfaCanpianSubAttrTable',0);teji=attr('XinfaCanpianTejiAttrTable',0)
        row=dict(exp=0,prime_attr_id=prime(4),sub_attr_ids=[sub],teji_attr_ids=[])
        with self.assertRaises(ValueError):fragment.validate_item(tid,row)
        row['prime_attr_id']=prime(5);self.assertEqual(fragment.validate_item(tid,row),row)
        row['teji_attr_ids']=[teji]
        with self.assertRaises(ValueError):fragment.validate_item(tid,row)
        row['prime_attr_id']=prime(15);self.assertEqual(fragment.validate_item(tid,row),row)
        row['sub_attr_ids']=[attr('XinfaCanpianSubAttrTable',1)]
        with self.assertRaises(ValueError):fragment.validate_item(tid,row)
        row['sub_attr_ids']=[];row['teji_attr_ids']=[999999]
        with self.assertRaises(ValueError):fragment.validate_item(tid,row)


if __name__=='__main__':unittest.main()

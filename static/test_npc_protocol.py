import hashlib,json,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from npc_protocol import *

class NpcCodecTests(unittest.TestCase):
    def test_camp_nature_native_and_variable_name_wire(self):
        for name in ('','x','商人','邮差测试名字'):
            npc=NpcSpawn(0x2000000001234,7788,-112,345,678,2,name,1.25,15,0,71,(1,1),10,5)
            image=build_native_spawn_image(npc)
            self.assertEqual(struct.unpack_from('<ii',image,0x4ff5),(10,5))
            packet=build_npc_spawn(npc)
            offset=12+0x5c+len(name.encode('utf-8'))+1-7
            self.assertEqual(struct.unpack_from('>ii',packet,offset),(10,5))
        for field,value in [('camp',True),('nature',2**31),('camp',-2**31-1)]:
            kwargs={field:value}
            with self.assertRaises(ValueError):build_npc_spawn(NpcSpawn(0x2000000001234,7788,0,0,0,**kwargs))

    def test_native_fixture_exact_offsets(self):
        npc=NpcSpawn(0x2000000001234,7788,-112,345,678,2,'商人',1.25,15,0,71)
        b=build_native_spawn_image(npc)
        self.assertEqual(len(b),0x5fc6)
        self.assertEqual(struct.unpack_from('<iiiB',b,0x19),(-112,345,678,2))
        self.assertEqual(struct.unpack_from('<Q',b,0x132)[0],npc.actor)
        self.assertEqual(b[0x13a:0x15a].split(b'\0')[0],'商人'.encode())
        self.assertEqual(struct.unpack_from('<ifBb',b,0x15a),(7788,1.25,15,0))
        self.assertEqual(b[0x4eec],0)
        self.assertEqual(struct.unpack_from('<i',b,0x50b6)[0],71)
        self.assertEqual(b[0x50bf:0x50e3],bytes(36))

    def test_leave_wire(self):
        p=build_npc_leave(0x2000000001234)
        self.assertEqual(struct.unpack('>IIIQ',p),(20,0x597,0x597,0x2000000001234))

    def test_separate_puppet_namespace(self):
        for rid in (0,0x1000000001234,0x1f000000001234):
            with self.assertRaises(ValueError):build_npc_leave(rid)
            with self.assertRaises(ValueError):build_native_spawn_image(NpcSpawn(rid,7788,0,0,0))

    def test_native_name_capacity(self):
        with self.assertRaises(ValueError):build_native_spawn_image(NpcSpawn(0x2000000001234,7788,0,0,0,name='甲'*11))
        with self.assertRaises(ValueError):build_native_spawn_image(NpcSpawn(0x2000000001234,7788,0,0,0,name='a\0b'))

    def test_talk_request_identity(self):
        actor=0x1000000004321;npc=0x2000000001234
        p=struct.pack('>IIIIQI',36,0xcdc,0,99,actor,0xcdc)+struct.pack('>Q',npc)
        self.assertEqual(decode_npc_talk_request(p,actor),dict(action='talk',npc=npc))
        with self.assertRaises(ValueError):decode_npc_talk_request(p,actor+1)

    def test_talk_response_order(self):
        p=build_npc_talk_response(0x2000000001234,(777,888),alliance_id=2,manor_id=3)
        self.assertEqual(struct.unpack('>IIIQiBiiBBB',p),(36,0xce5,0xce5,0x2000000001234,0,2,777,888,2,3,0))
        self.assertEqual(len(build_npc_talk_response(0x2000000001234)),28)
        self.assertEqual(len(build_npc_leave_talk(0x2000000001234)),20)

    def test_talk_special_union_not_truncated(self):
        with self.assertRaises(ValueError):build_npc_talk_response(0x2000000001234,npc_type=10)
        with self.assertRaises(ValueError):build_npc_talk_response(0x2000000001234,(1,2,3,4))

    def test_function_request_exact_native_fields(self):
        actor=0x1000000004321;npc=0x2000000001234
        body=struct.pack('>QiIii',npc,1010202700,2,-1,3002)
        p=struct.pack('>IIIIQI',28+len(body),0x151a,0,99,actor,0x151a)+body
        self.assertEqual(decode_npc_function_request(p,actor),dict(npc=npc,function_id=1010202700,params=(-1,3002)))
        with self.assertRaises(ValueError):decode_npc_function_request(p,actor+1)
        with self.assertRaises(ValueError):decode_npc_function_request(p+b'\0',actor)
        broken=bytearray(p);struct.pack_into('>I',broken,40,6)
        with self.assertRaises(ValueError):decode_npc_function_request(broken,actor)

    def test_function_response_result_is_explicit(self):
        p=build_npc_function_response(0x2000000001234,1010202700,(-1,3002),error=-120008)
        self.assertEqual(struct.unpack('>IIIiQiIii',p),(40,0x1519,0x1519,-120008,0x2000000001234,1010202700,2,-1,3002))
        with self.assertRaises(TypeError):build_npc_function_response(0x2000000001234,1)
        with self.assertRaises(ValueError):build_npc_function_response(0x2000000001234,1,range(6),error=0)

    def test_shop_open_request_original_executor_layout(self):
        actor=0x1000000004321;npc=0x2000000001234
        p=struct.pack('>IIIIQIBQI',41,0x37de,0,99,actor,0x37de,1,npc,3014)
        self.assertEqual(decode_npc_shop_open_request(p,actor),dict(npc=npc,shop_id=3014))
        with self.assertRaises(ValueError):decode_npc_shop_open_request(p,actor+1)

    def test_shop_open_stock_wire_offsets(self):
        stock=NpcShopStock(7788,2,3,4,5,(11,12,13),(21,22,23),24)
        p=build_npc_shop_open_response(0x2000000001234,3014,(stock,),error=0,dynamic=1,next_refresh=31,shop_type=2,type_count=3,next_buy=32)
        self.assertEqual(len(p),89)
        self.assertEqual(struct.unpack_from('>III B Q I i B I B i i I',p),(89,0x37dd,0x37dd,1,0x2000000001234,3014,0,1,31,2,3,32,1))
        self.assertEqual(struct.unpack_from('>iHHHI7i',p,47),(7788,2,3,4,5,11,12,13,21,22,23,24))
        self.assertEqual(len(build_npc_shop_open_response(0x2000000001234,3014,error=-120008)),47)
        with self.assertRaises(ValueError):build_npc_shop_open_response(0x2000000001234,3014,(stock,)*1801,error=0)

    def test_shop_buy_request_native_layout_and_identity(self):
        actor=0x1000000004321;npc=0x2000000001234
        p=struct.pack('>IIIIQI B Q I i I',49,0x37de,0,99,actor,0x37de,2,npc,3014,7788,3)
        self.assertEqual(decode_npc_shop_buy_request(p,actor),dict(npc=npc,shop_id=3014,shelf_id=7788,count=3))
        with self.assertRaises(ValueError):decode_npc_shop_buy_request(p,actor+1)
        for offset,value in [(28,1),(45,0)]:
            bad=bytearray(p)
            if offset==28:bad[offset]=value
            else:struct.pack_into('>I',bad,offset,value)
            with self.assertRaises(ValueError):decode_npc_shop_buy_request(bad,actor)

    def test_shop_buy_response_is_ack_without_inventory(self):
        p=build_npc_shop_buy_response(0x2000000001234,3014,7788,3,stock=47,error=0,next_buy=51)
        self.assertEqual(struct.unpack('>III B Q I i I i i i',p),(45,0x37dd,0x37dd,2,0x2000000001234,3014,7788,3,47,51,0))
        with self.assertRaises(TypeError):build_npc_shop_buy_response(0x2000000001234,3014,7788,3,error=0)
        with self.assertRaises(ValueError):build_npc_shop_buy_response(0x2000000001234,3014,7788,3,stock=-2,error=0)

    def test_spawn_original_encoder_fixture(self):
        npc=NpcSpawn(0x2000000001234,7788,-112,345,678,2,'商人',1.25,15,0,71)
        source=Path(__file__).parent/'npc/spawn_encoded_fixture.bin'
        self.assertEqual(build_npc_spawn(npc)[12:],source.read_bytes())

    def test_spawn_dynamic_name_and_hp_offsets(self):
        npc=NpcSpawn(0x2000000005678,7789,112,346,679,3,'x',2.25,16,1,72,(200,300))
        b=build_npc_spawn(npc)[12:]
        delta=len(b'x\0')-len('商人'.encode()+b'\0')
        self.assertEqual(struct.unpack_from('>iiiB',b,0x19),(112,346,679,3))
        self.assertEqual(struct.unpack_from('>Q',b,0x2e)[0],npc.actor)
        self.assertEqual(struct.unpack_from('>I',b,0x36)[0],2)
        self.assertEqual(b[0x3a:0x3c],b'x\0')
        self.assertEqual(struct.unpack_from('>ifBb',b,0x41+delta),(7789,2.25,16,1))
        self.assertEqual(struct.unpack_from('>IBii',b,0x84+delta),(1,1,200,300))
        self.assertEqual(struct.unpack_from('>i',b,0x89+delta+8)[0],72)
        self.assertEqual(len(b),1349+delta+8)

    def test_lord_original_codec_variants_and_independent_owner_segment(self):
        from dataclasses import replace
        evidence=Path(__file__).parent/'mall/fashion_resources/npc_lord_wire_variants_20261112.json'
        raw=evidence.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),'5cd2c88899f60767fecdc048bc989c1f3f596822f507bea7bff71485914d9bee')
        proof=json.loads(raw);self.assertFalse(proof['native_execution']);self.assertEqual(len(proof['cases']),8)
        for case in proof['cases']:
            with self.subTest(name=case['name'],hp=case['hp']):
                base=NpcSpawn(0x2000000001234,7788,-112,345,678,2,case['name'],1.25,15,0,71,case['hp'])
                lord=int(case['lord_value'],16);npc=replace(base,lord_rid=lord)
                before=build_npc_spawn(base)[12:];after=build_npc_spawn(npc)[12:]
                self.assertEqual(hashlib.sha256(before).hexdigest(),case['base_sha256'])
                self.assertEqual(hashlib.sha256(after).hexdigest(),case['variant_sha256'])
                self.assertEqual(struct.unpack_from('>Q',after,case['lord_wire_offset'])[0],lord)
                self.assertEqual(after[case['owner_wire_offset']:case['owner_wire_offset']+16],bytes(16))
                image=build_native_spawn_image(npc);plain=build_native_spawn_image(base)
                self.assertEqual(struct.unpack_from('<Q',image,0x53d6)[0],lord)
                self.assertEqual(image[:0x53d6]+image[0x53de:],plain[:0x53d6]+plain[0x53de:])

    def test_lord_codec_rejects_values_outside_original_u64(self):
        for value in(True,-1,2**64,'123'):
            with self.subTest(value=value),self.assertRaisesRegex(ValueError,'lord RID'):
                build_npc_spawn(NpcSpawn(0x2000000001234,7788,0,0,0,lord_rid=value))

    def test_compact_position_wire(self):
        p=build_npc_position_sync(0x2000000001234,0x123456,0x789abc,0xdef012,2)
        self.assertEqual(len(p),32)
        self.assertEqual(p[20:],bytes.fromhex('123456789abcdef012020000'))
        with self.assertRaises(ValueError):build_npc_position_sync(0x2000000001234,-1,0,0)

if __name__=='__main__':unittest.main()

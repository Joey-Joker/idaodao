"""角色详情两组帮派/盟会信息由原客户端decoder验证。"""
import json
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'static/mall')]
from actor_detail_protocol import build_actor_row,build_social_state,social_fields,_BASIC,_EXTENDED
from build_create_role_probe import cs
from emulate_empty_actor import CPU,OUTPUT


class ActorDetailSocialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.role=json.loads((ROOT/'offline_roles.json').read_text(encoding='utf8'))['roles'][0]

    def test_nonmember_bytes_keep_existing_profile(self):
        role=self.role;name=role['name'].encode();model=bytes.fromhex(role['model'])
        before=(bytes([role['level']])+cs(name)+model[:48]+bytes([role['career']])+
                _BASIC[55:63]+cs(name)+_BASIC[68:72]+b'\1'+_BASIC[73:]+_EXTENDED[:1]+model[48:]+_EXTENDED[217:])
        self.assertEqual(build_actor_row(role),before)

    def test_original_basic_and_extended_decoders_keep_same_social_identity(self):
        role=dict(self.role,name='角色中文',family_id=0x7100000000000031,family_name='归云帮',
                  family_duty=1,family_logo=3,family_word='云',alliance_id=6,alliance_duty=4,
                  badge_display=1,union_id=478,union_name='天外联盟',union_word='天外',union_duty=2)
        row=build_actor_row(role)
        basic=CPU(row);result,size=basic.run(0x3aca450)
        self.assertEqual(result,0)
        extended=CPU(row[size:]);self.assertEqual(extended.run(0x3acc160),(0,len(row)-size))
        for cpu,family,alliance in ((basic,0x6245,0x62d2),(extended,0x897,0xc25)):
            self.assertEqual(cpu.read(OUTPUT+family,8),role['family_id'])
            self.assertEqual(cpu.bytes(OUTPUT+family+8,32).split(b'\0')[0],role['family_name'].encode())
            self.assertEqual(cpu.read(OUTPUT+family+0x28,4),1)
            self.assertEqual(cpu.read(OUTPUT+family+0x2c,4),3)
            self.assertEqual(cpu.bytes(OUTPUT+family+0x30,7).split(b'\0')[0],role['family_word'].encode())
            self.assertEqual(cpu.read(OUTPUT+family+0x47,4),1)
            union = OUTPUT+family+0x51
            self.assertEqual(cpu.read(union,8),478)
            self.assertEqual(cpu.read(union+0x28,4),2)
            self.assertEqual(cpu.bytes(union+0x35,7),'天外'.encode()+b'\0')
            self.assertEqual(cpu.read(OUTPUT+alliance,1),6)
            self.assertEqual(cpu.read(OUTPUT+alliance+1,1),4)
            self.assertEqual(cpu.bytes(OUTPUT+alliance+2,14),bytes(14))

    def test_alliance_without_family_and_model_variants(self):
        model=bytes.fromhex(self.role['model']);model=model[:136]+bytes(4)+model[-124:]
        role=dict(self.role,model=model.hex(),alliance_id=5,alliance_duty=4)
        row=build_actor_row(role);basic=CPU(row);result,size=basic.run(0x3aca450)
        self.assertEqual(result,0)
        extended=CPU(row[size:]);self.assertEqual(extended.run(0x3acc160),(0,len(row)-size))
        for cpu,family,alliance in ((basic,0x6245,0x62d2),(extended,0x897,0xc25)):
            self.assertEqual(cpu.read(OUTPUT+family,8),0)
            self.assertEqual(cpu.bytes(OUTPUT+alliance,2),b'\5\4')

    def test_social_state_original_decoder_restores_and_clears_membership(self):
        actor=0x10000034fa031
        for role in ({'family_id':0x7100000000000031,'family_name':'归云帮',
                      'family_duty':1,'family_logo':3,'family_word':'云',
                      'alliance_id':6,'alliance_duty':4,'union_id':987,'union_word':'归云','badge_display':1},{}):
            packet=build_social_state(actor,role)
            self.assertEqual(int.from_bytes(packet[:4],'big'),len(packet))
            self.assertEqual(packet[4:12],bytes.fromhex('00000da300000da3'))
            cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3ade570),(0,len(packet)-12))
            self.assertEqual(cpu.read(OUTPUT,8),actor)
            self.assertEqual(cpu.bytes(OUTPUT+8,3),b'\x03\x00\x25')
            self.assertEqual(cpu.read(OUTPUT+0xb,8),role.get('union_id',0))
            self.assertEqual(cpu.bytes(OUTPUT+0xb+0x35,7).split(b'\0')[0],role.get('union_word','').encode())
            base = OUTPUT+0xb+2*0x4d85
            self.assertEqual(cpu.read(base-1,1),4)
            self.assertEqual(cpu.read(base,8),role.get('family_id',0))
            self.assertEqual(cpu.bytes(base+8,32).split(b'\0')[0],role.get('family_name','').encode())
            self.assertEqual(cpu.read(base+0x28,4),role.get('family_duty',0))
            self.assertEqual(cpu.read(base+0x2c,4),role.get('family_logo',0))
            self.assertEqual(cpu.bytes(base+0x30,7).split(b'\0')[0],role.get('family_word','').encode())
            self.assertEqual(cpu.read(base+0x47,4),role.get('badge_display',0))
            self.assertEqual(cpu.read(OUTPUT+0xa+0x4d85,1),31)
            self.assertEqual(cpu.bytes(OUTPUT+0xb+0x4d85,16),bytes((role.get('alliance_id',0),role.get('alliance_duty',0)))+bytes(14))

    def test_peer_entry_keeps_current_family_union_badges_and_faction(self):
        from native_raid_actor_protocol import build_enter

        role = dict(self.role, actor_id=0x10000034fa031, union_id=478, union_name='天外盟约', union_word='天外',
                    union_duty=0, family_id=298, family_name='归云帮', family_word='归云', family_logo=2,
                    family_duty=1, badge_display=1, alliance_id=6, alliance_duty=4)
        packet = build_enter(role,(100,200,0,0),direction=0.,speed_info=(200,100,0,0,0),
                             powers={0:(300,300)},equipment=(0,)*51,social=social_fields(role))
        cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3ac6c70),(0,len(packet)-12))
        self.assertEqual(cpu.read(OUTPUT+0x7f2,8),298)
        self.assertEqual(cpu.read(OUTPUT+0x7f2+0x47,4),1)
        self.assertEqual(cpu.bytes(OUTPUT+0x7f2+0x30,7),'归云'.encode()+b'\0')
        self.assertEqual(cpu.read(OUTPUT+0x843,8),478)
        self.assertEqual(cpu.bytes(OUTPUT+0x843+0x35,7),'天外'.encode()+b'\0')
        self.assertEqual(cpu.bytes(OUTPUT+0x5e94,2),b'\6\4')


if __name__=='__main__':
    unittest.main()

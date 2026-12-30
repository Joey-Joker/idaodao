"""Independent wire/position regressions for original ActorInfo stAvator."""
from pathlib import Path
from types import SimpleNamespace
import struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import role_appearance_protocol as p
from build_create_role_probe import Reader,encode_info


def actor(name=b'offline',count=0):
    model=bytes(136)+struct.pack('>i',count)+bytes(count*40+124)
    capture={'name':name,'model':model,'model_count':count,'career':4}
    args=SimpleNamespace(actor_id=0x10000034fa033,newbie_flag=0,level=130,
                         map_id=101,map_x=10,map_y=20,create_time=123)
    return encode_info(capture,args)


class RoleAppearanceTests(unittest.TestCase):
    def test_original_empty_profile_byte_exact(self):
        self.assertEqual(p.encode_avatar([0]*44,ext_count=0),bytes(186))
        self.assertEqual(p.decode_avatar(bytes(186))['equipment'],(0,)*51)

    def test_position44_to50_have_original_extension_order(self):
        ids=tuple(range(1000,1051));wire=p.encode_avatar(ids)
        self.assertEqual(wire[:176],struct.pack('>44i',*ids[:44]))
        self.assertEqual(wire[176:182],bytes(6))
        self.assertEqual(wire[182:],struct.pack('>8i',7,*ids[44:]))
        self.assertEqual(p.decode_avatar(wire)['equipment'],ids)

    def test_hair_pose_and_body_positions_are_not_fashion_indices(self):
        ids=[0]*51
        for pos in (16,17,18,23,33,44,49,50):ids[pos]=100000+pos
        decoded=p.decode_avatar(p.encode_avatar(ids))['equipment']
        self.assertEqual(decoded,tuple(ids))
        self.assertEqual(decoded[33],100033)
        self.assertEqual(decoded[50],100050)

    def test_dynamic_actor_span_preserves_model_and_other_fields(self):
        for name,count in ((b'a',0),('长名字'.encode(),3)):
            original,offsets=actor(name,count)
            field=next(x for x in offsets if x['field']=='stAvator')
            self.assertEqual(p.actor_avatar_span(original),(field['offset'],field['offset']+field['size']))
            ids=[0]*51;ids[18]=12345;ids[50]=54321
            changed=p.replace_actor_info_avatar(original,ids)
            start,end=p.actor_avatar_span(changed)
            self.assertEqual(start,field['offset'])
            self.assertEqual(changed[:start],original[:start])
            self.assertEqual(changed[end:],original[field['offset']+field['size']:])
            self.assertEqual(p.decode_avatar(changed[start:end])['equipment'],tuple(ids))
            rd=Reader(changed[start:]);p.read_avatar(rd)
            self.assertEqual(rd.pos,214)

    def test_extension_count_and_truncation_guards(self):
        ids=[0]*51;ids[50]=1
        for count in (-1,8,True):
            with self.assertRaises(ValueError):p.encode_avatar(ids,ext_count=count)
        with self.assertRaises(ValueError):p.encode_avatar(ids,ext_count=6)
        for count in (-1,8):
            with self.assertRaises(ValueError):p.decode_avatar(bytes(182)+struct.pack('>i',count))
        wire=p.encode_avatar(ids)
        for bad in (wire[:-1],wire+b'\0'):
            with self.assertRaises(ValueError):p.decode_avatar(bad)

    def test_unknown_nested_profiles_are_not_silently_skipped(self):
        for offset in (176,177,181):
            bad=bytearray(186);bad[offset]=1
            with self.assertRaises(ValueError):p.decode_avatar(bytes(bad))
        for ids in ([0]*43,[0]*52,[False]*51,[2**31]*51):
            with self.assertRaises(ValueError):p.encode_avatar(ids)


if __name__=='__main__':unittest.main()

"""Map/position edits preserve native variable-length identity and attributes."""
import copy,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from build_create_role_probe import records_from_file
from build_scene_probe import decode_scene
from role_scene import build_role_scene
from career_profiles import load_profiles

ROOT=Path(__file__).resolve().parents[1]

class SceneLocationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template=next(p for m,d,p in records_from_file(ROOT/'player_speed_candidate.dat') if m==0x3fd and d==0)
        cls.base=decode_scene(cls.template)
        from build_create_role_probe import Reader
        r=Reader(cls.template);r.take(32);r.string();cls.model=r.model()[0]
        p=load_profiles()[5]
        cls.args=dict(uid=cls.base['uid'],actor=cls.base['actor'],name='跨图测试',model=cls.model,career=5,
            primary=p['primary'],fight=p['fight'],powers=p['powers'])
    def test_full_location_roundtrip_preserves_other_scene_data(self):
        location=dict(map_id=10002,x=308359,y=132737,z=1234,layer=2,direction=1.25)
        result=decode_scene(build_role_scene(self.template,**self.args,location=location))
        for k,v in location.items():self.assertEqual(result[k],v)
        self.assertEqual(result['name'],'跨图测试');self.assertEqual(result['initial_name'],'跨图测试')
        self.assertEqual(result['weather'],self.base['weather'])
        self.assertEqual(result['power_points'],self.args['powers'])
    def test_absent_location_retains_original_map_and_position(self):
        result=decode_scene(build_role_scene(self.template,**self.args))
        for key in ('map_id','x','y','z','layer','direction'):self.assertEqual(result[key],self.base[key])
    def test_invalid_location_is_rejected_before_packet(self):
        for location in ({'map_id':0},{'x':True},{'z':2**31},{'layer':256},{'direction':float('nan')},{'extra':1}):
            with self.subTest(location=location),self.assertRaises(ValueError):
                build_role_scene(self.template,**self.args,location=location)
    def test_private_instance_id_uses_original_scene_field(self):
        iid=0x123456789abcdef0
        result=decode_scene(build_role_scene(self.template,**self.args,instance_id=iid))
        self.assertEqual(result['instance'],iid)
        self.assertEqual(result['map_id'],self.base['map_id'])
        for value in (-1,2**64,True):
            with self.assertRaises(ValueError):build_role_scene(self.template,**self.args,instance_id=value)

if __name__=='__main__':unittest.main()

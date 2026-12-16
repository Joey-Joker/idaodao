from pathlib import Path
import sys,struct,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_zhenwu_shadow import ZhenwuShadow,CareerPuppet,shadow_actor_id
from native_movement_state import MovementState

class ShadowTests(unittest.TestCase):
    def test_original_gender_configs_once_after_owned_ground_sample(self):
        for gender,config in ((0,10),(1,15),(2,20)):
            with self.subTest(gender=gender):
                events=[];owner=0x10000034fa034
                role=dict(actor_id=owner,career=0,model=gender.to_bytes(4,'big').hex())
                shadow=ZhenwuShadow(role,lambda *a,**kw:events.append((a,kw)))
                m=MovementState(owner,(269100,362800,5640,0))
                self.assertEqual(shadow.on_ground_sample(m),[])
                m.sampled=True;p=shadow.on_ground_sample(m)[0]
                self.assertEqual(struct.unpack_from('>QQIBBBiiiB',p,24),(shadow.actor,owner,config,2,0,0,*m.position))
                self.assertEqual(p[23],4)
                for n,index in enumerate((0,1,3,4)):
                    self.assertEqual(struct.unpack_from('>QQIBBBiiiB',p,24+36*n),
                        (shadow_actor_id(owner,index),owner,config+index,2,0,index,*m.position))
                self.assertEqual(len(p),24+36*4)
                self.assertEqual(shadow.on_ground_sample(m),[])
                self.assertEqual(len(events),1)
    def test_foreign_sample_and_other_career_rejected(self):
        r=dict(actor_id=1,career=0,model='00000000');s=ZhenwuShadow(r,lambda *a,**kw:None)
        m=MovementState(2,(1,2,3,0));m.sampled=True
        with self.assertRaises(ValueError):s.on_ground_sample(m)
        with self.assertRaises(ValueError):ZhenwuShadow(dict(r,career=2),lambda *a,**kw:None)
    def test_tangmen_original_first_puppet_gender_configs(self):
        for gender,config in ((0,1),(1,3),(2,5)):
            with self.subTest(gender=gender):
                s=CareerPuppet(dict(actor_id=1,career=4,model=gender.to_bytes(4,'big').hex()),lambda *a,**kw:None)
                m=MovementState(1,(100,200,30,0));m.sampled=True
                p=s.on_ground_sample(m)[0]
                self.assertEqual(struct.unpack_from('>QQIBBBiiiB',p,24),(s.actor,1,config,2,0,0,100,200,30,0))
                self.assertEqual(s.on_ground_sample(m),[])
    def test_slots_have_distinct_stable_puppet_rids(self):
        owners=(0x10000034fa034,0x10000034fa035)
        rids=[shadow_actor_id(owner,index)for owner in owners for index in(0,1,3,4)]
        self.assertEqual(len(rids),len(set(rids)))
        self.assertTrue(all(rid>>48==0x1f for rid in rids))
        self.assertEqual(shadow_actor_id(owners[0]),0x1f0000034fa034)
        self.assertEqual(shadow_actor_id(owners[0],3),shadow_actor_id(owners[0],3))
    def test_added_presentation_slots_match_original_gender_rows_and_leave_dynamic_slots_free(self):
        from native_career_puppet_owner import resource_catalog,GENDERS
        source=resource_catalog()['rows']
        careers={7:('AC_BAIHUA',(0,2,3)),8:('AC_SHENDAO',(0,1)),9:('AC_YIHUA',(1,)),13:('AC_WANXIANG',(0,))}
        for career,(name,indices)in careers.items():
            for gender in(0,1,2):
                with self.subTest(career=career,gender=gender):
                    owner=0x10000034fa034+career
                    s=CareerPuppet(dict(actor_id=owner,career=career,model=gender.to_bytes(4,'big').hex()),lambda *a,**kw:None)
                    m=MovementState(owner,(100,200,30,0));m.sampled=True
                    packet=s.on_ground_sample(m)[0]
                    states=[struct.unpack_from('>QQIBBBiiiB',packet,24+36*i)for i in range(packet[23])]
                    self.assertEqual(tuple(row[5]for row in states),indices)
                    self.assertEqual((s.actor,s.config),(states[0][0],states[0][2]))
                    for actor,actual_owner,config,state,selectable,index,*position in states:
                        row=source[config]
                        self.assertEqual((row['m_eMasterType'],row['m_eMasterCareer'],row['m_eMasterSex'],int(row['m_nConfigIdx'])),
                                         ('PMT_PLAYER',name,GENDERS[gender],index))
                        self.assertEqual((actual_owner,state,selectable,tuple(position)),(owner,2,0,m.position))
                        self.assertEqual(actor>>48,0x1f)
                    if career==9:
                        self.assertNotIn(shadow_actor_id(owner),{row[0]for row in states})
        with self.assertRaises(ValueError):
            CareerPuppet(dict(actor_id=1,career=12,model='00000000'),lambda *a,**kw:None)
    def test_reset_waits_for_new_scene_sample(self):
        owner=0x10000034fa034
        s=ZhenwuShadow(dict(actor_id=owner,career=0,model='00000000'),lambda *a,**kw:None)
        m=MovementState(owner,(100,200,30,0));m.sampled=True
        self.assertEqual(len(s.on_ground_sample(m)),5)
        s.reset();new=MovementState(owner,(500,600,70,1))
        self.assertEqual(s.on_ground_sample(new),[])
        new.sampled=True;packets=s.on_ground_sample(new)
        self.assertEqual(len(packets),5)
        for i in range(4):self.assertEqual(struct.unpack_from('>iiiB',packets[0],24+i*36+23),new.position)

    def test_original_appearance_applied_to_each_shadow_for_its_scene_lifetime(self):
        owner=0x10000034fa034
        s=ZhenwuShadow(dict(actor_id=owner,career=0,model='00000000'),lambda *a,**kw:None)
        m=MovementState(owner,(100,200,0,0));m.sampled=True
        packets=s.on_ground_sample(m)
        self.assertEqual(int.from_bytes(packets[0][4:8],'big'),0xda3)
        for (index,actor,config),packet in zip(s.bindings,packets[1:]):
            self.assertEqual(int.from_bytes(packet[4:8],'big'),0x161)
            self.assertEqual(struct.unpack_from('>QiIQIBIHBB',packet,12),
                (actor,1,180001,owner,0x53560000+index,1,0,1,0,0))
        self.assertEqual(s.on_ground_sample(m),[])

    def test_other_static_career_slots_receive_their_own_original_appearance(self):
        from native_career_puppet_owner import resource_catalog
        for career in (4,7,8,9,13):
            for gender in (0,1,2):
                s=CareerPuppet(dict(actor_id=99,career=career,model=gender.to_bytes(4,'big').hex()),lambda *a,**kw:None)
                m=MovementState(99,(100,200,30,0));m.sampled=True
                packets=s.on_ground_sample(m)
                self.assertEqual(len(packets),1+len(s.bindings))
                for (index,actor,config),packet in zip(s.bindings,packets[1:]):
                    self.assertEqual(int.from_bytes(packet[12:20],'big'),actor)
                    self.assertEqual(int.from_bytes(packet[24:28],'big'),int(resource_catalog()['rows'][config]['m_nBuffID']))
                self.assertEqual(s.on_ground_sample(m),[])

if __name__=='__main__':unittest.main()

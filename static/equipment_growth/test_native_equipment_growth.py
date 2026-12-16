from pathlib import Path
import copy,struct,sys,unittest
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import native_equipment_growth as g

def progress():
    return dict(slots=[dict(jinggong_level=0,jinggong_exp=0,zhuomo_level=0,zhuomo_exp=0,
        langwen=[[1,7]],teji_id=0,teji_exp=0,fumo=[])for _ in range(13)],jinggong_cd=0,zhuomo_cd=0,
        cur_fumo_plan=0,fumo_has_delete=0,teji_has_delete=0,switch_state=1)
def role(tid=10701001,level=130,count=600):
    return dict(level=level,career=5,actor_id=659,inventory=[dict(template_id=tid,guid=17,position=5,container=2,count=count,subtype=0)])
def command(action='jinggong',count=1,slot=0):return dict(action=action,slot=slot,material_container=2,material_position=5,count=count)

class EquipmentGrowthTests(unittest.TestCase):
    def test_original_material_boundary_rates(self):
        m=g.resources()['EquipMaterialTable'][0]
        self.assertEqual([g.gain(m,n,'jinggong')for n in (0,14,15,21,22)],[20,20,10,10,0])
        self.assertEqual([g.gain(m,n,'zhuomo')for n in (0,9,10,24,25,34,35)],[30,30,20,20,10,10,0])
    def test_real_three_materials_cross_level_exact_price_and_purity(self):
        p=progress();r=role();before=copy.deepcopy((p,r));out=g.quote(r,p,command(count=3),1000)
        self.assertEqual(out['progress']['slots'][0]['jinggong_level'],1)
        self.assertEqual(out['progress']['slots'][0]['jinggong_exp'],10)
        self.assertEqual(out['costs'],{'silver_total':3000})
        self.assertEqual(out['consumes'],[dict(guid=17,count=3)])
        self.assertEqual(out['progress']['jinggong_cd'],0)
        self.assertEqual((p,r),before)
        for key in ('langwen','fumo','teji_id','teji_exp'):self.assertEqual(out['progress']['slots'][0][key],p['slots'][0][key])
    def test_current_level_caps_and_surplus_material_preservation(self):
        p=progress();p['slots'][0].update(jinggong_level=99,jinggong_exp=4999)
        target=g._rows('jinggong')[0][100];p['slots'][0]['jinggong_exp']=target['nExp']-1
        out=g.quote(role(2460278),p,command(count=10),1000)
        self.assertEqual(out['progress']['slots'][0]['jinggong_level'],100)
        self.assertEqual(out['consumes'][0]['count'],1)
        with self.assertRaises(ValueError):g.quote(role(2460278),out['progress'],command(),1000)
    def test_high_rank_real_cd_is_charged_from_eligible_new_xp(self):
        p=progress();p['slots'][0].update(zhuomo_level=50,zhuomo_exp=289900)
        out=g.quote(role(2460278,level=136),p,command('zhuomo',5),1000)
        self.assertEqual(out['growth_result']['cooldown_added'],115)
        self.assertEqual(out['progress']['zhuomo_cd'],1115)
        self.assertEqual((out['progress']['slots'][0]['zhuomo_level'],out['progress']['slots'][0]['zhuomo_exp']),(51,0))
        self.assertEqual(out['costs']['silver_total'],25000)
    def test_original_fatigue_limits_and_invalid_material_reject(self):
        p=progress();p['jinggong_cd']=605801
        with self.assertRaises(ValueError):g.quote(role(),p,command(),1000)
        for r,c in ((role(count=1),command(count=2)),(role(tid=1),command()),(role(),dict(command(),material_container=1))):
            with self.assertRaises(ValueError):g.quote(r,progress(),c,1000)
    def test_source_specific_jinggong_attribute_and_zhuomo_rows(self):
        p=progress();p['slots'][0]['jinggong_level']=1;p['slots'][0]['zhuomo_level']=1
        values=g.jinggong_sources(p)
        self.assertEqual(len(values),1);self.assertEqual(sum(values[0]['fight']),10)
        self.assertAlmostEqual(g.zhuomo_coefficients(p)[0]['fAttrRate'],.005,places=7)
    def test_zhuomo_candidate_uses_actual_pvp_white_fixed_and_original_ratio(self):
        p=progress();p['slots'][3]['zhuomo_level']=45
        worn=[SimpleNamespace(template_id=4029006,container=8,position=3,guid=8)]
        out=g.zhuomo_white_candidate(p,worn)
        self.assertEqual(out[0]['primary'],[0]*6)
        self.assertEqual(out[0]['fight'][0],127) # 原云坠冠HP480，原45级rate .2649999857。
        self.assertEqual({r['field']for r in out[0]['fields']},{'nHpMax','fCritDamage'})
        self.assertEqual(out[0]['fields'][0]['value'],480)
    def test_zhuomo_blacklist_elements_primary_and_pve_are_excluded(self):
        from native_equipment_catalog import catalog
        row=catalog().row(4029006);raw=bytearray.fromhex(row['raw_hex'])
        for offset in (0x334,0x310,0x354,0x368,0x370):struct.pack_into('<i',raw,offset,10000)
        struct.pack_into('<f',raw,0x344,0)
        row['raw_hex']=raw.hex();fake=SimpleNamespace(row=lambda tid:copy.deepcopy(row))
        p=progress();p['slots'][3]['zhuomo_level']=1
        worn=[SimpleNamespace(template_id=4029006,container=8,position=3,guid=8)]
        result=g.zhuomo_white_candidate(p,worn,catalog=fake)[0]
        self.assertEqual(result['primary'],[0]*6)
        self.assertEqual(sum(result['fight']),50)
        self.assertEqual(result['fields'][0]['field'],'nHpMax')
        # 当前优先页的PVE帽覆盖同slot PVP帽，不能拿后备PVP白字加成。
        worn.append(SimpleNamespace(template_id=6003084,container=1,position=3,guid=9))
        self.assertEqual(g.zhuomo_white_candidate(p,worn),[])
        self.assertEqual(len(g.zhuomo_white_candidate(p,worn,active_container=8)),1)

if __name__=='__main__':unittest.main()

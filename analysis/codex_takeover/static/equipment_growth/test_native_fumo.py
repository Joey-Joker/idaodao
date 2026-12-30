from pathlib import Path
import copy,math,sys,unittest
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import native_fumo as f
from static.equipment_growth.test_native_equipment_growth import progress

def role():return dict(actor_id=659,career=5,level=130,inventory=[],equipped=[dict(template_id=6003084,container=1,position=3,guid=99)])
def command(action='fumo_reset',**extra):return dict(action=action,container=1,position=3,subposition=0,**extra)
def learned():
    p=progress();p['fumo_learned']=[[3,1,1]]
    return p

class NativeFumoTests(unittest.TestCase):
    def test_real_book_learning_consumes_exact_instance_and_preserves_shared_slots(self):
        book=next(r for r in f.resources()['EquipFumoLearnTable']if r['eEquipType']==1 and r['nLearnLevel']==1 and r['nEquipPosArray']==[3])
        r=role();r['inventory']=[dict(template_id=book['nItemID'],guid=41,count=2,container=2,position=7,subtype=0)]
        p=progress();before=copy.deepcopy((r,p));out=f.quote(r,p,dict(action='fumo_learn',container=2,position=7),100)
        self.assertEqual(out['progress']['fumo_learned'],[[3,1,1]])
        self.assertEqual(out['consumes'],[dict(guid=41,count=1)])
        self.assertEqual(out['progress']['slots'],p['slots']);self.assertEqual((r,p),before)
        with self.assertRaises(ValueError):f.quote(r,out['progress'],dict(action='fumo_learn',container=2,position=7),100)
    def test_source_auto_level_is_not_silently_guessed_as_only_rank_one(self):
        self.assertEqual(f.auto_learning_candidates(104),[])
        rows=f.auto_learning_candidates(105)
        self.assertEqual(len(rows),72);self.assertEqual({r['nLearnLevel']for r in rows},{1,2,3})
        self.assertEqual(f.state(progress()),[])
    def test_approved_production_creates_pending_without_mutating_input(self):
        p=learned();before=copy.deepcopy(p)
        result=f.quote(role(),p,command(),100)
        self.assertEqual(result['costs'],{'silver_total':1550})
        self.assertEqual(result['fumo_result']['score'],5)
        self.assertEqual(p,before)
    def test_first_original_range_has_five_point_growth_and_exact_cost(self):
        p=learned();before=copy.deepcopy(p)
        result=f.quote_reset_candidate(role(),p,command(),100,randbelow=lambda upper:0)
        self.assertEqual(result['costs'],{'silver_total':1550})
        self.assertEqual(result['fumo_result']['score'],5)
        self.assertEqual(result['fumo_result']['equip_type'],1)
        attr=result['fumo_result']['attr_id'];row=next(r for r in f.resources()['EquipFumoAttrTable']if r['nID']==attr)
        self.assertEqual(row['nSetID'],2201)
        self.assertLessEqual(row['nGongliMin'],5);self.assertGreaterEqual(row['nGongliMax'],5)
        self.assertEqual(p,before)
    def test_original_second_line_unlock_at_twenty(self):
        p=learned()
        with self.assertRaisesRegex(ValueError,'20'):f.quote_reset_candidate(role(),p,dict(command(),subposition=1),100)
        f._set(f._sub(p,3,1,0),0)[0]=20
        self.assertEqual(f.quote_reset_candidate(role(),p,dict(command(),subposition=1),100,randbelow=lambda upper:0)['fumo_result']['score'],5)
    def test_candidate_luck_threshold_and_pending_keep_replace(self):
        p=learned();old=f._set(f._sub(p,3,1,0),0);old[:]=[10,21340,0,0,3]
        result=f.quote_reset_candidate(role(),p,command(),100,randbelow=lambda upper:0)
        self.assertEqual(result['fumo_result']['score'],15)
        pending=result['progress'];before=copy.deepcopy(pending)
        replaced=f.quote(role(),pending,command('fumo_confirm',operation=1,plan=0),100)
        saved=f._set(f._sub(replaced['progress'],3,1,0),0)
        self.assertEqual(saved[:1],[15]);self.assertEqual(saved[2:],[0,0,0])
        self.assertEqual(pending,before)
        kept=f.quote(role(),pending,command('fumo_confirm',operation=0,plan=0),100)
        self.assertEqual(f._set(f._sub(kept['progress'],3,1,0),0),[10,21340,0,0,3])
    def test_original_inverse_budget_and_sparse_enum_mapping(self):
        pve=f.attribute_preview(21340,5,1,5)
        self.assertEqual({x['name']:x['value']for x in pve['attributes']},
            {'E_RES_ATTR_MAX_HP':33.0,'E_RES_ATTR_JIANXIN':2.0,'E_RES_ATTR_SUNSHINE_DEF':11.0})
        # PVP原固定功力2先扣除，余13/原系数1.6=8.125，原precision1截为8。
        pvp=f.attribute_preview(11101,15,2,5)
        self.assertEqual({x['name']:x['value']for x in pvp['attributes']},
            {'E_RES_ATTR_ZHANLI':2.0,'E_RES_ATTR_WAIGONG_AVOID_DMG_LVL':1.0,'E_RES_ATTR_SUNSHINE_ATK':8.0})
        avoid=next(x for x in pvp['attributes']if x['fumo_type']==95)
        self.assertEqual(avoid['wire_index'],96) # EF enum不是515 wire index。
        self.assertEqual(pvp['add_zhuomo_max'],3)
        self.assertAlmostEqual(pvp['unspent_budget'],.2,places=6)
    def test_every_original_attribute_row_has_resolved_weight_precision_and_type(self):
        sets={r['nSetID']:r['eEquipType']for r in f.resources()['EquipFumoSetTable']}
        for row in f.resources()['EquipFumoAttrTable']:
            with self.subTest(attr_id=row['nID']):
                preview=f.attribute_preview(row['nID'],row['nGongliMin'],sets[row['nSetID']],5)
                self.assertTrue(math.isfinite(preview['unspent_budget']))
                for attr in preview['attributes']:
                    self.assertTrue(0<=attr['wire_index']<169 and math.isfinite(attr['value']))
                    self.assertGreater(attr['precision'],0)
    def test_standard_sources_use_only_equipped_type_current_result_and_separate_rating(self):
        p=learned();f._set(f._sub(p,3,1,0),0)[:]=[5,21340,100,21341,0]
        worn=[SimpleNamespace(**row)for row in role()['equipped']]
        before=copy.deepcopy(p);out=f.sources(p,worn,5)
        self.assertEqual(len(out),1);source=out[0]
        self.assertEqual([(i,v)for i,v in enumerate(source['fight'])if v],[(0,33),(133,11)])
        self.assertEqual((source['explicit_rating'],source['explicit_pve_rating']),(0,2))
        self.assertEqual((source['fight'][91],source['fight'][99]),(0,0))
        self.assertEqual(p,before)
        self.assertEqual(f.sources(p,[],5),[])
        p['slots'][3]['fumo'][0][0]['sets'][0][1]=11101
        with self.assertRaisesRegex(ValueError,'不属于'):f.sources(p,worn,5)

if __name__=='__main__':unittest.main()

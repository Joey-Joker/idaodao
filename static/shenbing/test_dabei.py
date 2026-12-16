"""大悲赋原生升级事务、逐级属性与失败提示，仅使用临时存档。"""
from pathlib import Path
import copy,sys,tempfile,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static')]
from test_native_shenbing import TestMall,ACTOR,req,error,POLICIES
from native_shenbing import Shenbing
from native_shenbing_catalog import ShenbingCatalog
from native_shenbing_rewards import ShenbingRewards
from native_mall_catalog import MallCatalog
from native_items import NormalItem
from native_growth_profile import compose_profile
from career_profiles import load_profiles
from progression_state import scaled_powers


class DabeiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=ShenbingCatalog();cls.policies={**MallCatalog().policies,**POLICIES};cls.base=load_profiles(155)[0]

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.mall=TestMall(Path(self.tmp.name)/'role.json',policies=self.policies)
        state=copy.deepcopy(self.mall.store.state);state.equipped=[]
        state.wallets.update(silver=10**11,bound_silver=10**11,shenbing_soul=10**8)
        self.mall.store._commit(state);self.mall._restore();self.events=[];self.profiles=[];self.tick=0
        def prepare(progress):
            profile=compose_profile(self.base,self.mall.store.state,shenbing=progress)
            self.profiles.append(profile);return profile,scaled_powers(self.mall.store.state.powers,profile)
        self.handler=Shenbing(self.mall,dict(actor_id=ACTOR,career=0,level=155),'dabei',
            lambda event,**values:self.events.append(dict(event=event,**values)),
            catalog=self.catalog,wall_clock=lambda:1000,prepare_profile=prepare,rewards=ShenbingRewards())
        self.fund_materials('activate_shenbing',14)

    def send(self,mid,value):
        self.tick+=1;packet=req(mid,value,tick=self.tick)
        return packet,self.handler.handle_request(mid,packet)

    def fund_materials(self,action,value):
        q=self.catalog.quote(self.handler.role,self.mall.store.state.shenbing,dict(action=action,value=value),1000)
        state=copy.deepcopy(self.mall.store.state)
        state.items=[NormalItem(r['template_id'],100+i,r['count']+1,i)for i,r in enumerate(q['materials'])]
        self.mall.store._commit(state);self.mall._restore()
        return q

    def test_full_original_sixteen_levels_and_three_chapters_keep_current_effects(self):
        _,out=self.send(0x76c1,14);self.assertEqual(error(out[3]),0)
        for chapter_level in range(1,17):
            for zid in(1401,1402,1403):
                self.fund_materials('levelup_zhiliao',zid)
                _,out=self.send(0x76c7,zid);self.assertEqual(error(out[3]),0)
        for level in range(1,17):
            q=self.fund_materials('levelup_shenbing',14)
            packet,out=self.send(0x76c5,14);self.assertEqual(error(out[3]),0)
            profile=self.profiles[-1]
            self.assertIn(122501916+level,profile['skills'])
            self.assertEqual([s for s in profile['skills']if 122501917<=s<=122501932],[122501916+level])
            self.assertTrue(all(i.count==1 for i in self.mall.store.state.items if type(i)is NormalItem))
            saved=self.mall.store.path.read_bytes();self.handler.handle_request(0x76c5,packet)
            self.assertEqual(saved,self.mall.store.path.read_bytes())
        self.assertIn(6100206,[i.template_id for i in self.mall.store.state.items])
        self.assertEqual(self.mall.store.state.shenbing['rows'][14]['level'],16)

    def test_original_chapter_gate_explains_one_to_two_without_charging(self):
        state=copy.deepcopy(self.mall.store.state)
        state.shenbing['rows'][14]=dict(level=1,zhuhun=0,zhiliao={z:dict(level=1,timestamp=0)for z in(1401,1402,1403)})
        self.mall.store._commit(state);self.mall._restore();saved=self.mall.store.path.read_bytes()
        _,out=self.send(0x76c5,14)
        self.assertNotEqual(error(out[0]),0)
        self.assertIn('大悲赋升级条件：先将至少1个注解升至4级。'.encode(),out[1])
        self.assertEqual(saved,self.mall.store.path.read_bytes())

    def test_insufficient_material_and_money_have_distinct_truthful_notices(self):
        self.send(0x76c1,14)
        q=self.catalog.quote(self.handler.role,self.mall.store.state.shenbing,dict(action='levelup_zhiliao',value=1401),1000)
        saved=self.mall.store.path.read_bytes();_,out=self.send(0x76c7,1401)
        self.assertIn('神兵升级材料不足'.encode(),out[1]);self.assertEqual(saved,self.mall.store.path.read_bytes())
        state=copy.deepcopy(self.mall.store.state);state.wallets.update(silver=0,bound_silver=0)
        self.mall.store._commit(state);saved=self.mall.store.path.read_bytes();_,out=self.send(0x76c7,1401)
        self.assertIn('碎银和银两不足'.encode(),out[1]);self.assertEqual(saved,self.mall.store.path.read_bytes())

    def test_unknown_error_is_not_reported_as_a_material_shortage(self):
        with patch.object(self.handler.catalog,'quote',side_effect=__import__('native_purchase_store').PurchaseError('specific unhandled error')):
            _,out=self.send(0x76c1,14)
        self.assertEqual(len(out),1);self.assertNotEqual(error(out[0]),0)

    def test_save_failure_keeps_uncharged_state_and_does_not_publish_success(self):
        self.send(0x76c1,14);self.fund_materials('levelup_zhiliao',1401)
        before=copy.deepcopy(self.mall.store.state);saved=self.mall.store.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):self.send(0x76c7,1401)
        self.assertEqual(self.mall.store.state,before);self.assertEqual(self.mall.store.path.read_bytes(),saved)


if __name__=='__main__':unittest.main()

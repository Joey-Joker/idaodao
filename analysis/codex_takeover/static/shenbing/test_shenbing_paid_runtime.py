"""Real paid target rows require a composed executable profile before commit."""
from pathlib import Path
import copy,sys,tempfile,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static')]
from test_native_shenbing import TestMall,ACTOR,req,error,POLICIES
from native_shenbing import Shenbing
from native_shenbing_catalog import ShenbingCatalog
from native_purchase_store import ItemPolicy
from native_items import NormalItem
from native_growth_profile import compose_profile
from career_profiles import load_profiles
from progression_state import scaled_powers


class PaidRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=ShenbingCatalog();cls.base=load_profiles(155)[0]
    def case(self,sid,level,*,prepare=True):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        role=dict(actor_id=ACTOR,level=155,career=0)
        progress=dict(rows={sid:dict(level=level,zhuhun=int(level>16),zhiliao={z:dict(level=level+1,timestamp=0)
            for z in self.catalog.shenbing[sid]['m_nZhiliaoIdArray']})},qls_enabled=0,last_toggle=0)
        quote=self.catalog.quote(role,progress,dict(action='levelup_shenbing',value=sid),1000)
        policies=dict(POLICIES);items=[]
        for i,row in enumerate(quote['materials']):
            tid=row['template_id'];policies[tid]=ItemPolicy('normal',9999,allowed_flags=(0,1))
            items.append(NormalItem(tid,100+i,row['count']+5,i))
        mall=TestMall(Path(tmp.name)/'role.json',policies=policies,items=items)
        state=copy.deepcopy(mall.store.state);state.shenbing=progress;state.equipped=[];mall.store._commit(state);mall._restore()
        def project(progress):
            profile=compose_profile(self.base,mall.store.state,shenbing=progress)
            return profile,scaled_powers(mall.store.state.powers,profile)
        h=Shenbing(mall,role,'paid-source-test',lambda *a,**k:None,catalog=self.catalog,wall_clock=lambda:1000,
            prepare_profile=project if prepare else None)
        return h,quote
    def test_real_peacock_active_and_flying_knife_decorators_commit_original_cost_once(self):
        for sid,level in((10,11),(13,27),(16,3),(11,3),(12,3)):
            with self.subTest(sid=sid):
                h,q=self.case(sid,level);store=h.mall.store
                packet=req(0x76c5,sid,tick=level)
                with patch.object(store,'_commit',wraps=store._commit)as write:out=h.handle_request(0x76c5,packet)
                self.assertEqual(error(out[-1]),0);self.assertEqual(write.call_count,1)
                self.assertEqual(store.state.shenbing['rows'][sid]['level'],level+1)
                self.assertTrue(all(i.count==5 for i in store.state.items))
                raw=store.path.read_bytes();h.handle_request(0x76c5,packet);self.assertEqual(store.path.read_bytes(),raw)
    def test_missing_runtime_composition_rejects_before_any_cost(self):
        for sid,level in((10,11),(13,27),(11,3)):
            h,q=self.case(sid,level,prepare=False);raw=h.mall.store.path.read_bytes()
            out=h.handle_request(0x76c5,req(0x76c5,sid))
            self.assertNotEqual(error(out[0]),0);self.assertEqual(h.mall.store.path.read_bytes(),raw)
    def test_unrelated_profile_cannot_waive_known_decorator_guard(self):
        h,q=self.case(10,11);raw=h.mall.store.path.read_bytes()
        h.prepare_profile=lambda p:({},h.mall.store.state.powers)
        out=h.handle_request(0x76c5,req(0x76c5,10))
        self.assertNotEqual(error(out[0]),0);self.assertEqual(h.mall.store.path.read_bytes(),raw)
    def test_failed_save_keeps_materials_stats_progress_and_callback_unpublished(self):
        h,q=self.case(13,27);store=h.mall.store;raw=store.path.read_bytes();before=copy.deepcopy(store.state);called=[]
        h.post_commit=lambda p:called.append(p)
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):h.handle_request(0x76c5,req(0x76c5,13))
        self.assertEqual(store.path.read_bytes(),raw);self.assertEqual(store.state,before);self.assertEqual(called,[])

if __name__=='__main__':unittest.main()

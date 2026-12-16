"""Real1316 costs/profile, native level projection, isolated atomic role saves."""
from pathlib import Path
import copy,sys,tempfile,unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_native_shenbing import ACTOR,ROLE,TestMall,req,error,POLICIES
from native_items import NormalItem
from native_purchase_store import ItemPolicy,PurchaseError
from native_shenbing import Shenbing
from native_shenbing_catalog import ShenbingCatalog
from native_shenbing_fx import fulfilled_flags,FX_FLAGS


class PeacockFinalFXTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.path=Path(self.temp.name)/'role.json';self.events=[]
        self.catalog=ShenbingCatalog()
        self.policies=dict(POLICIES)|{tid:ItemPolicy('normal',9999,allowed_flags=(0,1)) for tid in (1082002,1082003)}
    def tearDown(self):self.temp.cleanup()
    def handler(self,*,prepare=None,post=None,items=None):
        mall=TestMall(self.path,policies=self.policies,items=items if items is not None else [
            NormalItem(1082002,701,405,0,flags=1),NormalItem(1082003,702,153,1)])
        handler=Shenbing(mall,ROLE,'fx-session',lambda event,**values:self.events.append((event,values)),
                        catalog=self.catalog,wall_clock=lambda:1000.,prepare_profile=prepare,post_commit=post)
        if 13 not in mall.store.state.shenbing['rows']:
            proposed=copy.deepcopy(mall.store.state)
            proposed.shenbing['rows'][13]=dict(level=15,zhuhun=0,zhiliao={
                zid:dict(level=16,timestamp=0) for zid in (1301,1302,1303)})
            mall.store._commit(proposed);mall._restore()
        return handler
    def upgrade(self,h):return h.handle_request(0x76c5,req(0x76c5,13,tick=16))
    def plan(self,h):return self.catalog.quote(ROLE,h.mall.store.state.shenbing,dict(action='levelup_shenbing',value=13),1000.)

    def test_actual_transition_costs_one_commit_no_extra_item_buff_or_wardrobe(self):
        h=self.handler();store=h.mall.store;before=copy.deepcopy(store.state)
        plan=self.plan(h)
        self.assertEqual(fulfilled_flags(self.catalog,plan,before.shenbing,dict(action='levelup_shenbing',value=13)),FX_FLAGS)
        with patch.object(store,'_commit',wraps=store._commit) as commit:
            packets=self.upgrade(h);self.assertEqual(commit.call_count,1)
        self.assertEqual([int.from_bytes(p[4:8],'big') for p in packets],[0x3e82,0x6cd,0x76c9,0x76c6])
        self.assertEqual(error(packets[-1]),0)
        self.assertEqual(store.state.items,[NormalItem(1082002,701,5,0,flags=1),NormalItem(1082003,702,3,1)])
        expected=copy.deepcopy(before);expected.items=copy.deepcopy(store.state.items)
        expected.shenbing['rows'][13]['level']=16;expected.shenbing_history=copy.deepcopy(store.state.shenbing_history)
        self.assertEqual(store.state,expected)
        self.assertEqual(packets[2],h.initial())
        self.assertEqual(self.events[-1][1]['rewards'],[])

    def test_relogin_and_duplicate_reproject_owned_rows_without_charging(self):
        h=self.handler();first=self.upgrade(h);raw=self.path.read_bytes();before=copy.deepcopy(h.mall.store.state)
        restarted=self.handler()
        with patch.object(self.catalog,'quote',side_effect=AssertionError('duplicate quote')):
            second=self.upgrade(restarted)
        self.assertEqual(first,second);self.assertEqual(second[2],restarted.initial())
        self.assertEqual(self.path.read_bytes(),raw);self.assertEqual(restarted.mall.store.state,before)

    def test_full_bag_does_not_require_space_for_display_item(self):
        items=[NormalItem(1082002,701,405,0),NormalItem(1082003,702,153,1)]+[
            NormalItem(100,800+i,1,i) for i in range(2,32)]
        h=self.handler(items=items);packets=self.upgrade(h)
        self.assertEqual(error(packets[-1]),0);self.assertEqual(len(h.mall.store.state.items),32)
        self.assertNotIn(1088013,[i.template_id for i in h.mall.store.state.items])

    def test_failed_save_or_profile_leaves_costs_progress_and_projection_unchanged(self):
        for stage in ('save','profile'):
            with self.subTest(stage=stage):
                self.path.unlink(missing_ok=True);applied=[]
                def prepare(progress):
                    if stage=='profile':raise PurchaseError('profile rejected')
                    return {},copy.deepcopy(h.mall.store.state.powers)
                h=self.handler(prepare=prepare,post=lambda profile:applied.append(profile));store=h.mall.store
                before=store.state;raw=self.path.read_bytes();initial=h.initial();restores=h.mall.restore_count
                if stage=='save':
                    with patch('native_purchase_store.os.replace',side_effect=OSError('disk full')):
                        with self.assertRaises(OSError):self.upgrade(h)
                else:self.assertNotEqual(error(self.upgrade(h)[0]),0)
                self.assertIs(store.state,before);self.assertEqual(self.path.read_bytes(),raw)
                self.assertEqual(h.initial(),initial);self.assertEqual(h.mall.restore_count,restores);self.assertEqual(applied,[])

    def test_original_child_gates_and_insufficient_materials_still_reject(self):
        for problem in ('children','materials'):
            with self.subTest(problem=problem):
                self.path.unlink(missing_ok=True);h=self.handler();state=copy.deepcopy(h.mall.store.state)
                if problem=='children':state.shenbing['rows'][13]['zhiliao'][1303]['level']=15
                else:state.items=[NormalItem(1082002,701,399,0),NormalItem(1082003,702,150,1)]
                h.mall.store._commit(state);h.mall._restore();before=h.mall.store.state;raw=self.path.read_bytes()
                self.assertNotEqual(error(self.upgrade(h)[0]),0)
                self.assertIs(h.mall.store.state,before);self.assertEqual(self.path.read_bytes(),raw)

    def test_tampered_fx_row_plan_or_other_row_never_gets_generic_permission(self):
        h=self.handler();progress=h.mall.store.state.shenbing;command=dict(action='levelup_shenbing',value=13)
        base=self.plan(h)
        for section,key,value in [('granted_flags','m_nFxItemId',1088014),('granted_flags','m_bFxActive',True),
                ('granted_flags','m_nBuffBehaviorId',300068),('granted_flags','m_nSkillDecoIdArray',[1]),
                ('granted_flags','m_nRewardId',41013),('costs','silver_total',1),('response','dst_level',17)]:
            with self.subTest(section=section,key=key):
                plan=copy.deepcopy(base);plan[section][key]=value
                with self.assertRaisesRegex(PurchaseError,'FX contract'):fulfilled_flags(self.catalog,plan,progress,command)
        for key,value in [('granted_skills',[122501915]),('materials',[])]:
            plan=copy.deepcopy(base);plan[key]=value
            with self.assertRaises(PurchaseError):fulfilled_flags(self.catalog,plan,progress,command)
        plan=copy.deepcopy(base);plan['target']['rows'][13]['zhuhun']=1
        with self.assertRaises(PurchaseError):fulfilled_flags(self.catalog,plan,progress,command)
        plan=copy.deepcopy(base);plan['source']['row_id']=1317
        self.assertFalse(fulfilled_flags(self.catalog,plan,progress,command))
        self.catalog.levels[13,16]['m_nMinActorLevel']=1
        with self.assertRaises(PurchaseError):fulfilled_flags(self.catalog,base,progress,command)

    def test_source_hash_is_checked_before_accepting_the_fx_contract(self):
        import native_shenbing_fx as fx
        h=self.handler();plan=self.plan(h);bad=Path(self.temp.name)/'changed.json';bad.write_text('{}')
        fx._original_row.cache_clear()
        try:
            with patch.object(fx,'DEFAULT_CATALOG',bad):
                with self.assertRaisesRegex(PurchaseError,'resource source'):
                    fulfilled_flags(self.catalog,plan,h.mall.store.state.shenbing,dict(action='levelup_shenbing',value=13))
        finally:fx._original_row.cache_clear()

    def test_real_level16_profile_and_powers_prepare_before_commit_for_all_careers(self):
        from career_profiles import load_profiles
        from native_shenbing_profile import compose_profile
        from progression_state import scaled_powers
        profiles=load_profiles(110)
        for career,base in profiles.items():
            with self.subTest(career=career):
                self.path.unlink(missing_ok=True);applied=[];holder={}
                def prepare(progress):
                    self.assertEqual(holder['h'].mall.store.state.shenbing['rows'][13]['level'],15)
                    profile=compose_profile(base,progress)
                    return profile,scaled_powers(holder['h'].mall.store.state.powers,profile)
                h=self.handler(prepare=prepare,post=lambda profile:applied.append(profile));holder['h']=h
                packets=self.upgrade(h);self.assertEqual(error(packets[-1]),0)
                self.assertEqual(len(applied),1);self.assertIn(122501916,applied[0]['skills'])
                self.assertEqual(applied[0],compose_profile(base,h.mall.store.state.shenbing))

    def test_real_session_upgrade_and_relogin_keep_actor_snapshot_and_attributes(self):
        from test_career_session_integration import CareerSessionTests,op
        from native_role_store import save_roles
        from native_purchase_store import Offer
        from build_full_attr_cache_probe import build_cache_sync
        from shenbing_protocol import build_shenbing_data,ShenbingState,ZhiliaoState
        c=CareerSessionTests();c.setUp()
        try:
            role=dict(c.session.roles.roles[0],career=5,level=110)
            save_roles(c.root/'offline_roles.json',[role]);session=c.fresh();c.login(session);c.select(session,role)
            store=session.active[2].store;state=copy.deepcopy(store.state)
            state.shenbing['rows'][13]=dict(level=15,zhuhun=0,zhiliao={
                zid:dict(level=16,timestamp=0) for zid in (1301,1302,1303)})
            for tid,count in ((1082002,400),(1082003,150)):
                store._deliver(state,Offer('temporary-original-material',tid,count,'points',0),1)
            store._commit(state)
            session=c.fresh();c.login(session);c.select(session,role)
            before=copy.deepcopy(session.active[2].store.state)
            packets=session.handle_request(0x76c5,req(0x76c5,13,tick=16,actor=role['actor_id']))
            mids=[op(p) for p in packets]
            self.assertLess(mids.index(0x76c9),mids.index(0x76c6))
            self.assertEqual(error(next(p for p in packets if op(p)==0x76c6)),0)
            expected=build_shenbing_data(role['actor_id'],[ShenbingState(13,16,tuple(
                ZhiliaoState(zid,16) for zid in (1301,1302,1303)))])
            self.assertEqual(next(p for p in packets if op(p)==0x76c9),expected)
            self.assertIn(122501916,session.profile['skills'])
            self.assertEqual(next(p for p in packets if op(p)==0x515),
                build_cache_sync(session.profile.get('primary_cache',session.profile['primary']),session.profile['fight']))
            after=copy.deepcopy(session.active[2].store.state)
            self.assertEqual(after.wallets,before.wallets)
            self.assertEqual(after.fashion_owned,before.fashion_owned);self.assertEqual(after.skill_books,before.skill_books)
            fresh=c.fresh();c.login(fresh);c.select(fresh,role)
            self.assertEqual(fresh.profile,session.profile);self.assertEqual(fresh.shenbing.initial(),expected)
            self.assertEqual(fresh.active[2].store.state,after)
        finally:c.tearDown()


if __name__=='__main__':unittest.main()

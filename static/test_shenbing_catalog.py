"""Independent resource quotes: original costs, ownership, cooldown and gates."""
import copy,struct,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_shenbing_catalog import ShenbingCatalog,ShenbingQuoteError
from shenbing_state import default_progress

ROLE={'level':110};NOW=1793370000
def request(action,value):return dict(action=action,value=value)
def state(level=0,children=None,zhuhun=0):
    return dict(rows={1:dict(level=level,zhiliao=copy.deepcopy(children or {}),zhuhun=zhuhun)},qls_enabled=0,last_toggle=0)

class ShenbingCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.catalog=ShenbingCatalog()
    def quote(self,progress,action,value=1,**kw):
        return self.catalog.quote(kw.get('role',ROLE),progress,request(action,value),kw.get('now',NOW))
    def error(self,code,progress,action,value=1,**kw):
        before=copy.deepcopy(progress)
        with self.assertRaises(ShenbingQuoteError) as caught:self.quote(progress,action,value,**kw)
        self.assertEqual(caught.exception.code,code);self.assertEqual(progress,before)

    def test_original_complete_resource_counts(self):
        self.assertEqual((len(self.catalog.shenbing),len(self.catalog.levels),len(self.catalog.zhiliao),len(self.catalog.child_levels)),(28,780,84,2256))
        self.assertTrue(all(row['m_nLevelup_cd']==0 for row in self.catalog.child_levels.values()))

    def test_activation_level_zero_is_owned_and_zero_count_legacy_items_are_free(self):
        progress=default_progress();before=copy.deepcopy(progress)
        plan=self.quote(progress,'activate_shenbing')
        self.assertEqual(progress,before)
        self.assertEqual(plan['target'],state())
        self.assertEqual(plan['costs'],dict(silver_total=0,shenbing_soul=15))
        self.assertEqual(plan['materials'],[]);self.assertEqual(plan['granted_skills'],[])
        self.assertEqual(plan['source']['row_id'],100)
        self.error('already_activated',plan['target'],'activate_shenbing')

    def test_original_minimum_actor_level_is_preserved(self):
        self.error('actor_level_required',default_progress(),'activate_shenbing',role={'level':78})
        self.assertEqual(self.quote(default_progress(),'activate_shenbing',role={'level':79})['response']['dst_level'],0)

    def test_first_upgrade_uses_target_level_cost_and_grants_original_skill(self):
        plan=self.quote(state(),'levelup_shenbing')
        self.assertEqual(plan['target']['rows'][1]['level'],1)
        self.assertEqual(plan['materials'],[dict(template_id=1082002,count=1)])
        self.assertEqual(plan['costs'],dict(silver_total=0,shenbing_soul=0))
        self.assertEqual(plan['granted_skills'],[122501709]);self.assertEqual(plan['source']['row_id'],101)

    def test_aggregate_chapter_threshold_counts_only_matching_parent_chapters(self):
        self.error('chapter_levels_required',state(1),'levelup_shenbing')
        self.error('chapter_levels_required',state(1,{101:dict(level=3,timestamp=0)}),'levelup_shenbing')
        p=self.quote(state(1,{101:dict(level=4,timestamp=0)}),'levelup_shenbing')
        self.assertEqual(p['response']['dst_level'],2)
        self.error('chapter_levels_required',p['target'],'levelup_shenbing')
        progress=copy.deepcopy(p['target']);progress['rows'][1]['zhiliao'][102]=dict(level=4,timestamp=0)
        self.assertEqual(self.quote(progress,'levelup_shenbing')['response']['dst_level'],3)

    def test_both_chapter_activation_entrypoints_use_level_one_costs(self):
        for action in ('activate_zhiliao','levelup_zhiliao'):
            p=self.quote(state(),'levelup_zhiliao' if action=='levelup_zhiliao' else action,101)
            self.assertEqual(p['target']['rows'][1]['zhiliao'][101],dict(level=1,timestamp=0))
            self.assertEqual(p['costs'],dict(silver_total=50000,shenbing_soul=5))
            self.assertEqual(p['materials'],[dict(template_id=1082001,count=10)])
            self.assertEqual(p['granted_skills'],[77010101])
            self.assertEqual(p['response']['levelup_timestamp'],0)
            self.error('already_activated',p['target'],'activate_zhiliao',101)

    def test_chapter_requires_its_own_parent_but_not_invented_sibling_or_parent_level(self):
        self.error('shenbing_not_activated',default_progress(),'levelup_zhiliao',101)
        self.error('shenbing_not_activated',state(),'levelup_zhiliao',201)
        self.assertEqual(self.quote(state(),'levelup_zhiliao',103)['response']['dst_level'],1)

    def test_absolute_ready_at_gates_and_expired_value_allows_upgrade(self):
        progress=state(0,{101:dict(level=1,timestamp=NOW+1)})
        self.error('cooldown_active',progress,'levelup_zhiliao',101)
        progress['rows'][1]['zhiliao'][101]['timestamp']=NOW
        p=self.quote(progress,'levelup_zhiliao',101)
        self.assertEqual(p['response']['dst_level'],2)
        self.assertEqual(p['target']['rows'][1]['zhiliao'][101]['timestamp'],0)

    def test_level_seventeen_requires_existing_zhuhun_flag(self):
        progress=state(0,{101:dict(level=16,timestamp=0)})
        self.error('zhuhun_required',progress,'levelup_zhiliao',101)
        progress['rows'][1]['zhuhun']=1
        self.error('actor_level_required',progress,'levelup_zhiliao',101)
        self.assertEqual(self.quote(progress,'levelup_zhiliao',101,role={'level':140})['response']['dst_level'],17)

    def test_resource_maxima_and_unknown_ids(self):
        self.error('maximum_level',state(32),'levelup_shenbing')
        self.error('maximum_level',state(0,{101:dict(level=32,timestamp=0)},1),'levelup_zhiliao',101)
        self.error('unknown_shenbing',default_progress(),'activate_shenbing',999999)
        self.error('unknown_zhiliao',state(),'levelup_zhiliao',999999)

    def test_unrecovered_nonzero_prerequisites_fail_closed(self):
        data=copy.deepcopy(self.catalog.data)
        for field in ('dwAchvIdArray','dwQuestIdArray','m_nPlotIdArray','m_nEventIdArray'):
            changed=copy.deepcopy(data);changed['tables']['ShenbingLevelPttTable']['100'][field]=[123]
            with self.assertRaises(ShenbingQuoteError) as caught:ShenbingCatalog(changed).quote(ROLE,default_progress(),request('activate_shenbing',1),NOW)
            self.assertEqual(caught.exception.code,'unsupported_prerequisite')

    def test_forged_costs_or_opcode(self):
        for req in [dict(action='activate_shenbing',value=1,cost=0),dict(action='activate_shenbing',value=1,mid=0x76c3),dict(action='activate_shenbing',value=True)]:
            with self.assertRaises(ShenbingQuoteError) as caught:self.catalog.quote(ROLE,default_progress(),req,NOW)
            self.assertEqual(caught.exception.code,'invalid_request')

    def test_zhuhun_uses_original_140_actor_and_16_inner_level_gates(self):
        self.error('actor_level_required',state(16),'enable_zhuhun',role={'level':139})
        self.error('shenbing_level_required',state(15),'enable_zhuhun',role={'level':140})
        self.error('shenbing_not_activated',default_progress(),'enable_zhuhun',role={'level':140})
        progress=state(16);before=copy.deepcopy(progress)
        plan=self.quote(progress,'enable_zhuhun',role={'level':140})
        self.assertEqual(progress,before)
        self.assertEqual(plan['target']['rows'][1],dict(level=16,zhiliao={},zhuhun=1))
        self.assertEqual(plan['costs'],dict(silver_total=0,shenbing_soul=0));self.assertEqual(plan['materials'],[])
        self.assertEqual(plan['source']['policy'],'offline-shenbing-advanced-v1')
        self.assertEqual(plan['response']['enabled'],1)
        self.error('already_zhuhun',plan['target'],'enable_zhuhun',role={'level':140})

    def test_zhuhun_requires_original_level17_presence_not_quality_guess(self):
        progress=dict(rows={8:dict(level=16,zhiliao={},zhuhun=0)},qls_enabled=0,last_toggle=0)
        self.error('zhuhun_unavailable',progress,'enable_zhuhun',8,role={'level':140})

    def test_zhuhun_does_not_charge_next_upgrade_cost_but_following_c5_c7_do(self):
        plan=self.quote(state(16,{101:dict(level=16,timestamp=0)}),'enable_zhuhun',role={'level':140})
        p5=self.quote(plan['target'],'levelup_shenbing',role={'level':140})
        self.assertEqual(p5['materials'],[dict(template_id=1082002,count=4)])
        p7=self.quote(plan['target'],'levelup_zhiliao',101,role={'level':140})
        self.assertEqual(p7['costs'],dict(silver_total=200000,shenbing_soul=0))
        self.assertEqual(p7['materials'],[dict(template_id=1080104,count=1),dict(template_id=1082001,count=20)])

    def test_parent_level17_also_requires_zhuhun_and_actor140(self):
        self.error('zhuhun_required',state(16),'levelup_shenbing',role={'level':140})
        self.error('actor_level_required',state(16,zhuhun=1),'levelup_shenbing',role={'level':139})

    def qls_state(self,level=8,enabled=0,last=0):
        return dict(rows={15:dict(level=level,zhiliao={},zhuhun=0)},qls_enabled=enabled,last_toggle=last)

    def test_qls_is_qinglongshou15_and_requires_second_completed_chapter(self):
        self.error('shenbing_not_activated',state(16),'toggle_qls',1)
        self.error('shenbing_level_required',self.qls_state(7),'toggle_qls',1)
        self.error('actor_level_required',self.qls_state(),'toggle_qls',1,role={'level':78})
        progress=self.qls_state();before=copy.deepcopy(progress)
        plan=self.quote(progress,'toggle_qls',1,role={'level':79})
        self.assertEqual(progress,before)
        self.assertEqual((plan['target']['qls_enabled'],plan['target']['last_toggle']),(1,NOW))
        self.assertEqual(plan['response']['shenbing_id'],15)
        self.assertEqual(plan['response']['timestamp'],NOW)
        self.assertEqual(plan['costs'],dict(silver_total=0,shenbing_soul=0));self.assertEqual(plan['materials'],[])

    def test_qls_cooldown_is_last_toggle_plus60_and_same_setting_is_idempotent(self):
        progress=self.qls_state(enabled=1,last=NOW)
        self.error('cooldown_active',progress,'toggle_qls',0,now=NOW+59)
        plan=self.quote(progress,'toggle_qls',0,now=NOW+60)
        self.assertEqual((plan['target']['qls_enabled'],plan['target']['last_toggle']),(0,NOW+60))
        repeat=self.quote(progress,'toggle_qls',1,now=NOW+1)
        self.assertEqual(repeat['target'],progress)
        self.assertEqual(repeat['response']['timestamp'],NOW)

    def test_corrupt_or_foreign_progress_is_rejected(self):
        bad=state(0,{201:dict(level=1,timestamp=0)})
        self.error('invalid_progress',bad,'levelup_shenbing')
        bad=state();bad['rows'][1]['level']=-1
        self.error('invalid_progress',bad,'levelup_shenbing')

    def test_current_skills_are_recomputed_without_mutating_progress(self):
        progress=state(1,{101:dict(level=2,timestamp=0)})
        before=copy.deepcopy(progress)
        self.assertEqual(self.catalog.granted_skills(progress),[77010102,122501709])
        self.assertEqual(progress,before)

    def test_snapshot_explicit_zero_chapters_clear_original_unknown_sentinel(self):
        from shenbing_protocol import build_shenbing_data,build_shenbing_native_image
        progress=state(1);before=copy.deepcopy(progress)
        rows=self.catalog.snapshot_rows(progress)
        self.assertEqual([(c.zhiliao_id,c.level,c.zhanli_add,c.levelup_timestamp)for c in rows[0].zhiliao],[(101,0,0,0),(102,0,0,0),(103,0,0,0)])
        wire=build_shenbing_data(0x1000000001234,rows)
        self.assertEqual(struct.unpack_from('>iii',wire,24),(1,1,3))
        self.assertEqual(struct.unpack_from('>12i',wire,36),(101,0,0,0,102,0,0,0,103,0,0,0))
        native=build_shenbing_native_image(0x1000000001234,rows)
        self.assertEqual(struct.unpack_from('<iii',native,12),(1,1,3))
        self.assertEqual(struct.unpack_from('<12i',native,24),(101,0,0,0,102,0,0,0,103,0,0,0))
        self.assertEqual(progress,before);self.assertEqual(self.catalog.granted_skills(progress),[122501709])

    def test_snapshot_preserves_trained_chapter_and_leaves_save_sparse(self):
        progress=state(1,{102:dict(level=4,timestamp=NOW+5)})
        rows=self.catalog.snapshot_rows(progress)
        self.assertEqual([(c.zhiliao_id,c.level,c.levelup_timestamp)for c in rows[0].zhiliao],[(101,0,0),(102,4,NOW+5),(103,0,0)])
        self.assertEqual(set(progress['rows'][1]['zhiliao']),{102})
        self.assertEqual(self.catalog.snapshot_rows(default_progress()),())

if __name__=='__main__':unittest.main()

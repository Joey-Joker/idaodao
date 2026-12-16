"""Offline schema and hostile-selection checks; never access live game/state."""
import hashlib,json,sys,unittest
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from native_knack_catalog import KnackCatalog,KnackError

class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.c=KnackCatalog()

    def test_source_identity(self):
        c=self.c
        self.assertEqual(hashlib.sha256((HERE/'KnackCfgTable.xml').read_bytes()).hexdigest(),c.source_sha256)
        self.assertEqual(c.sources[0]['offset'],0x261c1e42)
        self.assertEqual(c.sources[0]['length'],226312)
        self.assertEqual(c.sources[0]['sha256'],c.source_sha256)

    def test_all_careers_have_complete_unique_graph(self):
        ids=set();decos=[]
        for career in range(14):
            points=self.c.slots(career)
            self.assertEqual([p['iKnackPointPos'] for p in points],list(range(6)))
            for slot,point in enumerate(points):
                self.assertEqual(len(self.c.options(career,slot)),3)
                for child in self.c.options(career,slot):
                    self.assertNotIn(child['iKnackID'],ids);ids.add(child['iKnackID'])
                    self.assertEqual(child['eCareer'],career)
                    self.assertEqual(self.c.selection_deco_ids(career,255,slot,child['iKnackID']),[child['iSkillDecoID']])
                    decos.append(child['iSkillDecoID'])
        self.assertEqual(len(ids),252)
        self.assertEqual(len(decos),252)

    def test_level_boundary_every_option(self):
        for career in range(14):
            for slot,point in enumerate(self.c.slots(career)):
                level=point['iUnlockPosActorLevel']
                for child in self.c.options(career,slot):
                    with self.subTest(career=career,slot=slot,id=child['iKnackID']):
                        with self.assertRaises(KnackError):self.c.selection_deco_ids(career,level-1,slot,child['iKnackID'])
                        self.assertEqual(self.c.selection_deco_ids(career,level,slot,child['iKnackID']),[child['iSkillDecoID']])

    def test_foreign_career_and_wrong_slot_all_options(self):
        for career in range(14):
            for slot in range(6):
                for child in self.c.options(career,slot):
                    with self.assertRaises(KnackError):self.c.selection_deco_ids((career+1)%14,255,slot,child['iKnackID'])
                    with self.assertRaises(KnackError):self.c.selection_deco_ids(career,255,(slot+1)%6,child['iKnackID'])

    def test_native_six_ids_and_sparse_page(self):
        for career in range(14):
            defaults=self.c.resource_default_plan(career)
            ids=[r['knack_id'] for r in defaults]
            self.assertEqual(self.c.validate_page_ids(career,255,ids),defaults)
            self.assertEqual(len(self.c.page_deco_ids(career,255,defaults)),6)
            self.assertEqual(self.c.validate_page_ids(career,1,[0]*6),[])
            self.assertEqual(self.c.page_deco_ids(career,1,[]),[])
            self.assertEqual(self.c.normalize_selections(career,255,list(reversed(defaults))),defaults)
            sparse=[0]*6;sparse[4]=ids[4]
            self.assertEqual(self.c.validate_page_ids(career,255,sparse),[defaults[4]])

    def test_wudu_exact_native_ui_binding_and_levels(self):
        expected=[(50203,19001200),(50403,19002200),(50603,19003200),(50803,19004200),(51003,19005200),(50003,17110201)]
        self.assertEqual([p['iUnlockPosActorLevel'] for p in self.c.slots(5)],[31,41,51,61,61,61])
        for slot,(kid,deco) in enumerate(expected):self.assertEqual(self.c.selection_deco_ids(5,130,slot,kid),[deco])
        # Child pos0 must not let another slot's option pass at slot0.
        self.assertEqual(self.c.row(50003)['iKnackPointPos'],0)
        with self.assertRaises(KnackError):self.c.selection_deco_ids(5,130,0,50003)

    def test_exact_original_lua_default_plans(self):
        for career in range(14):
            plans=self.c.default_plans(career)
            self.assertEqual([p['name'] for p in plans],['话本配置','论剑配置','团战配置'])
            for p in plans:
                records=self.c.validate_page_ids(career,255,p['knack_ids'])
                self.assertEqual(len(records),6)
                self.assertEqual(len(self.c.page_deco_ids(career,255,records)),6)
        self.assertEqual(self.c.default_plans(5)[0]['knack_ids'],[50203,50403,50603,50803,51003,50003])
        self.assertEqual(self.c.default_plans(3)[0]['knack_ids'],[40103,40503,40303,40703,40903,41003])
        self.c.default_plans(5)[0]['knack_ids'].clear()
        self.assertEqual(len(self.c.default_plans(5)[0]['knack_ids']),6)

    def test_no_automatic_defaults_or_unlock_cost_inference(self):
        self.assertEqual(self.c.normalize_selections(5,130,[]),[])
        stat=self.c.readonly_stats(5,1)
        self.assertEqual(stat['level_eligible_slot_count'],0)
        self.assertEqual(stat['unlock_cost'],dict(status='not_defined_in_KnackCfgTable',currency=None,amount=None))
        self.assertEqual(self.c.readonly_stats(5,61)['level_eligible_slot_count'],6)

    def test_input_validation_and_duplicate_slots(self):
        for args in [(True,130,0,50203),(5,True,0,50203),(5,130,False,50203),(5,130,0,True),(14,130,0,50203),(5,256,0,50203),(5,130,6,50203),(5,130,0,0),(5,130,0,50201),(5,130,0,999999)]:
            with self.assertRaises(KnackError):self.c.selection_deco_ids(*args)
        for ids in ([0]*5,[0]*7,[False]*6,[0,0,0,0,0,-1]):
            with self.assertRaises(KnackError):self.c.validate_page_ids(5,130,ids)
        for records in ([dict(slot=0,knack_id=50203)]*2,[dict(slot=0,knack_id=50203,extra=True)],{},None):
            with self.assertRaises(KnackError):self.c.normalize_selections(5,130,records)

    def test_return_values_do_not_mutate_catalog_or_input(self):
        row=self.c.row(50201);row['iSelectKnackIDGroupArray'].clear()
        self.assertEqual(len(self.c.options(5,0)),3)
        plan=self.c.resource_default_plan(5);original=json.loads(json.dumps(plan))
        normalized=self.c.normalize_selections(5,130,plan);normalized[0]['knack_id']=999
        self.assertEqual(plan,original)
        self.assertEqual(self.c.resource_default_plan(5),original)

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(CatalogTests)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    report=dict(tests=result.testsRun,success=result.wasSuccessful(),failures=len(result.failures),errors=len(result.errors),coverage={'careers':14,'slots':84,'options':252,'level_boundaries':504,'wrong_career_and_slot_rejections':504})
    (HERE/'catalog_validation.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    raise SystemExit(not result.wasSuccessful())

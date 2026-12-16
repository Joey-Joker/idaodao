import sys,unittest
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_performance_atlas_runtime as r
from identity_performance_atlas_protocol import decode_snapshot

def context():
    return dict(actor=123,scene='owned-scene-1',map_id=10011,region_id=5,
        dead=False,actor_level=130,craft_skill_level=1,craft_proficiency_level=2,
        materials={'40103052':4},condition_values={'10002:1':True})

def start(c=None):
    return r.quote(c or context(),r.initial_state(),dict(action='atlas_create',atlas_id=254,token='original-request-1'),100)

class AtlasRuntimeTests(unittest.TestCase):
    def test_original_time_comparison_and_cross_midnight(self):
        self.assertEqual(r.time_condition_values(254,9),{'10002:1':True})
        self.assertEqual(r.time_condition_values(254,7),{'10002:1':False})
        self.assertEqual(r.time_condition_values(254,10.99),{'10002:1':False})
        self.assertEqual(r.time_condition_values(252,0),{'13104:1':True})
        self.assertEqual(r.time_condition_values(252,23),{'13104:1':True})
        self.assertEqual(r.time_condition_values(252,12),{'13104:1':False})
        with self.assertRaises(ValueError):r.time_condition_values(254,float('nan'))
    def test_original_resources_and_32_seconds(self):
        q=start();p=q['progress'];self.assertEqual(p['pending']['finish_at'],132)
        self.assertEqual(q['costs'],{});self.assertEqual(q['grants'],[]);self.assertEqual(q['packets'],[])
        self.assertEqual(q['effects'],[dict(type='atlas_cast',skill_id=2128001,duration_ms=32000)])
        self.assertEqual(len(p['pending']['waivers']),3)
        self.assertTrue(all(w['status']=='waived_offline'for w in p['pending']['waivers']))
        before=deepcopy(p)
        self.assertTrue(r.quote(context(),p,dict(action='atlas_tick',token='original-request-1'),131)['waiting'])
        done=r.quote(context(),p,dict(action='atlas_tick',token='original-request-1'),132)
        self.assertEqual(p,before)
        self.assertEqual(done['costs'],{'items':[dict(template_id=40103052,amount=1)]})
        self.assertEqual(done['grants'],[dict(template_id=40102126,amount=1,bound=True)])
        self.assertEqual(done['effects'],[dict(type='learn_recipe',recipe_id=1054)])
        self.assertEqual(decode_snapshot(done['packets'][0]),dict(atlas_id=254,item_id=40102126,error=0))
        self.assertTrue(r.quote(context(),done['progress'],dict(action='atlas_tick',token='original-request-1'),140)['idempotent'])
    def test_exact_region_map_and_requirements(self):
        for field,value in [('map_id',10010),('region_id',4),('actor_level',21),('craft_skill_level',0),('dead',True),('materials',{'40103052':0})]:
            c=context();c[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):start(c)
    def test_original_known_false_not_waived(self):
        c=context();c['condition_values']['9:18107']=False
        with self.assertRaisesRegex(ValueError,'not satisfied'):start(c)
    def test_no_original_time_state_no_faked_hour(self):
        c=context();c['condition_values']={}
        with self.assertRaisesRegex(ValueError,'time/condition'):start(c)
    def test_mid_cast_revocation_no_charge(self):
        p=start()['progress']
        for field,value in [('scene','scene-2'),('actor',456),('dead',True),('region_id',6),('materials',{'40103052':3}),('tool_signature','changed-tool')]:
            c=context();c[field]=value
            with self.subTest(field=field):
                q=r.quote(c,p,dict(action='atlas_tick',token='original-request-1'),135)
                self.assertIsNone(q['progress']['pending']);self.assertEqual(q['costs'],{});self.assertEqual(q['grants'],[])
    def test_only_learn_recipe_once_still_repeat_creation(self):
        q=start();q=r.quote(context(),q['progress'],dict(action='atlas_tick',token='original-request-1'),132)
        q=r.quote(context(),q['progress'],dict(action='atlas_create',atlas_id=254,token='2'),140)
        q=r.quote(context(),q['progress'],dict(action='atlas_tick',token='2'),172)
        self.assertEqual(q['effects'],[]);self.assertEqual(len(q['grants']),1)
        self.assertEqual(q['progress']['recipes'],[1054])
    def test_empty_and_owned_collection_snapshot(self):
        q=r.quote(None,r.initial_state(),dict(action='atlas_collect_list'),0)
        self.assertEqual(decode_snapshot(q['packets'][0])['times'],[0]*1000)
        state=r.initial_state();state['collections']['254']=100
        state['collection_records']['254']=r.collection_manifest(254)
        state['collection_exp']=state['collection_records']['254']['source_exp']
        q=r.quote(None,state,dict(action='atlas_collect_list'),110)
        self.assertEqual(decode_snapshot(q['packets'][0])['times'][253],100)
    def test_no_collection_eating_book_without_rewards(self):
        with self.assertRaisesRegex(ValueError,'not consumed'):
            r.quote(context(),r.initial_state(),dict(action='atlas_collect',atlas_id=254),100)
    def test_wait_token_and_pending(self):
        p=start()['progress']
        with self.assertRaisesRegex(ValueError,'already pending'):
            r.quote(context(),p,dict(action='atlas_create',atlas_id=254,token='2'),101)
        self.assertTrue(r.quote(context(),p,dict(action='atlas_create',atlas_id=254,token='original-request-1'),101)['idempotent'])
        with self.assertRaisesRegex(ValueError,'token mismatch'):
            r.quote(context(),p,dict(action='atlas_tick',token='other'),132)
    def test_canonical_progress_actual_validator_no_floats(self):
        from identity_state import default_progress,validate_progress
        from identity_performance_atlas import catalog
        self.assertTrue(all(row['cast_time_ms']%1000==0 for row in catalog()['rows'].values()))
        state=default_progress();state['activities']['atlas']=start()['progress']
        self.assertEqual(validate_progress(state),state)
        self.assertIs(type(state['activities']['atlas']['pending']['finish_at']),int)
        with self.assertRaisesRegex(ValueError,'integer epoch'):
            r.quote(context(),r.initial_state(),dict(action='atlas_create',atlas_id=254,token='x'),100.0)
    def test_collection_local_domains_exact_items_and_once(self):
        book=dict(template_id=40102126,container=2,position=1,guid=456,count=2,flags=1)
        manifest=r.collection_manifest(254)
        known={book['template_id'],manifest['source_prize']}
        q=r.quote_collection(r.initial_state(),254,book,200,known_templates=known)
        self.assertEqual(q['progress']['collection_exp'],manifest['source_exp'])
        self.assertEqual(q['wallet_grants'],{'bound_silver':manifest['source_money']})
        self.assertEqual(q['grants'],[dict(template_id=manifest['source_prize'],amount=1,flags=1)])
        self.assertEqual(q['consumes'][0]['amount'],1)
        self.assertFalse(q['metadata']['original_server_money_exp_domains_verified'])
        from identity_state import default_progress,validate_progress
        p=default_progress();p['activities']['atlas']=q['progress'];validate_progress(p)
        with self.assertRaisesRegex(ValueError,'already collected'):
            r.quote_collection(q['progress'],254,book,201,known_templates=known)
        with self.assertRaisesRegex(ValueError,'unknown'):
            r.quote_collection(r.initial_state(),254,book,201,known_templates={book['template_id']})
        self.assertEqual(len(r.collection_book_map()),89)
        self.assertEqual(r.collection_book_map()[40102111],161)
        self.assertNotIn(40102122,r.collection_book_map()) # Original copied book lacks the collectible extension.
    def test_collection_position_domain_tracks_expanded_capacity(self):
        book=dict(template_id=40102126,container=2,position=351,guid=456,count=2,flags=1)
        known={book['template_id'],r.collection_manifest(254)['source_prize']}
        q=r.quote_collection(r.initial_state(),254,book,200,known_templates=known,bag_slots=352)
        self.assertEqual(q['consumes'][0]['slot'],351)
        book['position']=651
        q=r.quote_collection(r.initial_state(),254,book,200,known_templates=known,bag_slots=352)
        self.assertEqual(q['consumes'][0]['slot'],651)
        book['position']=652
        with self.assertRaises(ValueError):r.quote_collection(r.initial_state(),254,book,200,known_templates=known,bag_slots=352)
        book['position']=651
        with self.assertRaises(ValueError):r.quote_collection(r.initial_state(),254,book,200,known_templates=known)
    def test_original_proficiency_threshold_and_recipe(self):
        from identity_crafting import initial_state
        craft=initial_state()
        craft['skills'].setdefault('1',dict(level=1,exp=0,recipes=[]))
        craft['proficiency']['1']=dict(level=1,exp=0)
        with self.assertRaisesRegex(ValueError,'proficiency level'):r.advance_creation_craft(craft,254)
        # The first Hangzhou location has the original requirement1, so initial
        # proficiency1/exp0 is reachable without an invented experience seed.
        q=r.advance_creation_craft(craft,151)
        self.assertEqual(q['progress']['proficiency']['1'],dict(level=1,exp=40))
        self.assertIn(1001,q['progress']['skills']['1']['recipes'])
        q=r.advance_creation_craft(q['progress'],151)
        q=r.advance_creation_craft(q['progress'],151)
        self.assertEqual(q['progress']['proficiency']['1'],dict(level=2,exp=20))
    def test_all_original_first_books_and_repeat_products(self):
        from identity_performance_atlas import catalog
        from identity_craft_catalog import catalog as craft_catalog
        for aid,row in catalog()['rows'].items():
            first=r.creation_product(aid,'trusted-server-nonce',first_creation=True)
            self.assertEqual(first['template_id'],row['item_id'])
            self.assertIsNone(first['ticket'])
            self.assertEqual(first['policy'],'first-creation-guaranteed-collectible-original-item')
            repeat=r.creation_product(aid,'trusted-server-nonce',first_creation=False)
            self.assertIn((repeat['template_id'],repeat['amount']),[(p['template_id'],p['amount'])for p in craft_catalog().products(row['recipe_id'])])
            self.assertEqual(repeat,r.creation_product(aid,'trusted-server-nonce',first_creation=False))
        products=[r.creation_product(161,'server-'+str(i),first_creation=False)for i in range(200)]
        self.assertEqual({p['template_id']for p in products},{40102122,40102111})
        self.assertTrue(all(p['policy']=='repeat-original-recipe-weights'for p in products))

if __name__=='__main__':unittest.main()

"""Pure CommonReward classification and isolated proposed-state delivery."""
from pathlib import Path
import copy,json,sys,tempfile,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from native_shenbing_rewards import (SCHEMA,SCALARS,ARRAYS,EXPIRY,physical_grants,ShenbingRewards,RewardError)
from native_purchase_store import PurchaseStore,ItemPolicy,PurchaseError
from native_items import NormalItem
from static.shenbing.build_reward_catalog import build


def reward():
    return dict(id=41013,need_notify=1,**{key:0 for key in SCALARS},**{key:[] for key in ARRAYS})|dict(
                item_ids=[100],item_counts=[2],item_bind=[0])


def policy():
    return dict(id=100,kind='normal',binding=0,ext_param_type=0,type_param=0,**{key:0 for key in EXPIRY})


class RewardTests(unittest.TestCase):
    def setUp(self):self.items={'100':dict(kind='normal',name='test')};self.policies={'100':policy()}
    def test_only_physical_rows_return_exact_count_and_binding(self):
        self.assertEqual(physical_grants(reward(),self.policies,self.items),[dict(template_id=100,count=2,flags=0)])
        self.policies['100']['binding']=2
        self.assertEqual(physical_grants(reward(),self.policies,self.items)[0]['flags'],1)
        self.policies['100']['binding']=0;r=reward();r['item_bind']=[1]
        self.assertEqual(physical_grants(r,self.policies,self.items)[0]['flags'],1)
        r=reward();r.update(money_types=[0],money_counts=[0])
        self.assertEqual(physical_grants(r,self.policies,self.items)[0]['count'],2)
    def test_non_physical_effects_are_rejected_instead_of_silently_dropped(self):
        for key in SCALARS+('title_ids','achievement_ids'):
            r=reward();r[key]=[1] if key in ARRAYS else 1
            with self.subTest(field=key),self.assertRaises(RewardError):physical_grants(r,self.policies,self.items)
        for a,b in (('money_types','money_counts'),('force_ids','force_points'),('score_types','score_counts')):
            r=reward();r[a]=[1];r[b]=[10]
            with self.assertRaises(RewardError):physical_grants(r,self.policies,self.items)
    def test_unknown_fields_binding_expiration_and_mismatched_arrays_reject(self):
        bads=[]
        for key,value in [('item_bind',[2]),('item_counts',[]),('item_counts',[0]),('item_counts',[True]),('need_notify',True)]:
            r=reward();r[key]=value;bads.append(r)
        bads.append(dict(reward(),future_skill_ids=[123]))
        for r in bads:
            with self.assertRaises(RewardError):physical_grants(r,self.policies,self.items)
        with self.assertRaises(RewardError):physical_grants(reward(),{},self.items)
        for field in EXPIRY:
            policies=copy.deepcopy(self.policies);policies['100'][field]=1
            with self.assertRaises(RewardError):physical_grants(reward(),policies,self.items)
    def catalog(self):
        return ShenbingRewards(dict(schema=SCHEMA,version=1,rewards={'41013':reward()},item_policies=self.policies),items=self.items)
    def test_delivery_only_mutates_isolated_copy_and_remains_part_of_one_commit(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'test.mall.json'
            store=PurchaseStore(path,0x1000000001234,{100:ItemPolicy('normal',99,allowed_flags=(0,1))},initial_wallets={'silver':100})
            before=store.state;proposed=copy.deepcopy(before);catalog=self.catalog()
            grants=catalog.deliver(store,proposed,41013)
            self.assertEqual(grants,[dict(template_id=100,count=2,flags=0)])
            self.assertIs(store.state,before);self.assertFalse(path.exists())
            self.assertEqual(proposed.items,[NormalItem(100,before.next_guid,2,0)])
            with self.assertRaises(RewardError):catalog.deliver(store,store.state,41013)
            proposed.wallets['silver']-=5;store._commit(proposed)
            loaded=PurchaseStore(path,store.actor,store.policies)
            self.assertEqual(loaded.state.items,proposed.items);self.assertEqual(loaded.state.wallets,{'silver':95})
            self.assertEqual(loaded.state.receipts,{})
    def test_missing_reward_never_grants_another_reward_or_zero_result(self):
        with self.assertRaises(RewardError):self.catalog().quote(41014)

    def build_fixture(self,folder):
        folder=Path(folder);source=folder/'events.jsonl';resources=folder/'resources.json';items=folder/'items.json'
        resources.write_text(json.dumps(dict(tables={'ShenbingLevelPttTable':{
            '116':dict(m_nShenbingId=1,m_nShenbingLevel=16,m_nRewardId=41013)}})))
        items.write_text(json.dumps(dict(items=self.items)))
        events=[dict(kind='shenbing_reward_table',name='CommonRewardPttTable',count=7685),
            dict(kind='shenbing_reward_rows',rows=[reward()]),
            dict(kind='shenbing_reward_item_policy_rows',rows=[policy()]),
            dict(kind='shenbing_reward_done',requested=[41013],unfiltered_total=7685,rewards=1,policies=1,
                 missing_rewards=[],missing_items=[],errors=0)]
        def save():source.write_text('\n'.join(json.dumps(dict(payload=event)) for event in events))
        save();return source,resources,items,events,save

    def test_compiler_tracks_exact_source_ids_counts_links_and_rejections(self):
        with tempfile.TemporaryDirectory() as folder:
            source,resources,items,events,save=self.build_fixture(folder)
            doc=build(source,resource_path=resources,item_path=items)
            self.assertTrue(doc['classifications']['41013']['supported'])
            self.assertEqual(doc['level_links']['116'],dict(shenbing_id=1,level=16,reward_id=41013))
            self.assertEqual(len(doc['source']['sha256']),64)
            events[1]['rows'][0]['title_ids']=[123];save()
            doc=build(source,resource_path=resources,item_path=items)
            self.assertFalse(doc['classifications']['41013']['supported'])
            self.assertIn('title_ids',doc['classifications']['41013']['reason'])

    def test_compiler_never_accepts_incomplete_duplicate_or_wrong_id_snapshots(self):
        with tempfile.TemporaryDirectory() as folder:
            source,resources,items,events,save=self.build_fixture(folder);original=copy.deepcopy(events)
            for defect in ('failed','duplicate','wrong_id','count'):
                events[:]=copy.deepcopy(original)
                if defect=='failed':events[-1]['errors']=1
                elif defect=='duplicate':events[1]['rows']*=2;events[-1]['rewards']=2
                elif defect=='wrong_id':events[-1]['requested']=[41014]
                else:events[-1]['rewards']=2
                save()
                with self.subTest(defect=defect),self.assertRaises(ValueError):build(source,resource_path=resources,item_path=items)


if __name__=='__main__':unittest.main()

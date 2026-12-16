import copy,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
import identity_treasure as t
from identity_treasure_catalog import catalog,TreasureRuleError
from identity_fishing_regions import RegionCatalog

class TreasureRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c=catalog();cls.g=RegionCatalog()
        candidates=[]
        for r in cls.c.regions(10001):
            for geo in cls.g.regions(10001,int(r['iTreasureRegionID'])):
                pos=[geo[k]for k in ('x','y','z')]
                if cls.g.contains(10001,int(r['iTreasureRegionID']),pos):candidates.append((r,pos))
        cls.region,cls.pos=candidates[0]
    def setUp(self):
        self.ctx=dict(actor=7,map_id=10001,instance_id=123,scene_generation=5,now=110,day=20261101,
                      actor_level=130,skill_level=1,alive=True,identity_unlocked=True,position=list(self.pos))
        self.bag=[dict(container=2,slot=31,uid=71,template_id=2100123,count=3)]
        self.cmd=dict(bag_slot=31,count=1)
        self.point=t.make_point(point_id='original-region-p1',map_id=10001,instance_id=123,scene_generation=5,
            region_id=int(self.region['iTreasureRegionID']),position=self.pos,created=100,expires=200,ticket=0,
            navigation_verified=True,region_catalog=self.g)
    def quote(self,**kw):
        args=dict(vitality_current=1000,region_catalog=self.g)
        args.update(kw)
        return t.quote_point_dig({},self.cmd,self.ctx,self.bag,[self.point],**args)
    @staticmethod
    def verified(branch,context):
        # Test-only trusted resolver. Production must prove actual original loot.
        return dict(verified=True,source_id='test-original-resolver',grants=[dict(template_id=12,amount=1,bound=True)],encounters=[])
    def test_exact_single_original_row_not_first_five_actor_row(self):
        r=self.c.reward(10001,130,1)
        self.assertEqual((int(r['iUniqueId']),int(r['iTeamActorNum'])),(335,1))
        b=self.c.branches(r)
        self.assertEqual(sum(x['weight']for x in b),100000000)
        self.assertEqual(self.c.select_branch(r,0)['id'],4618)
        self.assertEqual(self.c.select_branch(r,49890000)['id'],30103109)
        self.assertEqual(self.c.select_branch(r,79890000)['id'],30103159)
        self.assertEqual(self.c.select_branch(r,99999999)['id'],1300172)
        self.assertEqual([x['id']for x in b if x['weight']==0],[30101026])
    def test_original_tool_vitality_practice_and_actual_minlevel(self):
        q=self.quote(resolve_branch=self.verified)
        self.assertTrue(q['committable']);self.assertEqual(q['vitality_cost'],300)
        self.assertEqual(q['practice_gain'],300);self.assertEqual(q['consumes'][0]['amount'],1)
        self.assertEqual(q['state_after']['daily_count'],1)
        self.assertIsNone(q['identity_exp']);self.assertIsNone(q['money_award'])
        self.ctx['actor_level']=60
        with self.assertRaisesRegex(TreasureRuleError,'shovel_level'):self.quote()
    def test_missing_actual_drop_never_costs_or_substitutes_or_rerolls(self):
        before=copy.deepcopy(self.bag);q=self.quote()
        self.assertFalse(q['committable']);self.assertEqual(q['gaps'][0]['branch']['id'],4618)
        self.assertEqual(q['grants'],[]);self.assertEqual(self.bag,before)
        with self.assertRaisesRegex(TreasureRuleError,'unresolved'):t.apply_quote({},q,self.ctx,[self.point])
        self.assertEqual(self.quote()['outcomes'][0]['original'],q['outcomes'][0]['original'])
    def test_cost_ui_aggregate_across_stacks_but_never_duplicates(self):
        self.bag[0]['count']=1;self.bag.append(dict(container=2,slot=32,uid=72,template_id=2100123,count=2))
        q=t.quote_cost(dict(bag_slot=31,count=3),self.bag,vitality_current=900)
        self.assertEqual([x['amount']for x in q['consumes']],[1,2]);self.assertEqual(q['vitality_cost'],900)
        self.bag.append(copy.deepcopy(self.bag[1]))
        with self.assertRaisesRegex(TreasureRuleError,'duplicate'):t.quote_cost(dict(bag_slot=31,count=3),self.bag,vitality_current=900)
    def test_no_point_in_group_or_unverified_ground(self):
        args=dict(point_id='x',map_id=10001,instance_id=123,scene_generation=5,
            region_id=int(self.region['iTreasureRegionID']),position=self.pos,created=100,expires=200,ticket=0)
        with self.assertRaisesRegex(TreasureRuleError,'ground'):t.make_point(**args,navigation_verified=False)
        args['region_id']=123456
        with self.assertRaisesRegex(TreasureRuleError,'original_solo'):t.make_point(**args,navigation_verified=True)
    def test_replay_day_generation_expiry_and_range_gates(self):
        q=self.quote(resolve_branch=self.verified)
        after=t.apply_quote({},q,self.ctx,[self.point]);self.assertEqual(after['revision'],1)
        with self.assertRaisesRegex(TreasureRuleError,'stale'):t.apply_quote(after,q,self.ctx,[self.point])
        for field,value in [('scene_generation',6),('now',200),('alive',False)]:
            ctx=copy.deepcopy(self.ctx);ctx[field]=value
            with self.assertRaises(TreasureRuleError):t.quote_point_dig({},self.cmd,ctx,self.bag,[self.point],vitality_current=1000,region_catalog=self.g)
        ctx=copy.deepcopy(self.ctx);ctx['position'][0]+=1501
        with self.assertRaisesRegex(TreasureRuleError,'out_of_range'):t.apply_quote({},q,ctx,[self.point])
    def test_daily_reset_limit_batch_and_resource_shortfall(self):
        state=dict(day=20261101,daily_count=20)
        with self.assertRaisesRegex(TreasureRuleError,'daily_limit'):t.quote_point_dig(state,self.cmd,self.ctx,self.bag,[self.point],vitality_current=1000)
        self.ctx['day']=20261102
        q=t.quote_point_dig(state,self.cmd,self.ctx,self.bag,[self.point],vitality_current=1000,resolve_branch=self.verified)
        self.assertEqual(q['state_after']['daily_count'],1)
        with self.assertRaisesRegex(TreasureRuleError,'vitality'):self.quote(vitality_current=299)
        self.bag[0]['template_id']=2100020
        with self.assertRaisesRegex(TreasureRuleError,'digging_tool'):self.quote()
    def test_no_target_scan_stage_is_real_8000_and_same_scene(self):
        self.assertEqual(t.SKILL_ACTIONS[900403],'dig');self.assertNotIn(910101,t.SKILL_ACTIONS)
        self.assertEqual(len(t.nearby_points(self.ctx,[self.point])),1)
        p=copy.deepcopy(self.point);p['position'][0]+=8001
        self.assertFalse(t.nearby_points(self.ctx,[p]))
        p=copy.deepcopy(self.point);p['scene_generation']+=1
        self.assertFalse(t.nearby_points(self.ctx,[p]))
    def test_canonical_state_json_and_untrusted_boolean(self):
        for bad in ({'completed':{1:2}},{'revision':True},{'daily_count':1.0}):
            with self.assertRaises(TreasureRuleError):t.validate_treasure(bad)
        with self.assertRaises(TreasureRuleError):self.c.select_branch(self.c.reward(10001,130,1),True)

if __name__=='__main__':unittest.main()

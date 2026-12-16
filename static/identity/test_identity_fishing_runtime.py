from pathlib import Path
import copy,json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from identity_fishing_catalog import Catalog
from identity_fishing_regions import RegionCatalog
from identity_fishing_runtime import FishingRuntime,FishingRuleError,initial_state,force_probability,penguin_stop_force,POLICY,LOCAL_BITE_GUARANTEE_SECONDS

class FishingRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.c=Catalog();cls.g=RegionCatalog()
    def setUp(self):
        self.runtime=FishingRuntime(lambda n:0,catalog=self.c,regions=self.g)
        refresh=next(r for r in self.g.fishing_refreshes(10011)if r['geometry_complete']and not r['raw'].get('szShowConditionScript')and not int(r['raw'].get('nFishBaitId','0')))
        rid=refresh['region_ids'][0];point=self.g.regions(10011,rid)[0]
        self.context=dict(actor_id=73,scene_id='owned-scene',map_id=10011,plane=0,group_plane=0,plane_bypass=False,
                          position=[point['x'],point['y'],point['z']],target=[point['x'],point['y'],point['z']],
                          refresh_id=refresh['refresh_id'],region_id=rid,rod_id=4024004,bait_id=0,equipment_verified=True,condition_verified=True)
    def start(self,**kw):return self.runtime.start(initial_state(),self.context,now=1000,nonce='1'*32,vitality=64000,**kw)
    def pulling(self):
        first=self.start();bite=first['after']['session']['bite_at'];polled=self.runtime.poll(first['after'],self.context,now=bite)
        pulled=self.runtime.command(polled['after'],dict(mid=0x6401,action='pull_start',reserve=0),self.context,now=bite,vitality=64000)
        return pulled['after'],bite
    def test_start_checks_upper_but_does_not_debit(self):
        before=initial_state();out=self.start()
        self.assertEqual(out['vitality_cost'],0);self.assertEqual(out['item_grants'],[])
        self.assertEqual(before,initial_state());self.assertGreater(out['after']['session']['upper_cost'],0)
        self.assertEqual(out['receipt_scope'],'1'*32);self.assertEqual(out['policy'],POLICY)
        json.dumps(out['after'],allow_nan=False)
    def test_original_probability_scale_and_reject_fraction(self):
        values={int(r['nMaxTakeProb'])for r in self.c.rows('Data.Table.Fish.FishTable','nFishId').values()}
        self.assertEqual(values,{50,65,70,75,95,100})
        fish=self.c.fish(1)
        self.assertEqual(force_probability(fish,30),70)
        self.assertEqual(force_probability(fish,31),67)
        self.assertEqual(force_probability(fish,0),15)
        self.assertEqual(force_probability(fish,30,50),100)
        for bad in ('0.8',0.8,True):
            with self.assertRaises(FishingRuleError):force_probability(fish|{'nMaxTakeProb':bad},30)
    def test_25s_guarantee_is_named_local_policy(self):
        self.assertEqual(max(self.runtime.curve.values()),95)
        self.runtime.draw=lambda n:n-1
        self.assertEqual(self.runtime.bite_delay_for(0),LOCAL_BITE_GUARANTEE_SECONDS)
        self.assertEqual(LOCAL_BITE_GUARANTEE_SECONDS,25)
    def test_finish_one_debit_resource_weight_and_no_replay(self):
        state,now=self.pulling();before=copy.deepcopy(state)
        row=self.c.fish(state['session']['fish_id']);cmd=dict(mid=0x6403,action='pull_finish',force=int(row['nStandardForce']))
        out=self.runtime.command(state,cmd,self.context,now=now+1,vitality=64000)
        self.assertEqual(state,before);self.assertEqual(out['vitality_cost'],int(row['nSuccHuoliCost']))
        self.assertEqual(out['item_grants'][0]['template_id'],int(row['nItemId']))
        self.assertEqual(out['item_grants'][0]['fish_weight'],int(row['nMinWeight']))
        self.assertEqual(out['item_grants'][0]['flags'],self.runtime.products[row['nItemId']]['acquisition_flags'])
        self.assertTrue(out['primary_success']);self.assertEqual(out['after']['completed'],1)
        with self.assertRaises(FishingRuleError):self.runtime.command(out['after'],cmd,self.context,now=now+1,vitality=64000)
    def test_server_ticket_can_fail_then_original_backup(self):
        state,now=self.pulling();state['session']['success_ticket']=99;state['session']['take_bonus']=0
        row=self.c.fish(state['session']['fish_id']);out=self.runtime.command(state,dict(mid=0x6403,action='pull_finish',force=0),self.context,now=now+1,vitality=64000)
        self.assertFalse(out['primary_success']);self.assertEqual(out['vitality_cost'],int(row['nFailHuoliCost']))
        allowed={i for i,w in self.c.weighted_group(int(row['nBackupFishGroup']))if w}
        self.assertIn(out['after']['session']['caught_fish_id'],allowed)
    def test_insufficient_finish_balance_grants_nothing(self):
        state,now=self.pulling();before=copy.deepcopy(state)
        with self.assertRaises(FishingRuleError):self.runtime.command(state,dict(mid=0x6403,action='pull_finish',force=30),self.context,now=now+1,vitality=0)
        self.assertEqual(state,before)
    def test_before_bite_and_finish_without_start_rejected(self):
        first=self.start();state=first['after'];due=state['session']['bite_at']
        self.assertIsNone(self.runtime.poll(state,self.context,now=due-1))
        for cmd in [dict(mid=0x6401,action='pull_start',reserve=0),dict(mid=0x6403,action='pull_finish',force=30)]:
            with self.assertRaises(FishingRuleError):self.runtime.command(state,cmd,self.context,now=due-1,vitality=64000)
    def test_expiry_and_map_change_cancel_without_reward(self):
        first=self.start();state=first['after'];end=state['session']['pull_deadline']
        out=self.runtime.poll(state,self.context,now=end+1)
        self.assertEqual(out['after']['session']['phase'],'timeout');self.assertEqual(out['item_grants'],[]);self.assertEqual(out['vitality_cost'],0)
        changed=self.runtime.poll(state,self.context|{'map_id':10001},now=1001)
        self.assertEqual(changed['after']['session']['phase'],'cancelled');self.assertEqual(changed['response'],[])
    def test_tool_change_cancel_and_clock_rollback(self):
        state=self.start()['after']
        out=self.runtime.poll(state,self.context|{'rod_id':4024005},now=1001)
        self.assertEqual(out['after']['session']['phase'],'cancelled');self.assertEqual(len(out['response']),1)
        with self.assertRaises(FishingRuleError):self.runtime.poll(state,self.context,now=999)
    def test_forged_client_verdict_and_force_are_rejected(self):
        state,now=self.pulling()
        for cmd in [dict(mid=0x6403,action='pull_finish',force=30,success=True),dict(mid=0x6403,action='pull_finish',force=101)]:
            with self.assertRaises(FishingRuleError):self.runtime.command(state,cmd,self.context,now=now,vitality=64000)
    def test_only_the_late_mirror_from_a_penguin_round_uses_the_frozen_force(self):
        state, now = self.pulling()
        row = self.c.fish(state['session']['fish_id'])
        swept = int(row['nOnceCostTime'])
        offset = self.c.document['client_config']['PenguinFishDistanceOffset']
        frozen = penguin_stop_force(row, offset)
        mirrored = 100 - frozen
        self.assertNotEqual(mirrored, frozen)
        for assist, elapsed, force, expected in (
                (False, swept, mirrored, mirrored), (True, swept-1, mirrored, mirrored),
                (True, swept, mirrored, frozen), (True, swept, mirrored+1, mirrored+1)):
            with self.subTest(assist=assist, elapsed=elapsed, force=force):
                attempt = copy.deepcopy(state)
                if assist:
                    attempt['session']['penguin_assist'] = True
                cmd = dict(mid=0x6403, action='pull_finish', force=force)
                out = self.runtime.command(attempt, cmd, self.context, now=now+elapsed, vitality=64000)
                self.assertEqual(out['after']['session']['force'], expected)
                self.assertEqual(out['after']['session']['local_probability'],
                                 force_probability(row, expected, attempt['session']['take_bonus']))

    def test_original_area_plane_equipment_condition_and_distance(self):
        for context in [self.context|{'plane':2,'group_plane':3},self.context|{'equipment_verified':False},self.context|{'condition_verified':False},self.context|{'position':[0,0,0]},self.context|{'target':[0,0,0]},self.context|{'rod_id':999}]:
            with self.assertRaises(ValueError):self.runtime.start(initial_state(),context,now=1000,nonce='2'*32,vitality=64000)

    def test_original_rod_slot_accepts_unmapped_rods_and_rejects_other_tools(self):
        from identity_tools import rows
        tools=rows();mapping=copy.deepcopy(self.c.document['float_npc_by_item'])
        mapped={r['item_id']for r in mapping};unmapped=[]
        for tid,row in tools.items():
            context=self.context|dict(rod_id=tid)
            if 4 in row['equipment']['positions']:
                out=self.runtime.start(initial_state(),context,now=1000,nonce='2'*32,vitality=64000)
                self.assertEqual(out['after']['session']['rod_id'],tid)
                if tid not in mapped:unmapped.append(tid)
            else:
                with self.assertRaisesRegex(FishingRuleError,'original_fishing_rod_required'):
                    self.runtime.start(initial_state(),context,now=1000,nonce='2'*32,vitality=64000)
        self.assertEqual(set(unmapped),{4024011,4024012,4024013,4024022,4024023,4024024})
        self.assertEqual(self.c.document['float_npc_by_item'],mapping)

if __name__=='__main__':unittest.main()

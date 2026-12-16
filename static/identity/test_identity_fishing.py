from pathlib import Path
import copy,struct,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import identity_fishing_protocol as wire
from identity_fishing_catalog import Catalog
from identity_fishing_quote import ResolvedCatch,UnsupportedFishingRules,quote_completion,fish_item_wire

def request(mid,body,actor=73):return struct.pack('>IIQQI',28+len(body),mid,0,actor,mid)+body

class Protocol(unittest.TestCase):
    def test_original_force_request(self):
        p=request(0x6403,bytes.fromhex('fffffffe'))
        self.assertEqual(wire.decode_request(0x6403,p,73),dict(mid=0x6403,action='pull_finish',force=-2))
        for bad in (p+b'\0',p[:-1]):
            with self.assertRaises(ValueError):wire.decode_request(0x6403,bad,73)
        with self.assertRaises(ValueError):wire.decode_request(0x6403,p,74)
    def test_sell_is_npc_and_two_i32(self):
        d=wire.decode_request(0x6417,request(0x6417,struct.pack('>Qii',95,2,31)),73)
        self.assertEqual((d['npc_rid'],d['container'],d['position']),(95,2,31))
    def test_native_bite_golden(self):
        p=wire.bite_notice(1,3,1000,30,15,15,15,5)
        self.assertEqual(p,struct.pack('>IIIB7i',41,0x640b,0x640b,1,3,1000,30,15,15,15,5))
    def test_replies_native_widths(self):
        self.assertEqual(wire.result(0x6404,-196014,need_wait=1),struct.pack('>IIIiB',17,0x6404,0x6404,-196014,1))
        self.assertEqual(wire.finish_notice(2)[12:],b'\x02')
        with self.assertRaises(ValueError):wire.finish_notice(256)
        with self.assertRaises(ValueError):wire.reward_notice(True,3,45)
    def test_weight_preserves_normal_record(self):
        from native_items import item_wire,NormalItem
        ordinary=item_wire(NormalItem(88115,12345,1,5))
        fish=fish_item_wire(88115,12345,5,45)
        self.assertEqual(len(fish),63)
        self.assertEqual(fish[:59],ordinary[:59])
        self.assertEqual(struct.unpack_from('>i',fish,59),(45,))
        self.assertEqual(fish[41],0) # normal subtype stays zero

class Resources(unittest.TestCase):
    def setUp(self):self.cat=Catalog()
    def test_all_original_group_references(self):
        self.assertEqual(len(self.cat.rows('Data.Table.Fish.FishTable','nFishId')),203)
        for gid in self.cat.rows('Data.Table.Fish.FishGroupTable','nFishGroupId'):self.cat.weighted_group(gid)
        self.assertEqual([self.cat.choose(1,v)for v in range(3)],[3,7,7])
        with self.assertRaises(ValueError):self.cat.choose(1,3)
    def test_original_cost_ambiguity_retained(self):
        self.assertEqual(self.cat.costs(1),{'per_fish':{'success':100,'failure':50},'basic':{'success':150,'failure':90}})
    def test_original_region_center_not_radius(self):
        centers=self.cat.area_centers(10001,80355)
        self.assertTrue(any(p['PosX']=='266436'and p['PosY']=='305516'for p in centers))
        self.assertFalse(any('radius'in p for p in centers))

class Quote(unittest.TestCase):
    def setUp(self):
        self.cat=Catalog();r=self.cat.refresh(1)
        self.fish_id=next(i for i,w in self.cat.weighted_group(int(r['nFishGroupId']))if w>0)
        f=self.cat.fish(self.fish_id)
        self.session=dict(phase='pulling',consumed=False,actor_id=73,map_id=10001,region_id=80355,
                          refresh_id=1,fish_id=self.fish_id,bite_at=1000,pull_started_at=1001,
                          pull_deadline=1000+int(f['nPullTime']),server_session='owned-test-session')
        self.command=dict(mid=0x6403,action='pull_finish',force=30)
        self.kw=dict(actor_id=73,map_id=10001,position=(266436,305516),now=1004,current_vitality=64000,
                     contains_region=lambda *a:True,validate_conditions=lambda *a:True,validate_inventory=lambda *a:True,
                     resolve=lambda s,c,f:ResolvedCatch(s['server_session'],True,int(f['nFishId']),int(f['nMinWeight']),'TEST resolver, not production force formula'),
                     cost_source='per_fish',cost_rule_evidence='TEST explicit policy, precedence unresolved',resource_catalog=self.cat)
    def test_quote_is_pure_and_resource_reward(self):
        old=copy.deepcopy(self.session);out=quote_completion(self.session,self.command,**self.kw)
        self.assertEqual(self.session,old)
        self.assertEqual(out['item_grants'][0]['template_id'],int(self.cat.fish(self.fish_id)['nItemId']))
        self.assertTrue(out['after']['consumed'])
        with self.assertRaises(ValueError):quote_completion(out['after'],self.command,**self.kw)
    def test_missing_rules_never_grants(self):
        for k,v in (('resolve',None),('cost_source','')):
            with self.assertRaises(UnsupportedFishingRules):quote_completion(self.session,self.command,**(self.kw|{k:v}))
    def test_context_gates(self):
        for k,v in (('actor_id',74),('map_id',10011),('now',999),('now',9999),('contains_region',lambda *a:False),('validate_conditions',lambda *a:False),('validate_inventory',lambda *a:False),('current_vitality',0)):
            with self.assertRaises(ValueError):quote_completion(self.session,self.command,**(self.kw|{k:v}))
    def test_arbitrary_client_reward_cannot_replace_resolution(self):
        command=self.command|{'success':True,'fish_id':999999,'weight':999999}
        with self.assertRaises(ValueError):quote_completion(self.session,command,**self.kw)
        bad=lambda *args:ResolvedCatch('wrong-session',True,self.fish_id,1,'test')
        with self.assertRaises(ValueError):quote_completion(self.session,self.command,**(self.kw|{'resolve':bad}))

if __name__=='__main__':unittest.main()

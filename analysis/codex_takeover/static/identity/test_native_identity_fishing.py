"""Native cast/bite/pull/weighted-fish transaction on temporary shared stores."""
import copy,struct,sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_native_identity as fixtures
from native_identity import Identity
from native_items import EquipmentItem
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
ACTOR=fixtures.ACTOR
request=fixtures.request

class NativeFishingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.policies=MallCatalog().policies
    def setUp(self):
        fixtures.NativeIdentityTests.setUp(self)
        self.now=1000;self.c.instance_id=0;self.c.npcs=SimpleNamespace(scene='owned-scene')
        self.c.travel=SimpleNamespace(location={'map_id':10011});self.c.movement=SimpleNamespace(sampled=True,position=(0,0,0,0))
        self.identity=Identity(self.c,lambda *a,**kw:self.events.append((a,kw)),clock=lambda:self.now,rng=SimpleNamespace(randrange=lambda n:0))
        p=copy.deepcopy(self.mall.store.state);p.equipped=[EquipmentItem(4024004,500,4,0,container=7)];self.mall.store._commit(p)
        packets=self.identity.handle_request(0x641b,request(0x641b,struct.pack('>i',10011)))
        self.assertEqual(int.from_bytes(packets[0][4:8],'big'),0x641c)
        groups=self.identity.state['activities']['fishing_waters']['10011']['groups'];runtime=self.identity.fishing.runtime
        group=next(g for g in groups if not int(runtime.c.refresh(g['refresh_id']).get('nFishBaitId','0')))
        point=runtime.g.regions(10011,group['region_id'])[0];self.point=(point['x'],point['y'],point['z'])
        self.c.movement.position=(*self.point,0)
    def cast(self,flow=1):
        x,y,z=self.point
        body=struct.pack('>IIHB4iffQB',97085,97085,flow,2,0,x,y,z,0.,0.,0,0)
        raw=request(0x172,body,flow);return raw,self.identity.handle_request(0x172,raw)
    def pulling(self):
        raw,packets=self.cast();self.assertIn(0x6409,[int.from_bytes(p[4:8],'big') for p in packets])
        self.now=self.identity.fishing.state['session']['bite_at'];packets=self.identity.poll_replies()
        self.assertIn(0x640b,[int.from_bytes(p[4:8],'big') for p in packets])
        packets=self.identity.handle_request(0x6401,request(0x6401,bytes(4),2))
        self.assertEqual(packets[0][-4:],bytes(4));self.now+=1
        fish=self.identity.fishing.runtime.c.fish(self.identity.fishing.state['session']['fish_id'])
        return fish,request(0x6403,struct.pack('>i',int(fish['nStandardForce'])),3)
    def test_real_round_exact_cost_weight_practice_and_duplicate_once(self):
        draws=iter([640,*([0]*64)])
        self.identity.fishing.runtime.draw=lambda bound:next(draws)
        fish,raw=self.pulling();before=copy.deepcopy(self.mall.store.state)
        packets=self.identity.handle_request(0x6403,raw)
        self.assertIn(0x640d,[int.from_bytes(p[4:8],'big') for p in packets]);st=self.mall.store.state
        cost=int(fish['nSuccHuoliCost'])
        from achievement_catalog import catalog, event_requirements
        fishing_state=st.identity['activities']['fishing']
        fish_requirement=next(row for row in event_requirements()[169]
                              if row['iAchvReqParam1']==fishing_state['session']['caught_fish_id'])
        self.assertEqual(st.achievements['counters'][str(fish_requirement['dwAchvReqId'])],1)
        self.assertEqual(st.achievements['counters']['1668'],fishing_state['total_weight'])
        self.assertEqual(st.identity['vitality']['current'],before.identity['vitality']['current']-cost)
        catch=next(i for i in st.items if i.template_id==int(fish['nItemId']))
        self.assertEqual(catch.fish_weight,int(fish['nMinWeight']))
        self.assertEqual(st.identity['activities']['practice'],before.identity['activities']['practice'])
        self.assertEqual(st.identity['core']['talent_exp'],before.identity['core']['talent_exp'])
        loaded=PurchaseStore(self.path,ACTOR,self.policies,wall_clock=lambda:1000,mono_clock=lambda:100)
        self.assertEqual(loaded.state,st);saved=self.path.read_bytes()
        from achievement_progress import Conditions
        conditions=Conditions(loaded.state,dict(career=5,level=130))
        self.assertEqual(conditions.value(fish_requirement),1)
        self.assertEqual(conditions.value(catalog()['requirements']['1668']),
                         fishing_state['total_weight'])
        self.identity.handle_request(0x6403,raw);self.assertEqual(self.path.read_bytes(),saved)
    def test_failed_disk_finish_never_half_pays_and_retry_uses_same_ticket(self):
        fish,raw=self.pulling();before=copy.deepcopy(self.mall.store.state);saved=self.path.read_bytes()
        with patch('native_purchase_store.os.replace',side_effect=OSError('disk unavailable')):
            with self.assertRaises(OSError):self.identity.handle_request(0x6403,raw)
        self.assertEqual(self.mall.store.state,before);self.assertEqual(self.path.read_bytes(),saved)
        self.identity.handle_request(0x6403,raw)
        self.assertEqual(self.identity.fishing.state['session']['phase'],'completed')
    def test_cast_replay_and_disconnect_never_refill_or_award(self):
        raw,_=self.cast();saved=self.path.read_bytes();self.identity.handle_request(0x172,raw)
        self.assertEqual(self.path.read_bytes(),saved)
        vitality=copy.deepcopy(self.identity.state['vitality']);self.identity.close()
        self.assertEqual(self.identity.fishing.state['session']['phase'],'cancelled')
        self.assertEqual(self.identity.state['vitality'],vitality);self.assertEqual(self.mall.store.state.items,[])

class AssistedFishingTests(unittest.TestCase):
    def test_penguin_pull_uses_the_full_panel_window_and_settles_once(self):
        from fashion_pet_fishing import ASSIST, ROOT
        from identity_fishing_protocol import bite_notice, result
        from identity_fishing_runtime import penguin_stop_force
        from identity_hunting_pet_catalog import row as pet_resource
        from native_buff_protocol import build_buff_add, build_buff_remove
        from native_identity_pets import adoption_record, initial_state as pet_state
        from test_fashion_spatial_cast import SpatialTests, request as selected_cast

        self.sample = SpatialTests.sample.__get__(self)
        SpatialTests.start(self, ROOT)
        self.c.npcs.map_id = 10011
        self.c.travel.location = dict(self.c.travel.location, map_id=10011)
        self.c.role['level'] = 130
        self.c.fashion_summons.clock = lambda: self.now
        clock = 1800000000
        events = []
        self.identity = self.c.identity = Identity(self.c, lambda kind, **fields: events.append((kind, fields)),
                                                    clock=lambda: clock + int(self.now),
                                                    rng=SimpleNamespace(randrange=lambda n: 0))
        proposed = copy.deepcopy(self.store.state)
        proposed.equipped.append(EquipmentItem(4024004, proposed.next_guid, 4, 0, container=7))
        proposed.next_guid += 1
        pets = pet_state()
        pet = adoption_record(pet_resource(30108027), 3, 'offline-assisted-fishing', clock)
        pet_id = str(pet['rid'])
        pets['owned'][pet_id], pets['origins'][pet_id] = pet, {}
        proposed.identity['activities']['pets'] = pets
        self.store._commit(proposed)
        self.mall._restore()

        def send(mid, data, flow):
            return self.c.handle_request(mid, request(mid, data, flow, actor=self.owner))

        self.assertIn(0x641c, [int.from_bytes(p[4:8], 'big')
                              for p in send(0x641b, struct.pack('>i', 10011), 1)])
        fishing = self.identity.fishing
        groups = self.identity.state['activities']['fishing_waters']['10011']['groups']
        group = next(g for g in groups if not int(fishing.runtime.c.refresh(g['refresh_id']).get('nFishBaitId', '0')))
        point = fishing.runtime.g.regions(10011, group['region_id'])[0]
        x, y, z = (point[axis] for axis in ('x', 'y', 'z'))
        self.c.movement = SimpleNamespace(sampled=True, position=(x, y, z, 0))
        enabled = self.c.handle_request(0x172, selected_cast(ROOT, 2, actor=self.owner))
        assist = self.e.state['buffs'][str(self.owner)][str(ASSIST)]
        self.assertIn(build_buff_add(self.owner, ASSIST, self.owner, assist['serial'], 0, run_forever=True), enabled)
        body = struct.pack('>IIHB4iffQB', 97085, 97085, 3, 2, 0, x, y, z, 0., 0., 0, 0)
        self.assertIn(0x6409, [int.from_bytes(p[4:8], 'big') for p in send(0x172, body, 3)], events)

        s = fishing.state['session']
        self.now = s['bite_at'] - clock
        row = fishing.runtime.c.fish(s['fish_id'])
        force, left, right, window, once = (int(row[k]) for k in
            ('nStandardForce', 'nLeftDev', 'nRightDev', 'nPullTime', 'nOnceCostTime'))
        bite = bite_notice(1, s['fish_id'], s['bite_at'], force, left, right, window, once)
        self.assertIn(bite, self.identity.poll_replies())
        config = fishing.runtime.c.document['client_config']
        self.now += int(config['PenguinFishDelayTime'])
        self.assertIn(result(0x6402, 0), send(0x6401, bytes(4), 4))
        self.assertTrue(fishing.state['session']['penguin_assist'])
        disabled = self.c.handle_request(0x172, selected_cast(ROOT, 6, actor=self.owner))
        self.assertIn(build_buff_remove(self.owner, ASSIST, assist['serial']), disabled)
        self.now += window
        before = copy.deepcopy(self.store.state)
        self.assertNotIn(0x640c, [int.from_bytes(p[4:8], 'big') for p in self.identity.poll_replies()])
        frozen = penguin_stop_force(row, config['PenguinFishDistanceOffset'])
        self.assertNotEqual(frozen, 100 - frozen)
        finish = struct.pack('>i', 100 - frozen)
        packets = send(0x6403, finish, 5)
        self.assertIn(result(0x6404, 0), packets)
        self.assertEqual(fishing.state['session']['phase'], 'completed')
        self.assertEqual(fishing.state['session']['force'], frozen)
        self.assertEqual(self.store.state.identity['vitality']['current'],
                         before.identity['vitality']['current'] - int(row['nSuccHuoliCost']))
        catches = [item for item in self.store.state.items if item.template_id == int(row['nItemId'])]
        self.assertEqual([item.fish_weight for item in catches], [int(row['nMinWeight'])])
        saved = self.store.path.read_bytes()
        self.assertIn(result(0x6404, 0), send(0x6403, finish, 5))
        self.assertEqual(self.store.path.read_bytes(), saved)
        loaded = PurchaseStore(self.store.path, self.owner, self.store.policies, wall_clock=self.identity.clock)
        self.assertEqual(loaded.state.identity['activities']['fishing'], fishing.state)

if __name__=='__main__':unittest.main()

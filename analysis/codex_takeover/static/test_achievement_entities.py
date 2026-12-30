"""原拾趣点位、读条、中断和存档事务。"""
from copy import deepcopy
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from achievement_entities import ExplorationEntities, resources
from identity_core import initial_core
from native_purchase_store import PurchaseStore
import entity_protocol as wire
import native_inventory_store
from test_mall_voucher_exchange import request


class Terrain:
    def __init__(self):
        self.results = {}

    def request(self, scene, actor, mid, points, seed_z):
        key = str(len(self.results))
        self.results[key] = dict(scene=scene, points=[dict(p,ok=True,physical_z=500) for p in points])
        return key

    def take(self, key):
        return self.results.pop(key,None)


class ExplorationEntityTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.now = 100.
        self.store = PurchaseStore(Path(root)/'role.json',73,{},initial_powers={0:(100,100),1:(100,100)},wall_clock=lambda:1000)
        draft = deepcopy(self.store.state)
        draft.identity['core'] = initial_core(20,0,1000)
        draft.identity['core']['identities'] = [dict(identity_index=1,identity_id=2,identity_state=2,
                                                    level=0,consume_exp=0,talents=[])]
        self.store._commit(draft)
        mid,point = next((mid,p) for mid,points in resources()[1].items() for p in points if p['template']==10117006)
        self.point = point
        self.sample = dict(position=(point['x'],point['y'],250,point['layer']),
                           physical_position=(point['x'],point['y'],500))
        self.c = SimpleNamespace(active=[None,None,SimpleNamespace(store=self.store)],role=dict(level=20),
            scene_ready=True,travel=SimpleNamespace(location=dict(map_id=mid)),movement=SimpleNamespace(moving=False),
            npcs=SimpleNamespace(scene='scene',map_id=mid,terrain=Terrain(),clock=lambda:self.now,
                                 _refresh_native_position=lambda:self.sample))
        self.service = ExplorationEntities(self.c,lambda *a,**k:None)
        self.service.poll()
        self.assertIn(wire.ENTER,[int.from_bytes(p[4:8],'big') for p in self.service.poll()])
        self.rid = next(rid for rid,p in self.service.visible.items() if p==point)

    def activate(self):
        body = struct.pack('>iQQ',1,self.rid,self.store.actor)
        return self.service.handle(wire.ACTIVATE_REQ,request(self.store.actor,wire.ACTIVATE_REQ,1,body))

    def value(self):
        return self.store.state.achievements.get('counters',{}).get('11145',0)

    def test_original_resources_and_identity_distance_layer_level_gates(self):
        rows,maps = resources()
        self.assertEqual((len(rows),len(maps),sum(map(len,maps.values()))),(278,10,278))
        self.assertEqual({r['duration'] for r in rows.values()},{6000})
        self.assertEqual({p['layer'] for ps in maps.values() for p in ps},{0,1,2})
        for identity in (1,2):
            self.store.state.identity['core']['identities'][0]['identity_id'] = identity
            self.assertTrue(self.activate())
            self.assertIsNotNone(self.service.pending)
            self.service.cancel()
        for identity,state in ((3,2),(0,1)):
            row=self.store.state.identity['core']['identities'][0]
            row.update(identity_id=identity,identity_state=state)
            self.activate()
            self.assertIsNone(self.service.pending)
        row.update(identity_id=2,identity_state=2)
        self.c.role['level']=19
        self.activate()
        self.assertIsNone(self.service.pending)
        self.c.role['level']=20
        for position,physical in (((self.point['x'],self.point['y'],250,3),self.sample['physical_position']),
                                  (self.sample['position'],(self.point['x']+601,self.point['y'],500))):
            old=self.sample
            self.sample=dict(position=position,physical_position=physical)
            self.activate()
            self.assertIsNone(self.service.pending)
            self.sample=old
        self.assertEqual(self.value(),0)

    def test_six_second_collection_replay_atomic_failure_retry_and_reload(self):
        started=self.activate()
        self.assertEqual(started,[wire.build_collect_phase(900801,73,self.rid,2,6000)])
        deadline=self.service.pending[1]
        self.now+=5.9
        self.assertEqual(self.activate(),[])
        self.assertEqual(self.service.pending[1],deadline)
        self.service.poll()
        self.assertEqual(self.value(),0)
        self.now=deadline
        before=self.store.path.read_bytes()
        with patch.object(native_inventory_store,'atomic_replace',side_effect=OSError('disk failed')):
            packets=self.service.poll()
        self.assertEqual(self.value(),0)
        self.assertEqual(self.store.path.read_bytes(),before)
        self.assertNotIn(wire.build_activate_notify(self.rid,73,0),packets)
        self.activate()
        self.now+=6
        packets=self.service.poll()
        self.assertIn(wire.build_activate_notify(self.rid,73,0),packets)
        self.assertEqual(self.value(),1)
        saved=self.store.path.read_bytes()
        self.activate()
        self.now+=10
        self.service.poll()
        self.assertEqual(self.store.path.read_bytes(),saved)
        cold=PurchaseStore(self.store.path,73,{})
        self.assertEqual(cold.state.achievements['counters']['11145'],1)

    def test_explicit_cancel_movement_and_other_skill_interrupt(self):
        self.activate()
        self.service.observe_casts([wire.build_collect_phase(900801,73,self.rid,2,6000)])
        self.assertIsNotNone(self.service.pending)
        self.service.observe_casts([wire.build_collect_phase(900802,74,self.rid,2,6000)])
        self.assertIsNotNone(self.service.pending)
        self.service.observe_casts([wire.build_collect_phase(900802,73,self.rid,2,6000)])
        self.assertIsNone(self.service.pending)
        self.activate()
        self.service.observe_movement(SimpleNamespace(moving=True))
        self.assertIsNone(self.service.pending)
        self.activate()
        self.service.handle(0x17c,request(73,0x17c,1,b'\0'))
        self.assertIsNone(self.service.pending)
        self.now+=10
        self.service.poll()
        self.assertEqual(self.value(),0)

    def test_loss_of_position_health_identity_or_scene_interrupts_without_success(self):
        sample=self.sample
        for change,restore in (
                (lambda:setattr(self,'sample',None),lambda:setattr(self,'sample',sample)),
                (lambda:self.store.state.powers.update({0:(0,100)}),lambda:self.store.state.powers.update({0:(100,100)})),
                (lambda:self.c.role.update(level=19),lambda:self.c.role.update(level=20)),
                (lambda:setattr(self.c,'scene_ready',False),lambda:setattr(self.c,'scene_ready',True)),
                (lambda:self.store.state.travel.update(pending={'loading':True}),lambda:self.store.state.travel.update(pending=None)),
                (lambda:setattr(self.c.npcs,'scene','other'),lambda:setattr(self.c.npcs,'scene','scene'))):
            self.service.poll();self.service.poll()
            self.rid=next(rid for rid,p in self.service.visible.items() if p==self.point)
            self.activate()
            self.assertIsNotNone(self.service.pending)
            change()
            self.now+=6
            packets=self.service.poll()
            self.assertIsNone(self.service.pending)
            self.assertNotIn(wire.build_activate_notify(self.rid,73,0),packets)
            self.assertEqual(self.value(),0)
            restore()


if __name__=='__main__':
    unittest.main()

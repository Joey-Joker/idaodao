"""实际分配上的机关与装饰：原时长/条件、取消、存档和主子结算；只用临时角色。"""
import copy
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT
from static.calendar import test_force_ordinary as fixture
from native_force_ordinary import ForceOrdinary
from native_purchase_store import PurchaseStore, PurchaseError
from skill_protocol import build_cast_visual_probe
import entity_protocol as e
import quest_protocol as q


class Terrain:
    def __init__(self):
        self.pos = (295077, 259794, 1000, 0)
        self.calls, self.results = [], {}
        self.fresh = True

    def player_sample(self, *args):
        return dict(position=(*self.pos[:2], self.pos[2] // 2, self.pos[3]), physical_position=self.pos[:3]) if self.fresh else None

    def request(self, scene, actor, mid, points, z):
        token = str(len(self.calls) + 1)
        self.calls.append((token, scene, points))
        return token

    def complete(self, *, scene=None, ok=True):
        token, original_scene, points = self.calls[-1]
        self.results[token] = dict(scene=scene or original_scene, points=[
            dict(p, ok=ok, physical_z=1000, wire_z=500, z_factor=2) for p in points])

    def take(self, token):
        return self.results.pop(token, None)


class EntityCollection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.OrdinaryTests.setUpClass()

    def setup_case(self, case=(117, 1794448800, 281475032260660), *, instance=None):
        self.f = fixture.OrdinaryTests()
        self.f.fixture(case)
        self.addCleanup(self.f.doCleanups)
        self.terrain = Terrain()
        self.terrain.pos = (*self.f.center(self.f.task['area_id'])[:2], 1000, 0)
        self.f.npcs.terrain = self.terrain
        self.mono = 100.0
        identity = self.f.key if instance is None else f'{self.f.key}.{instance}'
        self.entities = self.f.service.entities[identity]
        for entity in self.f.service.entities.values(): entity.mono = lambda: self.mono
        self.f.c.movement.moving = False
        self.f.send(q.ACCEPT_REQ)
        first, second = (step['quest_id'] for step in self.f.task['steps'][:2])
        self.f.send(q.ACCEPT_REQ, qid=first)
        first_index=self.f.task['steps'][0]['source_indices'][0]
        if self.f.task['goals'][first_index]['kind']=='QRT_TRIG_ENTITY':
            self.assertEqual(self.entities.child,first)
            return
        if self.entities.requires_accepted_view:
            self.assertEqual(self.entities.poll_replies(), [])
            self.assertFalse(self.terrain.calls)
        self.f.talk(self.f.task['steps'][0]['source_indices'][0])
        self.f.send(q.COMMIT_REQ, qid=first)
        self.f.send(q.ACCEPT_REQ, qid=second)

    def test_263_two_collect_goals_then_both_merchants_before_primary_reward(self):
        self.setup_case((263,1794621600,281475032260659),instance=40752)
        self.assertEqual([s['source_indices'] for s in self.f.task['steps']],[[0],[1,4],[2,3]])
        services=[v for v in self.f.service.entities.values() if v.key=='263']
        self.assertEqual(len(services),61)
        self.assertEqual(sum(not v.collectable for v in services),47)
        self.assertEqual(len(self.f.task['entity_points']),14)
        world=fixture.npc_resources.resources()['worlds']['10011']['manifest']
        npcs=[p for p in world['npcs'] if p['force_task']==263]
        self.assertEqual({(p['template_id'],p['instance_id']) for p in npcs},
                         {(31120200+i,4826+i) for i in range(6)})
        self.assertTrue(all(fixture.npc_resources.visible(p,self.f.store.state,self.f.mall.actor,self.f.now) for p in npcs))
        for instance in (40734,40735,40738,40739,40740,40742,40728):
            self.assertNotIn(f'263.{instance}',self.f.service.entities)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45508),q.ACCEPT_RSP,-1,45508)
        for instance,local,count in ((40759,1,1),(40752,0,1),(40760,1,2),(40753,0,2)):
            self.entities=self.f.service.entities[f'263.{instance}'];self.spawn();self.start();packets=self.advance(1)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45507,local,count,0))
            self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
            if instance!=40753:self.f.result(self.f.send(q.COMMIT_REQ,qid=45507),q.COMMIT_RSP,-1,45507)
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45507),q.COMMIT_RSP,0,45507)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45508),q.ACCEPT_RSP,0,45508)
        for source,local in ((3,1),(2,0)):
            packets=self.f.talk(source)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45508,local,1,0))
            self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,-1)
            if source==3:self.f.result(self.f.send(q.COMMIT_REQ,qid=45508),q.COMMIT_RSP,-1,45508)
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45508),q.COMMIT_RSP,0,45508)
        self.assertEqual(self.f.store.state.actor_activity['active'],0)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_1'],300)
        self.assertEqual(state.wallets['tiankui'],100)
        self.assertEqual(state.actor_activity['active'],50)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)
        saved=self.f.path.read_bytes();self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_222_first_collect_child_needs_no_intro_and_middle_talk_gates_herbs(self):
        self.setup_case((222,1794535200,281475032260664),instance=40788)
        held=self.f.store.state.force_ordinary['accepted']['222']
        self.assertEqual(held['counters'],[0]*8)
        self.assertTrue(held['children'][0]['accepted_at'])
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45209),q.ACCEPT_RSP,-1,45209)
        later=self.f.service.entities['222.40809']
        self.assertEqual(later.poll_replies(),[]);self.assertFalse(self.terrain.calls)
        for instance in (40788,40789,40790):
            self.entities=self.f.service.entities[f'222.{instance}'];self.spawn();self.start();packets=self.advance(1)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIB',event,16),(1,45207,0))
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45207),q.COMMIT_RSP,0,45207)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45209),q.ACCEPT_RSP,-1,45209)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45208),q.ACCEPT_RSP,0,45208)
        event=next(p for p in self.f.talk(1) if fixture.opcode(p)==q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45208,0,1,0))
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45208),q.COMMIT_RSP,0,45208)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45209),q.ACCEPT_RSP,0,45209)
        for instance in (40809,40810,40811):
            self.entities=self.f.service.entities[f'222.{instance}'];self.spawn();self.start();self.advance(1)
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45209),q.COMMIT_RSP,0,45209)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,-1)
        self.f.send(q.ACCEPT_REQ,qid=45210);self.f.talk(3)
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45210),q.COMMIT_RSP,0,45210)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_3'],300)
        self.assertEqual(state.wallets['tiankui'],100)
        self.assertEqual(state.actor_activity['active'],50)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)
        saved=self.f.path.read_bytes();self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_265_water_and_wood_share_child_but_jar_waits_for_both_and_commit(self):
        self.setup_case((265,1794967200,281475032260659),instance=40776)
        self.assertEqual([s['source_indices'] for s in self.f.task['steps']],[[0],[1],[2,3],[4],[5]])
        for instance in range(40900,40913):self.assertNotIn(f'265.{instance}',self.f.service.entities)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45519),q.ACCEPT_RSP,-1,45519)
        self.f.talk(1);self.f.send(q.COMMIT_REQ,qid=45518)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45519),q.ACCEPT_RSP,0,45519)
        jar=self.f.service.entities['265.40801']
        self.assertEqual(jar.poll_replies(),[]);self.assertFalse(self.terrain.calls)
        for instance,local,count in ((40798,1,1),(40776,0,1),(40777,0,2),(40778,0,3)):
            self.entities=self.f.service.entities[f'265.{instance}'];self.spawn();self.start();packets=self.advance(1)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45519,local,count,0))
            self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
            if count<3:self.f.result(self.f.send(q.COMMIT_REQ,qid=45519),q.COMMIT_RSP,-1,45519)
            self.f.result(self.f.send(q.ACCEPT_REQ,qid=45520),q.ACCEPT_RSP,-1,45520)
        self.assertEqual(self.f.store.state.force_ordinary['accepted']['265']['counters'][:6],[1,1,3,1,0,0])
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45519),q.COMMIT_RSP,0,45519)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45520),q.ACCEPT_RSP,0,45520)
        self.entities=jar;self.spawn();self.start();packets=self.advance(1)
        event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45520,0,1,0))
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45520),q.COMMIT_RSP,0,45520)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,-1)
        self.finish_haizheng_dialog(45521,5)

    def test_265_parent_accept_uses_rectangle_extents_instead_of_unused_circle_radius(self):
        f=fixture.OrdinaryTests();f.fixture((265,1794967200,281475032260659))
        self.addCleanup(f.doCleanups)
        saved=f.path.read_bytes()
        f.c.movement.position=(125548,215041,1234,0)  # dx9000: outside halfX8000, inside raw LRange12000.
        f.result(f.send(q.ACCEPT_REQ),q.ACCEPT_RSP,-1)
        self.assertEqual(f.path.read_bytes(),saved)
        f.c.movement.position=(116548,227541,1234,0)  # dy12500: inside halfY13000, outside raw LRange12000.
        f.result(f.send(q.ACCEPT_REQ),q.ACCEPT_RSP,0)
        self.assertIn('265',f.store.state.force_ordinary['accepted'])

    def test_256_luqing_dialog_gates_original_tea_and_parent_uses_220_commerce_reward(self):
        self.setup_case((256,1794967200,281475032260662),instance=40656)
        self.assertEqual(len(self.f.task['entity_points']),25)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45910),q.ACCEPT_RSP,-1,45910)
        self.f.talk(1);self.f.result(self.f.send(q.COMMIT_REQ,qid=45909),q.COMMIT_RSP,0,45909)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45910),q.ACCEPT_RSP,0,45910)
        for count,instance in enumerate((40656,40657,40658),1):
            self.entities=self.f.service.entities[f'256.{instance}'];self.spawn();self.start();packets=self.advance(1)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45910,0,count,0))
            self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45910),q.COMMIT_RSP,0,45910)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,-1)
        self.f.send(q.ACCEPT_REQ,qid=45911);self.f.talk(3)
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45911),q.COMMIT_RSP,0,45911)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_2'],220)
        self.assertEqual(state.wallets['native_money_11'],5000)
        self.assertEqual(state.actor_activity['active'],50)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),10)
        saved=self.f.path.read_bytes();self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def spawn(self):
        self.terrain.pos = (self.entities.place['x'], self.entities.place['y'], 1000, self.entities.place['plane'])
        self.assertEqual(self.entities.poll_replies(), [])
        self.terrain.complete()
        packets = self.entities.poll_replies()
        packet = next(p for p in packets if fixture.opcode(p) == e.ENTER)
        cpu = CPU(packet[12:]); self.assertEqual(cpu.run(0x3954bf0), (0, len(packet) - 12))
        self.assertEqual(cpu.read(OUTPUT, 4), self.entities.data['entity_id'])
        self.assertEqual(cpu.read(OUTPUT + 0x5c, 4), self.entities.place['instance_id'])
        self.assertEqual(cpu.read(OUTPUT + 0x68, 4), 1000)  # Entity physical Z, not NPC wire500.
        self.assertEqual(cpu.read(OUTPUT + 0x6c, 1), self.entities.place['plane'])
        self.rid = self.entities.point['rid']
        return packets

    def raw(self, mid=e.ACTIVATE_REQ, *, entities=None, owner=None, body_owner=None):
        actor = self.f.mall.actor
        if mid == e.ACTIVATE_REQ:
            ids = [self.rid] if entities is None else entities
            body = struct.pack('>i', len(ids)) + struct.pack('>' + 'Q' * len(ids), *ids) + struct.pack('>Q', actor if body_owner is None else body_owner)
        else:
            body = b'\0'
        return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 70, actor if owner is None else owner, mid) + body

    def start(self):
        packets = self.f.service.handle_request(e.ACTIVATE_REQ, self.raw())
        self.assertIn(0x15f, list(map(fixture.opcode, packets)))
        self.assertNotIn(e.ACTIVATE_NOTIFY, list(map(fixture.opcode, packets)))
        self.assertNotIn(q.EVENT_NOTIFY, list(map(fixture.opcode, packets)))
        return packets

    def advance(self, seconds):
        self.mono += seconds
        self.f.now += seconds
        return self.entities.poll_replies()

    def counter(self):
        return self.f.store.state.force_ordinary['accepted'][self.f.key]['counters'][1]

    def finish_haizheng_dialog(self, last, arg):
        self.f.send(q.ACCEPT_REQ,qid=last);packets=self.f.talk(arg)
        event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,last,0,1,0))
        self.f.send(q.COMMIT_REQ,qid=last)
        self.assertEqual(self.f.store.state.actor_activity['active'],0)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_1'],300)
        self.assertEqual(state.wallets['tiankui'],100)
        self.assertEqual(state.actor_activity['active'],50)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)
        saved=self.f.path.read_bytes();self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_239_second_medicine_requires_first_bridge_commit_and_its_own_accept(self):
        self.setup_case((239,1794276000,281475032260667),instance=40995)
        later=self.f.service.entities['239.41018']
        self.terrain.pos=(later.place['x'],later.place['y'],1000,0)
        self.assertEqual(later.poll_replies(),[]);self.assertFalse(self.terrain.calls)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45621),q.ACCEPT_RSP,-1,45621)
        for instance in (40995,40996,40997):
            self.entities=self.f.service.entities[f'239.{instance}'];self.spawn();self.start();self.advance(1)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45621),q.ACCEPT_RSP,-1,45621)
        calls=len(self.terrain.calls);self.assertEqual(later.poll_replies(),[])
        self.assertEqual(len(self.terrain.calls),calls)
        self.f.send(q.COMMIT_REQ,qid=45620)
        self.assertEqual(later.poll_replies(),[])
        self.assertEqual(len(self.terrain.calls),calls)
        self.f.send(q.ACCEPT_REQ,qid=45621)
        for number,instance in enumerate((41018,41019,41020),1):
            self.entities=self.f.service.entities[f'239.{instance}'];self.spawn();self.start();packets=self.advance(1)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45621,0,number,0))
            self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
        self.f.send(q.COMMIT_REQ,qid=45621)
        self.finish_haizheng_dialog(45622,3)

    def test_218_both_book_halves_then_original_nonconsecutive_roster_and_final_dialog(self):
        self.setup_case((218,1794448800,281475032260660),instance=40925)
        self.assertEqual([s['quest_id'] for s in self.f.task['steps']],[45419,45420,45422,45423])
        roster=self.f.service.entities['218.40927']
        self.assertEqual(roster.poll_replies(),[])
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45422),q.ACCEPT_RSP,-1,45422)
        self.spawn();self.start();self.advance(1)
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45420),q.COMMIT_RSP,-1,45420)
        self.entities=self.f.service.entities['218.40926'];self.spawn();self.start();packets=self.advance(1)
        event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45420,1,1,0))
        self.f.send(q.COMMIT_REQ,qid=45420)
        saved=self.f.path.read_bytes();self.assertIsNone(self.f.send(q.ACCEPT_REQ,qid=45421))
        self.assertEqual(self.f.path.read_bytes(),saved)
        self.assertEqual(roster.poll_replies(),[])
        self.f.send(q.ACCEPT_REQ,qid=45422)
        self.entities=roster;self.spawn();self.start();packets=self.advance(1)
        event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45422,0,1,0))
        self.f.send(q.COMMIT_REQ,qid=45422)
        wire=self.f.quick.snapshot(self.f.store.state);cpu=CPU(wire[12:]);cpu.run(0x3ace3a0)
        root=OUTPUT+12
        parent=next(root+4+i*0x128 for i in range(cpu.read(root,4)) if cpu.read(root+4+i*0x128,4)==45418)
        self.assertEqual([cpu.read(parent+0x12+i*4,4) for i in range(4)],[1,1,1,0])
        self.finish_haizheng_dialog(45423,4)

    def test_239_second_bridge_save_failure_keeps_committed_first_bridge(self):
        self.setup_case((239,1794276000,281475032260667),instance=40995)
        for instance in (40995,40996,40997):
            self.entities=self.f.service.entities[f'239.{instance}'];self.spawn();self.start();self.advance(1)
        self.f.send(q.COMMIT_REQ,qid=45620);self.f.send(q.ACCEPT_REQ,qid=45621)
        self.entities=self.f.service.entities['239.41018'];self.spawn();self.start()
        before,saved=copy.deepcopy(self.f.store.state),self.f.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('next bridge disk failure')):
            self.advance(1)
        self.assertEqual(self.f.store.state,before);self.assertEqual(self.f.path.read_bytes(),saved)
        held=self.f.store.state.force_ordinary['accepted']['239']
        self.assertTrue(held['children'][1]['committed_at']);self.assertEqual(held['counters'][1:3],[3,0])
        self.start();self.advance(1)
        self.assertEqual(self.f.store.state.force_ordinary['accepted']['239']['counters'][1:3],[3,1])

    def test_218_quick_during_roster_commits_actual_tree_without_inventing_skipped_id(self):
        self.setup_case((218,1794448800,281475032260660),instance=40925)
        for instance in (40925,40926):
            self.entities=self.f.service.entities[f'218.{instance}'];self.spawn();self.start();self.advance(1)
        self.f.send(q.COMMIT_REQ,qid=45420);self.f.send(q.ACCEPT_REQ,qid=45422)
        self.entities=self.f.service.entities['218.40927'];self.spawn();self.start()
        self.quick_pending_must_not_credit_again()
        wire=self.f.quick.snapshot(self.f.store.state);cpu=CPU(wire[12:]);cpu.run(0x3ace3a0)
        root=OUTPUT+12
        self.assertTrue(cpu.read(root+0x73a4+45422//8,1)&(1<<(45422%8)))
        self.assertFalse(cpu.read(root+0x73a4+45421//8,1)&(1<<(45421%8)))

    def finish_two_category_case(self, sequence):
        child=self.f.task['steps'][1]['quest_id']
        last=self.f.task['steps'][2]['quest_id']
        for ordinal,(instance,local,count) in enumerate(sequence):
            self.entities=self.f.service.entities[f'{self.f.key}.{instance}'];self.spawn();self.start();packets=self.advance(1)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,child,local,count,0))
            saved=self.f.path.read_bytes();self.f.service.handle_request(e.ACTIVATE_REQ,self.raw())
            self.assertEqual(self.f.path.read_bytes(),saved)
            self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
            if ordinal+1<len(sequence):
                self.f.result(self.f.send(q.COMMIT_REQ,qid=child),q.COMMIT_RSP,-1,child)
        self.f.send(q.COMMIT_REQ,qid=child);self.f.send(q.ACCEPT_REQ,qid=last);self.f.talk(3)
        self.f.send(q.COMMIT_REQ,qid=last)
        self.assertEqual(self.f.store.state.actor_activity['active'],0)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        saved=self.f.path.read_bytes();self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_225_water_completes_once_and_three_herbs_are_still_required(self):
        self.setup_case((225,1794276000,281475032260660),instance=40932)
        self.assertEqual(self.f.task['goals'][1]['count'],3)
        self.assertEqual(self.f.task['goals'][2]['count'],1)
        self.assertEqual(self.entities.place['raw']['FlockID'],'0')
        self.finish_two_category_case(((40932,1,1),(40912,0,1),(40913,0,2),(40914,0,3)))
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_3'],300)
        self.assertEqual(state.wallets['tiankui'],100)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)

    def test_250_jiangnan_cannot_publish_in_dongyue_and_requires_both_categories(self):
        self.setup_case((250,1794362400,281475032260662),instance=40468)
        self.f.c.travel.location['map_id']=self.f.npcs.map_id=10002
        self.assertEqual(self.entities.poll_replies(),[])
        self.assertFalse(self.terrain.calls)
        self.f.c.travel.location['map_id']=self.f.npcs.map_id=10011
        self.finish_two_category_case(((40468,0,1),(40490,1,1),(40469,0,2),(40492,1,2),(40470,0,3),(40493,1,3)))
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_3'],220)
        self.assertEqual(state.wallets['tiankui'],100)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),10)

    def test_257_jiangnan_commerce_pays_song_money_and_no_tiankui(self):
        self.setup_case((257,1794621600,281475032260661),instance=40615)
        self.finish_two_category_case(((40615,0,1),(40635,1,1),(40616,0,2),(40636,1,2),(40617,0,3),(40637,1,3)))
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_2'],300)
        self.assertEqual(state.wallets['native_money_11'],5000)
        self.assertEqual(state.wallets.get('tiankui',0),0)
        self.assertNotIn('4294',state.weekly_calendar['statistics'])
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)

    def test_empty_visible_conditions_render_targets_before_accept_without_collect_permission(self):
        for tid,day,point,deco in ((227,1794535200,40940,40952),(258,1794967200,40523,40521)):
            with self.subTest(task=tid):
                self.f=fixture.OrdinaryTests();self.f.fixture((tid,day,281475032260664))
                self.addCleanup(self.f.doCleanups)
                self.terrain=Terrain();self.f.npcs.terrain=self.terrain
                self.mono=100.;self.f.c.movement.moving=False
                saved=self.f.path.read_bytes()
                for instance in (point,deco):
                    self.entities=self.f.service.entities[f'{tid}.{instance}'];self.entities.mono=lambda:self.mono
                    self.assertFalse(self.entities.requires_accepted_view)
                    self.assertIsNone(self.entities._scope(collection=True))
                    self.spawn()
                    denied=self.f.service.handle_request(e.ACTIVATE_REQ,self.raw())
                    notice=next(p for p in denied if fixture.opcode(p)==e.ACTIVATE_NOTIFY)
                    self.assertEqual(struct.unpack_from('>i',notice,28)[0],-1)
                    self.assertNotIn(0x15f,list(map(fixture.opcode,denied)))
                    self.assertNotIn(q.EVENT_NOTIFY,list(map(fixture.opcode,denied)))
                    self.assertIsNone(self.entities.pending)
                self.assertEqual(self.f.path.read_bytes(),saved)
                self.assertNotIn(str(tid),self.f.store.state.force_ordinary['accepted'])

    def test_visible_target_cancels_old_chant_when_authoritative_child_snapshot_commits(self):
        self.setup_case((258,1794967200,281475032260664),instance=40523)
        self.spawn();self.start();view=self.entities.context;rid=self.rid
        # 模拟新的合法持久化快照已经提交该子任务，旧读条回调尚未到期。
        proposed=copy.deepcopy(self.f.store.state)
        held=proposed.force_ordinary['accepted']['258']
        held['counters'][1]=3;held['children'][1]['committed_at']=int(self.f.now)
        self.f.store._commit(proposed);saved=self.f.path.read_bytes()
        packets=self.entities.poll_replies()
        self.assertIn(e.build_collect_phase(self.entities.skill,self.f.mall.actor,rid,0x200),packets)
        self.assertNotIn(q.EVENT_NOTIFY,list(map(fixture.opcode,packets)))
        self.assertIsNone(self.entities.pending)
        self.assertEqual(self.entities.context,view)
        self.assertEqual(self.entities.point['rid'],rid)
        self.assertTrue(self.entities.visible)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_227_flowers_commit_hides_first_npc_but_empty_visible_targets_remain(self):
        self.setup_case((227,1794535200,281475032260664),instance=40940)
        world=json.loads((HERE/'resources_force_ordinary_world.json').read_text('utf-8'))
        npc=next(p for p in world['worlds']['10002']['manifest']['npcs'] if p['template_id']==31120133)
        self.assertTrue(self.f.npcs.force_assignment_visible(npc))
        for instance in (40954,41333):self.assertNotIn(f'227.{instance}',self.f.service.entities)
        for instance,local,count in ((40940,0,1),(40937,1,1),(40941,0,2),(40938,1,2),(40942,0,3),(40939,1,3)):
            self.entities=self.f.service.entities[f'227.{instance}'];self.spawn();self.start();packets=self.advance(1)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45231,local,count,0))
            self.assertIn(e.LEAVE,list(map(fixture.opcode,self.entities.poll_replies())))
        self.assertTrue(self.f.npcs.force_assignment_visible(npc))
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45231),q.COMMIT_RSP,0,45231)
        self.assertFalse(self.f.npcs.force_assignment_visible(npc))
        self.entities=self.f.service.entities['227.40940']
        self.terrain.pos=(self.entities.place['x'],self.entities.place['y'],1000,0)
        self.mono+=8;self.f.now+=8
        self.assertIn(e.ENTER,list(map(fixture.opcode,self.entities.poll_replies())))
        self.rid=self.entities.point['rid'];saved=self.f.path.read_bytes()
        denied=self.f.service.handle_request(e.ACTIVATE_REQ,self.raw())
        self.assertNotIn(0x15f,list(map(fixture.opcode,denied)))
        self.assertEqual(self.f.path.read_bytes(),saved)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45233),q.ACCEPT_RSP,-1,45233)
        self.f.send(q.ACCEPT_REQ,qid=45232);self.f.talk(3);self.f.send(q.COMMIT_REQ,qid=45232)
        self.f.send(q.ACCEPT_REQ,qid=45233)
        self.entities=self.f.service.entities['227.40953'];self.spawn();self.start();self.advance(1)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,-1)
        self.f.send(q.COMMIT_REQ,qid=45233)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_3'],220)
        self.assertEqual(state.wallets['tiankui'],100)
        self.assertEqual(state.actor_activity['active'],50)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),10)
        saved=self.f.path.read_bytes();self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_258_original_grinding_then_wine_altar_before_final_mochou_dialog(self):
        self.setup_case((258,1794967200,281475032260664),instance=40523)
        self.assertEqual([s['source_indices'] for s in self.f.task['steps']],[[0],[1],[2],[4],[3]])
        self.assertNotIn('258.40890',self.f.service.entities)
        for child,instances in ((45920,(40523,40524,40525)),(45921,(40522,)),(45922,(40803,))):
            if child!=45920:self.f.result(self.f.send(q.ACCEPT_REQ,qid=child),q.ACCEPT_RSP,0,child)
            for count,instance in enumerate(instances,1):
                self.entities=self.f.service.entities[f'258.{instance}'];self.spawn();self.start();packets=self.advance(1)
                event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
                self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,child,0,count,0))
                self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
            self.f.result(self.f.send(q.COMMIT_REQ,qid=child),q.COMMIT_RSP,0,child)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,-1)
        self.f.send(q.ACCEPT_REQ,qid=45923);self.f.talk(3);self.f.send(q.COMMIT_REQ,qid=45923)
        self.finish_commerce_parent()

    def finish_commerce_parent(self):
        self.assertEqual(self.f.store.state.actor_activity['active'],0)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_2'],300)
        self.assertEqual(state.wallets['native_money_11'],5000)
        self.assertEqual(state.wallets.get('tiankui',0),0)
        self.assertEqual(state.actor_activity['active'],50)
        self.assertNotIn('4294',state.weekly_calendar['statistics'])
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)
        saved=self.f.path.read_bytes();self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_231_source4_intro_then_second_npc_and_both_original_categories(self):
        self.setup_case((231,1794535200,281475032260660),instance=41170)
        self.assertEqual([s['source_indices'] for s in self.f.task['steps']],[[4],[0],[1,2],[3]])
        self.assertEqual(self.f.store.state.force_ordinary['accepted']['231']['counters'][:5],[0,0,0,0,1])
        rejected=self.f.send(q.NPC_TALK_REQ,qid=46020,index=0)
        self.assertNotIn(q.EVENT_NOTIFY,list(map(fixture.opcode,rejected)))
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=46021),q.ACCEPT_RSP,-1,46021)
        self.f.talk(0);self.f.send(q.COMMIT_REQ,qid=46020);self.f.send(q.ACCEPT_REQ,qid=46021)
        for instance,local,count in ((41170,0,1),(41155,1,1),(41171,0,2),(41156,1,2),(41172,0,3),(41157,1,3)):
            self.entities=self.f.service.entities[f'231.{instance}'];self.spawn();self.start();packets=self.advance(1)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,46021,local,count,0))
            self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,-1)
        self.f.send(q.COMMIT_REQ,qid=46021);self.f.send(q.ACCEPT_REQ,qid=46022)
        self.f.talk(3);self.f.send(q.COMMIT_REQ,qid=46022)
        self.finish_commerce_parent()

    def test_232_oilstone_return_gates_two_task_owned_logs_and_original_dialog(self):
        self.setup_case((232,1794535200,281475032260663),instance=41184)
        self.assertEqual([s['quest_id'] for s in self.f.task['steps']],[46025,46027,46028,46029])
        wood=self.f.service.entities['232.41197']
        self.assertEqual(wood.poll_replies(),[])
        for instance in range(41345,41353):self.assertNotIn(f'232.{instance}',self.f.service.entities)
        for count,instance in enumerate((41184,41185,41186),1):
            self.entities=self.f.service.entities[f'232.{instance}'];self.spawn();self.start();packets=self.advance(1)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,46027,0,count,0))
        self.f.send(q.COMMIT_REQ,qid=46027)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=46029),q.ACCEPT_RSP,-1,46029)
        calls=len(self.terrain.calls);self.assertEqual(wood.poll_replies(),[])
        self.assertEqual(len(self.terrain.calls),calls)
        self.f.send(q.ACCEPT_REQ,qid=46028)
        self.f.result(self.f.send(q.COMMIT_REQ,qid=46028),q.COMMIT_RSP,-1,46028)
        self.f.talk(2);self.f.send(q.COMMIT_REQ,qid=46028);self.f.send(q.ACCEPT_REQ,qid=46029)
        for count,instance in enumerate((41197,41201),1):
            self.entities=self.f.service.entities[f'232.{instance}'];self.spawn();self.start();packets=self.advance(1)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,46029,0,count,0))
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,-1)
        self.f.send(q.COMMIT_REQ,qid=46029)
        compiled=json.loads((HERE/'resources_qiaoduan_compiled_catalog.json').read_text('utf-8'))
        self.assertIn('31120044',compiled['children']['46025']['events']['acceptEvent'])
        self.assertIn('31120044',compiled['children']['46029']['events']['commitEvent'])
        self.finish_commerce_parent()

    def test_232_noncollectable_decorations_show_without_accept_and_never_mutate_save(self):
        self.f=fixture.OrdinaryTests();self.f.fixture((232,1794535200,281475032260663))
        self.addCleanup(self.f.doCleanups)
        self.terrain=Terrain();self.f.npcs.terrain=self.terrain
        self.mono=100.;self.f.c.movement.moving=False
        ids=(41198,41199,41200,41278,41279,41280,41285,41286)
        saved=self.f.path.read_bytes()
        for instance in ids:
            self.entities=self.f.service.entities[f'232.{instance}'];self.entities.mono=lambda:self.mono
            self.assertFalse(self.entities.collectable)
            self.assertIsNone(self.entities.child);self.assertIsNone(self.entities.source_index)
            self.assertEqual(self.entities.cfg['m_enIsDisplayName'],'E_EDS_ALWAYS_HIDE')
            self.spawn()
            denied=self.f.service.handle_request(e.ACTIVATE_REQ,self.raw())
            notice=next(p for p in denied if fixture.opcode(p)==e.ACTIVATE_NOTIFY)
            self.assertEqual(struct.unpack_from('>i',notice,28)[0],-1)
            self.assertNotIn(0x15f,list(map(fixture.opcode,denied)))
            self.assertNotIn(q.EVENT_NOTIFY,list(map(fixture.opcode,denied)))
            self.assertIsNone(self.entities.pending)
        self.assertEqual(self.f.path.read_bytes(),saved)
        self.assertNotIn('232',self.f.store.state.force_ordinary['accepted'])
        self.f.now+=3*86400
        for instance in ids:
            entity=self.f.service.entities[f'232.{instance}']
            self.assertIn(e.LEAVE,list(map(fixture.opcode,entity.poll_replies())))
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_231_232_same_group_real_dual_assignment_preserves_both_child_snapshots(self):
        self.setup_case((231,1794535200,281475032260663),instance=41170)
        self.assertTrue({'231','232'}<=self.f.store.state.force_calendar['tasks'].keys())
        self.f.talk(0);self.f.send(q.COMMIT_REQ,qid=46020);self.f.send(q.ACCEPT_REQ,qid=46021)
        self.terrain.pos=(*self.f.center(80341)[:2],1000,0)
        self.f.send(q.ACCEPT_REQ,qid=46024);self.f.send(q.ACCEPT_REQ,qid=46025)
        self.f.npcs.talking=123;self.f.point=dict(template_id=31120158)
        self.f.send(q.NPC_TALK_REQ,qid=46025,index=0)
        self.f.send(q.COMMIT_REQ,qid=46025);self.f.send(q.ACCEPT_REQ,qid=46027)
        for identity in ('231.41170','232.41184'):
            self.entities=self.f.service.entities[identity];self.spawn();self.start();self.advance(1)
        self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
        self.assertEqual(self.f.store.state.force_ordinary['accepted']['231']['counters'][:5],[1,1,0,0,1])
        self.assertEqual(self.f.store.state.force_ordinary['accepted']['232']['counters'][:4],[1,1,0,0])
        packet=self.f.quick.snapshot(self.f.store.state);cpu=CPU(packet[12:])
        self.assertEqual(cpu.run(0x3ace3a0),(0,len(packet)-12))
        root=OUTPUT+12
        for qid,expected in ((46021,[1,0]),(46027,[1]),(46018,[1,1,0,0]),(46024,[1,0,0,0])):
            row=next(root+4+i*0x128 for i in range(cpu.read(root,4)) if cpu.read(root+4+i*0x128,4)==qid)
            self.assertEqual([cpu.read(row+0x12+i*4,4) for i in range(len(expected))],expected)
        self.assertEqual(self.f.store.state.actor_activity['active'],0)

    def single_clue_return(self,case,reputation):
        self.setup_case(case)
        child,last=(s['quest_id'] for s in self.f.task['steps'][1:])
        self.spawn();self.start()
        self.assertNotIn(q.EVENT_NOTIFY,list(map(fixture.opcode,self.advance(2.999))))
        packets=self.advance(.002)
        event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,child,0,1,0))
        self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
        self.assertEqual(self.counter(),1)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,-1)
        self.f.result(self.f.send(q.COMMIT_REQ,qid=child),q.COMMIT_RSP,0,child)
        saved=self.f.path.read_bytes()
        replay=self.f.send(q.COMMIT_REQ,qid=child)
        self.f.result(replay,q.COMMIT_RSP,-1,child)
        self.assertIn(q.SNAPSHOT,list(map(fixture.opcode,replay)))
        self.assertEqual(self.f.path.read_bytes(),saved)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=last),q.ACCEPT_RSP,0,last)
        self.f.talk(2);self.f.result(self.f.send(q.COMMIT_REQ,qid=last),q.COMMIT_RSP,0,last)
        compiled=json.loads((HERE/'resources_qiaoduan_compiled_catalog.json').read_text('utf-8'))
        for qid in (child,last):
            self.assertTrue(compiled['children'][str(qid)]['events']['commitEvent'].startswith('AddSelfTalkTime('))
        self.assertEqual(self.f.store.state.actor_activity['active'],0)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        state=self.f.store.state
        self.assertEqual(state.wallets[reputation],300)
        self.assertEqual(state.wallets['tiankui'],100)
        self.assertEqual(state.wallets.get('native_money_11',0),0)
        self.assertEqual(state.actor_activity['active'],50)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==88222 and i.flags&1),1)
        saved=self.f.path.read_bytes();self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_115_original_single_clue_and_qiluomei_return_pay_juezhixuan_reward(self):
        self.single_clue_return((115,1794621600,281475032260661),'native_force_3')

    def test_118_original_single_clue_and_qiluomei_return_pay_haizheng_reward(self):
        self.single_clue_return((118,1794967200,281475032260660),'native_force_1')

    def test_shared_area118_expiry_cancels_old_clue_before_real115_assignment(self):
        self.setup_case((118,1794967200,281475032260660))
        self.spawn();self.start();old_request=self.raw()
        self.f.now+=3*86400;self.mono+=3*86400
        packets=self.f.service.poll_replies()
        self.assertIn(e.LEAVE,list(map(fixture.opcode,packets)))
        self.assertNotIn(q.EVENT_NOTIFY,list(map(fixture.opcode,packets)))
        self.assertIsNone(self.entities.pending)
        self.assertNotIn('118',self.f.store.state.force_calendar['tasks'])
        self.assertNotIn('118',self.f.store.state.force_ordinary['accepted'])
        self.assertIn('115',self.f.store.state.force_calendar['tasks'])
        for tid in (115,118):
            self.assertEqual(self.f.npcs.force_assignment_visible(dict(force_task=tid,force_flock=0)),tid==115)
        stale=self.f.service.handle_request(e.ACTIVATE_REQ,old_request)
        self.assertIsNone(stale)
        self.assertEqual(self.f.store.state.actor_activity['active'],0)
        self.f.key='115';self.f.task=self.f.service.tasks['115']
        self.f.result(self.f.send(q.ACCEPT_REQ),q.ACCEPT_RSP,0)
        self.f.send(q.ACCEPT_REQ,qid=45186);self.f.talk(0);self.f.send(q.COMMIT_REQ,qid=45186)
        self.f.send(q.ACCEPT_REQ,qid=45187)
        self.entities=self.f.service.entities['115'];self.spawn();self.start();self.advance(3)
        self.assertEqual(self.counter(),1)
        self.f.send(q.COMMIT_REQ,qid=45187);self.f.send(q.ACCEPT_REQ,qid=45188)
        self.f.talk(2);self.f.send(q.COMMIT_REQ,qid=45188)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        self.assertEqual(self.f.store.state.wallets['native_force_3'],300)
        self.assertEqual(self.f.store.state.wallets.get('native_force_1',0),0)

    def sequential_treasure(self,case,first_point,last_point,reputation,money,amount):
        self.setup_case(case,instance=first_point)
        first,last=(s['quest_id'] for s in self.f.task['steps'][1:])
        later=self.f.service.entities[f'{self.f.key}.{last_point}']
        self.assertEqual(later.poll_replies(),[])
        self.assertFalse(self.terrain.calls)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=last),q.ACCEPT_RSP,-1,last)
        self.spawn();self.start()
        self.assertNotIn(q.EVENT_NOTIFY,list(map(fixture.opcode,self.advance(2.999))))
        packets=self.advance(.002)
        event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,first,0,1,0))
        self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
        self.assertEqual(self.f.store.state.force_ordinary['accepted'][self.f.key]['counters'][:3],[1,1,0])
        calls=len(self.terrain.calls)
        self.assertEqual(later.poll_replies(),[])
        self.assertEqual(len(self.terrain.calls),calls)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=last),q.ACCEPT_RSP,-1,last)
        self.f.result(self.f.send(q.COMMIT_REQ,qid=first),q.COMMIT_RSP,0,first)
        self.assertEqual(later.poll_replies(),[])
        self.assertEqual(len(self.terrain.calls),calls)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=last),q.ACCEPT_RSP,0,last)
        self.entities=later;self.spawn();self.start();packets=self.advance(3)
        event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,last,0,1,0))
        self.assertEqual(later.place['plane'],1 if case[0]==122 else 0)
        self.assertEqual(self.f.store.state.force_ordinary['accepted'][self.f.key]['counters'][:3],[1,1,1])
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,-1)
        self.assertEqual(self.f.store.state.actor_activity['active'],0)
        self.f.result(self.f.send(q.COMMIT_REQ,qid=last),q.COMMIT_RSP,0,last)
        compiled=json.loads((HERE/'resources_qiaoduan_compiled_catalog.json').read_text('utf-8'))
        self.assertTrue(compiled['children'][str(last)]['events']['commitEvent'].startswith('AddSelfTalkTime('))
        saved=self.f.path.read_bytes()
        replay=self.f.send(q.COMMIT_REQ,qid=last)
        self.f.result(replay,q.COMMIT_RSP,-1,last)
        self.assertIn(q.SNAPSHOT,list(map(fixture.opcode,replay)))
        self.assertEqual(self.f.path.read_bytes(),saved)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        state=self.f.store.state
        self.assertEqual(state.wallets[reputation],300)
        self.assertEqual(state.wallets[money],amount)
        self.assertEqual(state.actor_activity['active'],50)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==88222 and i.flags&1),1)
        saved=self.f.path.read_bytes();self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_116_original_two_clues_need_distinct_child_commits_before_reward(self):
        self.sequential_treasure((116,1794880800,281475032260666),40780,40781,'native_force_3','tiankui',100)

    def test_119_original_two_clues_pay_only_haizheng_renown_and_final_reward(self):
        self.sequential_treasure((119,1794880800,281475032260662),40782,40783,'native_force_1','tiankui',100)

    def test_122_second_original_clue_keeps_layer_one_and_commerce_reward(self):
        self.sequential_treasure((122,1794880800,281475032260660),40784,40785,'native_force_2','native_money_11',5000)
        self.assertEqual(self.f.store.state.wallets.get('tiankui',0),0)
        self.assertNotIn('4294',self.f.store.state.weekly_calendar['statistics'])

    def test_dongyue_treasures_share_one_real_slot_and_hide_unassigned_npcs(self):
        self.setup_case((116,1794880800,281475032260666),instance=40780)
        self.assertEqual({'116','119','122'}&self.f.store.state.force_calendar['tasks'].keys(),{'116'})
        for tid in (116,119,122):
            point=dict(force_task=tid,force_flock=0)
            self.assertEqual(self.f.npcs.force_assignment_visible(point),tid==116)
        saved=self.f.path.read_bytes()
        for qid in (45685,46085):
            self.f.result(self.f.send(q.ACCEPT_REQ,qid=qid),q.ACCEPT_RSP,-1,qid)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_121_either_original_layer_collects_once_then_returns_to_qiluomei(self):
        for instance,layer in ((40466,1),(40467,0)):
            with self.subTest(instance=instance,layer=layer):
                self.setup_case((121,1794621600,281475032260665),instance=instance)
                self.assertEqual(self.entities.place['plane'],layer)
                self.assertEqual([s['quest_id'] for s in self.f.task['steps']],[45988,45989,45990])
                self.spawn()
                self.terrain.pos=(self.entities.place['x'],self.entities.place['y'],1000,1-layer)
                self.assertIn(e.LEAVE,list(map(fixture.opcode,self.entities.poll_replies())))
                self.assertFalse(self.entities.visible)
                rejected=self.f.service.handle_request(e.ACTIVATE_REQ,self.raw())
                self.assertNotIn(0x15f,list(map(fixture.opcode,rejected)))
                self.assertNotIn(q.EVENT_NOTIFY,list(map(fixture.opcode,rejected)))
                self.terrain.pos=(self.entities.place['x'],self.entities.place['y'],1000,layer)
                self.assertIn(e.ENTER,list(map(fixture.opcode,self.entities.poll_replies())))
                self.start()
                self.assertNotIn(q.EVENT_NOTIFY,list(map(fixture.opcode,self.advance(2.999))))
                packets=self.advance(.002)
                event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
                self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45989,0,1,0))
                saved=self.f.path.read_bytes()
                self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
                self.assertEqual(self.counter(),1)
                self.f.service.handle_request(e.ACTIVATE_REQ,self.raw())
                self.assertEqual(self.f.path.read_bytes(),saved)
                self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,-1)
                self.f.send(q.COMMIT_REQ,qid=45989);self.f.send(q.ACCEPT_REQ,qid=45990)
                self.f.talk(2);self.f.send(q.COMMIT_REQ,qid=45990)
                self.assertEqual(self.f.store.state.actor_activity['active'],0)
                self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
                state=self.f.store.state
                self.assertEqual(state.wallets['native_force_2'],300)
                self.assertEqual(state.wallets['native_money_11'],5000)
                self.assertEqual(state.wallets.get('tiankui',0),0)
                self.assertEqual(state.actor_activity['active'],50)
                self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)
                self.assertEqual(sum(i.count for i in state.items if i.template_id==88219 and i.flags&1),1)
                saved=self.f.path.read_bytes();self.f.send(q.COMMIT_REQ)
                self.assertEqual(self.f.path.read_bytes(),saved)

    def test_209_original_herb_chain_preserves_both_intro_scripts_and_six_collects(self):
        self.setup_case((209,1794448800,281475032260664),instance=40843)
        self.assertEqual([s['quest_id'] for s in self.f.task['steps']],[45010,45011,45012])
        compiled=json.loads((HERE/'resources_qiaoduan_compiled_catalog.json').read_text('utf-8'))
        self.assertTrue(compiled['children']['45010']['events']['acceptEvent'].startswith('AddNpcTalkTime(31120020,'))
        self.assertIn('山上有狼',compiled['children']['45011']['events']['acceptEvent'])
        self.finish_two_category_case(((40843,0,1),(40840,1,1),(40845,0,2),(40858,1,2),(40847,0,3),(40859,1,3)))
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_3'],300)
        self.assertEqual(state.wallets['tiankui'],100)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)

    def test_229_original_intro_and_two_flower_categories_pay_commerce_reward(self):
        self.setup_case((229,1794276000,281475032260660),instance=41071)
        compiled=json.loads((HERE/'resources_qiaoduan_compiled_catalog.json').read_text('utf-8'))
        self.assertTrue(compiled['children']['46009']['events']['acceptEvent'].startswith('AddNpcTalkTime(31120159,'))
        self.finish_two_category_case(((41071,0,1),(41091,1,1),(41072,0,2),(41094,1,2),(41073,0,3),(41095,1,3)))
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_2'],300)
        self.assertEqual(state.wallets['native_money_11'],5000)
        self.assertEqual(state.wallets.get('tiankui',0),0)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)

    def test_230_original_intro_and_two_remedy_categories_pay_commerce_reward(self):
        self.setup_case((230,1794535200,281475032260665),instance=41129)
        compiled=json.loads((HERE/'resources_qiaoduan_compiled_catalog.json').read_text('utf-8'))
        self.assertTrue(compiled['children']['46014']['events']['acceptEvent'].startswith('AddNpcTalkTime(31120160,'))
        self.finish_two_category_case(((41129,1,1),(41113,0,1),(41130,1,2),(41114,0,2),(41131,1,3),(41115,0,3)))
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_2'],300)
        self.assertEqual(state.wallets['native_money_11'],5000)
        self.assertEqual(state.wallets.get('tiankui',0),0)
        self.assertNotIn('4294',state.weekly_calendar['statistics'])
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)

    def test_map_switch_same_original_instance_number_keeps_tasks_and_rids_separate(self):
        self.setup_case((224,1794276000,281475032260662),instance=40880)
        self.spawn();self.start();old_rid=self.rid;old_request=self.raw()
        self.f.now+=86400
        self.f.npcs.scene='switch-to-jiangnan'
        self.f.c.travel.location['map_id']=self.f.npcs.map_id=10011
        self.terrain.pos=(313352,255939,1000,0)
        packets=self.f.service.poll_replies()
        self.assertIn(e.LEAVE,list(map(fixture.opcode,packets)))
        self.assertIsNone(self.entities.pending)
        self.assertIn('250',self.f.store.state.force_calendar['tasks'])
        self.f.send(q.ACCEPT_REQ,qid=45106);self.f.send(q.ACCEPT_REQ,qid=45107)
        self.f.npcs.talking=123;self.f.point=dict(template_id=31120138)
        self.f.send(q.NPC_TALK_REQ,qid=45107,npc=123,index=0)
        self.f.send(q.COMMIT_REQ,qid=45107);self.f.send(q.ACCEPT_REQ,qid=45108)
        self.entities=self.f.service.entities['250.40880'];self.spawn();self.start();self.advance(1)
        self.assertNotEqual(old_rid,self.rid)
        state=self.f.store.state
        self.assertEqual(state.force_ordinary['accepted']['224']['counters'][1:3],[0,0])
        self.assertEqual(state.force_ordinary['accepted']['250']['counters'][1:3],[1,0])
        saved=self.f.path.read_bytes();self.f.service.handle_request(e.ACTIVATE_REQ,old_request)
        self.assertEqual(self.f.path.read_bytes(),saved)
        self.f.npcs.scene='back-to-dongyue'
        self.f.c.travel.location['map_id']=self.f.npcs.map_id=10002
        self.entities=self.f.service.entities['224.40880'];self.spawn();self.start();self.advance(1)
        self.assertEqual(self.f.store.state.force_ordinary['accepted']['224']['counters'][1:3],[0,1])
        self.assertEqual(self.f.store.state.force_ordinary['accepted']['250']['counters'][1:3],[1,0])

    def test_224_two_categories_use_separate_local_counters_and_require_both_before_return(self):
        self.setup_case((224,1794276000,281475032260662),instance=40819)
        for number,instance in enumerate((40819,40820,40821),1):
            self.entities=self.f.service.entities[f'224.{instance}'];self.spawn();self.start();packets=self.advance(1)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45218,0,number,0))
        held=self.f.store.state.force_ordinary['accepted']['224']
        self.assertEqual(held['counters'][1:3],[3,0])
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45218),q.COMMIT_RSP,-1,45218)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45219),q.ACCEPT_RSP,-1,45219)
        saved=self.f.path.read_bytes();self.f.service.handle_request(e.ACTIVATE_REQ,self.raw())
        self.assertEqual(self.f.path.read_bytes(),saved)  # Completed shellfish cannot count as a flower.
        self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
        packet=self.f.quick.snapshot(self.f.store.state);cpu=CPU(packet[12:]);self.assertEqual(cpu.run(0x3ace3a0),(0,len(packet)-12))
        root=OUTPUT+12
        child=next(root+4+i*0x128 for i in range(cpu.read(root,4)) if cpu.read(root+4+i*0x128,4)==45218)
        self.assertEqual([cpu.read(child+0x12+i*4,4) for i in range(2)],[3,0])
        for number,instance in enumerate((40853,40861,40862),1):
            self.entities=self.f.service.entities[f'224.{instance}'];self.spawn();self.start();packets=self.advance(1)
            event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
            self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45218,1,number,0))
        self.assertEqual(self.f.store.state.force_ordinary['accepted']['224']['counters'][1:3],[3,3])
        self.f.send(q.COMMIT_REQ,qid=45218);self.f.send(q.ACCEPT_REQ,qid=45219)
        packets=self.f.talk(3)
        event=next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45219,0,1,0))
        self.f.send(q.COMMIT_REQ,qid=45219)
        self.assertEqual(self.f.store.state.actor_activity['active'],0)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        state=self.f.store.state
        self.assertEqual(state.wallets['native_force_3'],500)
        self.assertEqual(state.wallets['tiankui'],150)
        self.assertEqual(state.actor_activity['active'],50)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),50)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==140102 and i.flags&1),1)
        saved=self.f.path.read_bytes();self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_224_switching_entity_category_interrupts_old_timer_without_cross_credit(self):
        self.setup_case((224,1794276000,281475032260662),instance=40819)
        self.spawn();self.start();first=self.entities
        self.entities=self.f.service.entities['224.40853'];self.spawn()
        packets=self.f.service.handle_request(e.ACTIVATE_REQ,self.raw())
        self.assertIsNone(first.pending)
        phases=[struct.unpack_from('>H',p,43)[0] for p in packets if fixture.opcode(p)==0x15f]
        self.assertEqual(phases,[0x200,2])
        self.advance(1)
        self.assertEqual(self.f.store.state.force_ordinary['accepted']['224']['counters'][1:3],[0,1])
        self.f.store.state=PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
        self.assertEqual(self.f.store.state.force_ordinary['accepted']['224']['counters'][1:3],[0,1])

    def test_224_last_category_save_failure_keeps_other_category_and_partial_progress(self):
        self.setup_case((224,1794276000,281475032260662),instance=40819)
        for instance in (40819,40820,40821,40853,40861):
            self.entities=self.f.service.entities[f'224.{instance}'];self.spawn();self.start();self.advance(1)
        self.entities=self.f.service.entities['224.40862'];self.spawn();self.start()
        before,saved=copy.deepcopy(self.f.store.state),self.f.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('last category disk failure')):
            packets=self.advance(1)
        self.assertEqual(self.f.store.state,before)
        self.assertEqual(self.f.path.read_bytes(),saved)
        self.assertEqual(self.f.store.state.force_ordinary['accepted']['224']['counters'][1:3],[3,2])
        self.assertNotIn(q.EVENT_NOTIFY,list(map(fixture.opcode,packets)))
        self.start();self.advance(1)
        self.assertEqual(self.f.store.state.force_ordinary['accepted']['224']['counters'][1:3],[3,3])

    def test_236_two_distinct_pickups_persist_partial_count_and_only_primary_pays(self):
        self.setup_case((236,1794276000,281475032260663),instance=40955)
        self.assertEqual(self.f.task['goals'][1]['count'], 2)
        self.spawn(); self.start(); self.advance(1)
        self.assertEqual(self.counter(),1)
        self.f.result(self.f.send(q.COMMIT_REQ,qid=45605),q.COMMIT_RSP,-1,45605)
        self.f.result(self.f.send(q.ACCEPT_REQ,qid=45606),q.ACCEPT_RSP,-1,45606)
        self.f.store.state = PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
        self.assertEqual(self.counter(),1)
        self.entities = self.f.service.entities['236.40956']
        self.spawn(); self.start()
        self.advance(0.999); self.assertEqual(self.counter(),1)
        packets = self.advance(0.002)
        event = next(p for p in packets if fixture.opcode(p)==q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB',event,16),(1,45605,0,2,0))
        self.assertEqual(self.counter(),2)
        saved = self.f.path.read_bytes(); self.f.service.handle_request(e.ACTIVATE_REQ,self.raw())
        self.assertEqual(self.f.path.read_bytes(),saved)
        self.f.send(q.COMMIT_REQ,qid=45605)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,-1)
        self.f.send(q.ACCEPT_REQ,qid=45606); self.f.talk(2); self.f.send(q.COMMIT_REQ,qid=45606)
        self.assertEqual(self.f.store.state.actor_activity['active'],0)
        self.f.result(self.f.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        state = self.f.store.state
        self.assertEqual(state.wallets['native_force_1'],300)
        self.assertEqual(state.wallets['tiankui'],100)
        self.assertEqual(state.actor_activity['active'],50)
        self.assertEqual(sum(i.count for i in state.items if i.template_id==20261091 and i.flags&1),25)
        saved = self.f.path.read_bytes(); self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_236_same_original_point_hide_interval_survives_relogin_then_allows_second_pickup(self):
        self.setup_case((236,1794276000,281475032260663),instance=40955)
        self.spawn(); self.start(); self.advance(1)
        held = self.f.store.state.force_ordinary['accepted']['236']
        deadline = held['entity_ready_at']['40955']
        self.assertEqual(deadline,int(self.f.now*1000)+8000)
        packets = self.f.service.handle_request(e.ACTIVATE_REQ,self.raw())
        self.assertNotIn(0x15f,list(map(fixture.opcode,packets)))
        self.assertEqual(self.counter(),1)
        self.assertIn(e.LEAVE,list(map(fixture.opcode,self.entities.poll_replies())))
        self.f.store.state = PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies).state
        self.f.npcs.scene = 'relogin-236'
        self.f.service = ForceOrdinary(self.f.c,self.f.quick,lambda *a,**k:None,clock=lambda:self.f.now)
        self.entities = self.f.service.entities['236.40955']; self.entities.mono=lambda:self.mono
        calls = len(self.terrain.calls)
        self.assertEqual(self.entities.poll_replies(),[])
        self.advance(7.999)
        self.assertEqual(len(self.terrain.calls),calls)
        self.assertEqual(self.counter(),1)
        self.advance(0.002)
        self.terrain.complete()
        packets = self.entities.poll_replies()
        self.assertIn(e.ENTER,list(map(fixture.opcode,packets)))
        self.rid = self.entities.point['rid']; self.start(); self.advance(1)
        self.assertEqual(self.counter(),2)

    def test_236_second_save_failure_rolls_back_both_count_and_new_point_cooldown(self):
        self.setup_case((236,1794276000,281475032260663),instance=40955)
        self.spawn(); self.start(); self.advance(1)
        self.entities = self.f.service.entities['236.40956']; self.spawn(); self.start()
        before,saved = copy.deepcopy(self.f.store.state),self.f.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace',side_effect=OSError('second pickup disk failure')):
            packets = self.advance(1)
        self.assertEqual(self.f.store.state,before)
        self.assertEqual(self.f.path.read_bytes(),saved)
        self.assertEqual(self.counter(),1)
        self.assertNotIn('40956',self.f.store.state.force_ordinary['accepted']['236']['entity_ready_at'])
        self.assertNotIn(q.EVENT_NOTIFY,list(map(fixture.opcode,packets)))
        self.start(); self.advance(0.999); self.assertEqual(self.counter(),1)
        self.advance(0.002); self.assertEqual(self.counter(),2)

    def test_236_partial_collection_then_quick_cannot_receive_another_entity_credit(self):
        self.setup_case((236,1794276000,281475032260663),instance=40955)
        self.spawn(); self.start(); self.advance(1)
        self.entities = self.f.service.entities['236.40956']; self.spawn(); self.start()
        self.quick_pending_must_not_credit_again()

    def test_224_one_category_finished_then_quick_cancels_other_category_without_extra_credit(self):
        self.setup_case((224,1794276000,281475032260662),instance=40819)
        for instance in (40819,40820,40821):
            self.entities=self.f.service.entities[f'224.{instance}'];self.spawn();self.start();self.advance(1)
        self.entities=self.f.service.entities['224.40853'];self.spawn();self.start()
        self.quick_pending_must_not_credit_again()

    def quick_pending_must_not_credit_again(self):
        for sequence in range(1,101):
            body=struct.pack('>BBHBIHHHi',3,2,0,0,0,1,0,0,77)
            raw=struct.pack('>IIIIQI',28+len(body),0x3e80,0,sequence,self.f.mall.actor,0x3e80)+body
            token=self.f.quick.nonce+'.'+hashlib.sha256(raw).hexdigest()
            choices=self.f.quick.eligible(self.f.store.state)
            choices.sort(key=lambda key:hashlib.sha256((token+':'+key+':'+str(
                self.f.store.state.force_calendar['tasks'][key]['period'])).encode('ascii')).digest())
            if self.f.key in choices[:2]:break
        else:self.fail('No real Quick selection includes'+self.f.key)
        self.f.quick.handle_request(0x3e80,raw)
        self.assertIn(self.f.key,self.f.store.state.force_completion['finished'])
        self.assertNotIn(self.f.key,self.f.store.state.force_ordinary['accepted'])
        saved=self.f.path.read_bytes();packets=self.advance(2)
        self.assertNotIn(q.EVENT_NOTIFY,list(map(fixture.opcode,packets)))
        self.assertIsNone(self.entities.pending)
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_236_saved_counter_and_original_point_cooldown_boundary_validation(self):
        self.setup_case((236,1794276000,281475032260663),instance=40955)
        self.spawn(); self.start(); self.advance(1)
        doc = json.loads(self.f.path.read_bytes())
        for change in ('overcount','boolcount','unknownpoint','badtime','futureuse','missingprogress'):
            with self.subTest(change=change):
                bad = copy.deepcopy(doc); held=bad['force_ordinary']['accepted']['236']
                if change=='overcount': held['counters'][1]=3
                elif change=='boolcount': held['counters'][1]=True
                elif change=='unknownpoint': held['entity_ready_at']={'99999':int(self.f.now*1000)+8000}
                elif change=='badtime': held['entity_ready_at']['40955']='later'
                elif change=='futureuse': held['entity_ready_at']['40955']=held['expires']*1000+8000
                else: held['counters'][1]=0
                self.f.path.write_text(json.dumps(bad),encoding='utf-8')
                with self.assertRaises(PurchaseError): PurchaseStore(self.f.path,self.f.mall.actor,self.f.policies)

    def test_original_241_one_second_and_return_dialog_before_primary_reward(self):
        self.setup_case((241, 1794276000, 281475032260668), instance=41230)
        self.spawn(); self.start()
        self.assertEqual(self.entities.skill, 900213)
        self.advance(0.999); self.assertEqual(self.counter(), 0)
        packets = self.advance(0.002)
        event = next(p for p in packets if fixture.opcode(p) == q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB', event, 16), (1, 45629, 0, 1, 0))
        self.f.send(q.COMMIT_REQ, qid=45629)
        self.f.result(self.f.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
        self.f.send(q.ACCEPT_REQ, qid=45630)
        packets = self.f.talk(2)
        event = next(p for p in packets if fixture.opcode(p) == q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB', event, 16), (1, 45630, 0, 1, 0))
        self.f.send(q.COMMIT_REQ, qid=45630)
        self.assertEqual(self.f.store.state.actor_activity['active'], 0)
        self.f.result(self.f.send(q.COMMIT_REQ), q.COMMIT_RSP, 0)
        self.assertEqual(self.f.store.state.wallets['native_force_1'], 220)
        self.assertEqual(self.f.store.state.wallets['tiankui'], 100)
        self.assertEqual(self.f.store.state.actor_activity['active'], 50)
        self.assertEqual(sum(i.count for i in self.f.store.state.items if i.template_id == 20261091 and i.flags & 1), 10)
        saved = self.f.path.read_bytes(); self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_original_241_layer_one_is_preserved_and_cannot_collect_from_layer_zero(self):
        self.setup_case((241, 1794276000, 281475032260668), instance=41231)
        self.spawn()
        self.assertEqual(self.terrain.calls[-1][2][0]['layer'], 1)
        self.assertEqual(self.entities.place['plane'], 1)
        self.start(); self.terrain.pos = (*self.terrain.pos[:3], 0)
        self.advance(2)
        self.assertIsNone(self.entities.pending)
        self.assertEqual(self.counter(), 0)
        self.terrain.pos = (*self.terrain.pos[:3], 1)
        self.entities.poll_replies()
        self.start(); self.advance(1)
        self.assertEqual(self.counter(), 1)

    def test_241_all_original_points_have_distinct_rids_and_switching_collect_cancels_previous(self):
        self.setup_case((241, 1794276000, 281475032260668), instance=41230)
        self.terrain.pos = (293549, 213599, 1000, 0)
        self.f.service.poll_replies()
        self.assertEqual(len(self.terrain.calls), 15)
        for token, scene, points in self.terrain.calls:
            self.terrain.results[token] = dict(scene=scene, points=[dict(p, ok=True, physical_z=1000, wire_z=500) for p in points])
        packets = self.f.service.poll_replies()
        self.assertEqual(list(map(fixture.opcode, packets)).count(e.ENTER), 12)  # Other3 are original terrain layer1.
        services = [v for v in self.f.service.entities.values() if v.key == '241']
        self.assertEqual(len({v.point['rid'] for v in services}), 15)
        self.rid = self.entities.point['rid']; self.start()
        first = self.entities
        self.entities = self.f.service.entities['241.41233']
        self.terrain.pos = (self.entities.place['x'], self.entities.place['y'], 1000, self.entities.place['plane'])
        self.rid = self.entities.point['rid']
        packets = self.f.service.handle_request(e.ACTIVATE_REQ, self.raw())
        rejected = next(p for p in packets if fixture.opcode(p) == e.ACTIVATE_NOTIFY)
        self.assertEqual(struct.unpack('>QQi', rejected[12:]), (first.point['rid'], self.f.mall.actor, -1))
        self.assertIsNone(first.pending)
        phases = [struct.unpack_from('>H', p, 43)[0] for p in packets if fixture.opcode(p) == 0x15f]
        self.assertEqual(phases, [0x200, 2])
        self.mono += 1; self.f.now += 1
        packets = self.f.service.poll_replies()
        self.assertEqual(list(map(fixture.opcode, packets)).count(q.EVENT_NOTIFY), 1)
        self.assertEqual(self.counter(), 1)

    def test_original_120_isolated_clue_and_four_seas_reward_persist_once(self):
        self.setup_case((120, 1794189600, 281475032260661))
        self.assertEqual(self.entities.data['conditions']['referenced_qiaoduan_id'], 45887)
        self.assertEqual(self.entities.place['x'], 288459)
        self.assertEqual(self.entities.place['y'], 281259)
        self.spawn()
        other = self.f.service.entities['117']
        self.assertEqual(other.poll_replies(), [])
        self.assertIsNone(other.point)
        self.start(); self.advance(2.99)
        self.assertEqual(self.counter(), 0)
        packets = self.advance(0.02)
        event = next(p for p in packets if fixture.opcode(p) == q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB', event, 16), (1, 45887, 0, 1, 0))
        self.f.send(q.COMMIT_REQ, qid=45887)
        self.assertEqual(self.f.store.state.wallets.get('native_money_11', 0), 0)
        self.f.result(self.f.send(q.COMMIT_REQ), q.COMMIT_RSP, 0)
        state = self.f.store.state
        self.assertEqual(state.wallets['native_force_2'], 300)
        self.assertEqual(state.wallets['native_money_11'], 5000)
        self.assertEqual(state.wallets.get('native_force_1', 0), 0)
        self.assertEqual(state.wallets.get('tiankui', 0), 0)
        self.assertEqual(state.actor_activity['active'], 50)
        self.assertEqual(sum(i.count for i in state.items if i.template_id == 88219 and i.flags & 1), 1)
        self.assertEqual(sum(i.count for i in state.items if i.template_id == 20261091 and i.flags & 1), 25)
        self.assertNotIn('4294', state.weekly_calendar['statistics'])  # Song money is not silver income.
        saved = self.f.path.read_bytes()
        self.f.store.state = PurchaseStore(self.f.path, self.f.mall.actor, self.f.policies).state
        self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_original_phase_visible_entity_three_seconds_and_only_main_reward_once(self):
        self.setup_case(); self.spawn(); self.start()
        self.assertEqual(self.counter(), 0)
        deadline = self.entities.pending['finish_at']
        self.advance(1)
        self.assertEqual(self.f.service.handle_request(e.ACTIVATE_REQ, self.raw()), [])
        self.assertEqual(self.entities.pending['finish_at'], deadline)
        self.advance(1.999)
        self.assertEqual(self.counter(), 0)
        packets = self.advance(0.002)
        self.assertEqual(self.counter(), 1)
        event = next(p for p in packets if fixture.opcode(p) == q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB', event, 16), (1, 45487, 0, 1, 0))
        self.assertEqual(self.f.store.state.actor_activity['active'], 0)
        self.assertEqual(self.f.store.state.wallets.get('native_force_1', 0), 0)
        saved = self.f.path.read_bytes()
        packets=self.f.service.handle_request(e.ACTIVATE_REQ, self.raw())
        repeated=next(p for p in packets if fixture.opcode(p)==e.ACTIVATE_NOTIFY)
        self.assertEqual(struct.unpack_from('>QQi',repeated,12),(self.rid,self.f.mall.actor,-1))
        self.assertNotIn(0x15f,list(map(fixture.opcode,packets)))
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.f.result(self.f.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
        self.f.send(q.COMMIT_REQ, qid=45487)
        self.assertIn(e.LEAVE, list(map(fixture.opcode, self.entities.poll_replies())))
        self.f.result(self.f.send(q.COMMIT_REQ), q.COMMIT_RSP, 0)
        state = self.f.store.state
        self.assertEqual(state.wallets['native_force_1'], 300)
        self.assertEqual(state.wallets['tiankui'], 100)
        self.assertEqual(state.actor_activity['active'], 50)
        self.assertEqual(sum(i.count for i in state.items if i.template_id == 88219 and i.flags & 1), 1)
        self.assertEqual(sum(i.count for i in state.items if i.template_id == 20261091 and i.flags & 1), 25)
        saved = self.f.path.read_bytes(); self.f.send(q.COMMIT_REQ)
        self.assertEqual(self.f.path.read_bytes(), saved)

    def test_cancel_movement_range_scene_expiry_death_and_stale_position_cannot_complete(self):
        for reason in ('cancel', 'movement', 'range', 'scene', 'expiry', 'death', 'stale'):
            with self.subTest(reason=reason):
                self.setup_case(); self.spawn(); self.start()
                if reason == 'cancel':
                    self.f.service.handle_request(0x17c, self.raw(0x17c))
                elif reason == 'movement':
                    self.f.c.movement.moving = True
                    self.f.service.observe_movement(self.f.c.movement)
                elif reason == 'range': self.terrain.pos = (292367, 259182, 1000, 0)
                elif reason == 'scene': self.f.c.scene_ready = False
                elif reason == 'expiry': self.f.now = self.f.store.state.force_calendar['tasks']['117']['expires']
                elif reason == 'death': self.f.store.state.powers[0] = (0, 280)
                elif reason == 'stale': self.terrain.fresh = False
                self.advance(4)
                self.assertIsNone(self.entities.pending)
                self.assertEqual(self.counter(), 0)

    def test_end_save_failure_has_no_counter_and_retry_requires_new_real_duration(self):
        self.setup_case(); self.spawn(); self.start()
        before, saved = copy.deepcopy(self.f.store.state), self.f.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('test disk unavailable')):
            packets = self.advance(3)
        self.assertEqual(self.f.store.state, before)
        self.assertEqual(self.f.path.read_bytes(), saved)
        self.assertNotIn(q.EVENT_NOTIFY, list(map(fixture.opcode, packets)))
        rejected = next(p for p in packets if fixture.opcode(p) == e.ACTIVATE_NOTIFY)
        self.assertEqual(struct.unpack('>QQi', rejected[12:]), (self.rid, self.f.mall.actor, -1))
        self.start(); self.advance(2.99)
        self.assertEqual(self.counter(), 0)
        self.advance(0.02)
        self.assertEqual(self.counter(), 1)

    def test_owner_batch_range_layer_and_height_boundaries(self):
        self.setup_case(); self.spawn()
        for raw in (self.raw(owner=self.f.mall.actor + 1), self.raw(body_owner=self.f.mall.actor + 1), self.raw()[:-1]):
            self.assertEqual(self.f.service.handle_request(e.ACTIVATE_REQ, raw), [])
        self.f.service.handle_request(e.ACTIVATE_REQ, self.raw(entities=[self.rid, self.rid]))
        self.assertIsNone(self.entities.pending)
        for position in ((292367,259182,1000,0), (292166,259182,1201,0), (292166,259182,1000,1)):
            self.terrain.pos = position
            self.f.service.handle_request(e.ACTIVATE_REQ, self.raw())
            self.assertIsNone(self.entities.pending)
        self.terrain.pos = (292366,259182,1000,0)
        self.start()  # Explicit local maximum200cm guard includes its boundary.

    def test_disconnect_never_finishes_in_background_or_accepts_old_scene_entity(self):
        self.setup_case(); self.spawn(); self.start()
        old_request = self.raw()
        self.f.store.state = PurchaseStore(self.f.path, self.f.mall.actor, self.f.policies).state
        self.f.npcs.scene = 'after-reconnect'
        self.f.service = ForceOrdinary(self.f.c, self.f.quick, lambda *a, **k: None, clock=lambda: self.f.now)
        self.entities = self.f.service.entities['117']
        self.entities.mono = lambda: self.mono
        self.mono += 100
        self.assertEqual(self.counter(), 0)
        self.spawn()
        self.assertIsNone(self.f.service.handle_request(e.ACTIVATE_REQ, old_request))
        self.assertIsNone(self.entities.pending)
        self.start(); self.advance(3)
        self.assertEqual(self.counter(), 1)

    def test_other_accepted_player_skill_interrupts_but_other_actor_does_not(self):
        self.setup_case(); self.spawn(); self.start()
        npc_cast = build_cast_visual_probe(17121901, 0x2000000000123, 5, routine=0x101)
        self.assertEqual(self.f.service.observe_casts([npc_cast]), [])
        self.assertIsNotNone(self.entities.pending)
        own_cast = build_cast_visual_probe(17121901, self.f.mall.actor, 5, routine=0x101)
        packets = self.f.service.observe_casts([own_cast])
        self.assertIn(0x15f, list(map(fixture.opcode, packets)))
        self.advance(4)
        self.assertEqual(self.counter(), 0)

    def test_remote_quick_during_collect_completes_once_and_revokes_pending_collection(self):
        self.setup_case(); self.spawn(); self.start()
        for sequence in range(1, 101):
            body = struct.pack('>BBHBIHHHi', 3,2,0,0,0,1,0,0,77)
            raw = struct.pack('>IIIIQI',28+len(body),0x3e80,0,sequence,self.f.mall.actor,0x3e80)+body
            token = self.f.quick.nonce + '.' + hashlib.sha256(raw).hexdigest()
            choices = self.f.quick.eligible(self.f.store.state)
            choices.sort(key=lambda key: hashlib.sha256((token + ':' + key + ':' + str(
                self.f.store.state.force_calendar['tasks'][key]['period'])).encode('ascii')).digest())
            if '117' in choices[:2]: break
        else: self.fail('No actual Quick allocation includes Task117')
        self.f.quick.handle_request(0x3e80,raw)
        self.assertIn('117', self.f.store.state.force_completion['finished'])
        self.assertNotIn('117', self.f.store.state.force_ordinary['accepted'])
        saved = self.f.path.read_bytes()
        packets = self.advance(4)
        self.assertIsNone(self.entities.pending)
        self.assertNotIn(q.EVENT_NOTIFY, list(map(fixture.opcode,packets)))
        self.assertEqual(self.f.path.read_bytes(),saved)

    def test_missing_or_wrong_scene_terrain_cannot_publish_guessed_entity_height(self):
        for ok, scene in ((False, None), (True, 'another-scene')):
            with self.subTest(ok=ok, scene=scene):
                self.setup_case()
                self.entities.poll_replies()
                self.terrain.complete(ok=ok, scene=scene)
                self.assertEqual(self.entities.poll_replies(), [])
                self.assertFalse(self.entities.visible)
                self.assertIsNone(self.entities.point)


if __name__ == '__main__':
    unittest.main()

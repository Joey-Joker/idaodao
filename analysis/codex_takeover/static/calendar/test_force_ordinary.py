"""普通任务真实分配上的生命周期、原生快照与跨路径原子结算；仅临时角色。"""
import copy
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT
from native_items import NormalItem, response
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore, PurchaseError, MAX_MONEY
from native_force_quick import ForceQuick
from native_force_ordinary import ForceOrdinary
from native_world_npcs import WorldNpcs
import force_ordinary_npcs as npc_resources
import force_ordinary_state as ordinary
import force_ordinary_regions as regions
import quest_protocol as q

CASES = ((207, 1794189600, 281475032260663), (226, 1794535200, 281475032260661),
         (252, 1794621600, 281475032260660))


def opcode(packet):
    return int.from_bytes(packet[4:8], 'big')


class OrdinaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policies = MallCatalog().policies

    def fixture(self, case=CASES[0]):
        tid, day, actor = case
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path, self.now = Path(temp.name) / 'role.json', day + 100
        self.store = PurchaseStore(self.path, actor, self.policies,
            initial_items=[NormalItem(9554049, 10001, 10, 0, flags=1)], wall_clock=lambda: self.now)
        self.mall = SimpleNamespace(store=self.store, actor=actor, _restore=lambda: None,
            snapshot_packets=lambda: [], money=lambda: response(0x6cd, bytes(8)))
        self.role = dict(actor_id=actor, name='测试角色', model=bytes(264).hex(), level=150, career=5)
        self.key, self.task = str(tid), ordinary.catalog()['tasks'][str(tid)]
        self.npcs = SimpleNamespace(terrain=None, scene='test-scene', map_id=self.task['map_id'], talking=None,
            interaction_point=lambda actor: self.point if actor == self.npcs.talking else None)
        self.c = SimpleNamespace(scene_ready=True, travel=SimpleNamespace(location={'map_id': self.task['map_id']}),
            npcs=self.npcs, movement=SimpleNamespace(actor=actor, sampled=True, position=self.center(self.task['area_id'])))
        self.quick = ForceQuick(self.c, self.mall, self.role, 'a' * 32, lambda *a, **k: None, clock=lambda: self.now)
        self.quick.initial()
        self.assertIn(self.key, self.store.state.force_calendar['tasks'])
        self.service = ForceOrdinary(self.c, self.quick, lambda *a, **k: None, clock=lambda: self.now)
        self.serial = 0

    def center(self, area):
        rows = regions.catalog()['maps'][str(self.task['map_id'])]['areas']
        row = next(row for row in rows if row['area_id'] == area)
        return row['x'], row['y'], 1234, 0

    def request(self, mid, *, qid=None, entry=0, mask=0, actor=None, index=0, npc=123):
        qid = self.task['quest_id'] if qid is None else qid
        if mid == q.NPC_TALK_REQ:
            body = struct.pack('>IQi', qid, npc, index)
        elif mid == q.CANCEL_REQ:
            body = struct.pack('>I', qid)
        else:
            body = struct.pack('>IB', qid, entry) + (struct.pack('>I', mask) if mid == q.COMMIT_REQ else b'')
        self.serial += 1
        return struct.pack('>IIIIQI', 28 + len(body), mid, 0, self.serial, actor or self.mall.actor, mid) + body

    def send(self, mid, **kw):
        return self.service.handle_request(mid, self.request(mid, **kw))

    def result(self, packets, mid, value, qid=None):
        packet = next(p for p in packets if opcode(p) == mid)
        self.assertEqual(struct.unpack_from('>Ii', packet, 12), (self.task['quest_id'] if qid is None else qid, value))

    def talk(self, index):
        goal = self.task['goals'][index]
        step = next(step for step in self.task['steps'] if index in step['source_indices'])
        self.npcs.talking = 123
        self.point = dict(template_id=goal['target'])
        return self.send(q.NPC_TALK_REQ, qid=step['quest_id'], index=index)

    def goals(self):
        # 原PostLoad建立桥段前置；同一桥段内的两个NPC目标没有额外顺序。
        for step in self.task['steps']:
            qid = step['quest_id']
            self.result(self.send(q.ACCEPT_REQ, qid=qid), q.ACCEPT_RSP, 0, qid)
            for index in reversed(step['source_indices']):
                goal = self.task['goals'][index]
                if goal['kind'] == 'QRT_NPC_TALK':
                    packets = self.talk(index)
                else:
                    self.c.movement.position = self.center(goal['area_id'])
                    self.now += 1
                    packets = self.service.poll_replies()
                event = next(p for p in packets if opcode(p) == q.EVENT_NOTIFY)
                self.assertEqual(struct.unpack_from('>BIBiB', event, 16),
                                 (1, qid, step['source_indices'].index(index), 1, 0))
            self.result(self.send(q.COMMIT_REQ, qid=qid), q.COMMIT_RSP, 0, qid)

    def begin_first_area(self):
        first, second = self.task['steps'][:2]
        self.send(q.ACCEPT_REQ, qid=first['quest_id'])
        self.talk(0)
        self.send(q.COMMIT_REQ, qid=first['quest_id'])
        self.send(q.ACCEPT_REQ, qid=second['quest_id'])

    def test_all_three_actual_weekday_assignments_and_full_original_reward_once(self):
        for case in CASES:
            with self.subTest(task=case[0]):
                self.fixture(case)
                self.result(self.send(q.ACCEPT_REQ), q.ACCEPT_RSP, 0)
                self.goals()
                self.assertEqual(self.store.state.actor_activity['active'], 0)
                self.assertEqual(self.store.state.wallets.get('native_force_3', 0), 0)
                self.assertEqual(self.store.state.wallets.get('tiankui', 0), 0)
                self.assertEqual(self.store.state.force_completion['count'], 0)
                packets = self.send(q.COMMIT_REQ)
                self.result(packets, q.COMMIT_RSP, 0)
                self.assertNotIn(self.key, self.store.state.force_calendar['tasks'])
                self.assertFalse(self.store.state.force_ordinary['accepted'])
                self.assertEqual(self.store.state.wallets['native_force_3'], 300 if case[0] == 252 else 220)
                self.assertEqual(self.store.state.wallets['tiankui'], 100)
                self.assertEqual(self.store.state.actor_activity['active'], 50)
                self.assertNotIn('4180', self.store.state.weekly_calendar['statistics'])
                self.assertEqual(sum(i.count for i in self.store.state.items if i.template_id == 20261091 and i.flags & 1),
                                 25 if case[0] == 252 else 10)
                self.assertEqual(self.store.state.force_completion['count'], 1)
                saved = self.path.read_bytes()
                self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
                self.assertEqual(self.path.read_bytes(), saved)
                self.store.state = PurchaseStore(self.path, self.mall.actor, self.policies).state
                self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
                self.assertEqual(self.path.read_bytes(), saved)
                wire = next(p for p in packets if opcode(p) == q.SNAPSHOT)
                cpu = CPU(wire[12:])
                self.assertEqual(cpu.run(0x3ace3a0), (0, len(wire) - 12))
                root = OUTPUT + 12
                self.assertEqual(cpu.read(root, 4), 1)  # Actual daily wrapper remains held.
                qid = self.task['quest_id']
                self.assertTrue(cpu.read(root + 0x73a4 + qid // 8, 1) & (1 << (qid % 8)))

    def test_accept_rejects_wrong_owner_unassigned_map_area_plane_and_quick_entry(self):
        self.fixture()
        original = self.path.read_bytes()
        self.assertEqual(self.send(q.ACCEPT_REQ, actor=self.mall.actor + 1), [])
        for entry in (4, 5, 6):
            self.result(self.send(q.ACCEPT_REQ, entry=entry), q.ACCEPT_RSP, -1)
        self.c.travel.location['map_id'] = 10002
        self.result(self.send(q.ACCEPT_REQ), q.ACCEPT_RSP, -1)
        self.c.travel.location['map_id'] = 10001
        self.c.movement.position = (0, 0, 0, 0)
        self.result(self.send(q.ACCEPT_REQ), q.ACCEPT_RSP, -1)
        self.c.movement.sampled = False
        self.result(self.send(q.ACCEPT_REQ), q.ACCEPT_RSP, -1)
        self.assertEqual(self.path.read_bytes(), original)
        self.c.movement.sampled = True
        self.c.movement.position = self.center(self.task['area_id'])
        self.store.state.travel['pending'] = {'test': True}
        self.result(self.send(q.ACCEPT_REQ), q.ACCEPT_RSP, -1)
        self.store.state.travel['pending'] = None
        proposed = copy.deepcopy(self.store.state)
        proposed.force_calendar['tasks'].pop(self.key)
        self.store._commit(proposed)
        self.result(self.send(q.ACCEPT_REQ), q.ACCEPT_RSP, -1)

    def test_unavailable_assigned_task_replies_without_accepting_or_rewarding(self):
        self.fixture()
        self.assertIn('216', self.store.state.force_calendar['tasks'])
        original = self.path.read_bytes()
        for request, response in ((q.ACCEPT_REQ, q.ACCEPT_RSP), (q.COMMIT_REQ, q.COMMIT_RSP),
                                  (q.CANCEL_REQ, q.CANCEL_RSP)):
            with self.subTest(request=request):
                packets = self.send(request, qid=45408)
                self.assertIsNotNone(packets)
                self.result(packets, response, -1, qid=45408)
                self.assertIn(q.SNAPSHOT, [opcode(packet) for packet in packets])
                self.assertTrue(any('暂不支持手动完成'.encode('utf-8') in packet for packet in packets))
                self.assertEqual(self.path.read_bytes(), original)
        self.assertNotIn('216', self.store.state.force_ordinary['accepted'])
        self.assertNotIn('216', self.store.state.force_completion['finished'])
        self.assertEqual(self.send(q.ACCEPT_REQ, qid=45408, actor=self.mall.actor + 1), [])
        self.assertIsNone(self.send(q.ACCEPT_REQ, qid=65000))
        self.assertIsNone(self.send(q.ACCEPT_REQ, qid=1801))

    def test_member_round_credits_family_once_with_complete_ordinary_transaction(self):
        self.fixture()
        proposed = copy.deepcopy(self.store.state)
        proposed.force_completion['count'] = 1
        proposed.social.update(alliance_id=5, family_id=999, joined_at=self.now,
            owned_family=dict(id=999, name='测试帮派', leader=self.mall.actor, alliance=5, logo=1, word='',
                created_at=self.now, level=1, exp=0, money=700, jade=0, health=0, member_max=150))
        self.store._commit(proposed)
        self.result(self.send(q.ACCEPT_REQ), q.ACCEPT_RSP, 0)
        self.goals()
        before, saved = copy.deepcopy(self.store.state), self.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('disk full')):
            self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
        self.assertEqual(self.store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, 0)
        self.assertEqual(self.store.state.social['owned_family']['money'], 150700)
        receipt = self.store.state.force_ordinary['finished'][self.key]
        self.assertEqual((receipt['rounds'], receipt['guild_no_recipient']), (1, 0))
        saved = self.path.read_bytes()
        self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
        self.assertEqual(self.path.read_bytes(), saved)
        cold = PurchaseStore(self.path, self.mall.actor, self.policies)
        self.assertEqual(cold.state.social['owned_family']['money'], 150700)
        self.assertEqual(cold.state.force_ordinary, self.store.state.force_ordinary)
        malformed = copy.deepcopy(cold.state)
        next(iter(malformed.force_ordinary['history'].values()))['guild_no_recipient'] = 1
        with self.assertRaises(PurchaseError):
            cold._commit(malformed)

    def test_original_region_boundaries_and_fresh_position_required(self):
        self.fixture()
        self.npcs.terrain = SimpleNamespace(player_sample=lambda *a: None)
        self.result(self.send(q.ACCEPT_REQ), q.ACCEPT_RSP, -1)
        self.npcs.terrain = None
        self.result(self.send(q.ACCEPT_REQ), q.ACCEPT_RSP, 0)
        self.begin_first_area()
        self.c.movement.position = (304358 + 700, 265298, -999999, 0)
        self.now += 1
        self.service.poll_replies()
        self.assertEqual(self.store.state.force_ordinary['accepted'][self.key]['counters'][1], 0)
        self.c.movement.position = (304358 + 699, 265298, -999999, 0)
        self.now += 1
        self.service.poll_replies()
        self.assertEqual(self.store.state.force_ordinary['accepted'][self.key]['counters'][1], 1)
        self.assertTrue(regions.contains(10002, 80348, (264372 + 18000, 216703 + 23000)))
        self.assertFalse(regions.contains(10002, 80348, (264372 + 18001, 216703)))
        self.assertFalse(regions.contains(10011, 80348, (264372, 216703)))

    def test_dialog_open_wrong_npc_index_and_duplicates_cannot_fabricate_goals(self):
        self.fixture()
        self.send(q.ACCEPT_REQ)
        saved = self.path.read_bytes()
        self.send(q.NPC_TALK_REQ, index=0)
        self.assertEqual(self.path.read_bytes(), saved)
        self.npcs.talking = 123
        self.point = dict(template_id=10101037)
        first = self.task['steps'][0]['quest_id']
        last = self.task['steps'][-1]['quest_id']
        self.result(self.send(q.ACCEPT_REQ, qid=last), q.ACCEPT_RSP, -1, last)
        self.send(q.NPC_TALK_REQ, qid=first, index=0)
        self.send(q.NPC_TALK_REQ, index=1)
        self.send(q.NPC_TALK_REQ, index=99)
        self.assertEqual(self.path.read_bytes(), saved)
        self.send(q.ACCEPT_REQ, qid=first)
        self.talk(0)
        saved = self.path.read_bytes()
        self.talk(0)
        self.talk(4)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.store.state.force_ordinary['accepted'][self.key]['counters'], [1, 0, 0, 0, 0, 0, 0, 0])
        packets = self.send(q.ACCEPT_REQ, qid=first)
        self.assertLess(list(map(opcode, packets)).index(q.ACCEPT_RSP), list(map(opcode, packets)).index(q.SNAPSHOT))
        wire = next(p for p in packets if opcode(p) == q.SNAPSHOT)
        cpu = CPU(wire[12:]); cpu.run(0x3ace3a0)
        self.assertEqual(cpu.read(OUTPUT + 12 + 4, 4), self.task['quest_id'])
        self.assertEqual(cpu.read(OUTPUT + 12 + 4 + 0x12, 4), 0)  # Parent waits for committed child.
        self.assertEqual(cpu.read(OUTPUT + 12 + 4 + 0x128, 4), first)
        self.assertEqual(cpu.read(OUTPUT + 12 + 4 + 0x128 + 0x12, 4), 1)
        self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
        self.result(self.send(q.CANCEL_REQ), q.CANCEL_RSP, -1)

    def test_ordinary_and_quick_share_daily_round_and_snapshot_without_clearing_held(self):
        self.fixture()
        self.send(q.ACCEPT_REQ)
        wire = self.quick.snapshot(self.store.state)
        cpu = CPU(wire[12:]); cpu.run(0x3ace3a0)
        self.assertEqual(cpu.read(OUTPUT + 12, 4), 2)
        self.goals()
        self.send(q.COMMIT_REQ)
        self.assertEqual(self.store.state.force_completion['count'], 1)
        body = struct.pack('>BBHBIHHHi', 3, 2, 0, 0, 0, 1, 0, 0, 77)
        request = struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, 1, self.mall.actor, 0x3e80) + body
        packets = self.quick.handle_request(0x3e80, request)
        self.assertEqual(self.store.state.force_completion['rounds'], 1)
        self.assertEqual(self.store.state.force_completion['count'], 1)
        self.assertEqual(len(self.store.state.force_ordinary['history']), 1)
        wire = next(p for p in packets if opcode(p) == q.SNAPSHOT)
        cpu = CPU(wire[12:]); cpu.run(0x3ace3a0)
        root = OUTPUT + 12
        qid = self.task['quest_id']
        self.assertTrue(cpu.read(root + 0x73a4 + qid // 8, 1) & (1 << (qid % 8)))

    def test_quick_can_complete_held_ordinary_without_leaving_conflicting_snapshot(self):
        self.fixture()
        self.send(q.ACCEPT_REQ)
        for serial in range(1, 101):
            body = struct.pack('>BBHBIHHHi', 3, 2, 0, 0, 0, 1, 0, 0, 77)
            request = struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, serial, self.mall.actor, 0x3e80) + body
            import hashlib
            token = 'a' * 32 + '.' + hashlib.sha256(request).hexdigest()
            candidates = self.quick.eligible(self.store.state)
            candidates.sort(key=lambda key: hashlib.sha256((token + ':' + key + ':' + str(
                self.store.state.force_calendar['tasks'][key]['period'])).encode('ascii')).digest())
            if self.key in candidates[:2]:
                self.quick.handle_request(0x3e80, request)
                break
        else:
            self.fail('No deterministic original assignment selection')
        self.assertNotIn(self.key, self.store.state.force_ordinary['accepted'])
        self.assertIn(self.key, self.store.state.force_completion['finished'])
        self.assertNotIn(self.key, self.store.state.force_ordinary['finished'])
        saved = self.path.read_bytes()
        self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_save_failure_and_reward_limit_roll_back_complete_transaction(self):
        self.fixture()
        saved = self.path.read_bytes()
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('test failure')):
            self.result(self.send(q.ACCEPT_REQ), q.ACCEPT_RSP, -1)
        self.assertEqual(self.path.read_bytes(), saved)
        self.send(q.ACCEPT_REQ)
        self.goals()
        self.result(self.send(q.COMMIT_REQ, mask=1), q.COMMIT_RSP, -1)
        saved = self.path.read_bytes()
        before = copy.deepcopy(self.store.state)
        with patch('native_purchase_store.legacy.atomic_replace', side_effect=OSError('test failure')):
            self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.store.state, before)
        self.store.state.wallets['tiankui'] = MAX_MONEY
        before = copy.deepcopy(self.store.state)
        self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
        self.assertEqual(self.store.state, before)

    def test_full_bag_and_daily_activity_limit_leave_task_and_rewards_unchanged(self):
        self.fixture()
        self.send(q.ACCEPT_REQ)
        self.goals()
        proposed = copy.deepcopy(self.store.state)
        proposed.items = [NormalItem(20261091, 20000 + i, 50000, i, flags=1) for i in range(32)]
        self.store._commit(proposed)
        before = copy.deepcopy(self.store.state)
        self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
        self.assertEqual(self.store.state, before)
        proposed.items = []
        proposed.actor_activity.update(active=0, daily=15000)
        self.store._commit(proposed)
        before = copy.deepcopy(self.store.state)
        self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
        self.assertEqual(self.store.state, before)

    def test_real_world_catalog_activates_only_assigned_main_and_one_original_point_per_held_flock(self):
        self.fixture(CASES[2])
        world = npc_resources.resources()['worlds']['10011']
        npcs = WorldNpcs(dict(actor_id=self.mall.actor), None, lambda *a, **k: None,
                         manifest=world['manifest'], functions=world['functions'])
        npcs.scene_ready(10011)
        npcs.position = (248721, 124421, 0, 0)
        self.assertFalse(npcs._nearby())  # No task owner bound yet.
        self.c.npcs = npcs
        self.service = ForceOrdinary(self.c, self.quick, lambda *a, **k: None, clock=lambda: self.now)
        main = npcs._nearby()
        self.assertEqual([(p['template_id'], p['instance_id']) for _, p in main], [(31120139, 4672)])
        self.send(q.ACCEPT_REQ)
        active = npcs._nearby()
        self.assertEqual(sorted(p['template_id'] for _, p in active), [31120139, 31120140, 31120143])
        before = [p['instance_id'] for _, p in active]
        self.store.state = PurchaseStore(self.path, self.mall.actor, self.policies).state
        self.assertEqual([p['instance_id'] for _, p in npcs._nearby()], before)
        # ForceCalendar may publish a new assignment before the next Quest cleanup poll.
        assignment = self.store.state.force_calendar['tasks'][self.key]
        assignment.update(period=assignment['period'] + 7 * 86400, expires=assignment['expires'] + 7 * 86400)
        self.assertEqual([p['template_id'] for _, p in npcs._nearby()], [31120139])
        self.now = self.store.state.force_calendar['tasks'][self.key]['expires']
        self.assertFalse(npcs._nearby())

    def test_movement_sample_records_short_area_visit_without_waiting_for_poll_timer(self):
        self.fixture()
        self.send(q.ACCEPT_REQ)
        self.begin_first_area()
        self.service.poll_replies()
        self.c.movement.position = self.center(80407)
        self.assertIn(q.EVENT_NOTIFY, list(map(opcode, self.service.observe_movement(self.c.movement))))
        self.assertEqual(self.store.state.force_ordinary['accepted'][self.key]['counters'][1], 1)
        self.c.movement.actor += 1
        with self.assertRaises(ValueError):
            self.service.observe_movement(self.c.movement)

    def test_expiry_clears_actual_held_state_and_schema46_read_only_migration(self):
        self.fixture()
        self.send(q.ACCEPT_REQ)
        self.now = self.store.state.force_ordinary['accepted'][self.key]['expires'] + 1
        self.service.poll_replies()
        self.assertNotIn(self.key, self.store.state.force_ordinary['accepted'])
        self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
        doc = json.loads(self.path.read_bytes())
        doc['version'] = 46; del doc['social'], doc['partners'], doc['children'], doc['story_opening']
        del doc['force_ordinary']
        self.path.write_text(json.dumps(doc), encoding='utf-8')
        saved = self.path.read_bytes()
        loaded = PurchaseStore(self.path, self.mall.actor, self.policies)
        self.assertEqual(loaded.state.force_ordinary, ordinary.initial())
        self.assertEqual(self.path.read_bytes(), saved)
        loaded.state.force_ordinary['accepted']['207'] = {'quest_id': 45001}
        with self.assertRaises(PurchaseError):
            loaded._commit(loaded.state)

    def test_compiled_child_local_counter_partial_reload_and_sequential_commit(self):
        self.fixture(CASES[2])
        self.send(q.ACCEPT_REQ)
        self.send(q.ACCEPT_REQ, qid=45116)
        self.talk(0)
        self.send(q.COMMIT_REQ, qid=45116)
        self.send(q.ACCEPT_REQ, qid=45117)
        packets = self.talk(2)
        event = next(p for p in packets if opcode(p) == q.EVENT_NOTIFY)
        self.assertEqual(struct.unpack_from('>BIBiB', event, 16), (1, 45117, 1, 1, 0))
        self.store.state = PurchaseStore(self.path, self.mall.actor, self.policies).state
        packet = self.quick.snapshot(self.store.state)
        cpu = CPU(packet[12:]); self.assertEqual(cpu.run(0x3ace3a0), (0, len(packet) - 12))
        root = OUTPUT + 12
        parent, child = root + 4, root + 4 + 0x128
        self.assertEqual(cpu.read(parent, 4), 45115)
        self.assertEqual([cpu.read(parent + 0x12 + i * 4, 4) for i in range(3)], [1, 0, 0])
        self.assertEqual(cpu.read(child, 4), 45117)
        self.assertEqual(cpu.read(child + 4, 4), 901920)
        self.assertEqual([cpu.read(child + 0x12 + i * 4, 4) for i in range(3)], [0, 1, 0])
        self.result(self.send(q.COMMIT_REQ, qid=45117), q.COMMIT_RSP, -1, 45117)
        self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, -1)
        self.talk(1)
        self.result(self.send(q.COMMIT_REQ, qid=45117), q.COMMIT_RSP, 0, 45117)
        saved = self.path.read_bytes()
        self.result(self.send(q.COMMIT_REQ, qid=45117), q.COMMIT_RSP, -1, 45117)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(self.store.state.actor_activity['active'], 0)
        self.result(self.send(q.COMMIT_REQ), q.COMMIT_RSP, 0)
        self.assertEqual(self.store.state.actor_activity['active'], 50)

    def test_schema47_pending_wire_progress_resets_read_only_but_completed_rewards_remain(self):
        self.fixture()
        self.send(q.ACCEPT_REQ)
        self.send(q.ACCEPT_REQ, qid=45002)
        self.talk(0)
        doc = json.loads(self.path.read_bytes())
        doc['version'] = 47; del doc['social'], doc['partners'], doc['children'], doc['story_opening']
        del doc['force_ordinary']['accepted'][self.key]['children']
        del doc['force_ordinary']['accepted'][self.key]['entity_ready_at']
        self.path.write_text(json.dumps(doc), encoding='utf-8')
        saved = self.path.read_bytes()
        loaded = PurchaseStore(self.path, self.mall.actor, self.policies)
        held = loaded.state.force_ordinary['accepted'][self.key]
        self.assertEqual(held['counters'], [0] * 8)
        self.assertEqual(held['children'], ordinary.child_states(self.task))
        self.assertEqual(loaded.state.wallets, self.store.state.wallets)
        self.assertEqual(self.path.read_bytes(), saved)
        doc['force_ordinary']['accepted'][self.key]['counters'][0] = True
        self.path.write_text(json.dumps(doc), encoding='utf-8')
        with self.assertRaises(PurchaseError):
            PurchaseStore(self.path, self.mall.actor, self.policies)
        self.fixture()
        self.send(q.ACCEPT_REQ); self.goals(); self.send(q.COMMIT_REQ)
        completed = copy.deepcopy(self.store.state)
        doc = json.loads(self.path.read_bytes()); doc['version'] = 47; del doc['social'], doc['partners'], doc['children'], doc['story_opening']
        self.path.write_text(json.dumps(doc), encoding='utf-8')
        saved = self.path.read_bytes()
        loaded = PurchaseStore(self.path, self.mall.actor, self.policies)
        self.assertEqual(loaded.state.force_ordinary, completed.force_ordinary)
        self.assertEqual(loaded.state.wallets, completed.wallets)
        self.assertEqual(loaded.state.items, completed.items)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_schema48_migration_keeps_real_child_progress_read_only(self):
        self.fixture()
        self.send(q.ACCEPT_REQ); self.send(q.ACCEPT_REQ, qid=45002); self.talk(0)
        original = copy.deepcopy(self.store.state.force_ordinary)
        doc = json.loads(self.path.read_bytes()); doc['version'] = 48; del doc['social'], doc['partners'], doc['children'], doc['story_opening']
        del doc['force_ordinary']['accepted'][self.key]['entity_ready_at']
        self.path.write_text(json.dumps(doc), encoding='utf-8')
        saved = self.path.read_bytes()
        loaded = PurchaseStore(self.path, self.mall.actor, self.policies)
        self.assertEqual(loaded.state.force_ordinary, original)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_repeated_accept_never_sends_success_that_reexecutes_original_accept_script(self):
        self.fixture(CASES[1])
        first=self.task['steps'][0]['quest_id']
        compiled=json.loads((HERE/'resources_qiaoduan_compiled_catalog.json').read_text('utf-8'))
        self.assertIn('AddNpcTalkTime',compiled['children'][str(first)]['events']['acceptEvent'])
        self.result(self.send(q.ACCEPT_REQ),q.ACCEPT_RSP,0)
        self.result(self.send(q.ACCEPT_REQ,qid=first),q.ACCEPT_RSP,0,first)
        self.talk(0)
        saved=self.path.read_bytes()
        before=copy.deepcopy(self.store.state)
        for qid in (self.task['quest_id'],first):
            packets=self.send(q.ACCEPT_REQ,qid=qid)
            self.result(packets,q.ACCEPT_RSP,-1,qid)
            ids=list(map(opcode,packets))
            self.assertLess(ids.index(q.ACCEPT_RSP),ids.index(q.SNAPSHOT))
            self.assertNotIn(q.EVENT_NOTIFY,ids)
            self.assertEqual(self.path.read_bytes(),saved)
            self.assertEqual(self.store.state,before)

    def test_repeated_commit_never_sends_success_that_reexecutes_original_commit_script(self):
        self.fixture(CASES[2])
        last=self.task['steps'][-1]['quest_id']
        compiled=json.loads((HERE/'resources_qiaoduan_compiled_catalog.json').read_text('utf-8'))
        self.assertIn('AddNpcTalkTime',compiled['children'][str(last)]['events']['commitEvent'])
        self.send(q.ACCEPT_REQ);self.goals()
        saved=self.path.read_bytes()
        packets=self.send(q.COMMIT_REQ,qid=last)
        self.result(packets,q.COMMIT_RSP,-1,last)
        self.assertIn(q.SNAPSHOT,list(map(opcode,packets)))
        self.assertEqual(self.path.read_bytes(),saved)
        self.result(self.send(q.COMMIT_REQ),q.COMMIT_RSP,0)
        before=copy.deepcopy(self.store.state);saved=self.path.read_bytes()
        packets=self.send(q.COMMIT_REQ)
        self.result(packets,q.COMMIT_RSP,-1)
        self.assertIn(q.SNAPSHOT,list(map(opcode,packets)))
        self.assertEqual(self.path.read_bytes(),saved)
        self.assertEqual(self.store.state,before)


if __name__ == '__main__':
    unittest.main()

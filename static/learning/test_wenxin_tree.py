"""原角色入口的文心研讨定位、扣料和持久修炼回归。"""
from copy import deepcopy
from pathlib import Path
import socket
import struct
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CORE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CORE), str(CORE/'static'), str(CORE/'static/learning')]
import test_fashion_panda_summons as fixture
from career_session import create_career_handlers
from native_entry_skills import EntrySkills
from native_item_effects import ItemEffects
from native_items import Inventory, NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore
from native_raid_team import Registry, RaidTeam
from static.dungeons.test_raid_team import member
from native_wenxin_tree import RULES
from npc_terrain import TerrainBridge

ACTOR = fixture.ACTOR
GOLD, PURPLE = 202207148, 202207143


def op(packet):
    return int.from_bytes(packet[4:8], 'big')


class WenxinTreeTests(unittest.TestCase):
    sample = fixture.PandaSummonTests.sample
    height = fixture.PandaSummonTests.height
    space = fixture.PandaSummonTests.space

    @classmethod
    def setUpClass(cls):
        cls.catalog = MallCatalog()
        fixture.PandaSummonTests.setUpClass()

    def setUp(self):
        import tempfile
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.now = 1795039200.
        self.sent = []
        self.events = []
        self.terrain = TerrainBridge(clock=lambda: self.now)
        self.terrain.bind(self.sent.append)
        effect = ItemEffects(ACTOR, powers={0: (100, 300), 1: (400, 500)}, clock=lambda: self.now)
        server = SimpleNamespace(actor=ACTOR, save_path=self.folder/f'role_inventory_{ACTOR}.json',
                                 bag=Inventory([NormalItem(33350001, 11, 3, 0, flags=1),
                                                NormalItem(33350002, 12, 3, 1, flags=1)], (), effect),
                                 transfers=SimpleNamespace(stack_limits={}))
        self.emit = lambda event, **values: self.events.append((event, values))
        self.mall = Mall(server, 'isolated-tree', self.emit, catalog=self.catalog)
        self.store = self.mall.store
        self.store.wall_clock = lambda: self.now
        self.c = create_career_handlers(CORE/'player_speed_candidate.dat', self.emit, terrain=self.terrain)[0]
        self.c.role = dict(actor_id=ACTOR, level=92, career=5)
        self.c.profile = deepcopy(fixture.PandaSummonTests.profiles[5])
        self.c.scene_ready = True
        self.c.npcs = SimpleNamespace(map_id=10001, scene=fixture.SCENE, handle_request=lambda *args: None)
        self.c.active = [SimpleNamespace(entry_skills=EntrySkills(ACTOR, self.c.profile, clock=lambda: self.now)),
                         object(), self.mall]
        self.terrain.activate(fixture.SCENE, ACTOR, 10001)
        self.sample()
        self.trees = self.c.wenxin_trees
        self.store._commit(deepcopy(self.store.state))

    def train(self):
        return self.store.state.cultivation['fusion']['training']

    def count(self, tid):
        return sum(i.count for i in self.store.state.items if i.template_id == tid)

    def poll(self, elapsed=0):
        self.now += elapsed
        self.sample()
        return self.trees.poll()

    def queue(self, spell=GOLD, flow=1):
        cast = fixture.request(spell=spell, flow=flow)
        self.assertEqual(self.c.handle_request(0x172, cast), [])
        self.assertIsNotNone(self.trees.pending)
        self.height()
        self.assertEqual(self.poll(), [])
        return cast

    def open(self, spell=GOLD, flow=1):
        cast = self.queue(spell, flow)
        self.space(summon=None)
        packets = self.poll()
        self.assertIn(0x7ab4, list(map(op, packets)), self.events)
        return cast, packets

    def seat(self, spell, flow=2, *, target=None):
        if target is None:
            target = self.trees.room['wire'].host
        return self.c.handle_request(0x172, fixture.selected_cast(spell, flow, selected=target))

    def test_original_ground_and_store_commit_once(self):
        for spell in (GOLD, PURPLE):
            with self.subTest(spell=spell):
                cast, packets = self.open(spell)
                rule = RULES[spell]
                self.assertEqual(self.count(rule.item), 2)
                self.assertEqual(self.train()['tree']['uses'][rule.counter], 1)
                room = self.trees.room['wire']
                self.assertEqual((room.kind, room.master, room.owner_slot), (rule.kind, ACTOR, 0))
                npc = next(p[12:] for p in packets if op(p) == 0x58d)
                extra = struct.unpack_from('>I', npc, 0x36)[0] - 7
                self.assertEqual(struct.unpack_from('>i', npc, 0x41+extra)[0], rule.npc)
                self.assertEqual(struct.unpack_from('>iiiB', npc, 0x19), (10020, 20000, 1500, 0))
                self.assertEqual(self.c.handle_request(0x172, cast), [])
                query = struct.pack('>IIQQIQ',36,0x7ab2,1,ACTOR,0x7ab2,room.host)
                self.assertEqual(self.c.handle_request(0x7ab2, query), [room.query_reply()])
                self.poll(600)
                self.assertIsNone(self.train()['tree']['run'])
        self.assertEqual(self.train()['wuxing'], 4500)
        self.assertEqual(self.count(33350031)+self.count(33350032), 0)

    def test_native_seat_acceleration_rejoin_and_bound_tail(self):
        self.open(PURPLE)
        rule = RULES[PURPLE]
        bad = self.seat(rule.join, target=(2<<48)|23)
        self.assertIn(0x17d, list(map(op, bad)))
        self.assertEqual(self.trees.room['wire'].owner_slot, 0)
        self.assertIn(0x161, list(map(op, self.seat(rule.join))))
        self.assertEqual(self.trees.room['wire'].owner_slot, 1)
        effect, = [p for p in self.poll(60) if op(p) == 0x1b43]
        self.assertEqual(struct.unpack_from('>iqii', effect, 12), (750, 750, 750, 1))
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        native = CPU(effect[8:])
        native.reg['r8'] = 3
        self.assertEqual(native.run(0x3cbddd0), (0, len(effect)-8))
        self.assertEqual(native.read(OUTPUT+16, 4), 750)
        self.assertEqual(native.read(OUTPUT+20, 4), 1)
        self.assertIn(0x162, list(map(op, self.seat(rule.leave, 3, target=0))))
        self.poll(60)
        self.assertEqual(self.train()['wuxing'], 900)
        self.seat(rule.join, 4)
        self.poll(48)
        self.assertEqual(self.train()['wuxing'], 1500)
        packets = self.poll(432)
        self.assertIn(0x7ab5, list(map(op, packets)))
        self.assertIn(0x597, list(map(op, packets)))
        self.assertEqual(self.count(33350032), 5)
        self.assertEqual(next(item.flags for item in self.store.state.items if item.template_id == 33350032), 1)
        self.poll(60)
        self.assertEqual(self.count(33350032), 5)
        self.assertEqual(self.train()['tree']['uses'], {'purple': 1})

    def test_denied_cylinder_and_failed_disk_do_not_consume(self):
        saved = self.store.path.read_bytes()
        self.queue()
        self.space(cylinder=False, summon=None)
        output = self.poll()
        self.assertIn(0x17d, list(map(op, output)))
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.queue(flow=2)
        self.space(summon=None)
        with patch.object(self.store, '_commit', side_effect=OSError('isolated write failure')):
            output = self.poll()
        self.assertIn(0x17d, list(map(op, output)))
        self.assertIsNone(self.trees.room)
        self.assertEqual(self.store.path.read_bytes(), saved)
        self.assertEqual(self.count(33350001), 3)
        self.open(flow=2)
        self.assertEqual(self.count(33350001), 2)

    def test_reopen_persistent_run_and_weekly_limit(self):
        self.open()
        self.poll(50)
        saved = PurchaseStore(self.store.path, ACTOR, self.catalog.policies, wall_clock=lambda: self.now,
                              mono_clock=lambda: self.now)
        self.assertEqual(saved.state.cultivation, self.store.state.cultivation)
        self.trees.clear()
        self.mall.store = self.store = saved
        self.assertTrue(self.trees.sync())
        self.poll(550)
        self.assertEqual(self.train()['wuxing'], 3000)
        self.open(flow=3)
        self.poll(600)
        reply = self.c.handle_request(0x172, fixture.request(spell=GOLD, flow=4))
        self.assertIn(0x17d, list(map(op, reply)))
        self.assertEqual(self.train()['tree']['uses'], {'gold': 2})
        self.assertEqual(self.count(33350001), 1)
        self.poll(7*86400)
        self.open(flow=4)
        self.assertEqual(self.train()['tree']['uses'], {'gold': 1})

    def test_another_save_after_position_check_prevents_consumption(self):
        self.queue()
        self.space(summon=None)
        other = PurchaseStore(self.store.path, ACTOR, self.catalog.policies, wall_clock=lambda: self.now,
                              mono_clock=lambda: self.now)
        proposed = deepcopy(other.state)
        proposed.wallets['points'] += 1
        other._commit(proposed)
        latest = self.store.path.read_bytes()
        self.assertIn(0x17d, list(map(op, self.poll())))
        self.assertIsNone(self.trees.room)
        self.assertEqual(self.store.path.read_bytes(), latest)
        self.assertEqual(self.count(33350001), 3)

    def test_reward_storage_failure_keeps_pending_tail_and_awards_once(self):
        from native_purchase_store import PurchaseError

        self.open()
        self.seat(RULES[GOLD].join)
        with patch.object(self.store, '_deliver', side_effect=PurchaseError('Bag is full')):
            self.poll(600)
        self.assertEqual(self.train()['wuxing'], 3000)
        self.assertIsNone(self.trees.room)
        self.assertTrue(self.train()['tree']['run']['attended'])
        self.assertEqual(self.count(33350031), 0)
        self.poll(5)
        self.assertEqual(self.count(33350031), 5)
        self.assertIsNone(self.train()['tree']['run'])
        self.poll(5)
        self.assertEqual(self.count(33350031), 5)

    def connect(self, coordinator, registry):
        own, remote = socket.socketpair()
        self.addCleanup(own.close)
        self.addCleanup(remote.close)
        coordinator.connection = own
        actor = coordinator.role['actor_id']
        coordinator.team_member = lambda: member(actor, map_id=coordinator.npcs.map_id,
            instance=coordinator.instance_id, x=10000, y=20000, level=coordinator.role['level'])
        coordinator.team = RaidTeam(registry, coordinator, self.emit)
        self.addCleanup(coordinator.team.detach)

    def guest_session(self, registry, actor, *, item=None, map_id=10001):
        scene = f'{actor:032x}'
        terrain = TerrainBridge(clock=lambda: self.now)
        terrain.bind([].append)
        effect = ItemEffects(actor, powers={0: (100, 300), 1: (400, 500)}, clock=lambda: self.now)
        stacks = [] if item is None else [NormalItem(item, 11, 2, 0, flags=1)]
        server = SimpleNamespace(actor=actor, save_path=self.folder/f'role_inventory_{actor}.json',
                                 bag=Inventory(stacks, (), effect),
                                 transfers=SimpleNamespace(stack_limits={}))
        mall = Mall(server, f'visitor-{actor}', self.emit, catalog=self.catalog)
        mall.store.wall_clock = lambda: self.now
        c = create_career_handlers(CORE/'player_speed_candidate.dat', self.emit, terrain=terrain)[0]
        c.role = dict(actor_id=actor, level=92, career=5)
        c.profile = deepcopy(self.c.profile)
        c.scene_ready = True
        c.npcs = SimpleNamespace(map_id=map_id, scene=scene)
        c.active = [SimpleNamespace(entry_skills=EntrySkills(actor, c.profile, clock=lambda: self.now)),
                    object(), mall]
        terrain.activate(scene, actor, map_id)
        self.connect(c, registry)
        return c, mall, terrain

    def guest_sample(self, guest):
        c, _, terrain = guest
        payload = self.sample()
        payload.update(actor=str(c.role['actor_id']), scene=c.npcs.scene, map_id=c.npcs.map_id)
        self.assertTrue(terrain.receive(payload))

    def guest_cast(self, guest, spell, target=0, flow=1):
        c, _, _ = guest
        self.guest_sample(guest)
        body = struct.pack('>IIHBffQB', spell, spell, flow, 3, 0., 0., target, 0)
        packet = struct.pack('>IIQQI', 28+len(body), 0x172, flow, c.role['actor_id'], 0x172)+body
        return c.handle_request(0x172, packet)

    def guest_count(self, guest, tid):
        return sum(item.count for item in guest[1].store.state.items if item.template_id == tid)

    def guest_training(self, guest):
        return guest[1].store.state.cultivation['fusion']['training']

    def test_gold_guest_after_room_expires_and_no_guest_item_cost(self):
        registry = Registry()
        self.connect(self.c, registry)
        guest = self.guest_session(registry, ACTOR+1)
        self.open()
        rule = RULES[GOLD]
        self.seat(rule.join)
        host = self.trees.room['wire'].host
        self.assertIn(0x58d, list(map(op, guest[0].wenxin_trees.poll())))
        self.assertEqual(self.guest_cast(guest, 202207150, host)[0][4:8], bytes.fromhex('00000161'))
        self.assertEqual(self.trees.room['wire'].slot_of(ACTOR+1), 2)
        occupancy = self.poll()
        self.assertIn(0x7ab4, list(map(op, occupancy)))
        self.assertIn(0x161, list(map(op, occupancy)))
        self.assertEqual(self.guest_count(guest, rule.item), 0)
        self.poll(60)
        guest[0].wenxin_trees.poll()
        self.assertEqual(self.guest_training(guest)['wuxing'], 500)
        self.guest_cast(guest, rule.leave, flow=2)
        self.poll(540)
        guest[0].wenxin_trees.poll()
        self.assertEqual(self.count(33350031), 10)
        self.assertEqual(self.guest_training(guest)['wuxing'], 1000)
        self.assertIsNotNone(self.guest_training(guest)['tree']['run'])
        self.assertEqual(self.guest_count(guest, 33350031), 0)
        self.poll(300)
        guest[0].wenxin_trees.poll()
        self.assertIsNone(self.guest_training(guest)['tree']['run'])
        self.assertEqual(self.guest_training(guest)['tree']['uses'], {'gold_guest': 1})
        self.open(flow=3)
        again = self.guest_cast(guest, 202207150, self.trees.room['wire'].host, flow=3)
        self.assertIn(0x17d, list(map(op, again)))

    def test_purple_shared_balance_failed_debit_and_offline_attendance(self):
        registry = Registry()
        self.connect(self.c, registry)
        guest = self.guest_session(registry, ACTOR+1, item=33350002)
        absent = self.guest_session(registry, ACTOR+2)
        stranger = self.guest_session(registry, ACTOR+3, item=33350002, map_id=10003)
        self.open(PURPLE)
        host = self.trees.room['wire'].host
        self.seat(RULES[PURPLE].join)
        for blocked in (stranger, absent):
            output = self.guest_cast(blocked, 202207145, host)
            self.assertIn(0x17d, list(map(op, output)))
        with patch.object(guest[1].store, '_commit', side_effect=OSError('isolated write failure')):
            output = self.guest_cast(guest, 202207145, host)
        self.assertIn(0x17d, list(map(op, output)))
        self.assertEqual(self.guest_count(guest, 33350002), 2)
        self.assertEqual(self.trees.room['wire'].slot_of(ACTOR+1), 0)
        self.guest_cast(guest, 202207145, host)
        self.assertEqual(self.guest_count(guest, 33350002), 1)
        self.guest_cast(guest, 202207145, host)
        self.assertEqual(self.guest_count(guest, 33350002), 1)
        self.guest_cast(guest, RULES[PURPLE].leave, flow=2)
        self.guest_cast(guest, 202207145, host, flow=3)
        self.assertEqual(self.trees.room['wire'].slot_of(ACTOR+1), 2)
        self.assertEqual(self.guest_training(guest)['tree']['uses'], {'purple': 1})
        self.trees.clear()
        self.now += 600
        packets = guest[0].wenxin_trees.poll()
        self.assertIn(0x162, list(map(op, packets)))
        self.assertEqual(self.guest_count(guest, 33350032), 10)
        self.poll()
        self.assertEqual(self.count(33350032), 10)

    def test_failed_guest_reservation_does_not_raise_host_tail_reward(self):
        registry = Registry()
        self.connect(self.c, registry)
        guest = self.guest_session(registry, ACTOR+1, item=33350002)
        self.open(PURPLE)
        self.seat(RULES[PURPLE].join)
        host = self.trees.room['wire'].host
        with patch.object(guest[1].store, '_commit', side_effect=OSError('isolated write failure')):
            self.guest_cast(guest, 202207145, host)
        self.assertEqual(self.train()['tree']['run']['visitors'], [ACTOR+1])
        self.poll(600)
        self.assertEqual(self.count(33350032), 5)
        self.assertEqual(self.guest_count(guest, 33350002), 2)

    def invite(self, target_ids, *, friends=False, team_only=False, host=None, caller=ACTOR):
        if host is None:
            host = self.trees.room['wire'].host
        body = struct.pack('>QBi', host, friends, len(target_ids))
        body += b''.join(struct.pack('>Qi', actor, 1) for actor in target_ids)
        body += bytes([team_only])
        return self.c.handle_request(0x7ab6, struct.pack('>IIQQI',28+len(body),0x7ab6,1,caller,0x7ab6)+body)

    def test_room_invitation_decodes_original_packets_and_checks_live_team(self):
        registry = Registry()
        self.connect(self.c, registry)
        guest = self.guest_session(registry, ACTOR+1)
        other = self.guest_session(registry, ACTOR+2)
        g = guest[0].team
        registry.create(self.c.team.lease)
        token = registry.invite(self.c.team.lease, ACTOR+1)
        self.assertTrue(registry.answer(g.lease, token, True))
        registry.poll(g.lease)
        self.open()
        host = self.trees.room['wire'].host
        self.assertEqual(self.invite([ACTOR+1], team_only=True), [])
        packet, = registry.poll(g.lease)
        self.assertEqual(op(packet), 0x7ab7)
        self.assertEqual(struct.unpack_from('>QQiii', packet, 12), (host, ACTOR, int(self.now)+600, 323, 0))
        from static.mall.emulate_empty_actor import CPU, OUTPUT
        native = CPU(packet[12:])
        self.assertEqual(native.run(0x3978040), (0, 28))
        self.assertEqual(native.read(OUTPUT, 8), host)
        self.invite([ACTOR+1], team_only=True)
        self.assertEqual(registry.poll(g.lease), [])
        self.assertIn(0x17d, list(map(op, self.guest_cast(other, 202207150, host))))
        self.assertIn(0x161, list(map(op, self.guest_cast(guest, 202207150, host))))

    def test_gold_counts_only_original_four_guest_entries_even_after_vacancy(self):
        registry = Registry()
        self.connect(self.c, registry)
        guests = [self.guest_session(registry, ACTOR+n) for n in range(1,6)]
        self.open()
        self.seat(RULES[GOLD].join)
        wire = self.trees.room['wire']
        for guest, spell in zip(guests[:4], range(202207150, 202207154), strict=True):
            self.assertIn(0x161, list(map(op, self.guest_cast(guest, spell, wire.host))))
        self.guest_cast(guests[0], RULES[GOLD].leave, flow=2)
        denied = self.guest_cast(guests[-1], 202207150, wire.host)
        self.assertIn(0x17d, list(map(op, denied)))
        self.poll(600)
        self.assertEqual(self.count(33350031), 25)

    def test_exchange_three_native_shelves_and_consume_delivered_items(self):
        from native_market import Market
        from test_native_market import error, group

        state = deepcopy(self.store.state)
        state.items = [NormalItem(33350031, state.next_guid, 260, 0, flags=1),
                       NormalItem(33350032, state.next_guid+1, 80, 1, flags=1)]
        state.next_guid += 2
        self.store._commit(state)
        self.mall._restore()
        self.c.market = Market(self.mall, self.c.session_nonce, self.emit, role=self.c.role)
        self.c.fashion_encore = self.c.fitting_lottery = SimpleNamespace(
            handle_request=lambda *args: None, shop=SimpleNamespace(limit_rows=lambda: []))
        self.c.handle_request(0x37de, group([4411], actor=ACTOR))
        for seq, shelf in enumerate((201105,201106,201166), 10):
            body = struct.pack('>BQIiI', 2, 0, 4411, shelf, 1)
            raw = struct.pack('>IIQQI', 28+len(body),0x37de,seq,ACTOR,0x37de)+body
            self.assertEqual(error(self.c.handle_request(0x37de, raw)), 0)
        self.assertEqual(self.count(33350031)+self.count(33350032), 0)
        self.assertEqual((self.count(33350001),self.count(33350002)), (1,2))
        self.open(GOLD)
        self.poll(600)
        self.open(PURPLE, flow=3)
        self.poll(600)
        self.assertEqual(self.train()['wuxing'], 4500)
        self.assertEqual((self.count(33350001),self.count(33350002)), (0,1))

    def test_full_insight_gold_page_reward_persists(self):
        proposed = deepcopy(self.store.state)
        proposed.cultivation['fusion'] = dict(version=1, selected_serial=0, backup=[],
                                             training=dict(wuxing=405000, nodes={}))
        self.store._commit(proposed)
        self.open()
        self.assertEqual(self.count(33350033), 175)
        self.seat(RULES[GOLD].join)
        self.poll(600)
        self.assertEqual(self.count(33350033), 180)
        self.assertEqual(self.train()['wuxing'], 405000)
        self.assertEqual(self.count(33350031), 0)


if __name__ == '__main__':
    unittest.main()

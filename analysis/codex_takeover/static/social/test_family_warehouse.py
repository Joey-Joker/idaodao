"""Warehouse persistence, authorization and original client wire formats."""
import copy
import json
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import family_protocol
import family_drunk_mail_protocol as mail
import family_warehouse as warehouse
from native_family import FamilyService
from native_family_drunk_mail import FamilyDrunkMail
from native_items import NormalItem, item_wire
from native_purchase_store import PurchaseStore
from native_social import NativeSocial, _world
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM
from static.social import test_social_state as fixtures


class WarehouseTests(unittest.TestCase):
    def setUp(self):
        base = fixtures.SocialStateTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        self.base = base
        for social in base.services:
            social.join_alliance(social.actor, 5)
            social.mall.items = SimpleNamespace(transfers=SimpleNamespace(stack_limits={2002063: 99}))
            social.mall._restore = lambda: None
        family = base.service.create_family(base.actor, base.request, request_key='a' * 64)['family']
        leader, member = base.stores
        state = copy.deepcopy(member.state)
        state.social.update(family_id=family['id'], joined_at=1800000000)
        state.items.append(NormalItem(2002063, 1234567, 7, 1))
        member._commit(state)
        self.services = [FamilyService(social.actor, social.emit, social) for social in base.services]
        self.member, self.leader = member, leader

    def send(self, index, mid, body, seq=1):
        owner = self.base.roles[index]['actor_id']
        request = struct.pack('>IIIIQI', 28 + len(body), mid, 0, seq, owner, mid) + body
        return {struct.unpack_from('>I', p, 4)[0]: p[12:]
                for p in self.services[index].handle_request(mid, request)}

    def transfer(self, index, source, destination, count, seq):
        return self.send(index, 0x3e80, struct.pack('>BBHBHHi', 1, *source, *destination, count, 456), seq)

    def original_page(self, body, *, container=0x15, occupied=()):
        cpu = CPU(body)
        self.assertEqual(cpu.run(0x3a36280), (0, len(body)))
        self.assertEqual(cpu.read(OUTPUT + 4, 1), container)
        size = 24 if container == warehouse.INCENTIVE else 64
        self.assertEqual(cpu.read(OUTPUT + 5, 4), size)
        actual = []
        for index in range(size):
            row = OUTPUT + 9 + index * 909
            self.assertEqual(cpu.read(row, 2), index)
            if cpu.read(row + 8, 8):
                actual.append((index, cpu.read(row + 8, 8)))
        self.assertEqual(actual, list(occupied))

    def test_shared_vault_permissions_atomicity_and_reload(self):
        page = (0x15, 7)
        denied = self.send(1, warehouse.GET_REQ, b'\x15')[warehouse.GET_RSP]
        self.assertLess(struct.unpack_from('>i', denied)[0], 0)
        level = copy.deepcopy(self.leader.state)
        level.social['commission']['projects']['5'] = [1, 0, 0]
        self.leader._commit(level)
        self.original_page(self.send(1, warehouse.GET_REQ, b'\x15')[warehouse.GET_RSP])
        self.assertLess(struct.unpack_from('>i', self.transfer(1, (2, 1), (0x15, 8), 1, 1)[0x3e81], 1)[0], 0)
        self.assertLess(struct.unpack_from('>i', self.transfer(1, (2, 0), page, 1, 2)[0x3e81], 1)[0], 0)

        auth = struct.pack('>BBQ', 0, 1, 0)
        self.assertLess(struct.unpack('>i', self.send(1, warehouse.AUTH_REQ, auth)[warehouse.AUTH_RSP])[0], 0)
        self.assertEqual(self.send(0, warehouse.AUTH_REQ, auth)[warehouse.AUTH_RSP], bytes(4))
        self.assertLess(struct.unpack_from('>i', self.transfer(1, (2, 1), page, 4, 3)[0x3e81], 1)[0], 0)
        summary = self.send(1, family_protocol.SIMPLE_REQ, bytes(4))[family_protocol.SIMPLE_RSP]
        cpu = CPU(summary)
        self.assertEqual(cpu.run(0x39d3750), (0, len(summary)))
        self.assertEqual((cpu.read(OUTPUT + 0x2d1, 4), cpu.read(OUTPUT + 0x2d6, 1)), (1, 1))

        self.assertEqual(self.send(0, warehouse.AUTH_REQ, struct.pack('>BBQ', 0, 2, 500))[warehouse.AUTH_RSP], bytes(4))
        self.assertLess(struct.unpack_from('>i', self.transfer(1, (2, 1), page, 4, 4)[0x3e81], 1)[0], 0)
        self.assertEqual(self.send(0, warehouse.AUTH_REQ, bytes(10))[warehouse.AUTH_RSP], bytes(4))
        before = self.member.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertLess(struct.unpack_from('>i', self.transfer(1, (2, 1), page, 4, 5)[0x3e81], 1)[0], 0)
        self.assertEqual(self.member.path.read_bytes(), before)
        self.original_page(self.send(0, warehouse.GET_REQ, b'\x15')[warehouse.GET_RSP])
        deposited = self.transfer(1, (2, 1), page, 4, 5)
        self.assertIn(0x3e82, deposited)
        stored = self.member.state.social['warehouse']['families']
        _, row = next(iter(stored.values()))['7']
        guid = row['guid']
        self.assertNotEqual(guid, 1234567)
        self.original_page(deposited[warehouse.GET_RSP], occupied=[(7, guid)])
        self.assertEqual(self.member.state.items[1].count, 3)
        after = self.member.path.read_bytes()
        self.assertEqual(self.transfer(1, (2, 1), page, 4, 5), deposited)
        self.assertEqual(self.member.path.read_bytes(), after)

        self.base.services[1].leave_family(self.member.actor, request_key='b' * 64)
        cold = PurchaseStore(self.leader.path, self.leader.actor, self.base.policies)
        social = NativeSocial(self.base.service.mall, self.base.roles[0], self.base.service.emit)
        social.mall.store = cold
        self.services[0] = FamilyService(social.actor, social.emit, social)
        self.original_page(self.send(0, warehouse.GET_REQ, b'\x15')[warehouse.GET_RSP], occupied=[(7, guid)])
        with self.assertRaisesRegex(ValueError, '仓库'):
            social.leave_family(cold.actor, request_key='c' * 64)
        taken = self.transfer(0, page, (2, 4), 4, 6)
        self.original_page(taken[warehouse.GET_RSP])
        self.assertEqual((cold.state.items[-1].guid, cold.state.items[-1].count), (guid, 4))
        social.mall.store = PurchaseStore(cold.path, cold.actor, self.base.policies)
        self.original_page(self.send(0, warehouse.GET_REQ, b'\x15')[warehouse.GET_RSP])
        social.leave_family(cold.actor, request_key='c' * 64)

    def test_move_across_pages_and_merge_back_into_bag(self):
        state = copy.deepcopy(self.leader.state)
        state.social['commission']['projects']['5'] = [9, 0, 0]
        self.leader._commit(state)
        self.transfer(1, (2, 1), (21, 63), 3, 10)
        result = self.transfer(1, (21, 63), (22, 7), 3, 11)
        self.assertEqual(struct.unpack('>BiIi', result[0x3e81]), (1, 0, 2002063, 456))
        self.original_page(self.send(1, warehouse.GET_REQ, b'\x15')[warehouse.GET_RSP])
        moved = self.member.state.social['warehouse']['families']
        _, row = next(iter(moved.values()))['71']
        self.original_page(self.send(1, warehouse.GET_REQ, b'\x16')[warehouse.GET_RSP],
                           container=22, occupied=[(7, row['guid'])])
        self.transfer(1, (22, 7), (2, 1), 3, 12)
        self.original_page(self.send(1, warehouse.GET_REQ, b'\x16')[warehouse.GET_RSP], container=22)
        self.assertEqual((self.member.state.items[1].guid, self.member.state.items[1].count), (1234567, 7))

    def test_incentive_stock_donation_sort_and_admin_discard(self):
        container = warehouse.INCENTIVE
        page = bytes([container])
        donor_slot = (2, 1)
        start, next_slot = (container, 23), (container, 22)
        mid = 0x3e80
        result = 0x3e81
        level = copy.deepcopy(self.leader.state)
        denied = self.send(1, warehouse.GET_REQ, page)[warehouse.GET_RSP]
        self.assertLess(struct.unpack_from('>i', denied)[0], 0)
        level.social['commission']['projects']['5'] = [1, 0, 0]
        self.leader._commit(level)
        self.original_page(self.send(1, warehouse.GET_REQ, page)[warehouse.GET_RSP], container=container)

        donated = self.transfer(1, donor_slot, start, 3, 2)
        self.assertEqual(struct.unpack('>BiIi', donated[result]), (1, 0, 2002063, 456))
        self.assertIn(0x3e82, donated)
        notice = donated.pop(warehouse.INCENTIVE_NOTICE)
        cpu = CPU(notice)
        self.assertEqual(cpu.run(0x3a365e0), (0, len(notice)))
        self.assertEqual((cpu.read(OUTPUT + 0x20, 1), cpu.read(OUTPUT + 0x21, 1),
                          cpu.read(OUTPUT + 0x22, 4), cpu.read(OUTPUT + 0x26, 4)), (26, 0, 2002063, 3))
        before = self.member.path.read_bytes()
        self.assertEqual(self.transfer(1, donor_slot, start, 3, 2), donated)
        self.assertEqual(self.member.path.read_bytes(), before)
        self.assertLess(struct.unpack_from('>i', self.transfer(1, start, donor_slot, 1, 3)[result], 1)[0], 0)
        self.assertLess(struct.unpack_from('>i', self.transfer(0, start, next_slot, 1, 4)[result], 1)[0], 0)
        self.assertLess(struct.unpack_from('>i', self.transfer(1, donor_slot, (container, 24), 1, 5)[result], 1)[0], 0)
        self.assertLess(struct.unpack_from('>i', self.transfer(1, (2, 0), next_slot, 1, 6)[result], 1)[0], 0)
        self.transfer(1, donor_slot, next_slot, 2, 7)

        sort = struct.pack('>BBIHHHIHHi', 5, container, 1, 23, 22, 3, 1, 22, 0, 591)
        self.assertLess(struct.unpack_from('>i', self.send(1, mid, sort, 7)[result], 1)[0], 0)
        before = self.leader.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertLess(struct.unpack_from('>i', self.send(0, mid, sort, 7)[result], 1)[0], 0)
        self.assertEqual(self.leader.path.read_bytes(), before)
        self.base.service.set_family_duty([self.member.actor], 2, 'b'*64)
        sorted_page = self.send(1, mid, sort, 7)
        self.assertEqual(struct.unpack('>BiIi', sorted_page[result]), (5, 0, 0, 591))
        store = self.member.state.social['warehouse']['families']
        _, row = next(iter(store.values()))['320']
        self.assertEqual(row['count'], 5)
        self.original_page(sorted_page[warehouse.GET_RSP], container=container, occupied=[(0, row['guid'])])
        self.assertEqual(self.send(1, mid, sort, 7), sorted_page)

        discard = struct.pack('>BBHii', 2, container, 0, 5, 592)
        self.base.service.set_family_duty([self.member.actor], 10, 'c'*64)
        self.assertLess(struct.unpack_from('>i', self.send(1, mid, discard, 9)[result], 1)[0], 0)
        removed = self.send(0, mid, discard, 9)
        self.assertEqual(struct.unpack('>BiIi', removed[result]), (2, 0, 2002063, 592))
        self.assertIn(warehouse.INCENTIVE_NOTICE, removed)
        self.original_page(removed[warehouse.GET_RSP], container=container)
        self.services[0].social.mall.store = PurchaseStore(self.leader.path, self.leader.actor, self.base.policies)
        self.original_page(self.send(0, warehouse.GET_REQ, page)[warehouse.GET_RSP], container=container)

    def test_incentive_full_bag_mail_retains_physical_item_through_retry_and_reload(self):
        now = int(self.leader.wall_clock())
        leader = copy.deepcopy(self.leader.state)
        leader.social['commission']['projects']['5'] = [1, 0, 0]
        leader.items = [NormalItem(2002063, 1000 + pos, 99, pos, flags=1) for pos in range(leader.bag_slots)]
        self.leader._commit(leader)
        member = copy.deepcopy(self.member.state)
        member.items[1] = NormalItem(2002063, 1234567, 7, 1, expire_time=now + 3600)
        self.member._commit(member)
        settings = struct.pack('>BBi', 0, warehouse.COMMISSION_ACTIVITY, 9)
        self.assertEqual(self.send(0, warehouse.SET_RATE_REQ, settings)[warehouse.SET_RATE_RSP], bytes(4) + settings)
        self.transfer(1, (2, 1), (warehouse.INCENTIVE, 23), 3, 10)
        actors, families = _world(self.base.root)
        family = families[self.leader.state.social['family_id']]
        draft = copy.deepcopy(self.leader.state)
        with patch('family_warehouse.secrets.randbelow', side_effect=[9, 8, 0, 7, 25]) as rolls:
            packets = warehouse.draw_activity_rewards(draft, actors, family, warehouse.COMMISSION_ACTIVITY, 3,
                                                       self.base.roles[0]['name'], now, self.base.policies)
        self.assertEqual([call.args[0] for call in rolls.call_args_list], [10, 10, 26, 10, 26])
        self.assertEqual([struct.unpack_from('>I', packet, 4)[0] for packet in packets],
                         [warehouse.GET_RSP, warehouse.INCENTIVE_NOTICE, mail.NEW_MAIL])
        guild = f"{family['id']:016x}"
        self.assertEqual(draft.social['warehouse']['families'][guild]['343'][1]['count'], 2)
        key, entry = next(iter(draft.social['gift_depot']['warehouse_mail'].items()))
        reward = warehouse.stored_item(entry[1])
        self.assertEqual((reward.template_id, reward.count, reward.expire_time), (2002063, 1, now + 3600))
        before = self.leader.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                self.leader._commit(draft)
        self.assertEqual(self.leader.path.read_bytes(), before)
        self.assertFalse(self.leader.state.social['gift_depot']['warehouse_mail'])
        self.leader._commit(draft)

        cold = PurchaseStore(self.leader.path, self.leader.actor, self.base.policies, wall_clock=self.leader.wall_clock)
        social = self.base.service
        social.mall.store = cold
        social.mall.snapshot_packets = lambda proposed: []
        mailbox = FamilyDrunkMail(SimpleNamespace(social=social), social.mall, social.role, social.emit)
        mail_id = int(key, 16)

        def ask(mid, body):
            raw = struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, cold.actor, mid) + body
            return mailbox.handle_request(mid, raw)

        self.assertIn(struct.pack('>Q', mail_id), ask(mail.LIST_REQ, bytes(20))[0])
        handle = struct.pack('>iQQ', 0, 0, mail_id)
        full = ask(mail.READ_REQ, handle)[0][8:]
        self.assertIn(item_wire(reward), full)
        decoded = CPU(full)
        decoded.reg.update(rdx=STREAM)
        self.assertEqual(decoded.run(0x3be7a00), (0, len(full)))
        self.assertEqual((decoded.read(OUTPUT + 8, 8), decoded.read(OUTPUT + 0x503, 1),
                          decoded.read(OUTPUT + 0x5ae, 4)), (mail_id, 1, reward.template_id))
        claim = handle + struct.pack('>i', 2)
        self.assertEqual(ask(mail.CLAIM_REQ, claim)[0], mail.claim_result(mail_id, -1))
        self.assertFalse(cold.state.social['gift_depot']['warehouse_mail'][key][3])
        room = copy.deepcopy(cold.state)
        room.items.pop()
        cold._commit(room)
        self.assertEqual(ask(mail.CLAIM_REQ, claim), [mail.claim_result(mail_id)])
        item = cold.state.items[-1]
        self.assertEqual(item_wire(item), item_wire(reward))
        self.assertNotIn(item_wire(reward), ask(mail.READ_REQ, handle)[0])
        saved = cold.path.read_bytes()
        self.assertEqual(ask(mail.CLAIM_REQ, claim), [mail.claim_result(mail_id)])
        self.assertEqual(cold.path.read_bytes(), saved)

    def test_incentive_rate_updates_and_version69_warehouse_migration(self):
        level = copy.deepcopy(self.leader.state)
        level.social['commission']['projects']['5'] = [1, 0, 0]
        level.items.append(NormalItem(2002063, 654321, 2, 2))
        self.leader._commit(level)
        self.transfer(0, (2, 2), (21, 0), 2, 3)
        legacy = json.loads(self.leader.path.read_bytes())
        legacy['version'] = 69
        del legacy['achievements']
        legacy['social']['warehouse']['auth'] = {'0': [2, 500]}
        del legacy['social']['warehouse']['reward_rates']
        self.leader.path.write_bytes(json.dumps(legacy).encode())
        before = self.leader.path.read_bytes()
        cold = PurchaseStore(self.leader.path, self.leader.actor, self.base.policies)
        self.assertEqual(cold.state.social['warehouse']['auth'], {'0': [2, 500]})
        self.assertEqual(cold.state.social['warehouse']['reward_rates'], {})
        self.assertEqual(self.leader.path.read_bytes(), before)
        self.services[0].social.mall.store = cold
        self.original_page(self.send(0, warehouse.GET_REQ, b'\x15')[warehouse.GET_RSP], occupied=[(0, 654321)])

        setting = struct.pack('>BBi', 0, 4, 7)
        packet = self.send(1, warehouse.SET_RATE_REQ, setting)[warehouse.SET_RATE_RSP]
        self.assertLess(struct.unpack_from('>i', packet)[0], 0)
        packet = self.send(0, warehouse.SET_RATE_REQ, setting)[warehouse.SET_RATE_RSP]
        cpu = CPU(packet)
        self.assertEqual(cpu.run(0x39db800), (0, len(packet)))
        self.assertEqual(cpu.read(OUTPUT + 6, 4), 7)
        reader = self.send(1, warehouse.GET_RATES_REQ, b'\0')[warehouse.GET_RATES_RSP]
        cpu = CPU(reader)
        self.assertEqual(cpu.run(0x39dbaa0), (0, len(reader)))
        self.assertEqual([cpu.read(OUTPUT + 5 + i * 8, 4) for i in range(11)], [0, 0, 0, 0, 7, 0, 0, 0, 0, 0, 0])
        self.assertEqual(PurchaseStore(cold.path, cold.actor, self.base.policies).state.social['warehouse']['reward_rates'], {'4': 7})

        removal = struct.pack('>BBi', 0, 4, 0)
        self.assertEqual(self.send(0, warehouse.SET_RATE_REQ, removal)[warehouse.SET_RATE_RSP], bytes(4) + removal)
        after = cold.path.read_bytes()
        self.assertEqual(self.send(0, warehouse.SET_RATE_REQ, setting)[warehouse.SET_RATE_RSP], packet)
        self.assertEqual(cold.path.read_bytes(), after)
        self.assertEqual(self.send(1, warehouse.GET_RATES_REQ, b'\0')[warehouse.GET_RATES_RSP], bytes(49))

        self.base.service.mall.store = cold
        self.base.service.set_family_duty([self.member.actor], 12, 'b'*64)
        before = cold.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes', side_effect=OSError('journal write failed')):
            self.assertLess(struct.unpack_from('>i', self.send(1, warehouse.SET_RATE_REQ, setting)[warehouse.SET_RATE_RSP])[0], 0)
        self.assertEqual(cold.path.read_bytes(), before)
        self.assertEqual(self.send(1, warehouse.SET_RATE_REQ, setting)[warehouse.SET_RATE_RSP], packet)
        self.assertEqual(cold.state.social['warehouse']['reward_rates'], {'4': 7})
        self.assertEqual(self.member.state.social['warehouse']['reward_rates'], {})
        reader = self.send(0, warehouse.GET_RATES_REQ, b'\0')[warehouse.GET_RATES_RSP]
        self.assertEqual(struct.unpack_from('>i', reader, 5 + 4*4)[0], 7)

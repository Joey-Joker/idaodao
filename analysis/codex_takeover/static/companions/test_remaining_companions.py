import copy
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory, gettempdir
import unittest
from unittest.mock import patch

TYPE362_ONLY = '--type362' in sys.argv
TYPE362_BLOCKED = []


def type362_audit(event, args):
    if event == 'import' and args[0].split('.')[-1] == 'current_listen_static':
        TYPE362_BLOCKED.append((event, args[0]))
        raise PermissionError('type362测试禁止原生oracle')
    if event not in {'open', 'os.listdir', 'os.scandir', 'os.remove', 'os.rmdir',
                     'os.mkdir', 'os.rename', 'os.replace', 'os.chmod', 'os.utime'}:
        return
    paths = args[:2] if event in {'os.rename', 'os.replace'} else args[:1]
    for value in paths:
        if not isinstance(value, (str, bytes, os.PathLike)):
            continue
        path = Path(os.fsdecode(value)).resolve()
        parts = {part.lower() for part in path.parts}
        prohibited = bool(parts & {'offline_sessions', 'backups', 'xversion'}) or path.suffix.lower() in {'.exe', '.dll'}
        prohibited |= path.name.lower() in {'player_speed_candidate.dat', 'skills_candidate.187.bin',
                                            'skills_bar_candidate.343.bin', 'client_text_nr2.bin'}
        writing = event not in {'open', 'os.listdir', 'os.scandir'}
        if event == 'open':
            writing = any(flag in (args[1] or '') for flag in 'wax+') or bool(
                args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
        if prohibited or (writing and not path.is_relative_to(TYPE362_TEMP_ROOT)):
            TYPE362_BLOCKED.append((event, str(path)))
            raise PermissionError('type362测试访问越界：' + str(path))


if TYPE362_ONLY:
    TYPE362_TEMP_ROOT = Path(gettempdir()).resolve()
    sys.addaudithook(type362_audit)

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from achievement_catalog import catalog as achievement_catalog
from achievement_progress import Conditions
import child_protocol as child
import partner_protocol as partner
import native_partner_catalog as catalog
import native_partner_growth as growth
import partner_gameplay
import partner_state
import child_adventures
from native_purchase_store import ItemPolicy, Offer, PurchaseStore
from native_items import NormalItem
from native_children import NativeChildren
from native_partners import NativePartners
from types import SimpleNamespace


ACTOR = 0x100000010001


def request(mid, body, seq=1, actor=ACTOR):
    return struct.pack('>IIQQI', 28 + len(body), mid, seq, actor, mid) + body


def result(packets, mid):
    packet = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == mid)
    return struct.unpack_from('>i', packet, 12)[0]


class RemainingCompanionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory(prefix='remaining_companions_')
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'companion.json'
        self.now = 1795130000
        self.role = dict(actor_id=ACTOR, level=120, career=5)
        self.events = []

    def adopt(self, service, name='小师妹', seq=1):
        raw = request(child.ADOPT_REQ, child._text(name) + child._text('师兄') + struct.pack('>3i', 3, 6, 9), seq)
        return service.handle_request(child.ADOPT_REQ, raw)

    def services(self):
        tids = [3330221, 3330210, 3330902, 3332036, 3330300, 3330601, 3330602, 3330603, 3330897, 1090146, 1090135, 3330906, 3330200]
        store = PurchaseStore(self.path, ACTOR, {tid: ItemPolicy('normal', 9999, allowed_flags=(0, 1)) for tid in tids},
                              initial_items=[NormalItem(tid, i + 1, 200, i, flags=1) for i, tid in enumerate(tids[:5])],
                              initial_wallets={'bound_points': 1000}, wall_clock=lambda: self.now, mono_clock=lambda: self.now)
        mall = SimpleNamespace(store=store, nonce='remaining', _restore=lambda: None, snapshot_packets=lambda: [])
        return store, NativeChildren(mall, self.role, lambda *a, **k: None), NativePartners(mall, self.role, lambda *a, **k: None)

    def send(self, service, mid, fmt, *values, seq=1):
        packets = service.handle_request(mid, request(mid, struct.pack(fmt, *values), seq))
        for packet in packets:
            self.assertEqual(int.from_bytes(packet[:4], 'big'), len(packet))
        return packets

    def call(self, service, mid, fmt, *values, seq=1):
        from test_partner_protocol import decode
        packets = self.send(service, mid, fmt, *values, seq=seq)
        for packet in packets:
            if 0x7f27 <= int.from_bytes(packet[4:8], 'big') <= 0x7f4b:
                _, status, consumed = decode(0x3b9d970, packet[8:])
                self.assertEqual((status, consumed), (0, len(packet) - 8), hex(mid))
        return packets

    def count(self, store, tid):
        return sum(item.count for item in store.state.items if item.template_id == tid)

    def test_old_skill_configuration_request_is_rejected_after_dedup_capacity(self):
        store, service, _ = self.services()
        self.adopt(service)
        old_request = request(child.SKILL_PAGE_NAME_REQ,
                              b'\x00' + child._text('旧配置'), 500)
        draft = copy.deepcopy(store.state)
        draft.children['skills']['pages'][0]['name'] = '当前配置'
        draft.children['skills']['request_ids'] = [
            hashlib.sha256(str(index).encode()).hexdigest() for index in range(4096)
        ]
        store._commit(draft)
        saved = self.path.read_bytes()

        replay, = service.handle_request(child.SKILL_PAGE_NAME_REQ, old_request)

        self.assertEqual(int.from_bytes(replay[4:8], 'big'), child.SKILL_PAGE_NAME_RSP)
        self.assertEqual(struct.unpack_from('>i', replay, 12)[0], -120008)
        self.assertEqual(store.state.children['skills']['pages'][0]['name'], '当前配置')
        self.assertEqual(self.path.read_bytes(), saved)

    def test_third_adoption_uses_points_when_certificate_is_expired(self):
        store, service, _ = self.services()
        self.adopt(service)
        self.adopt(service, '第二位', 2)
        draft = copy.deepcopy(store.state)
        expired = NormalItem(1090146, 900, 1, 20, flags=1, expire_time=self.now - 1)
        draft.items.append(expired)
        draft.wallets['bound_points'] = 8000
        store._commit(draft)

        packets = service.handle_request(child.ADOPT_REQ,
            request(child.ADOPT_REQ, child._text('第三位') + child._text('师兄') + struct.pack('>3i', 3, 6, 9), 3))

        self.assertEqual(result(packets, child.ADOPT_RSP), 0)
        self.assertIn(expired, store.state.items)
        self.assertEqual(store.state.wallets['bound_points'], 0)
        self.assertEqual(len(store.state.children['children']), 3)

    def test_expired_skill_material_does_not_abort_partial_upgrade(self):
        store, service, _ = self.services()
        store.policies[1083002] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = copy.deepcopy(store.state)
        draft.children['skills']['entries'] = [[10701, 0, 0]]
        draft.wallets['silver'] = 100000
        usable = NormalItem(1083002, 901, 1, 20)
        expired = NormalItem(1083002, 902, 1, 21, expire_time=self.now - 1)
        draft.items.extend((usable, expired))
        store._commit(draft)
        service.mall.money = lambda: b''

        with patch('native_children.randbelow', return_value=0):
            packets = service.handle_request(child.SKILL_UPGRADE_REQ,
                request(child.SKILL_UPGRADE_REQ, struct.pack('>2i', 10701, 2), 40))

        self.assertEqual(result(packets, child.SKILL_UPGRADE_RSP), 0)
        entry, = store.state.children['skills']['entries']
        self.assertEqual((entry[0], entry[1]), (10701, 1))
        self.assertNotIn(usable, store.state.items)
        self.assertIn(expired, store.state.items)
        self.assertEqual(store.state.wallets['silver'], 50000)

    def test_successful_breakthrough_updates_original_type366_conditions(self):
        from achievement_catalog import event_requirements
        from achievement_progress import Conditions

        store, _, service = self.services()
        base = catalog.partners()[1]
        advancement = catalog.advancement_rows()
        cost = int(advancement[(int(base['levelupcfg']), 5, 8)]['frag_cost'])
        progression = partner_state.new_partner()
        progression.update(adv_level=5, adv_progress=8)
        draft = copy.deepcopy(store.state)
        draft.partners['owned']['1'] = progression
        store._commit(draft)

        requirements = {row['dwAchvReqId']: row for row in event_requirements()[366]
                        if row['dwAchvReqId'] in (27061, 27062)}
        self.assertEqual((requirements[27061]['iAchvReqParam1'], requirements[27061]['iAchvReqParam2']), (5, 9))
        self.assertEqual((requirements[27062]['iAchvReqParam1'], requirements[27062]['iAchvReqParam2']), (6, 9))
        conditions = Conditions(store.state, self.role)
        self.assertEqual((conditions.value(requirements[27061]), conditions.value(requirements[27062])), (0, 0))

        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            rejected = self.call(service, partner.BREAK_REQ, '>iB', 1, 0)
        self.assertEqual(result(rejected, partner.BREAK_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(Conditions(store.state, self.role).value(requirements[27061]), 0)

        packets = self.call(service, partner.BREAK_REQ, '>iB', 1, 0)
        self.assertEqual(result(packets, partner.BREAK_RSP), 0)
        self.assertEqual((store.state.partners['owned']['1']['adv_level'],
                          store.state.partners['owned']['1']['adv_progress']), (5, 9))
        conditions = Conditions(store.state, self.role)
        self.assertEqual((conditions.value(requirements[27061]), conditions.value(requirements[27062])), (1, 0))

        saved = self.path.read_bytes()
        self.call(service, partner.BREAK_REQ, '>iB', 1, 0)
        self.assertEqual(self.path.read_bytes(), saved)
        cold = PurchaseStore(self.path, ACTOR, store.policies)
        conditions = Conditions(cold.state, self.role)
        self.assertEqual((conditions.value(requirements[27061]), conditions.value(requirements[27062])), (1, 0))

    def test_break_gift_replay_failure_reload_and_native_packets(self):
        store, _, service = self.services()
        service.unlock(1)
        self.assertTrue(store.state.partners['skills']['1'])
        self.assertEqual(result(self.call(service, partner.BREAK_REQ, '>iB', 1, 0), partner.BREAK_RSP), 0)
        self.assertEqual(store.state.partners['owned']['1']['adv_progress'], 1)
        self.assertEqual(self.count(store, 3330221), 164)
        saved = self.path.read_bytes()
        self.call(service, partner.BREAK_REQ, '>iB', 1, 0)
        self.assertEqual(self.path.read_bytes(), saved)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(result(self.call(service, partner.BREAK_REQ, '>iB', 1, 1, seq=2), partner.BREAK_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(result(self.call(service, partner.GIFT_REQ, '>4i', 1, 1, 3330902, 100), partner.GIFT_RSP), 0)
        self.assertEqual(store.state.partners['owned']['1']['friendly'], 400)
        self.assertEqual(self.count(store, 3330902), 100)
        saved = self.path.read_bytes()
        self.call(service, partner.GIFT_REQ, '>4i', 1, 1, 3330902, 100)
        self.assertEqual(self.path.read_bytes(), saved)
        reloaded, _, restored = self.services()
        self.assertEqual(reloaded.state.partners, store.state.partners)
        self.assertIsNotNone(restored.initial())
        self.assertEqual(result(self.call(service, partner.GIFT_REQ, '>6i', 1, 2, 3330902, 1, 3330902, 1, seq=3), partner.GIFT_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_partner_gift_stops_consuming_when_favor_reaches_cap(self):
        store, _, service = self.services()
        service.unlock(1)
        cap = max(int(row['stage_down']) for (group, _), row in catalog.favor_stages().items()
                  if group == int(catalog.partners()[1]['favor_set_id']))
        draft = copy.deepcopy(store.state)
        draft.partners['owned']['1']['friendly'] = cap - 1
        extra_gift = NormalItem(3330906, 1001, 10, 30)
        draft.items.append(extra_gift)
        store._commit(draft)
        before = self.count(store, 3330902)

        packets = self.call(service, partner.GIFT_REQ, '>6i', 1, 2, 3330902, 100, 3330906, 10)

        self.assertEqual(result(packets, partner.GIFT_RSP), 0)
        self.assertEqual(store.state.partners['owned']['1']['friendly'], cap)
        self.assertEqual(self.count(store, 3330902), before - 1)
        self.assertIn(extra_gift, store.state.items)
        saved = self.path.read_bytes()

        self.call(service, partner.GIFT_REQ, '>6i', 1, 2, 3330902, 100, 3330906, 10)
        self.assertEqual(self.path.read_bytes(), saved)
        reloaded, _, restored = self.services()
        self.call(restored, partner.GIFT_REQ, '>6i', 1, 2, 3330902, 100, 3330906, 10)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(reloaded.state.partners['owned']['1']['friendly'], cap)
        self.assertEqual(self.count(reloaded, 3330902), before - 1)
        self.assertIn(extra_gift, reloaded.state.items)

    def test_expired_child_gift_is_rejected_without_consuming_it(self):
        store, service, _ = self.services()
        self.adopt(service)
        store.policies[1090113] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = copy.deepcopy(store.state)
        expired = NormalItem(1090113, 999, 1, 5, expire_time=self.now - 1)
        draft.items.append(expired)
        store._commit(draft)
        saved = self.path.read_bytes()

        packets = service.handle_request(child.RAISE_REQ,
            request(child.RAISE_REQ, struct.pack('>3i', 1, 2, expired.position), seq=80))

        self.assertEqual(result(packets, child.RAISE_RSP), -120008)
        self.assertEqual(store.state.items[-1], expired)
        self.assertEqual(store.state.children['children'][0]['powers'][10][0], 0)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_expired_partner_gift_is_rejected_without_consuming_it(self):
        from dataclasses import replace

        store, _, service = self.services()
        service.unlock(1)
        draft = copy.deepcopy(store.state)
        index = next(i for i, item in enumerate(draft.items) if item.template_id == 3330902)
        expired = replace(draft.items[index], expire_time=self.now - 1)
        draft.items[index] = expired
        store._commit(draft)
        friendly = store.state.partners['owned']['1']['friendly']
        saved = self.path.read_bytes()

        packets = self.call(service, partner.GIFT_REQ, '>4i', 1, 1, 3330902, 1)

        self.assertEqual(result(packets, partner.GIFT_RSP), -120008)
        self.assertIn(expired, store.state.items)
        self.assertEqual(store.state.partners['owned']['1']['friendly'], friendly)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_partner_gift_request_replay_survives_session_reload(self):
        store, _, service = self.services()
        service.unlock(1)
        raw = request(partner.GIFT_REQ, struct.pack('>4i', 1, 1, 3330902, 1), 240)

        first = service.handle_request(partner.GIFT_REQ, raw)
        self.assertEqual(result(first, partner.GIFT_RSP), 0)
        saved = self.path.read_bytes()
        friendly = store.state.partners['owned']['1']['friendly']
        gifts = self.count(store, 3330902)

        reloaded = PurchaseStore(self.path, ACTOR, store.policies)
        mall = SimpleNamespace(store=reloaded, nonce='next-session', _restore=lambda: None,
                               snapshot_packets=lambda: [])
        restored = NativePartners(mall, self.role, lambda *a, **kw: None)
        replay = restored.handle_request(partner.GIFT_REQ, raw)

        self.assertEqual(result(replay, partner.GIFT_RSP), 0)
        self.assertEqual(reloaded.state.partners['owned']['1']['friendly'], friendly)
        self.assertEqual(self.count(reloaded, 3330902), gifts)
        self.assertEqual(self.path.read_bytes(), saved)

        next_request = request(partner.GIFT_REQ, struct.pack('>4i', 1, 1, 3330902, 1), 241)
        fresh = restored.handle_request(partner.GIFT_REQ, next_request)
        self.assertEqual(result(fresh, partner.GIFT_RSP), 0)
        self.assertGreater(reloaded.state.partners['owned']['1']['friendly'], friendly)
        self.assertEqual(self.count(reloaded, 3330902), gifts - 1)

    def test_partner_formation_request_replay_survives_session_reload(self):
        store, _, service = self.services()
        draft = copy.deepcopy(store.state)
        for partner_id in (1, 2):
            draft.partners['owned'][str(partner_id)] = partner_state.new_partner()
            draft.partners['skills'][str(partner_id)] = list(
                map(int, catalog.partners()[partner_id]['skills'].split(';')))
        store._commit(draft)
        original = request(partner.FORMATION_REQ, struct.pack('>7i', 1, 0, 0, 0, 0, 0, 0), 250)
        replacement = request(partner.FORMATION_REQ, struct.pack('>7i', 2, 0, 0, 0, 0, 0, 0), 251)

        self.assertEqual(result(service.handle_request(partner.FORMATION_REQ, original),
                                partner.FORMATION_RSP), 0)
        self.assertEqual(result(service.handle_request(partner.FORMATION_REQ, replacement),
                                partner.FORMATION_RSP), 0)
        saved = self.path.read_bytes()
        reloaded = PurchaseStore(self.path, ACTOR, store.policies)
        mall = SimpleNamespace(store=reloaded, nonce='formation-reconnect', _restore=lambda: None,
                               snapshot_packets=lambda: [])
        restored = NativePartners(mall, self.role, lambda *a, **kw: None)

        replay = restored.handle_request(partner.FORMATION_REQ, original)

        self.assertEqual(result(replay, partner.FORMATION_RSP), 0)
        self.assertEqual(reloaded.state.partners['battle_array'], [2, 0, 0, 0, 0, 0, 0])
        self.assertEqual(self.path.read_bytes(), saved)
        fresh = request(partner.FORMATION_REQ, struct.pack('>7i', 1, 0, 0, 0, 0, 0, 0), 252)
        self.assertEqual(result(restored.handle_request(partner.FORMATION_REQ, fresh),
                                partner.FORMATION_RSP), 0)
        self.assertEqual(reloaded.state.partners['battle_array'], [1, 0, 0, 0, 0, 0, 0])

    def test_partner_infight_request_replay_survives_session_reload(self):
        store, _, service = self.services()
        draft = copy.deepcopy(store.state)
        for partner_id in (1, 2):
            draft.partners['owned'][str(partner_id)] = partner_state.new_partner()
            draft.partners['skills'][str(partner_id)] = list(
                map(int, catalog.partners()[partner_id]['skills'].split(';')))
        store._commit(draft)
        original = request(partner.INFIGHT_REQ, struct.pack('>i', 1), 260)
        replacement = request(partner.INFIGHT_REQ, struct.pack('>i', 2), 261)

        self.assertEqual(result(service.handle_request(partner.INFIGHT_REQ, original),
                                partner.INFIGHT_RSP), 0)
        self.assertEqual(result(service.handle_request(partner.INFIGHT_REQ, replacement),
                                partner.INFIGHT_RSP), 0)
        saved = self.path.read_bytes()
        reloaded = PurchaseStore(self.path, ACTOR, store.policies)
        mall = SimpleNamespace(store=reloaded, nonce='infight-reconnect', _restore=lambda: None,
                               snapshot_packets=lambda: [])
        restored = NativePartners(mall, self.role, lambda *a, **kw: None)

        replay = restored.handle_request(partner.INFIGHT_REQ, original)

        self.assertEqual(result(replay, partner.INFIGHT_RSP), 0)
        self.assertEqual(reloaded.state.partners['infight'], 2)
        self.assertEqual(restored.deployment_version, 0)
        self.assertEqual(self.path.read_bytes(), saved)
        fresh = request(partner.INFIGHT_REQ, struct.pack('>i', 1), 262)
        self.assertEqual(result(restored.handle_request(partner.INFIGHT_REQ, fresh),
                                partner.INFIGHT_RSP), 0)
        self.assertEqual(reloaded.state.partners['infight'], 1)
        self.assertEqual(restored.deployment_version, 1)

    def test_weekly_child_gift_limit_refreshes_at_utc8_monday(self):
        store, service, _ = self.services()
        self.adopt(service)
        store.policies[1090113] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = copy.deepcopy(store.state)
        draft.items.extend(NormalItem(1090113, 1000 + i, 1, 10 + i) for i in range(6))
        store._commit(draft)
        monday = 1794758400  # 2026-11-16 00:00 UTC+8
        self.now = monday + 7 * 86400 - 1

        for i in range(5):
            packets = service.handle_request(child.RAISE_REQ,
                request(child.RAISE_REQ, struct.pack('>3i', 1, 2, 10 + i), seq=90 + i))
            self.assertEqual(result(packets, child.RAISE_RSP), 0)

        self.now += 1
        packets = service.handle_request(child.RAISE_REQ,
            request(child.RAISE_REQ, struct.pack('>3i', 1, 2, 15), seq=95))

        self.assertEqual(result(packets, child.RAISE_RSP), 0)
        self.assertEqual(store.state.children['children'][0]['limits'], [[self.now, 1, 4]])

    def test_equipment_forge_wear_remove_resolve_and_id_never_reused(self):
        store, _, service = self.services()
        service.unlock(1)
        self.assertEqual(result(self.call(service, partner.FORGE_REQ, '>BiiB', 0, 111, 2, 0), partner.FORGE_RSP), 0)
        self.assertEqual(len(store.state.partners['equipment']), 2)
        first = store.state.partners['equipment'][0]
        self.assertEqual(self.count(store, 3332036), 180)
        self.call(service, partner.WEAR_REQ, '>3i', 1, 0, first['id'])
        self.assertEqual(service._record(1, store.state.partners['owned']['1'])['equip'][0], first['id'])
        packets = self.call(service, partner.WEAR_REQ, '>3i', 1, 0, first['id'], seq=9)
        self.assertEqual(result(packets, partner.WEAR_RSP), 0)
        wear, = (packet for packet in packets if int.from_bytes(packet[4:8], 'big') == partner.WEAR_RSP)
        self.assertEqual(struct.unpack('>i', wear[-4:]), (0,))
        self.call(service, partner.EQUIP_LIST_REQ, '>i', 0)
        saved = self.path.read_bytes()
        self.assertEqual(result(self.call(service, partner.RESOLVE_EQUIP_REQ, '>2i', 1, first['id']), partner.RESOLVE_EQUIP_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        removed = self.call(service, partner.WEAR_REQ, '>3i', 1, 0, 0, seq=2)
        wear, = (packet for packet in removed if int.from_bytes(packet[4:8], 'big') == partner.WEAR_RSP)
        self.assertEqual(struct.unpack('>i', wear[-4:]), (first['id'],))
        saved = self.path.read_bytes()
        self.call(service, partner.WEAR_REQ, '>3i', 1, 0, first['id'], seq=9)
        self.assertEqual(service._record(1, store.state.partners['owned']['1'])['equip'][0], 0)
        self.assertEqual(self.path.read_bytes(), saved)
        self.call(service, partner.WEAR_REQ, '>3i', 1, 0, first['id'], seq=10)
        saved = self.path.read_bytes()
        replay = self.call(service, partner.WEAR_REQ, '>3i', 1, 0, 0, seq=2)
        wear, = (packet for packet in replay if int.from_bytes(packet[4:8], 'big') == partner.WEAR_RSP)
        self.assertEqual(struct.unpack('>i', wear[-4:]), (0,))
        self.assertEqual(service._record(1, store.state.partners['owned']['1'])['equip'][0], first['id'])
        self.assertEqual(self.path.read_bytes(), saved)
        self.call(service, partner.WEAR_REQ, '>3i', 1, 0, 0, seq=11)
        self.assertEqual(result(self.call(service, partner.RESOLVE_EQUIP_REQ, '>3i', 2, 1, 2, seq=2), partner.RESOLVE_EQUIP_RSP), 0)
        self.assertEqual(store.state.partners['equipment'], [])
        self.call(service, partner.FORGE_REQ, '>BiiB', 0, 111, 1, 0, seq=3)
        self.assertEqual(store.state.partners['equipment'][0]['id'], 3)

    def test_forge_replay_preserves_created_equipment_after_it_is_resolved(self):
        store, _, service = self.services()
        raw = request(partner.FORGE_REQ, struct.pack('>BiiB', 0, 111, 1, 0), 36)
        with patch('partner_gameplay.randbelow', return_value=0):
            first = service.handle_request(partner.FORGE_REQ, raw)
        original_reply = next(packet for packet in first
                              if int.from_bytes(packet[4:8], 'big') == partner.FORGE_RSP)
        equipment, = store.state.partners['equipment']
        self.assertEqual(result(first, partner.FORGE_RSP), 0)

        resolve = request(partner.RESOLVE_EQUIP_REQ,
                          struct.pack('>2i', 1, equipment['id']), 37)
        self.assertEqual(result(service.handle_request(partner.RESOLVE_EQUIP_REQ, resolve),
                                partner.RESOLVE_EQUIP_RSP), 0)
        self.assertEqual(store.state.partners['equipment'], [])
        save_before = self.path.read_bytes()
        reloaded = PurchaseStore(self.path, ACTOR, store.policies)
        restored = NativePartners(
            SimpleNamespace(store=reloaded, nonce='forge-reconnect',
                            _restore=lambda: None, snapshot_packets=lambda: []),
            self.role, lambda *a, **kw: None)

        replay = restored.handle_request(partner.FORGE_REQ, raw)
        replay_reply = next(packet for packet in replay
                            if int.from_bytes(packet[4:8], 'big') == partner.FORGE_RSP)

        self.assertEqual(replay_reply, original_reply)
        self.assertEqual(reloaded.state.partners['equipment'], [])
        self.assertEqual(self.path.read_bytes(), save_before)

    def test_type362_forge_receipts_restore_after_resolve_cold_reload_and_replay(self):
        store, _, service = self.services()
        originals = []
        for seq, draws, quality, count in ((360, [70, 0, 70, 0], 'PEQ_ZI', 2),
                                           (361, [97, 0], 'PEQ_CHENG', 1)):
            raw = request(partner.FORGE_REQ, struct.pack('>BiiB', 0, 111, count, 0), seq)
            with patch('partner_gameplay.randbelow', side_effect=draws):
                packets = service.handle_request(partner.FORGE_REQ, raw)
            self.assertEqual(result(packets, partner.FORGE_RSP), 0)
            receipt = store.state.partners['operations'][hashlib.sha256(raw).hexdigest()]
            self.assertEqual(receipt['action'], 'forge')
            self.assertEqual([catalog.equipment()[tid]['eQuality']
                              for tid in receipt['result']['equipment_templates']], [quality] * count)
            originals.append((raw, next(packet for packet in packets
                                       if int.from_bytes(packet[4:8], 'big') == partner.FORGE_RSP)))
        self.assertEqual(tuple(store.state.achievements['counters'][str(rid)]
                               for rid in (27001, 27002)), (2, 1))
        ids = [item['id'] for item in store.state.partners['equipment']]
        self.assertEqual(result(self.send(service, partner.RESOLVE_EQUIP_REQ, '>4i', 3, *ids, seq=362),
                                partner.RESOLVE_EQUIP_RSP), 0)
        draft = copy.deepcopy(store.state)
        for rid in ('27001', '27002'):
            draft.achievements['counters'].pop(rid)
        store._commit(draft)

        cold, _, restored = self.services()
        self.assertEqual(cold.state.partners['equipment'], [])
        requirements = achievement_catalog()['requirements']
        conditions = Conditions(cold.state, self.role)
        self.assertEqual(tuple(conditions.value(requirements[str(rid)])
                               for rid in (27001, 27002)), (2, 1))
        saved = self.path.read_bytes()
        for raw, original in originals:
            replay = restored.handle_request(partner.FORGE_REQ, raw)
            self.assertEqual(result(replay, partner.FORGE_RSP), 0)
            self.assertEqual(next(packet for packet in replay
                                  if int.from_bytes(packet[4:8], 'big') == partner.FORGE_RSP), original)
        self.assertEqual(cold.state.partners, store.state.partners)
        self.assertEqual(self.path.read_bytes(), saved)
        conditions = Conditions(cold.state, self.role)
        self.assertEqual(tuple(conditions.value(requirements[str(rid)])
                               for rid in (27001, 27002)), (2, 1))

    def test_type362_forge_history_keeps_higher_saved_counters(self):
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', side_effect=[70, 0, 97, 0]):
            packets = self.send(service, partner.FORGE_REQ, '>BiiB', 0, 111, 2, 0)
        self.assertEqual(result(packets, partner.FORGE_RSP), 0)
        draft = copy.deepcopy(store.state)
        draft.achievements['counters'].update({'27001': 7, '27002': 9})
        store._commit(draft)

        cold, _, _ = self.services()
        conditions = Conditions(cold.state, self.role)
        requirements = achievement_catalog()['requirements']
        self.assertEqual(tuple(conditions.value(requirements[str(rid)])
                               for rid in (27001, 27002)), (7, 9))

    def test_type362_blue_forge_does_not_count_as_purple_or_gold(self):
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', return_value=0):
            packets = self.send(service, partner.FORGE_REQ, '>BiiB', 0, 111, 2, 0)
        self.assertEqual(result(packets, partner.FORGE_RSP), 0)
        receipt, = store.state.partners['operations'].values()
        self.assertEqual([catalog.equipment()[tid]['eQuality']
                          for tid in receipt['result']['equipment_templates']], ['PEQ_LAN', 'PEQ_LAN'])

        cold, _, _ = self.services()
        conditions = Conditions(cold.state, self.role)
        requirements = achievement_catalog()['requirements']
        self.assertEqual(tuple(conditions.value(requirements[str(rid)])
                               for rid in (27001, 27002)), (0, 0))

    def test_type362_legacy_forge_without_templates_does_not_infer_quality(self):
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', side_effect=[70, 0, 97, 0]):
            packets = self.send(service, partner.FORGE_REQ, '>BiiB', 0, 111, 2, 0)
        self.assertEqual(result(packets, partner.FORGE_RSP), 0)
        draft = copy.deepcopy(store.state)
        receipt, = draft.partners['operations'].values()
        del receipt['result']['equipment_templates']
        for rid in ('27001', '27002'):
            draft.achievements['counters'].pop(rid)
        store._commit(draft)
        requirements = achievement_catalog()['requirements']

        for resolved in (False, True):
            if resolved:
                ids = [item['id'] for item in store.state.partners['equipment']]
                self.assertEqual(result(self.send(service, partner.RESOLVE_EQUIP_REQ, '>3i', 2, *ids),
                                        partner.RESOLVE_EQUIP_RSP), 0)
            with self.subTest(resolved=resolved):
                cold, _, _ = self.services()
                conditions = Conditions(cold.state, self.role)
                self.assertEqual(tuple(conditions.value(requirements[str(rid)])
                                       for rid in (27001, 27002)), (0, 0))

    def test_type362_legacy_forge_requires_nonempty_equipment_ids(self):
        _, _, service = self.services()
        with patch('partner_gameplay.randbelow', side_effect=[70, 0]):
            packets = self.send(service, partner.FORGE_REQ, '>BiiB', 0, 111, 1, 0)
        self.assertEqual(result(packets, partner.FORGE_RSP), 0)
        document = json.loads(self.path.read_bytes())
        (token, receipt), = document['partners']['operations'].items()
        for legacy_result in ({}, {'equipment_ids': []}):
            with self.subTest(legacy_result=legacy_result):
                receipt['result'] = legacy_result
                self.path.write_text(json.dumps(document), encoding='utf8')
                with self.assertRaisesRegex(ValueError, f'forge receipt {token} equipment_ids'):
                    self.services()

    def test_type362_corrupt_forge_receipts_are_rejected_on_cold_load(self):
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', side_effect=[70, 0]):
            packets = self.send(service, partner.FORGE_REQ, '>BiiB', 0, 111, 1, 0)
        self.assertEqual(result(packets, partner.FORGE_RSP), 0)
        saved = self.path.read_bytes()
        document = json.loads(saved)
        token, receipt = next(iter(document['partners']['operations'].items()))
        equipment_id, = receipt['result']['equipment_ids']
        template_id, = receipt['result']['equipment_templates']
        blue_template = next(tid for tid, row in catalog.equipment().items()
                             if row['eQuality'] == 'PEQ_LAN' and tid != template_id)
        duplicate_token = 'f' * 64
        corruptions = (
            lambda row: row['result'].update(equipment_ids=[]),
            lambda row: row['result'].update(equipment_templates=[2**32 - 1]),
            lambda row: row['result'].update(equipment_templates=[blue_template]),
            lambda row: None,
        )
        for index, corrupt in enumerate(corruptions):
            with self.subTest(corruption=index):
                malformed = copy.deepcopy(document)
                target = malformed['partners']['operations'][token]
                corrupt(target)
                if index == len(corruptions) - 1:
                    malformed['partners']['operations'][duplicate_token] = copy.deepcopy(receipt)
                self.path.write_text(json.dumps(malformed), encoding='utf8')
                with self.assertRaisesRegex(ValueError, 'invalid partner operation forge result'):
                    PurchaseStore(self.path, ACTOR, store.policies,
                                  wall_clock=lambda: self.now, mono_clock=lambda: self.now)
        self.path.write_bytes(saved)
        loaded = PurchaseStore(self.path, ACTOR, store.policies,
                               wall_clock=lambda: self.now, mono_clock=lambda: self.now)
        conditions = Conditions(loaded.state, self.role)
        self.assertEqual(conditions.value(achievement_catalog()['requirements']['27001']), 1)

    def test_type362_non_forge_receipt_with_templates_does_not_count(self):
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', side_effect=[70, 0, 97, 0]):
            packets = self.send(service, partner.FORGE_REQ, '>BiiB', 0, 111, 2, 0)
        self.assertEqual(result(packets, partner.FORGE_RSP), 0)
        ids = [item['id'] for item in store.state.partners['equipment']]
        self.assertEqual(result(self.send(service, partner.RESOLVE_EQUIP_REQ, '>3i', 2, *ids),
                                partner.RESOLVE_EQUIP_RSP), 0)
        draft = copy.deepcopy(store.state)
        forge_token, = (token for token, receipt in draft.partners['operations'].items()
                        if receipt['action'] == 'forge')
        templates = draft.partners['operations'].pop(forge_token)['result']['equipment_templates']
        receipt, = draft.partners['operations'].values()
        self.assertEqual(receipt['action'], 'resolve_equipment')
        receipt['result']['equipment_templates'] = templates
        for rid in ('27001', '27002'):
            draft.achievements['counters'].pop(rid)
        store._commit(draft)

        cold, _, _ = self.services()
        conditions = Conditions(cold.state, self.role)
        requirements = achievement_catalog()['requirements']
        self.assertEqual(tuple(conditions.value(requirements[str(rid)])
                               for rid in (27001, 27002)), (0, 0))

    def test_type362_forge_failure_retries_same_token_after_cold_reload(self):
        store, _, service = self.services()
        store._commit(copy.deepcopy(store.state))
        before = copy.deepcopy(store.state)
        saved = self.path.read_bytes()
        raw = request(partner.FORGE_REQ, struct.pack('>BiiB', 0, 111, 2, 0), 363)
        token = hashlib.sha256(raw).hexdigest()
        with patch('partner_gameplay.randbelow', side_effect=[70, 0, 97, 0]), patch(
                'native_inventory_store.atomic_replace', side_effect=OSError('forge disk full')):
            failed = service.handle_request(partner.FORGE_REQ, raw)
        self.assertEqual(result(failed, partner.FORGE_RSP), -120008)
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertNotIn(token, store.state.partners['operations'])

        cold, _, restored = self.services()
        self.assertEqual(cold.state, before)
        with patch('partner_gameplay.randbelow', side_effect=[70, 0, 97, 0]):
            retried = restored.handle_request(partner.FORGE_REQ, raw)
        self.assertEqual(result(retried, partner.FORGE_RSP), 0)
        receipt, = cold.state.partners['operations'].values()
        self.assertEqual(receipt['action'], 'forge')
        self.assertEqual(receipt['result']['equipment_ids'], [1, 2])
        self.assertEqual([catalog.equipment()[tid]['eQuality']
                          for tid in receipt['result']['equipment_templates']], ['PEQ_ZI', 'PEQ_CHENG'])
        self.assertEqual(tuple(cold.state.achievements['counters'][rid] for rid in ('27001', '27002')), (1, 1))
        committed = copy.deepcopy(cold.state)
        saved = self.path.read_bytes()
        with patch('partner_gameplay.apply', side_effect=AssertionError('重放不得再次制造')):
            replay = restored.handle_request(partner.FORGE_REQ, raw)
        self.assertEqual(result(replay, partner.FORGE_RSP), 0)
        self.assertEqual(cold.state, committed)
        self.assertEqual(self.path.read_bytes(), saved)
        again, _, _ = self.services()
        self.assertEqual(again.state.partners, committed.partners)
        self.assertEqual(again.state.achievements, committed.achievements)
        self.assertEqual(self.count(again, 3332036), self.count(cold, 3332036))

    def test_type362_same_template_distinct_tokens_count_distinct_outputs(self):
        store, _, service = self.services()
        requirements = achievement_catalog()['requirements']
        for count, seq in enumerate((364, 365), 1):
            raw = request(partner.FORGE_REQ, struct.pack('>BiiB', 0, 111, 1, 0), seq)
            with patch('partner_gameplay.randbelow', side_effect=[70, 0]):
                packets = service.handle_request(partner.FORGE_REQ, raw)
            self.assertEqual(result(packets, partner.FORGE_RSP), 0)
            saved = self.path.read_bytes()
            with patch('partner_gameplay.apply', side_effect=AssertionError('重复token不得新增产出')):
                replay = service.handle_request(partner.FORGE_REQ, raw)
            self.assertEqual(result(replay, partner.FORGE_RSP), 0)
            self.assertEqual(self.path.read_bytes(), saved)
            self.assertEqual(tuple(Conditions(store.state, self.role).value(requirements[rid])
                                   for rid in ('27001', '27002')), (count, 0))
        receipts = list(store.state.partners['operations'].values())
        self.assertEqual(receipts[0]['result']['equipment_templates'], receipts[1]['result']['equipment_templates'])
        self.assertEqual([row['result']['equipment_ids'] for row in receipts], [[1], [2]])
        draft = copy.deepcopy(store.state)
        draft.achievements['counters'].pop('27001')
        store._commit(draft)
        cold, _, _ = self.services()
        self.assertEqual(tuple(Conditions(cold.state, self.role).value(requirements[rid])
                               for rid in ('27001', '27002')), (2, 0))

    def test_type362_receipt_template_quality_overrides_equipment_quality_field(self):
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', return_value=0):
            packets = self.send(service, partner.FORGE_REQ, '>BiiB', 0, 111, 1, 0, seq=366)
        self.assertEqual(result(packets, partner.FORGE_RSP), 0)
        draft = copy.deepcopy(store.state)
        equipment, = draft.partners['equipment']
        self.assertEqual(catalog.equipment()[equipment['template_id']]['eQuality'], 'PEQ_LAN')
        equipment['quality'] = 3
        store._commit(draft)
        cold, _, _ = self.services()
        requirements = achievement_catalog()['requirements']
        self.assertEqual(tuple(Conditions(cold.state, self.role).value(requirements[rid])
                               for rid in ('27001', '27002')), (0, 0))

    def test_type362_obtaining_purple_and_gold_items_does_not_count_as_forge(self):
        store, _, service = self.services()
        rows = [next(row for row in catalog.equipment().values()
                     if row['eQuality'] == quality and int(row.get('nItemId', '0')))
                for quality in ('PEQ_ZI', 'PEQ_CHENG')]
        draft = copy.deepcopy(store.state)
        for row in rows:
            tid = int(row['nItemId'])
            store.policies[tid] = ItemPolicy('normal', 1, allowed_flags=(0, 1))
            store._deliver(draft, Offer('type362.obtain.fixture', tid, 1, 'points', 0, 1), 1)
        store._commit(draft)
        requests = []
        for seq, row in enumerate(rows, 367):
            tid = int(row['nItemId'])
            source = next(item for item in store.state.items if item.template_id == tid)
            raw = request(0x3e80, struct.pack('>BBHBIHHHi', 3, 2, source.position, 0, 0, 1, 0, 0, 123), seq)
            packets = service.handle_request(0x3e80, raw)
            reply = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x3e81)
            self.assertEqual(struct.unpack_from('>i', reply, 13)[0], 0)
            receipt = store.state.partners['operations'][hashlib.sha256(raw).hexdigest()]
            self.assertEqual(receipt['action'], 'equipment_import')
            self.assertEqual(receipt['result']['template_id'], tid)
            requests.append(raw)
        self.assertEqual([item['template_id'] for item in store.state.partners['equipment']],
                         [int(row['nId']) for row in rows])
        self.assertTrue(all(row['action'] == 'equipment_import' for row in store.state.partners['operations'].values()))
        cold = PurchaseStore(self.path, ACTOR, store.policies)
        restored = NativePartners(SimpleNamespace(store=cold, _restore=lambda: None, snapshot_packets=lambda: []),
                                  self.role, lambda *args, **kwargs: None)
        saved = self.path.read_bytes()
        for raw in requests:
            restored.handle_request(0x3e80, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(cold.state.partners, store.state.partners)
        requirements = achievement_catalog()['requirements']
        self.assertEqual(tuple(cold.state.achievements.get('counters', {}).get(rid, 0)
                               for rid in ('27001', '27002')), (0, 0))
        self.assertEqual(tuple(Conditions(cold.state, self.role).value(requirements[rid])
                               for rid in ('27001', '27002')), (0, 0))

    def test_type362_gold_forge_extract_import_retry_keeps_one_success(self):
        store, _, service = self.services()
        draft = copy.deepcopy(store.state)
        for tid, count in ((3332173, 1), (3332169, 40), (3332159, 0)):
            store.policies[tid] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
            if count:
                store._deliver(draft, Offer('type362.forge.fixture', tid, count, 'points', 0, 1), 1)
        store._commit(draft)
        forge = request(partner.FORGE_REQ, struct.pack('>BiiB', 1, 20101, 1, 0), 369)
        self.assertEqual(result(service.handle_request(partner.FORGE_REQ, forge), partner.FORGE_RSP), 0)
        forged, = store.state.partners['equipment']
        self.assertEqual((forged['template_id'], forged['quality']), (20101, 3))
        self.assertEqual(store.state.achievements['counters']['27002'], 1)
        extract = request(partner.EXTRACT_REQ, struct.pack('>2i', 1, forged['id']), 370)
        self.assertEqual(result(service.handle_request(partner.EXTRACT_REQ, extract), partner.EXTRACT_RSP), 0)
        self.assertEqual(store.state.partners['equipment'], [])
        source = next(item for item in store.state.items if item.template_id == 3332159)
        imported = request(0x3e80, struct.pack('>BBHBIHHHi', 3, 2, source.position, 0, 0, 1, 0, 0, 123), 371)
        before = copy.deepcopy(store.state)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('import disk full')):
            failed = service.handle_request(0x3e80, imported)
        reply = next(packet for packet in failed if int.from_bytes(packet[4:8], 'big') == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', reply, 13)[0], -120008)
        self.assertEqual(store.state, before)
        self.assertEqual(self.path.read_bytes(), saved)
        cold = PurchaseStore(self.path, ACTOR, store.policies)
        restored = NativePartners(SimpleNamespace(store=cold, _restore=lambda: None, snapshot_packets=lambda: []),
                                  self.role, lambda *args, **kwargs: None)
        success = restored.handle_request(0x3e80, imported)
        reply = next(packet for packet in success if int.from_bytes(packet[4:8], 'big') == 0x3e81)
        self.assertEqual(struct.unpack_from('>i', reply, 13)[0], 0)
        equipment, = cold.state.partners['equipment']
        self.assertEqual((equipment['template_id'], equipment['quality']), (20101, 3))
        self.assertGreater(equipment['id'], forged['id'])
        self.assertEqual(self.count(cold, 3332159), 0)
        forge_receipt = cold.state.partners['operations'][hashlib.sha256(forge).hexdigest()]
        self.assertEqual(forge_receipt, dict(action='forge', partner_id=0,
            result=dict(equipment_ids=[forged['id']], equipment_templates=[20101])))
        import_receipt = cold.state.partners['operations'][hashlib.sha256(imported).hexdigest()]
        self.assertEqual(import_receipt, dict(action='equipment_import', partner_id=0,
            result=dict(template_id=3332159, equipment_ids=[equipment['id']])))
        saved = self.path.read_bytes()
        restored.handle_request(0x3e80, imported)
        restored.handle_request(partner.FORGE_REQ, forge)
        self.assertEqual(self.path.read_bytes(), saved)
        again = PurchaseStore(self.path, ACTOR, store.policies)
        self.assertEqual(tuple(again.state.achievements['counters'].get(rid, 0) for rid in ('27001', '27002')), (0, 1))
        requirements = achievement_catalog()['requirements']
        self.assertEqual(tuple(Conditions(again.state, self.role).value(requirements[rid])
                               for rid in ('27001', '27002')), (0, 1))

    def test_dispatch_time_claim_once_restart_and_busy(self):
        store, _, service = self.services()
        service.unlock(1)
        draft = copy.deepcopy(store.state)
        draft.partners['owned']['1']['level'] = 60
        store._commit(draft)
        self.assertEqual(result(self.call(service, partner.DISPATCH_REQ, '>iiB', 1, 1001, 0), partner.DISPATCH_RSP), 0)
        self.assertEqual(self.count(store, 3330300), 199)
        saved = self.path.read_bytes()
        self.assertEqual(result(self.call(service, partner.DISPATCH_REWARD_REQ, '>ii', 1, 1001), partner.DISPATCH_REWARD_RSP), -120008)
        self.assertEqual(result(self.call(service, partner.INFIGHT_REQ, '>i', 1), partner.INFIGHT_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        self.now += 3600
        reloaded, _, restored = self.services()
        self.call(restored, partner.DISPATCH_INFO_REQ, '>i', 0)
        self.assertEqual(result(self.call(restored, partner.DISPATCH_REWARD_REQ, '>ii', 1, 1001), partner.DISPATCH_REWARD_RSP), 0)
        self.assertEqual(self.count(reloaded, 3330601), 1)
        saved = self.path.read_bytes()
        self.assertEqual(result(self.call(restored, partner.DISPATCH_REWARD_REQ, '>ii', 1, 1001),
                                partner.DISPATCH_REWARD_RSP), 0)
        packets = self.call(restored, partner.DISPATCH_REWARD_REQ, '>ii', 1, 1001, seq=2)
        self.assertEqual(result(packets, partner.DISPATCH_REWARD_RSP), -120008)
        self.assertIn('此行侠奖励已领取'.encode(), packets[-1])
        self.assertEqual(self.path.read_bytes(), saved)

    def test_dispatch_does_not_consume_expired_original_cost_item(self):
        from dataclasses import replace

        store, _, service = self.services()
        service.unlock(1)
        draft = copy.deepcopy(store.state)
        draft.partners['owned']['1']['level'] = 60
        expired = next(item for item in draft.items if item.template_id == 3330300)
        expired = replace(expired, expire_time=self.now - 1)
        draft.items[draft.items.index(next(item for item in draft.items if item.template_id == 3330300))] = expired
        store._commit(draft)
        saved = self.path.read_bytes()

        packets = self.call(service, partner.DISPATCH_REQ, '>iiB', 1, 1001, 0)

        self.assertEqual(result(packets, partner.DISPATCH_RSP), -120008)
        self.assertEqual(next(item for item in store.state.items if item.template_id == 3330300), expired)
        self.assertNotIn('1001', store.state.partners['dispatches'])
        self.assertEqual(self.path.read_bytes(), saved)

    def test_abandon_cleans_all_pages_replay_and_cooldown(self):
        store, service, _ = self.services()
        self.adopt(service)
        self.adopt(service, '另一位', 2)
        draft = copy.deepcopy(store.state)
        draft.children['practice'] = 1
        for page in draft.children['skills']['pages']:
            page['practice'] = 1
            page['children'][0].update(index=1, passive=[1, 0, 0, 0, 0])
        store._commit(draft)
        raw = request(child.ABANDON_REQ, struct.pack('>i', 1))
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(result(service.handle_request(child.ABANDON_REQ, raw), child.ABANDON_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertNotIn('2648', store.state.achievements.get('counters', {}))
        self.assertEqual(result(service.handle_request(child.ABANDON_REQ, raw), child.ABANDON_RSP), 0)
        self.assertEqual(store.state.achievements.get('counters', {}).get('2648', 0), 1)
        self.assertEqual(store.state.children['practice'], 0)
        self.assertTrue(all(page['children'][0]['index'] == 0 for page in store.state.children['skills']['pages']))
        saved = self.path.read_bytes()
        self.assertEqual(result(service.handle_request(child.ABANDON_REQ, raw), child.ABANDON_RSP), 0)
        self.assertEqual(self.path.read_bytes(), saved)
        raw2 = request(child.ABANDON_REQ, struct.pack('>i', 2), 2)
        self.assertEqual(result(service.handle_request(child.ABANDON_REQ, raw2), child.ABANDON_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        self.now += 172800
        self.assertEqual(result(service.handle_request(child.ABANDON_REQ, raw2), child.ABANDON_RSP), 0)
        self.assertEqual(store.state.achievements['counters']['2648'], 2)
        cold, _, _ = self.services()
        self.assertEqual(cold.state.achievements['counters']['2648'], 2)

    def test_attribute_transfer_uses_actor_fields_and_formation_ratio(self):
        state = partner_state.initial()
        state['owned']['1'] = dict(partner_state.new_partner(), level=100, adv_progress=1)
        outside = growth.attribute_sources(state)[0]
        state['battle_array'][0] = 1
        fight = growth.attribute_sources(state)[0]
        self.assertEqual(fight['fight'][0], 315)
        self.assertEqual(fight['fight'][0], outside['fight'][0] * 9)

    def test_story_branch_rewards_native_packets_replay_and_restart(self):
        from test_child_protocol import decode as decode_child
        store, service, _ = self.services()
        self.adopt(service)
        draft = copy.deepcopy(store.state)
        draft.children['children'][0]['tour'][0] = 2
        store._commit(draft)
        rule = next(r for r in child_adventures.groups() if r.get('m_iTreeId') == '1001')
        raw = request(child.TREE_GROUP_REQ, struct.pack('>ii', 1, 1), 2)
        with patch('child_adventures.groups', return_value=[rule]):
            replies = service.handle_request(child.TREE_GROUP_REQ, raw)
        for packet in replies:
            mid = int.from_bytes(packet[4:8], 'big')
            if 0x7b0d <= mid <= 0x7b54:
                _, status, consumed = decode_child(mid, packet[12:])
                self.assertEqual((status, consumed), (0, len(packet) - 12))
        owned = store.state.children['children'][0]
        self.assertEqual(owned['tour'], [1, 1])
        self.assertNotIn('2649', store.state.achievements['counters'])
        saved = self.path.read_bytes()
        service.handle_request(child.TREE_GROUP_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        reloaded, restored, _ = self.services()
        for node, choice in [(1, 2), (2, 3)]:
            raw = request(child.TREE_SELECT_REQ, struct.pack('>4i', 1, 1001, node, choice), 2 + node)
            if node == 2:
                saved = self.path.read_bytes()
                with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
                    restored.handle_request(child.TREE_SELECT_REQ, raw)
                self.assertEqual(self.path.read_bytes(), saved)
                self.assertNotIn('2649', reloaded.state.achievements['counters'])
            replies = restored.handle_request(child.TREE_SELECT_REQ, raw)
            packet = next(p for p in replies if int.from_bytes(p[4:8], 'big') == child.TREE_SELECT_RSP)
            self.assertEqual(struct.unpack_from('>i', packet, 28)[0], 0)
            _, status, used = decode_child(child.TREE_SELECT_RSP, packet[12:])
            self.assertEqual((status, used), (0, len(packet) - 12))
            self.assertEqual(reloaded.state.achievements['counters'].get('2649', 0), int(node == 2))
        self.assertEqual(reloaded.state.children['children'][0]['prime'][4], owned['prime'][4] + 10)
        saved = self.path.read_bytes()
        restored.handle_request(child.TREE_SELECT_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        raw = request(child.TREE_SELECT_REQ, struct.pack('>4i', 1, 1001, 2, 3), 99)
        restored.handle_request(child.TREE_SELECT_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_graduated_quests_finish_offline_once_and_save_failure_retries(self):
        from test_child_protocol import decode as decode_child
        store, service, _ = self.services()
        self.adopt(service)
        draft = copy.deepcopy(store.state)
        draft.children['children'][0]['growth'][0] = 2
        store._commit(draft)
        raw = request(child.QUEST_REQ, struct.pack('>4i', 1, 1, 0, 0), 2)
        packets = service.handle_request(child.QUEST_REQ, raw)
        self.assertEqual(result(packets, child.QUEST_RSP), 0)
        packet = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.QUEST_RSP)
        _, status, used = decode_child(child.QUEST_RSP, packet[12:])
        self.assertEqual((status, used), (0, len(packet) - 12))
        self.now += 299
        self.assertEqual(service.poll_quests(), [])
        saved = self.path.read_bytes()
        self.now += 1
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(service.poll_quests(), [])
        self.assertEqual(self.path.read_bytes(), saved)
        self.now += 5
        reloaded, restored, _ = self.services()
        self.assertTrue(restored.poll_quests())
        self.assertEqual(reloaded.state.wallets['bound_silver'], 200000)
        self.assertGreater(reloaded.state.children['children'][0]['level'], 1)
        saved = self.path.read_bytes()
        self.assertEqual(restored.poll_quests(), [])
        self.assertEqual(self.path.read_bytes(), saved)

    def test_exclusive_weekly_quest_refreshes_at_utc8_monday(self):
        store, service, _ = self.services()
        store.policies[1001950] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        self.adopt(service)
        draft = copy.deepcopy(store.state)
        draft.children['children'][0]['growth'][0] = 2
        store._commit(draft)
        monday = 1794758400  # 2026-11-16 00:00 UTC+8
        self.now = monday - 3600
        store.wall_clock = lambda: self.now

        first = service.handle_request(child.QUEST_REQ,
            request(child.QUEST_REQ, struct.pack('>4i', 1, 8, 0, 0), seq=20))
        self.assertEqual(result(first, child.QUEST_RSP), 0)
        self.now += 3300
        self.assertTrue(service.poll_quests())

        same_week = service.handle_request(child.QUEST_REQ,
            request(child.QUEST_REQ, struct.pack('>4i', 1, 8, 0, 0), seq=21))
        self.assertEqual(result(same_week, child.QUEST_RSP), -120008)
        self.now = monday + 7 * 86400
        next_week = service.handle_request(child.QUEST_REQ,
            request(child.QUEST_REQ, struct.pack('>4i', 1, 8, 0, 0), seq=22))
        self.assertEqual(result(next_week, child.QUEST_RSP), 0)
        self.assertEqual(store.state.children['exclusive_quests'], [[8, self.now]])

    def test_auto_story_chat_native_packets_reload_and_single_reward(self):
        from test_child_protocol import decode as decode_child
        import native_child_catalog as children_catalog
        store, service, _ = self.services()
        self.adopt(service)
        draft = copy.deepcopy(store.state)
        draft.children['children'][0]['tour'][0] = 2
        store._commit(draft)
        raw = request(child.TREE_AUTO_REQ, struct.pack('>i', 1), 20)
        original_group = next(r for r in child_adventures.groups() if r['m_iTreeId'] == '1001')
        with patch('child_adventures.randbelow', return_value=0), patch('child_adventures.groups', return_value=[original_group]):
            packets = service.handle_request(child.TREE_AUTO_REQ, raw)
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (child.TREE_AUTO_RSP, child.CHAT_NOTIFY):
                _, status, used = decode_child(mid, packet[12:])
                self.assertEqual((status, used), (0, len(packet) - 12))
        row = store.state.children['children'][0]
        journey = store.state.children['tour_progress'][str(row['rid'])]
        self.assertEqual((journey['tree'], journey['route'], journey['active']), (1001, [1, 2, 3], 0))
        self.assertEqual(row['tour'], [1, 0])
        self.assertEqual(store.state.achievements['counters'].get('2649', 0), 1)
        self.assertEqual(store.state.children['pending_chats'][str(row['rid'])], 1001)
        saved = self.path.read_bytes()
        service.handle_request(child.TREE_AUTO_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        reloaded, service, _ = self.services()
        self.assertEqual(reloaded.state.achievements['counters']['2649'], 1)
        packets = service.handle_request(child.CHAT_REQ, request(child.CHAT_REQ, struct.pack('>i', 1), 21))
        self.assertEqual(struct.unpack_from('>2i', packets[0], 12), (1, 1001))
        option = next(r for r in children_catalog.rows('chat_options') if r['m_iChatOptionIdName'] == 'youli1001_1')
        raw = request(child.CHAT_OPTION_REQ, struct.pack('>3i', 1, 1001, int(option['m_iChatOptionId'])), 22)
        previous_trust = row['powers'][10][0]
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            service.handle_request(child.CHAT_OPTION_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        packets = service.handle_request(child.CHAT_OPTION_REQ, raw)
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.CHAT_OPTION_RSP)
        self.assertEqual(struct.unpack_from('>4i', reply, 12), (1, 1001, int(option['m_iChatOptionId']), 0))
        _, status, used = decode_child(child.CHAT_OPTION_RSP, reply[12:])
        self.assertEqual((status, used), (0, len(reply) - 12))
        self.assertEqual(reloaded.state.children['children'][0]['powers'][10][0], previous_trust + int(option['m_RewardValue']))
        self.assertNotIn('pending_chats', reloaded.state.children)
        saved = self.path.read_bytes()
        service.handle_request(child.CHAT_OPTION_REQ, raw)
        service.handle_request(child.CHAT_OPTION_REQ, request(child.CHAT_OPTION_REQ, struct.pack('>3i', 1, 1001, int(option['m_iChatOptionId'])), 23))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_card_collection_stage_is_atomic_ordered_and_not_repeatable(self):
        import companion_rewards
        import native_child_catalog as children_catalog
        from test_child_protocol import decode as decode_child
        store, service, _ = self.services()
        for reward in companion_rewards.rows().values():
            for tid in reward['m_nItemIdArray']:
                store.policies[tid] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = copy.deepcopy(store.state)
        draft.children['cards']['entries'] = [dict(id=k, sources=[[1, self.now]]) for k in list(children_catalog.index('postcards'))[:40]]
        store._commit(draft)
        self.assertEqual(result(service.handle_request(child.CARD_COLLECT_REQ, request(child.CARD_COLLECT_REQ, struct.pack('>i', 40), 30)), child.CARD_COLLECT_RSP), -120008)
        raw = request(child.CARD_COLLECT_REQ, struct.pack('>i', 25), 31)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            service.handle_request(child.CARD_COLLECT_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        packets = service.handle_request(child.CARD_COLLECT_REQ, raw)
        self.assertEqual(result(packets, child.CARD_COLLECT_RSP), 0)
        self.assertEqual(store.state.children['cards']['collect_value'], 25)
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (child.CARD_COLLECT_RSP, child.CARD_COLLECT_NOTIFY):
                _, status, used = decode_child(mid, packet[12:])
                self.assertEqual((status, used), (0, len(packet) - 12))
        saved = self.path.read_bytes()
        service.handle_request(child.CARD_COLLECT_REQ, raw)
        service.handle_request(child.CARD_COLLECT_REQ, request(child.CARD_COLLECT_REQ, struct.pack('>i', 25), 32))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_zero_partner_ids_are_rejected_without_crash_or_mutation(self):
        store, _, service = self.services()
        before = copy.deepcopy(store.state)
        for mid, body in ((partner.GIFT_REQ, struct.pack('>4i', 0, 1, 3330902, 1)),
                          (partner.WEAR_REQ, struct.pack('>3i', 0, 0, 0)),
                          (partner.ADVANCED_REQ, struct.pack('>i', 0))):
            self.assertEqual(service.handle_request(mid, request(mid, body)), [])
        self.assertEqual(store.state, before)

    def test_equipment_attributes_go_to_correct_owner_and_reverse_on_removal(self):
        store, _, service = self.services()
        service.unlock(1)
        draft = copy.deepcopy(store.state)
        draft.partners['equipment'] = [dict(id=1, template_id=20013, partner_id=0, slot=0, quality=1)]
        store._commit(draft)
        before = service._record(1, store.state.partners['owned']['1'])
        baseline = growth.attribute_sources(store.state.partners)
        self.call(service, partner.WEAR_REQ, '>3i', 1, 0, 1)
        after = service._record(1, store.state.partners['owned']['1'])
        attr = growth.secondary_ids()['waigong_atk_min']
        before_attack = next(v for k, v, _ in before['second_attrs'] if k == attr)
        after_attack = next(v for k, v, _ in after['second_attrs'] if k == attr)
        self.assertAlmostEqual(after_attack - before_attack, 4200)
        sources = growth.attribute_sources(store.state.partners)
        self.assertEqual(len(sources), len(baseline) + 1)
        self.assertEqual(sources[-1]['fight'][attr], 12)
        reloaded, _, restored = self.services()
        self.assertEqual(restored._record(1, reloaded.state.partners['owned']['1']), after)
        self.call(restored, partner.WEAR_REQ, '>3i', 1, 0, 0, seq=2)
        self.assertEqual(growth.attribute_sources(reloaded.state.partners), baseline)
        self.assertEqual(restored._record(1, reloaded.state.partners['owned']['1']), before)

    def test_promotion_rewards_save_failure_replay_and_reload(self):
        import companion_rewards
        from native_purchase_store import Offer
        for promotion in catalog.tables()['promote']:
            reward_ids = [int(value) for value in promotion['nRewardIds'].split(';') if value]
            self.assertEqual(len(reward_ids), len(promotion['nQuestIds'].split(';')))
            items, money = {}, {}
            for reward_id in reward_ids:
                reward = companion_rewards.rows()[str(reward_id)]
                for tid, count in zip(reward['m_nItemIdArray'], reward['m_nItemNumArray'], strict=True):
                    items[tid] = items.get(tid, 0) + count
                for kind, count in zip(reward['m_nMoneyTypeArray'], reward['m_nMoneyNumArray'], strict=True):
                    money[kind] = money.get(kind, 0) + count
            self.assertEqual(items, {int(promotion['nCostItemId']): int(promotion['nCostItemNum'])})
            self.assertEqual(money, {1: 6_000_000})
        store, _, service = self.services()
        service.unlock(1)
        rule = next(r for r in catalog.tables()['promote'] if r['nPartnerId'] == '1')
        cost = int(rule['nCostItemId'])
        for reward in companion_rewards.rows().values():
            for tid in reward['m_nItemIdArray']:
                store.policies[tid] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        store.policies[cost] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = copy.deepcopy(store.state)
        store._deliver(draft, Offer('promotion-material', cost, 3, 'points', 0, 1), 1)
        store._commit(draft)
        raw = request(partner.ADVANCED_REQ, struct.pack('>i', 1), 50)
        packets = service.handle_request(partner.ADVANCED_REQ, raw)
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == partner.ADVANCED_RSP)
        self.assertEqual(struct.unpack_from('>ii', reply, 12), (1, -120008))
        draft = copy.deepcopy(store.state)
        draft.partners['owned']['1']['friendly'] = 10000
        draft.partners['owned']['1']['level'] = 106
        store._commit(draft)
        before = copy.deepcopy(store.state)
        packets = service.handle_request(partner.ADVANCED_REQ, raw)
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == partner.ADVANCED_RSP)
        self.assertEqual(struct.unpack_from('>ii', reply, 12), (1, -120008))
        self.assertEqual(store.state, before)
        draft = copy.deepcopy(store.state)
        draft.partners['owned']['1']['level'] = 107
        store._commit(draft)
        service.role['level'] = 106
        before = copy.deepcopy(store.state)
        packets = service.handle_request(partner.ADVANCED_REQ, raw)
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == partner.ADVANCED_RSP)
        self.assertEqual(struct.unpack_from('>ii', reply, 12), (1, -120008))
        self.assertEqual(store.state, before)
        service.role['level'] = 107
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            service.handle_request(partner.ADVANCED_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        self.call(service, partner.ADVANCED_REQ, '>i', 1, seq=50)
        self.assertEqual(store.state.partners['owned']['1']['advanced'], 1)
        self.assertEqual(self.count(store, cost), 0)
        self.assertEqual(store.state.wallets['bound_silver'], 6_000_000)
        saved = self.path.read_bytes()
        service.handle_request(partner.ADVANCED_REQ, raw)
        service.handle_request(partner.ADVANCED_REQ, request(partner.ADVANCED_REQ, struct.pack('>i', 1), 51))
        self.assertEqual(self.path.read_bytes(), saved)
        cold = PurchaseStore(self.path, ACTOR, store.policies)
        self.assertEqual(cold.state.partners, store.state.partners)
        self.assertEqual(cold.state.wallets, store.state.wallets)
        self.assertEqual(sorted(cold.state.items, key=lambda item: item.guid),
                         sorted(store.state.items, key=lambda item: item.guid))

    def test_story_records_resource_marker_and_rejects_route_without_tree(self):
        import child_state
        store, service, _ = self.services()
        self.adopt(service)
        import companion_rewards
        for reward in companion_rewards.rows().values():
            for tid in reward['m_nItemIdArray']:
                store.policies[tid] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        draft = copy.deepcopy(store.state)
        row = draft.children['children'][0]
        row['powers'][2][0] = 101
        row['tour'][1] = 1
        journey = child_adventures.progress(draft.children, row)
        journey.update(group=1, tree=1031, node=42, active=1, route=[42])
        store._commit(draft)
        raw = request(child.TREE_SELECT_REQ, struct.pack('>4i', 1, 1031, 42, 43), 60)
        service.handle_request(child.TREE_SELECT_REQ, raw)
        row = store.state.children['children'][0]
        journey = store.state.children['tour_progress'][str(row['rid'])]
        self.assertIn([1031, 103109], journey['records'])
        self.assertTrue(child_adventures.condition('if ChildCheckCompleteNode(1031,103109) then return true else return false end', row, journey))
        cold = PurchaseStore(self.path, ACTOR, store.policies)
        self.assertEqual(cold.state.children, store.state.children)
        invalid = copy.deepcopy(cold.state.children)
        invalid['tour_progress'][str(row['rid'])].update(tree=0, node=0, active=0, route=[42])
        with self.assertRaisesRegex(ValueError, 'tour route'):
            child_state.validate(invalid)

    def test_child_power_state_obeys_original_resource_bounds(self):
        import child_state

        store, service, _ = self.services()
        self.adopt(service)
        valid = copy.deepcopy(store.state.children)
        child_state.validate(valid)

        invalid_value = copy.deepcopy(valid)
        invalid_value['children'][0]['powers'][0][0] = 1001
        with self.assertRaisesRegex(ValueError, 'child power value'):
            child_state.validate(invalid_value)

        invalid_limit = copy.deepcopy(valid)
        invalid_limit['children'][0]['powers'][0][1] -= 1
        with self.assertRaisesRegex(ValueError, 'child power value'):
            child_state.validate(invalid_limit)

    def test_lesson_chat_and_deferred_graduation_survive_reload(self):
        store, service, _ = self.services()
        self.adopt(service)
        draft = copy.deepcopy(store.state)
        row = draft.children['children'][0]
        row['growth'][1] = 29
        store._commit(draft)
        raw = request(child.LESSON_REQ, struct.pack('>7i', 1, *([22] * 6)), 70)
        self.assertEqual(result(service.handle_request(child.LESSON_REQ, raw), child.LESSON_RSP), 0)
        draft = copy.deepcopy(store.state)
        row = draft.children['children'][0]
        row['tour'][1] = 1
        child_adventures.progress(draft.children, row).update(group=1, tree=1001, node=2, active=1, route=[1, 2])
        store._commit(draft)
        self.now += 1051
        packets = service.poll_lessons()
        self.assertTrue(any(int.from_bytes(p[4:8], 'big') == child.CHAT_NOTIFY for p in packets))
        self.assertEqual(store.state.children['pending_chats'][str(row['rid'])], 2)
        reloaded, restored, _ = self.services()
        raw = request(child.TREE_SELECT_REQ, struct.pack('>4i', 1, 1001, 2, 3), 71)
        restored.handle_request(child.TREE_SELECT_REQ, raw)
        raw = request(child.TREE_INFO_REQ, struct.pack('>i', 1), 72)
        packets = restored.handle_request(child.TREE_INFO_REQ, raw)
        journey = reloaded.state.children['tour_progress'][str(row['rid'])]
        self.assertEqual((journey['tree'], journey['node'], journey['active']), (6004, 1, 1))
        self.assertEqual([reloaded.state.achievements['counters'].get(rid, 0)
                          for rid in ('2647', '2649')], [1, 1])
        saved = self.path.read_bytes()
        restored.handle_request(child.TREE_INFO_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        raw = request(child.TREE_AUTO_REQ, struct.pack('>i', 1), 73)
        restored.handle_request(child.TREE_AUTO_REQ, raw)
        journey = reloaded.state.children['tour_progress'][str(row['rid'])]
        self.assertEqual(journey['active'], 0)
        self.assertIn(6004, journey['completed'])
        self.assertEqual([reloaded.state.achievements['counters'][rid]
                          for rid in ('2647', '2649')], [1, 1])
        cold, _, _ = self.services()
        self.assertEqual(cold.state.achievements['counters'], reloaded.state.achievements['counters'])

    def test_summon_lifecycle_follow_rebuild_death_travel_and_restart(self):
        from unittest.mock import Mock
        from native_partner_summons import PartnerSummons
        store, _, service = self.services()
        service.unlock(1)
        service.set_infight(1)
        draft = copy.deepcopy(store.state)
        draft.powers[0] = (100, 100)
        store._commit(draft)
        coordinator = SimpleNamespace(scene_ready=True, partners=service, role=self.role,
            npcs=SimpleNamespace(map_id=10012, scene=5213), active=(None, None, service.mall),
            session_nonce='summon-test', instance_id=1, connection=Mock())
        summons = PartnerSummons(coordinator, None, lambda *a, **k: None, clock=lambda: self.now)

        def deliver():
            packets = summons.poll()
            total = 0
            while packets:
                for packet in packets:
                    summons.send(coordinator.connection, packet)
                    total += 1
                packets = list(summons.pending)
            return total

        self.assertEqual(summons.poll(), [])
        sample = dict(position=(1000, 1000, 100, 0))
        summons.terrain = SimpleNamespace(player_sample=lambda *args: sample)
        self.assertEqual(deliver(), 2)
        actor = summons.entity['actor']
        self.assertEqual(service._record(1, store.state.partners['owned']['1'])['npc_rid'], actor)
        self.assertEqual(summons.poll(), [])
        self.now += 1
        sample['position'] = (1401, 1000, 100, 0)
        self.assertEqual(deliver(), 1)
        self.assertEqual(summons.entity['position'], sample['position'])
        draft = copy.deepcopy(store.state)
        draft.partners['owned']['1']['level'] += 1
        store._commit(draft)
        self.assertEqual(deliver(), 3)
        self.assertNotEqual(summons.entity['actor'], actor)
        actor = summons.entity['actor']
        coordinator.instance_id = 2
        self.assertEqual(deliver(), 2)
        self.assertNotEqual(summons.entity['actor'], actor)
        draft = copy.deepcopy(store.state)
        draft.powers[0] = (0, 100)
        store._commit(draft)
        self.assertEqual(deliver(), 2)
        self.assertEqual(service.npc_rids, {})
        self.assertEqual(summons.poll(), [])
        cold, _, restored = self.services()
        self.assertEqual(restored._record(1, cold.state.partners['owned']['1'])['npc_rid'], 0)
        draft = copy.deepcopy(store.state)
        draft.powers[0] = (100, 100)
        store._commit(draft)
        deliver()
        coordinator.scene_ready = False
        self.assertEqual(deliver(), 2)
        self.assertIsNone(summons.entity)

    def test_fragment_conversion_uses_item_ids_atomic_reward_and_no_partner_deletion(self):
        store, _, service = self.services()
        store.policies[3330220] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        service.unlock(1)
        raw = request(partner.RESOLVE_FRAG_REQ, struct.pack('>3i', 1, 3330221, 2), 80)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            service.handle_request(partner.RESOLVE_FRAG_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(result(self.call(service, partner.RESOLVE_FRAG_REQ, '>3i', 1, 3330221, 2, seq=80), partner.RESOLVE_FRAG_RSP), 0)
        self.assertEqual(self.count(store, 3330221), 168)
        self.assertEqual(self.count(store, 3330220), 10)
        self.assertIn('1', store.state.partners['owned'])
        saved = self.path.read_bytes()
        service.handle_request(partner.RESOLVE_FRAG_REQ, raw)
        self.call(service, partner.RESOLVE_FRAG_REQ, '>5i', 2, 3330221, 3330222, 1, 9999, seq=81)
        self.call(service, partner.RESOLVE_FRAG_REQ, '>5i', 2, 3330221, 3330221, 1, 1, seq=82)
        self.assertEqual(self.path.read_bytes(), saved)
        cold = PurchaseStore(self.path, ACTOR, store.policies)
        self.assertEqual(cold.state.partners, store.state.partners)
        self.assertEqual(self.count(cold, 3330220), 10)

    def test_equipment_extract_import_atomic_roundtrip_and_stable_attributes(self):
        store, _, service = self.services()
        store.policies[3332005] = ItemPolicy('normal', 1, allowed_flags=(0, 1))
        service.unlock(1)
        draft = copy.deepcopy(store.state)
        draft.partners['equipment'] = [dict(id=40, template_id=20013, partner_id=1, slot=0, quality=1)]
        store._commit(draft)
        raw = request(partner.EXTRACT_REQ, struct.pack('>2i', 1, 40), 90)
        self.assertEqual(result(service.handle_request(partner.EXTRACT_REQ, raw), partner.EXTRACT_RSP), -120008)
        self.call(service, partner.WEAR_REQ, '>3i', 1, 0, 0, seq=91)
        before = growth.equipment_record(store.state.partners['equipment'][0])
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            service.handle_request(partner.EXTRACT_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(result(self.call(service, partner.EXTRACT_REQ, '>2i', 1, 40, seq=90), partner.EXTRACT_RSP), 0)
        self.assertEqual(store.state.partners['equipment'], [])
        self.assertEqual(self.count(store, 3332005), 1)
        saved = self.path.read_bytes()
        service.handle_request(partner.EXTRACT_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        source = next(item for item in store.state.items if item.template_id == 3332005)
        use = request(0x3e80, struct.pack('>BBHBIHHHi', 3, 2, source.position, 0, 0, 1, 0, 0, 123), 92)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            service.handle_request(0x3e80, use)
        self.assertEqual(self.path.read_bytes(), saved)
        service.handle_request(0x3e80, use)
        self.assertEqual(self.count(store, 3332005), 0)
        equipment, = store.state.partners['equipment']
        self.assertEqual(equipment['id'], 41)
        self.assertEqual(growth.equipment_record(equipment), dict(before, id=41))
        saved = self.path.read_bytes()
        service.handle_request(0x3e80, use)
        self.assertEqual(self.path.read_bytes(), saved)
        reloaded = PurchaseStore(self.path, ACTOR, store.policies)
        reconnect_mall = SimpleNamespace(store=reloaded, nonce='equipment-reconnect',
                                         _restore=lambda: None, snapshot_packets=lambda: [])
        reconnect = NativePartners(reconnect_mall, self.role, lambda *a, **kw: None)
        reconnect.handle_request(0x3e80, use)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(len(reloaded.state.partners['equipment']), 1)
        self.assertEqual(self.count(reloaded, 3332005), 0)
        cold = PurchaseStore(self.path, ACTOR, store.policies)
        self.assertEqual(cold.state.partners, store.state.partners)
        current = NativePartners(SimpleNamespace(store=cold, nonce='remaining', _restore=lambda: None),
                                 self.role, lambda *a, **kw: None)
        current.set_formation([1, 0, 0, 0, 0, 0, 0])
        newer_save = self.path.read_bytes()
        with patch.object(service.mall, 'snapshot_packets', side_effect=AssertionError('不应发送过期背包')):
            rejection, notice = service.handle_request(0x3e80, use)
        self.assertEqual(int.from_bytes(rejection[4:8], 'big'), 0x3e81)
        self.assertEqual(struct.unpack_from('>BiIi', rejection, 12), (3, -120008, 3332005, 123))
        self.assertIn('其他会话更新'.encode(), notice)
        self.assertEqual(self.path.read_bytes(), newer_save)

    def test_child_fashion_collect_config_select_native_reload_and_atomicity(self):
        import child_fashion
        from native_purchase_store import Offer
        from test_child_protocol import decode as decode_child
        store, service, _ = self.services()
        store.policies[6200001] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        self.adopt(service)
        draft = copy.deepcopy(store.state)
        store._deliver(draft, Offer('child-fashion-test', 6200001, 2, 'points', 0, 1), 1)
        store._commit(draft)
        source = next(item for item in store.state.items if item.template_id == 6200001)
        raw = request(child.FASHION_COLLECT_REQ, struct.pack('>BH', 2, source.position), 100)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            service.handle_request(child.FASHION_COLLECT_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertNotIn('2652', store.state.achievements['counters'])
        packets = service.handle_request(child.FASHION_COLLECT_REQ, raw)
        self.assertEqual(result(packets, child.FASHION_COLLECT_RSP), 0)
        self.assertEqual(self.count(store, 6200001), 1)
        self.assertEqual(store.state.fashion_owned[3801], 0)
        self.assertEqual(store.state.achievements['counters'].get('2652', 0), 1)
        bitmap = bytes.fromhex(child_fashion.project(store.state, self.now)['wardrobe'])
        self.assertTrue(bitmap[3801 // 8] & (1 << (3801 % 8)))
        saved = self.path.read_bytes()
        service.handle_request(child.FASHION_COLLECT_REQ, raw)
        service.handle_request(child.FASHION_COLLECT_REQ, request(child.FASHION_COLLECT_REQ, struct.pack('>BH', 2, source.position), 101))
        self.assertEqual(self.path.read_bytes(), saved)
        row = store.state.children['children'][0]
        outfit = [0] * 35
        outfit[2] = 3801
        old_config = request(child.FASHION_CONFIG_REQ, struct.pack('>QB35i', row['rid'], 1, *outfit), 102)
        packets.extend(service.handle_request(child.FASHION_CONFIG_REQ, old_config))
        self.assertEqual(store.state.children['children'][0]['fashion']['sets'][1], outfit)
        self.assertEqual(store.state.children['children'][0]['fashion']['changed'], 0)
        old_select = request(child.FASHION_SELECT_REQ, struct.pack('>QB', row['rid'], 1), 103)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            service.handle_request(child.FASHION_SELECT_REQ, old_select)
        self.assertEqual(self.path.read_bytes(), saved)
        packets.extend(service.handle_request(child.FASHION_SELECT_REQ, old_select))
        self.assertEqual(store.state.children['children'][0]['fashion']['selected'], 1)
        self.assertEqual(store.state.children['pending_chats'][str(row['rid'])], 1)
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (child.FASHION_COLLECT_RSP, child.FASHION_CONFIG_RSP, child.FASHION_SELECT_RSP, child.FULL_SYNC, child.CHAT_NOTIFY):
                _, status, used = decode_child(mid, packet[12:])
                self.assertEqual((status, used), (0, len(packet) - 12), hex(mid))
        saved = self.path.read_bytes()
        outfit[2] = 3802
        service.handle_request(child.FASHION_CONFIG_REQ, request(child.FASHION_CONFIG_REQ, struct.pack('>QB35i', row['rid'], 2, *outfit), 104))
        service.handle_request(child.FASHION_SELECT_REQ, request(child.FASHION_SELECT_REQ, struct.pack('>QB', row['rid'], 30), 105))
        self.assertEqual(self.path.read_bytes(), saved)
        cold = PurchaseStore(self.path, ACTOR, store.policies)
        self.assertEqual(child_fashion.project(cold.state, self.now), child_fashion.project(store.state, self.now))
        self.assertEqual(cold.state.achievements['counters']['2652'], 1)
        draft = copy.deepcopy(cold.state)
        draft.fashion_owned[3802] = 0
        cold._commit(draft)
        reconnect_mall = SimpleNamespace(store=cold, nonce='fashion-reconnect',
                                         _restore=lambda: None, snapshot_packets=lambda: [])
        reconnect = NativeChildren(reconnect_mall, self.role, lambda *a, **kw: None)
        outfit[2] = 3802
        newer_config = request(child.FASHION_CONFIG_REQ,
                               struct.pack('>QB35i', row['rid'], 1, *outfit), 106)
        self.assertEqual(result(reconnect.handle_request(child.FASHION_CONFIG_REQ, newer_config),
                                child.FASHION_CONFIG_RSP), 0)
        newer_select = request(child.FASHION_SELECT_REQ, struct.pack('>QB', row['rid'], 2), 107)
        self.assertEqual(result(reconnect.handle_request(child.FASHION_SELECT_REQ, newer_select),
                                child.FASHION_SELECT_RSP), 0)
        saved = self.path.read_bytes()
        self.assertEqual(cold.state.children['children'][0]['fashion']['sets'][1][2], 3802)
        self.assertEqual(cold.state.children['children'][0]['fashion']['selected'], 2)
        replayed_config = reconnect.handle_request(child.FASHION_CONFIG_REQ, old_config)
        replayed_select = reconnect.handle_request(child.FASHION_SELECT_REQ, old_select)
        self.assertEqual(cold.state.children['children'][0]['fashion']['sets'][1][2], 3802)
        self.assertEqual(cold.state.children['children'][0]['fashion']['selected'], 2)
        config_reply = next(packet for packet in replayed_config
                            if int.from_bytes(packet[4:8], 'big') == child.FASHION_CONFIG_RSP)
        select_reply = next(packet for packet in replayed_select
                            if int.from_bytes(packet[4:8], 'big') == child.FASHION_SELECT_RSP)
        self.assertEqual(struct.unpack_from('>i', config_reply, 12)[0], 0)
        self.assertEqual(struct.unpack_from('>i', config_reply, 12 + 13 + 4 * 2)[0], 3802)
        self.assertEqual(struct.unpack_from('>i', select_reply, 12)[0], 0)
        self.assertEqual(select_reply[12 + 12], 2)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_old_fashion_requests_are_rejected_after_child_replacement(self):
        store, service, _ = self.services()
        self.adopt(service)
        original = store.state.children['children'][0]
        outfit = [0] * 35
        old_config = request(child.FASHION_CONFIG_REQ,
                             struct.pack('>QB35i', original['rid'], 1, *outfit), 120)
        old_select = request(child.FASHION_SELECT_REQ,
                             struct.pack('>QB', original['rid'], 1), 121)
        self.assertEqual(result(service.handle_request(child.FASHION_CONFIG_REQ, old_config),
                                child.FASHION_CONFIG_RSP), 0)
        self.assertEqual(result(service.handle_request(child.FASHION_SELECT_REQ, old_select),
                                child.FASHION_SELECT_RSP), 0)

        self.assertEqual(result(service.handle_request(
            child.ABANDON_REQ, request(child.ABANDON_REQ, struct.pack('>i', 1), 122)),
            child.ABANDON_RSP), 0)
        self.now += 48 * 60 * 60
        self.assertEqual(result(self.adopt(service, '替换师妹', 123), child.ADOPT_RSP), 0)
        replacement = store.state.children['children'][0]
        self.assertNotEqual(replacement['rid'], original['rid'])
        saved = self.path.read_bytes()

        self.assertEqual(result(service.handle_request(child.FASHION_CONFIG_REQ, old_config),
                                child.FASHION_CONFIG_RSP), -120008)
        self.assertEqual(result(service.handle_request(child.FASHION_SELECT_REQ, old_select),
                                child.FASHION_SELECT_RSP), -120008)
        self.assertEqual(store.state.children['children'][0], replacement)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_child_expired_fashion_full_and_single_views_preserve_saved_sets(self):
        import child_fashion
        store, service, _ = self.services()
        self.adopt(service)
        draft = copy.deepcopy(store.state)
        row = draft.children['children'][0]
        row['fashion']['sets'][0][2] = 3801
        row['fashion']['sets'][1][2] = 3802
        draft.fashion_owned = {3801: self.now + 1, 3802: 0}
        store._commit(draft)
        saved = self.path.read_bytes()
        self.assertEqual(child_fashion.project(store.state, self.now)['children'][0]['fashion']['sets'][0][2], 3801)
        self.now += 1
        projected = child_fashion.project(store.state, self.now)
        self.assertEqual(projected['children'][0]['fashion']['sets'][0][2], 0)
        self.assertEqual(projected['children'][0]['fashion']['sets'][1][2], 3802)
        self.assertEqual(service.initial(), child.build_full(projected))
        packets = service.handle_request(child.SINGLE_REQ, request(child.SINGLE_REQ, struct.pack('>i', 1)))
        self.assertIn(child.build_single(0, projected['children'][0]), packets)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(store.state.children['children'][0]['fashion']['sets'][0][2], 3801)

    def test_child_combined_slot_growth_requirements_save_and_reload(self):
        from test_child_protocol import decode as decode_child
        store, service, _ = self.services()
        self.adopt(service)
        unlock = request(child.SKILL_UNLOCK_REQ, struct.pack('>3i', 1, 0, 0), 130)
        saved = self.path.read_bytes()
        self.assertEqual(result(service.handle_request(child.SKILL_UNLOCK_REQ, unlock), child.SKILL_UNLOCK_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        draft = copy.deepcopy(store.state)
        draft.children['children'][0]['growth'][1] = 2
        draft.children['skills']['entries'] = [[10102, 0, 0], [20101, 0, 0]]
        store._commit(draft)
        packets = service.handle_request(child.SKILL_UNLOCK_REQ, unlock)
        self.assertEqual(result(packets, child.SKILL_UNLOCK_RSP), 0)
        self.assertEqual(store.state.children['children'][0]['combine_slots'], [1, 0])
        load = request(child.SKILL_LOAD_REQ, struct.pack('>4i', 1, 0, 0, 10101), 131)
        saved = self.path.read_bytes()
        self.assertEqual(result(service.handle_request(child.SKILL_LOAD_REQ, load), child.SKILL_LOAD_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        draft = copy.deepcopy(store.state)
        draft.children['children'][0]['prime'][:5] = [50, 0, 0, 50, 200]
        store._commit(draft)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            self.assertEqual(result(service.handle_request(child.SKILL_LOAD_REQ, load), child.SKILL_LOAD_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        packets.extend(service.handle_request(child.SKILL_LOAD_REQ, load))
        page = store.state.children['skills']['pages'][0]
        self.assertEqual(page['children'][0]['combine'], [10102, 0])
        saved = self.path.read_bytes()
        service.handle_request(child.SKILL_LOAD_REQ, load)
        for kind, slot, skill in ((1, 0, 10101), (0, 1, 10101), (0, 0, 20101), (0, 0, 10103)):
            raw = request(child.SKILL_LOAD_REQ, struct.pack('>4i', 1, kind, slot, skill), 132)
            self.assertEqual(result(service.handle_request(child.SKILL_LOAD_REQ, raw), child.SKILL_LOAD_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        cold = PurchaseStore(self.path, ACTOR, store.policies)
        self.assertEqual(cold.state.children, store.state.children)
        raw = request(child.SKILL_UNLOAD_REQ, struct.pack('>3i', 1, 0, 0), 133)
        packets.extend(service.handle_request(child.SKILL_UNLOAD_REQ, raw))
        self.assertEqual(store.state.children['skills']['pages'][0]['children'][0]['combine'], [0, 0])
        saved = self.path.read_bytes()
        replay = service.handle_request(child.SKILL_LOAD_REQ, load)
        self.assertIn(service.initial(), replay)
        self.assertEqual(store.state.children['skills']['pages'][0]['children'][0]['combine'], [0, 0])
        self.assertIn(__import__('hashlib').sha256(load).hexdigest(),
                      store.state.children['skills']['request_ids'])
        self.assertEqual(self.path.read_bytes(), saved)
        reloaded = PurchaseStore(self.path, ACTOR, store.policies)
        self.assertIn(__import__('hashlib').sha256(load).hexdigest(),
                      reloaded.state.children['skills']['request_ids'])
        mall = SimpleNamespace(store=reloaded, nonce='skill-config-reconnect', _restore=lambda: None,
                               snapshot_packets=lambda: [])
        restored = NativeChildren(mall, self.role, lambda *a, **kw: None)
        replay = restored.handle_request(child.SKILL_LOAD_REQ, load)
        self.assertIn(restored.initial(), replay)
        self.assertEqual(reloaded.state.children['skills']['pages'][0]['children'][0]['combine'], [0, 0])
        self.assertEqual(self.path.read_bytes(), saved)
        fresh = request(child.SKILL_LOAD_REQ, struct.pack('>4i', 1, 0, 0, 10101), 134)
        self.assertEqual(result(restored.handle_request(child.SKILL_LOAD_REQ, fresh), child.SKILL_LOAD_RSP), 0)
        saved = self.path.read_bytes()
        replay = restored.handle_request(child.SKILL_UNLOAD_REQ, raw)
        self.assertIn(restored.initial(), replay)
        self.assertEqual(reloaded.state.children['skills']['pages'][0]['children'][0]['combine'], [10102, 0])
        self.assertEqual(self.path.read_bytes(), saved)
        for packet in packets:
            mid = int.from_bytes(packet[4:8], 'big')
            if mid in (child.SKILL_UNLOCK_RSP, child.SKILL_LOAD_RSP, child.SKILL_UNLOAD_RSP):
                _, status, used = decode_child(mid, packet[12:])
                self.assertEqual((status, used), (0, len(packet) - 12))

    def test_child_trend_and_skill_page_name_native_save_failure_and_reload(self):
        from test_child_protocol import decode as decode_child
        store, service, _ = self.services()
        self.adopt(service)
        page = request(child.SKILL_PAGE_NAME_REQ, b'\x09' + child._text('游历配置'), 110)
        trend = request(child.TREND_REQ, struct.pack('>ii', 1, 5), 111)
        for mid, raw in ((child.SKILL_PAGE_NAME_REQ, page), (child.TREND_REQ, trend)):
            saved = self.path.read_bytes()
            with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
                packets = service.handle_request(mid, raw)
            self.assertEqual(self.path.read_bytes(), saved)
            packets = service.handle_request(mid, raw)
            reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == mid + 1)
            self.assertEqual(struct.unpack_from('>i', reply, 12)[0], 0)
            _, status, used = decode_child(mid + 1, reply[12:])
            self.assertEqual((status, used), (0, len(reply) - 12))
            saved = self.path.read_bytes()
            service.handle_request(mid, raw)
            self.assertEqual(self.path.read_bytes(), saved)
        row = store.state.children['children'][0]
        self.assertEqual((row['trend'], row['trend_changed']), (5, self.now))
        self.assertEqual(store.state.children['skills']['pages'][9]['name'], '游历配置')
        cold, _, _ = self.services()
        self.assertEqual(cold.state.children, store.state.children)
        repeated_trend = request(child.TREND_REQ, struct.pack('>ii', 1, 5), 114)
        self.now += 60
        packets = service.handle_request(child.TREND_REQ, repeated_trend)
        self.assertEqual(result(packets, child.TREND_RSP), 0)
        self.assertEqual(store.state.children['children'][0]['trend_changed'], self.now - 60)
        self.assertEqual(self.path.read_bytes(), saved)
        service.handle_request(child.TREND_REQ, request(child.TREND_REQ, struct.pack('>ii', 1, 99), 112))
        service.handle_request(child.SKILL_PAGE_NAME_REQ, request(child.SKILL_PAGE_NAME_REQ, b'\x0a' + child._text('越界'), 113))
        self.assertEqual(self.path.read_bytes(), saved)

    def test_child_trend_replay_is_bound_to_the_original_child(self):
        store, service, _ = self.services()
        self.adopt(service)
        original = store.state.children['children'][0]
        trend = request(child.TREND_REQ, struct.pack('>ii', original['index'], 5), 140)
        self.assertEqual(result(service.handle_request(child.TREND_REQ, trend), child.TREND_RSP), 0)
        self.assertEqual(store.state.children['children'][0]['trend'], 5)

        abandon = request(child.ABANDON_REQ, struct.pack('>i', original['index']), 141)
        self.assertEqual(result(service.handle_request(child.ABANDON_REQ, abandon), child.ABANDON_RSP), 0)
        self.assertEqual(result(self.adopt(service, '新师妹', 142), child.ADOPT_RSP), 0)
        replacement = store.state.children['children'][0]
        self.assertNotEqual(replacement['rid'], original['rid'])
        self.assertEqual(replacement['trend'], 3)
        saved = self.path.read_bytes()

        replay = service.handle_request(child.TREND_REQ, trend)

        self.assertEqual(result(replay, child.TREND_RSP), -120008)
        self.assertEqual(store.state.children['children'][0]['trend'], 3)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_child_food_uses_recipe_trust_native_packets_and_no_double_charge(self):
        from native_purchase_store import Offer
        from test_child_protocol import decode as decode_child
        store, service, _ = self.services()
        store.policies[2220001] = ItemPolicy('normal', 9999, allowed_flags=(0, 1))
        self.adopt(service)
        draft = copy.deepcopy(store.state)
        draft.children['children'][0]['flavor'][0] = 1
        store._deliver(draft, Offer('feed-test', 2220001, 3, 'points', 0, 1), 1)
        store._commit(draft)
        source = next(item for item in store.state.items if item.template_id == 2220001)
        raw = request(child.FEED_REQ, struct.pack('>3i', 1, 2, source.position), 120)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            packets = service.handle_request(child.FEED_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        failure = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.FEED_RSP)
        _, status, used = decode_child(child.FEED_RSP, failure[12:])
        self.assertEqual((status, used), (0, len(failure) - 12))
        packets = service.handle_request(child.FEED_REQ, raw)
        reply = next(p for p in packets if int.from_bytes(p[4:8], 'big') == child.FEED_RSP)
        _, status, used = decode_child(child.FEED_RSP, reply[12:])
        self.assertEqual((status, used), (0, len(reply) - 12))
        self.assertEqual(struct.unpack_from('>4iBBii', reply, 12), (1, 2, source.position, 2220001, 0, 2, 10, 1))
        self.assertEqual(self.count(store, 2220001), 2)
        self.assertEqual(store.state.children['children'][0]['powers'][10][0], 1)
        saved = self.path.read_bytes()
        service.handle_request(child.FEED_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        cold = PurchaseStore(self.path, ACTOR, store.policies)
        self.assertEqual(cold.state.children, store.state.children)
        draft = copy.deepcopy(store.state)
        draft.children['children'][0]['powers'][10][0] = 400
        store._commit(draft)
        saved = self.path.read_bytes()
        service.handle_request(child.FEED_REQ, request(child.FEED_REQ, struct.pack('>3i', 1, 2, source.position), 121))
        self.assertEqual(self.path.read_bytes(), saved)


if __name__ == '__main__':
    if TYPE362_ONLY:
        run = unittest.main(argv=[sys.argv[0], '-v', '-k', 'type362'], exit=False)
        oracle_loaded = any(name.split('.')[-1] == 'current_listen_static' for name in sys.modules)
        print(f'type362 audit: blocked={TYPE362_BLOCKED!r}, oracle_loaded={oracle_loaded}', flush=True)
        raise SystemExit(not run.result.wasSuccessful() or bool(TYPE362_BLOCKED) or oracle_loaded)
    unittest.main()

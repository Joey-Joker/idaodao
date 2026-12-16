import copy
import hashlib
import json
import struct
import unittest
from unittest.mock import patch

import native_partner_catalog as catalog
import native_partner_growth as growth
import partner_protocol as protocol
import partner_state
import test_companion_care as care
from native_items import NormalItem
from native_purchase_store import ItemPolicy, PurchaseStore
from test_offline_companion_progression import ACTOR, request, result
from test_partner_protocol import decode, OUTPUT


class PartnerEquipmentEffectsTests(unittest.TestCase):
    setUp = care.CompanionCareTests.setUp
    services = care.CompanionCareTests.services

    def test_active_special_ids_reach_original_decoder_without_flat_buff_attributes(self):
        item = dict(template_id=20101, id=123, partner_id=11)
        record = growth.equipment_record(item)
        self.assertEqual([row['tid'] for row in record['accessories']],
                         [296, 297, 298, 299, 300, 486, 366])
        body = protocol.equipment_record(record)
        cpu, status, used = decode(0x3ab70d0, body)
        self.assertEqual((status, used), (0, len(body)))
        self.assertEqual(cpu.read(OUTPUT + 13, 4), 7)
        for index, tid in ((5, 486), (6, 366)):
            row = record['accessories'][index]
            self.assertEqual(row, dict(tid=tid, prime_values=[0.0] * 8,
                                       common_attrs=[], play_type=0))
            base = OUTPUT + 17 + 101 * index
            self.assertEqual(cpu.read(base, 4), tid)
            self.assertEqual(struct.unpack('<8f', cpu.bytes(base + 6, 32)), (0.0,) * 8)
            self.assertEqual(cpu.read(base + 38, 2), 0)
        progression = partner_state.new_partner()
        before = growth.project_record(11, progression)
        after = growth.project_record(11, progression, [dict(item, slot=3)])
        self.assertEqual(after['expedition_zhanli'] - before['expedition_zhanli'], 3500)
        self.assertEqual([after['prime_attrs'][i][1] - before['prime_attrs'][i][1] for i in range(8)],
                         [4500.0] * 5 + [0.0] * 3)

    def test_all_templates_preserve_attributes_and_exclude_retired_special_ids(self):
        baseline = json.loads((catalog.RESOURCE_DIR /
                               'partner_equipment_effects_20261125_evidence.json').read_text(encoding='utf-8'))
        changed, retired_only = [], []
        for tid, template in catalog.equipment().items():
            with self.subTest(tid=tid):
                record = growth.equipment_record(dict(template_id=tid, id=123, partner_id=11))
                self.assertEqual({k: str(v) for k, v in growth.equipment_attributes(tid).items()},
                                 baseline['before_templates'][str(tid)]['attributes'])
                emitted = [row['tid'] for row in record.get('accessories', [])]
                expected = []
                for field in ('nAdvanAccessRandomPoolId', 'nExpedAccessRandomPoolId'):
                    for accessory_id in growth.pool_accessory_ids(int(template.get(field, '0'))):
                        if '已失效' not in growth.equipment_accessories()[accessory_id]['szName']:
                            expected.append(accessory_id)
                basic = baseline['before_templates'][str(tid)]['accessory_ids']
                self.assertEqual(emitted, basic + expected)
                self.assertLessEqual(len(emitted), 8)
                body = protocol.equipment_record(record)
                _, status, used = decode(0x3ab70d0, body)
                self.assertEqual((status, used), (0, len(body)))
                if expected:
                    changed.append(tid)
                else:
                    self.assertEqual(hashlib.sha256(body).hexdigest(),
                                     baseline['before_templates'][str(tid)]['wire_sha256'])
                    if template.get('nExpedAccessRandomPoolId'):
                        retired_only.append(tid)
        self.assertEqual(len(changed), 26)
        self.assertEqual(len(retired_only), 26)

    def test_equipment_list_and_relogin_keep_display_projection_read_only(self):
        store, _, service = self.services()
        draft = copy.deepcopy(store.state)
        draft.partners['equipment'] = [dict(id=1, template_id=20101, partner_id=0, slot=3, quality=3)]
        store._commit(draft)
        saved = self.path.read_bytes()
        raw = request(protocol.EQUIP_LIST_REQ, struct.pack('>i', 0), 70)
        packets = service.handle_request(protocol.EQUIP_LIST_REQ, raw)
        self.assertEqual(result(packets, protocol.EQUIP_LIST_RSP), 0)
        packet = next(p for p in packets if int.from_bytes(p[4:8], 'big') == protocol.EQUIP_LIST_RSP)
        cpu, status, used = decode(0x3b9d970, packet[8:])
        self.assertEqual((status, used), (0, len(packet) - 8))
        # 联合包 selector、结果和装备数各4字节，随后是原装备对象。
        self.assertEqual(cpu.read(OUTPUT + 12 + 13, 4), 7)
        self.assertEqual([cpu.read(OUTPUT + 12 + 17 + 101 * i, 4) for i in (5, 6)], [486, 366])
        self.assertEqual(self.path.read_bytes(), saved)
        reloaded = PurchaseStore(self.path, ACTOR, store.policies)
        self.assertEqual(reloaded.state.partners, store.state.partners)
        cold_store, _, cold_service = self.services()
        self.assertEqual(cold_service.handle_request(protocol.EQUIP_LIST_REQ, raw), packets)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(cold_store.state.partners, store.state.partners)

    def test_forge_rollback_wear_extract_and_import_keep_special_ids(self):
        store, _, service = self.services()
        for tid in (3332173, 3332159):
            store.policies[tid] = ItemPolicy('normal', 1, allowed_flags=(0, 1))
        draft = copy.deepcopy(store.state)
        draft.items.append(NormalItem(3332173, 4, 1, 3, flags=1))
        draft.partners['owned']['11'] = partner_state.new_partner()
        store._commit(draft)
        raw = request(protocol.FORGE_REQ, struct.pack('>BiiB', 1, 20101, 1, 0), 80)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            packets = service.handle_request(protocol.FORGE_REQ, raw)
        self.assertEqual(result(packets, protocol.FORGE_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(store.state.partners['equipment'], [])
        packets = service.handle_request(protocol.FORGE_REQ, raw)
        self.assertEqual(result(packets, protocol.FORGE_RSP), 0)
        forged = growth.equipment_record(store.state.partners['equipment'][0])
        self.assertEqual([row['tid'] for row in forged['accessories'][-2:]], [486, 366])
        packet = next(p for p in packets if int.from_bytes(p[4:8], 'big') == protocol.FORGE_RSP)
        cpu, status, used = decode(0x3b9d970, packet[8:])
        self.assertEqual((status, used), (0, len(packet) - 8))
        self.assertEqual(cpu.read(OUTPUT + 12 + 13, 4), 7)
        saved = self.path.read_bytes()
        service.handle_request(protocol.FORGE_REQ, raw)
        self.assertEqual(self.path.read_bytes(), saved)
        for seq, eid in ((81, 1), (82, 0)):
            wear = request(protocol.WEAR_REQ, struct.pack('>3i', 11, 3, eid), seq)
            self.assertEqual(result(service.handle_request(protocol.WEAR_REQ, wear), protocol.WEAR_RSP), 0)
            self.assertEqual([row['tid'] for row in
                              growth.equipment_record(store.state.partners['equipment'][0])['accessories'][-2:]],
                             [486, 366])
        extract = request(protocol.EXTRACT_REQ, struct.pack('>2i', 1, 1), 83)
        self.assertEqual(result(service.handle_request(protocol.EXTRACT_REQ, extract), protocol.EXTRACT_RSP), 0)
        self.assertEqual(store.state.partners['equipment'], [])
        item = next(item for item in store.state.items if item.template_id == 3332159)
        use = request(0x3e80, struct.pack('>BBHBIHHHi', 3, 2, item.position, 0, 0, 1, 0, 0, 123), 84)
        service.handle_request(0x3e80, use)
        self.assertEqual(growth.equipment_record(store.state.partners['equipment'][0]), dict(forged, id=2))
        saved = self.path.read_bytes()
        service.handle_request(0x3e80, use)
        cold = PurchaseStore(self.path, ACTOR, store.policies)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(cold.state.partners, store.state.partners)


if __name__ == '__main__':
    unittest.main()

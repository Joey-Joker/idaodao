import copy
import math
import struct
import unittest
from unittest.mock import patch

import test_companion_care as care
from test_offline_companion_progression import result
from test_partner_protocol import decode, OUTPUT, info
import native_partner_catalog as catalog
import native_partner_growth as growth
import native_lingshi_catalog as lingshi
import partner_state
import partner_protocol as protocol


class PartnerAccessoryTests(unittest.TestCase):
    setUp = care.CompanionCareTests.setUp
    services = care.CompanionCareTests.services
    forge = care.CompanionCareTests.forge

    def decode_equipment(self, record):
        body = protocol.equipment_record(record)
        cpu, status, used = decode(0x3ab70d0, body)
        self.assertEqual((status, used), (0, len(body)))
        self.assertEqual(cpu.read(OUTPUT + 0x339, 1), record['bound'])
        self.assertEqual(cpu.read(OUTPUT + 0x33a, 2), record['sell_times'])
        self.assertEqual(cpu.read(OUTPUT + 0x33c, 4), record['trade_limit'])
        return cpu

    def assert_guarantees(self, packet, expected):
        mid = int.from_bytes(packet[4:8], 'big')
        self.assertIn(mid, (protocol.LIST_RSP, protocol.FORGE_RSP))
        cpu, status, used = decode(0x3b9d970, packet[8:])
        self.assertEqual((status, used), (0, len(packet) - 8))
        start = OUTPUT + 4 + (0x372e8 if mid == protocol.LIST_RSP else 0x4108)
        self.assertEqual(cpu.read(start, 4), len(expected))
        self.assertEqual([struct.unpack('<iii', cpu.bytes(start + 4 + 12*i, 12))
                          for i in range(len(expected))], expected)

    def test_all_equipment_templates_decode_in_original_format(self):
        counts = [0, 0]
        for tid, template in catalog.equipment().items():
            with self.subTest(tid=tid):
                record = growth.equipment_record(dict(template_id=tid, id=123, partner_id=11))
                cpu = self.decode_equipment(record)
                kind = int(template.get('bWithAccessory') == 'TRUE')
                counts[kind] += 1
                self.assertEqual(cpu.read(OUTPUT + 12, 1), kind)
                self.assertEqual(struct.unpack('<iii', cpu.bytes(OUTPUT, 12)), (tid, 123, 11))
                if not kind:
                    continue
                self.assertEqual(cpu.read(OUTPUT + 13, 4), len(record['accessories']))
                for i, row in enumerate(record['accessories']):
                    base = OUTPUT + 17 + 101*i
                    self.assertEqual(cpu.read(base, 4), row['tid'])
                    self.assertEqual(cpu.read(base + 4, 2), 8)
                    self.assertEqual(struct.unpack('<8f', cpu.bytes(base + 6, 32)), tuple(row['prime_values']))
                    self.assertEqual(cpu.read(base + 38, 2), len(row['common_attrs']))
                    for j, (kind, value) in enumerate(row['common_attrs']):
                        actual_kind, actual = struct.unpack('<hf', cpu.bytes(base + 40 + j*6, 6))
                        self.assertEqual(actual_kind, kind)
                        self.assertAlmostEqual(actual, value, places=5)
                    self.assertEqual(cpu.read(base + 100, 1), 0)
        self.assertEqual(counts, [140, 68])

    def test_known_basic_pools_keep_ids_values_and_attribute_totals(self):
        attack = growth.equipment_record(dict(template_id=20013, id=1, partner_id=0))['accessories']
        self.assertEqual([row['tid'] for row in attack], [1, 2, 11, 13, 14])
        self.assertEqual(attack[0]['common_attrs'], [(growth.secondary_ids()['waigong_atk_min'], 4200.0),
                                                   (growth.secondary_ids()['waigong_atk_max'], 4200.0)])
        self.assertEqual(attack[2]['common_attrs'], [(growth.secondary_ids()['hit_rate'], 0.96)])
        primary = growth.equipment_record(dict(template_id=20084, id=2, partner_id=0))['accessories']
        self.assertEqual([row['tid'] for row in primary], [258, 259, 260, 261, 262])
        for index, row in zip((0, 2, 1, 4, 3), primary):
            self.assertEqual(row['prime_values'], [3168.0 if j == index else 0.0 for j in range(8)])
            self.assertEqual(row['common_attrs'], [])
        self.assertEqual(growth.equipment_attributes(20084), dict.fromkeys(growth.PRIMES[:5], 3168))
        # 高级/神思按原池ID展示，触发效果尚未接入，属性载荷保持为零。
        special = growth.equipment_record(dict(template_id=20101, id=3, partner_id=0))['accessories']
        self.assertEqual([row['tid'] for row in special], [296, 297, 298, 299, 300, 486, 366])
        for row in special[5:]:
            self.assertEqual(row['prime_values'], [0.0] * 8)
            self.assertEqual(row['common_attrs'], [])
            self.assertEqual(row['play_type'], 0)

    def test_advanced_and_expedition_pools_add_expedition_rating(self):
        self.assertEqual(growth.equipment_attributes(20101)['expedition_zhanli'], 3500)
        progression = partner_state.new_partner()
        before = growth.project_record(11, progression)['expedition_zhanli']
        equipment = [dict(id=1, partner_id=11, slot=0, template_id=20101)]
        after = growth.project_record(11, progression, equipment)['expedition_zhanli']
        self.assertEqual(after, before + 3500)

    def test_special_pool_ratings_cover_all_matching_templates(self):
        pool_rows = {int(row['iPoolId']): row for row in lingshi.tables()['RandomPoolTable']}
        equipment_rows = growth.equipment_accessories()
        matched_templates = 0
        for template_id, template in catalog.equipment().items():
            selected_ids = []
            for field in ('nAdvanAccessRandomPoolId', 'nExpedAccessRandomPoolId'):
                pool_id = int(template.get(field, '0'))
                if not pool_id:
                    continue
                pool = pool_rows[pool_id]
                selected = sorted(lingshi.original_pool(pool_id), key=lambda pair: -pair[1])
                selected_ids.extend(accessory_id for accessory_id, _ in selected[:int(pool['iOutputNum'])])
            if not selected_ids:
                continue
            matched_templates += 1
            expected = sum(int(equipment_rows[accessory_id].get('nExpeditionZhanli', '0'))
                           for accessory_id in selected_ids)
            actual = growth.equipment_attributes(template_id).get('expedition_zhanli', 0)
            self.assertEqual(actual, expected, template_id)
        self.assertEqual(matched_templates, 52)

    def test_native_accessory_offsets_and_mixed_list(self):
        record = dict(tid=20084, id=7, partner_id=11, bound=1, sell_times=2, trade_limit=1794900060,
                      accessories=[dict(tid=258, prime_values=[0.0, 12.5, 0.0, 0.0, 0.0, 0.0, 0.0, 33.25],
                                        common_attrs=[(0, 45.5), (168, 9.25)], play_type=2)])
        cpu = self.decode_equipment(record)
        base = OUTPUT + 17
        self.assertEqual(cpu.read(base, 4), 258)
        self.assertEqual(struct.unpack('<8f', cpu.bytes(base + 6, 32)), tuple(record['accessories'][0]['prime_values']))
        self.assertEqual(struct.unpack('<hfhf', cpu.bytes(base + 40, 12)), (0, 45.5, 168, 9.25))
        self.assertEqual(cpu.read(base + 100, 1), 2)
        data = info()
        data['equipment'].append(record)
        packet = protocol.build_list(data)
        cpu, status, used = decode(0x3b9d970, packet[8:])
        self.assertEqual((status, used), (0, len(packet) - 8))
        self.assertEqual(cpu.read(OUTPUT + 4 + 0x225c8 + 0x340 + 12, 1), 1)
        self.assertEqual(cpu.read(OUTPUT + 4 + 0x36ac8, 4), data['equipment_cur_id'])

    def test_accessory_capacity_nonfinite_and_truncation(self):
        record = growth.equipment_record(dict(template_id=20084, id=1, partner_id=0))
        one = dict(record, accessories=record['accessories'][:1])
        body = protocol.equipment_record(one)
        for length in range(len(body)):
            _, status, _ = decode(0x3ab70d0, body[:length])
            self.assertNotEqual(status, 0, length)
        for key, values in [('prime_values', [0.0]*9), ('common_attrs', [(0, 0.0)]*11),
                            ('prime_values', [math.nan]), ('common_attrs', [(0, math.inf)])]:
            invalid = copy.deepcopy(one)
            invalid['accessories'][0][key] = values
            with self.assertRaises(ValueError):
                protocol.equipment_record(invalid)
        with self.assertRaises(ValueError):
            protocol.equipment_record(dict(one, accessories=one['accessories']*9))

    def test_guarantees_sync_initial_forge_replay_and_reload(self):
        store, _, service = self.services()
        self.assert_guarantees(service.initial(), [(1, 0, 0), (2, 0, 0), (3, 0, 0)])
        with patch('partner_gameplay.randbelow', return_value=0):
            packets = self.forge(service, 119, 3)
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') in (protocol.LIST_RSP, protocol.FORGE_RSP):
                self.assert_guarantees(packet, [(1, 0, 0), (2, 3, 3), (3, 0, 0)])
        with patch('partner_gameplay.randbelow', return_value=0):
            self.forge(service, 120, seq=3)
        saved = self.path.read_bytes()
        with patch('partner_gameplay.randbelow', side_effect=AssertionError('重复请求不应重抽')):
            packets = self.forge(service, 119, 3)
        self.assertEqual(self.path.read_bytes(), saved)
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') in (protocol.LIST_RSP, protocol.FORGE_RSP):
                self.assert_guarantees(packet, [(1, 0, 0), (2, 0, 4), (3, 0, 0)])
        cold, _, restored = self.services()
        self.assertEqual(cold.state.partners, store.state.partners)
        self.assert_guarantees(restored.initial(), [(1, 0, 0), (2, 0, 4), (3, 0, 0)])

    def test_failed_forge_reports_committed_counters_and_retry_resets(self):
        store, _, service = self.services()
        with patch('partner_gameplay.randbelow', return_value=0):
            self.forge(service, 115, 9)
        saved = self.path.read_bytes()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            packets = self.forge(service, 116, seq=3)
        self.assertEqual(result(packets, protocol.FORGE_RSP), -120008)
        self.assertEqual(self.path.read_bytes(), saved)
        self.assert_guarantees(packets[0], [(1, 9, 0), (2, 0, 0), (3, 0, 0)])
        with patch('partner_gameplay.randbelow', return_value=0):
            packets = self.forge(service, 116, seq=3)
        self.assertEqual(result(packets, protocol.FORGE_RSP), 0)
        self.assertEqual(store.state.partners['equipment'][-1]['quality'], 2)
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') in (protocol.LIST_RSP, protocol.FORGE_RSP):
                self.assert_guarantees(packet, [(1, 0, 0), (2, 0, 0), (3, 0, 0)])


if __name__ == '__main__':
    unittest.main()

import struct
import unittest

import native_partner_growth
import partner_state
from achievement_catalog import catalog
from achievement_progress import Conditions
from native_purchase_store import State


class PartnerAchievementPowerTests(unittest.TestCase):
    def test_owned_partner_power_is_unavailable_without_authoritative_rating(self):
        partner_id = 11
        progression = dict(partner_state.new_partner(), level=64)
        state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        state.partners['owned'][str(partner_id)] = progression
        state.partners['equipment'] = []
        role = dict(career=5, level=150)
        requirement = catalog()['requirements']['27211']

        before = Conditions(state, role)
        self.assertIsNone(before.value(requirement))
        self.assertFalse(before.term(27211, 5000))

        state.partners['owned'][str(partner_id)], _ = native_partner_growth.train(
            progression, partner_id, 1, [(3330203, 1)], role['level'])
        progression = state.partners['owned'][str(partner_id)]
        packet_record = native_partner_growth.project_record(
            partner_id, progression, state.partners['equipment'])
        after = Conditions(state, role)
        self.assertEqual(packet_record['zhanli'], 5067)
        self.assertIsNone(after.value(requirement))
        self.assertNotIn(27211, after.values())
        self.assertFalse(after.term(27211, 5000))
        self.assertFalse(after.eligible(catalog()['definitions']['270220'], 0))

        from native_achievements import initial_packets
        packets = initial_packets(state, role, now=0)
        initial = next(packet for packet in packets if int.from_bytes(packet[4:8], 'big') == 0x1D6B)
        completed_count, = struct.unpack_from('>I', initial, 20)
        offset = 24 + 8 * completed_count
        level_count, = struct.unpack_from('>I', initial, offset)
        offset += 4 + 12 * level_count
        requirement_count, = struct.unpack_from('>I', initial, offset)
        offset += 4
        values = {}
        for _ in range(requirement_count):
            requirement_id, wide = struct.unpack_from('>Ii', initial, offset)
            offset += 8
            values[requirement_id] = struct.unpack_from('>Q' if wide else '>I', initial, offset)[0]
            offset += 8 if wide else 4
        self.assertNotIn(27211, values)

        refreshed = set()
        for packet in packets:
            if int.from_bytes(packet[4:8], 'big') == 0x1D79:
                count, = struct.unpack_from('>i', packet, 12)
                refreshed.update(struct.unpack_from(f'>{count}I', packet, 16))
        self.assertNotIn(27211, refreshed)

    def test_locked_partner_has_zero_power(self):
        state = State([], {0: (100, 100), 1: (100, 100)}, {}, {}, {})
        self.assertEqual(Conditions(state, dict(career=5, level=150)).value(
            catalog()['requirements']['27211']), 0)


if __name__ == '__main__':
    unittest.main()

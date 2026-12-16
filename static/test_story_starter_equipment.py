import copy
import json
from pathlib import Path
import re
import struct
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parent


class StarterEquipmentSourceTests(unittest.TestCase):
    def test_all_fourteen_profiles_include_every_original_starter_item_in_its_slot(self):
        text = (ROOT / 'careers/StarterEquipmentConfig.xml').read_text('utf8')
        table = ET.fromstring(re.sub(r'\[([^\]]+)\]', r'\1', text))
        profiles = json.loads((ROOT / 'careers/equipment_profiles.json').read_text('utf8'))['profiles']
        items = json.loads((ROOT / 'equipment/catalog.json').read_text('utf8'))['items']
        seen = set()
        for row in table.iter('m_Items'):
            if 'nCareer' not in row.attrib:
                continue
            career = row.attrib['nCareer']
            seen.add(career)
            arrays = [[int(item.attrib['v']) for item in row.findall(
                f'./dwBodyItemID{i}Array/dwBodyItemID{i}Array')] for i in (1, 2, 3)]
            with self.subTest(career=career):
                self.assertEqual(arrays[0], arrays[1])
                self.assertEqual(arrays[0], arrays[2])
                actual = profiles[career]['equipment']
                self.assertEqual([item['template_id'] for item in actual], arrays[0])
                for item in actual:
                    original = items[str(item['template_id'])]
                    self.assertEqual(original['allowed_slots'], [item['position']])
                    self.assertIn(item['container'], original['allowed_containers'])
                    self.assertEqual(item['durability'], original['durability'])
                    self.assertEqual(original['level_min'], 1)
                    self.assertEqual(original['martial_art_demand'], [int(career)])
        self.assertEqual(seen, {str(career) for career in range(14)})


class StarterEquipmentSessionTests(unittest.TestCase):
    def setUp(self):
        from static.test_career_session_integration import CareerSessionTests
        self.flow = CareerSessionTests()
        self.flow.setUp()
        self.addCleanup(self.flow.tearDown)
        self.addCleanup(lambda: self.flow.session.close())

    def test_original_armor_is_received_once_and_survives_cold_reselection(self):
        from static.test_career_session_integration import op, partner_request
        for career in (9, 11, 12):
            with self.subTest(career=career):
                role = self.flow.create(career)
                packets = self.flow.select(self.flow.session, role)
                self.flow.assert_packets(packets, role)
                session = self.flow.session
                session.handle_request(0xd47, partner_request(0xd47, role['actor_id'],
                                       struct.pack('>III', session.travel.location['map_id'], 0, 0)))
                store = session.active[2].store
                before = copy.deepcopy(store.state)
                self.assertEqual([item.position for item in before.equipped], [0, 1, 4, 6, 8])
                self.assertEqual(len({item.guid for item in before.equipped}), 5)
                self.assertEqual(role['level'], 1)
                session.close()
                self.flow.session = self.flow.fresh()
                self.flow.login(self.flow.session)
                packets = self.flow.select(self.flow.session, role)
                self.flow.assert_packets(packets, role)
                restored = self.flow.session.active[2].store.state
                self.assertEqual(restored.equipped, before.equipped)
                self.assertEqual(restored.items, before.items)
                self.assertEqual(restored.wallets, before.wallets)
                self.assertEqual(restored.actor_experience, before.actor_experience)
                self.assertEqual(restored.story_opening, before.story_opening)
                self.assertTrue(any(op(packet) == 0x3e82 for packet in packets))

    def test_existing_two_weapon_save_keeps_its_equipment_on_reselection(self):
        role = self.flow.create(9)
        self.flow.select(self.flow.session, role)
        store = self.flow.session.active[2].store
        legacy = copy.deepcopy(store.state)
        legacy.equipped = [item for item in legacy.equipped if item.position in (0, 1)]
        store._commit(legacy)
        self.flow.session.close()
        self.flow.session = self.flow.fresh()
        self.flow.login(self.flow.session)
        self.flow.select(self.flow.session, role)
        restored = self.flow.session.active[2].store.state
        self.assertEqual(restored.equipped, legacy.equipped)
        self.assertEqual(restored.items, legacy.items)
        self.assertEqual(restored.wallets, legacy.wallets)
        self.assertEqual(restored.actor_experience, legacy.actor_experience)


if __name__ == '__main__':
    unittest.main()

import copy
import random
import struct
import unittest
from unittest.mock import Mock, patch

import test_fashion_spatial_cast as fixture
from fashion_mahjong_draw import JACKET, LEAVES, MARKER, ROOT, SELECTOR, pick, selector_row
from fashion_protocol import build_set_wire
from literal_skill_books import material
from native_buff_protocol import build_buff_add, build_buff_remove


class MahjongDrawTests(unittest.TestCase):
    sample = fixture.SpatialTests.sample

    def start(self):
        fixture.SpatialTests.start(self, ROOT)
        self.e.cosmetic_rng.seed(1)

    def request(self, spell=ROOT, flow=1):
        self.sample()
        return self.c.handle_request(0x172, fixture.request(spell, flow, actor=self.owner))

    def equip(self, index):
        body = struct.pack('>BBi', 3, index, 0)
        request = struct.pack('>IIQQI', 28 + len(body), 0x48a, 0, self.owner, 0x48a) + body
        out = self.c.handle_request(0x48a, request)
        self.assertTrue(any(packet[4:8] == bytes.fromhex('0000048b') and not int.from_bytes(packet[12:16], 'big')
                            for packet in out))
        return out

    def add_outfit(self):
        outfit = copy.deepcopy(self.store.state)
        ids = [0] * 35
        ids[2] = JACKET
        outfit.fashion_owned[JACKET] = 0
        outfit.fashion_sets[1] = build_set_wire(ids).hex()
        self.store._commit(outfit)
        self.mall._restore()

    def test_worn_jacket_draw_clears_old_tiles_and_uses_one_committed_draw(self):
        self.start()
        rng = self.e.cosmetic_rng.getstate()
        self.request()
        self.assertFalse(self.e.last_result['accepted'])
        self.assertEqual(self.e.cosmetic_rng.getstate(), rng)
        self.add_outfit()
        self.equip(1)
        self.assertIn(JACKET, self.c.profile['_literal_fashion_equipped'])

        trial = random.Random(1)
        first_roll = trial.randint(0, 99)
        self.assertEqual(first_roll, 17)
        direct = self.request(LEAVES[1], 2)
        old = self.e.state['buffs'][str(self.owner)]['401600']
        self.assertIn(build_buff_add(self.owner, 401600, self.owner, old['serial'], 0,
                                     run_forever=True), direct)
        self.assertEqual(self.e.cosmetic_rng.getstate(), trial.getstate())
        self.assertEqual(self.request(LEAVES[1], 2), [])
        self.assertEqual(self.e.cosmetic_rng.getstate(), trial.getstate())

        before = copy.deepcopy(self.e.state)
        authority = self.e.authority

        def fail(action, proposal):
            if action == 'commit':
                raise OSError('failed test write')
            return authority(action, proposal)

        with patch.object(self.e, 'authority', side_effect=fail):
            rejected = self.request(flow=3)
        self.assertFalse(self.e.last_result['accepted'])
        self.assertFalse(any(packet[4:8] in (bytes.fromhex('00000161'), bytes.fromhex('00000162'))
                             for packet in rejected))
        self.assertEqual(self.e.state, before)
        self.assertEqual(self.e.cosmetic_rng.getstate(), trial.getstate())

        self.assertEqual((trial.randint(0, 99), trial.randint(0, 99)), (72, 97))
        accepted = self.request(flow=3)
        self.assertTrue(self.e.last_result['accepted'], self.e.last_result)
        active = self.e.state['buffs'][str(self.owner)]
        new = active['401611']
        self.assertEqual(set(map(int, active)), {MARKER, 401636, 401611})
        self.assertEqual(active['401636']['until'], self.now + 2.5)
        remove = build_buff_remove(self.owner, 401600, old['serial'])
        add = build_buff_add(self.owner, 401611, self.owner, new['serial'], 0, run_forever=True)
        self.assertIn(remove, accepted)
        self.assertIn(add, accepted)
        self.assertLess(accepted.index(remove), accepted.index(add))
        self.assertEqual(self.e.cosmetic_rng.getstate(), trial.getstate())
        self.request(SELECTOR, 4)
        self.assertEqual(self.e.cosmetic_rng.getstate(), trial.getstate())
        self.equip(0)
        cleanup = self.c.accepted_combat(self.c.active[0].poll_replies())
        self.assertIn(build_buff_remove(self.owner, 401611, new['serial']), cleanup)
        self.assertFalse(self.e.state['buffs'].get(str(self.owner)))

    def test_original_selector_and_all_seventeen_tile_intervals(self):
        expected = [((0, 33), LEAVES[0]), ((34, 66), LEAVES[1]), ((67, 99), LEAVES[2])]
        rows = material()['rows']
        sets = [selector_row(), *(rows[leaf] for leaf in LEAVES)]
        five = ((0, 20), (21, 40), (41, 60), (61, 80), (81, 99))
        seven = ((0, 14), (15, 28), (29, 42), (43, 56), (57, 70), (71, 85), (86, 99))
        for row, cases in zip(sets, (expected, list(zip(five, range(401595, 401600))),
                                     list(zip(five, range(401600, 401605))),
                                     list(zip(seven, range(401605, 401612)))), strict=True):
            for endpoints, selected in cases:
                for value in endpoints:
                    with self.subTest(skill=row['id'], roll=value):
                        rng = Mock()
                        rng.randint.return_value = value
                        actual, ops = pick(row, rng)
                        rng.randint.assert_called_once_with(0, 99)
                        self.assertEqual((actual, int(ops[0]['arguments'][2]['value'])), (value, selected))

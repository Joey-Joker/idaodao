"""原整套染色条件、保存槽、真实染色事务与重载回归。"""
from copy import deepcopy
import struct
import unittest
from unittest.mock import patch

from achievement_catalog import catalog
from achievement_dyes import catalog as dye_catalog
from achievement_progress import Conditions
from fashion_dye_protocol import EMPTY_DYE
from native_purchase_store import PurchaseStore, State

PARTS = (1318, 1319, 1320, 1321)


def basic(bits=3, values=(0.566, 0.687, 0.5, 0.25)):
    return struct.pack('>BB4fQi', 1, bits, *values, 0, 0).hex()


class DyeConditionTests(unittest.TestCase):
    def state(self, wire):
        state = State([], {0:(100,100),1:(100,100)}, {}, {}, {})
        state.fashion_dyes = {fid:dict(flag=1, current=EMPTY_DYE.hex(), saved=[wire] + [None] * 15)
                              for fid in PARTS}
        return state

    def value(self, state, rid=23686):
        return Conditions(state, dict(career=5, level=150)).value(catalog()['requirements'][str(rid)])

    def test_all_original_dye_requirements_resolve_real_set_parts_and_ranges(self):
        data = dye_catalog()
        self.assertEqual((len(data['sets']), len(data['ranges'])), (903, 87))
        for req in catalog()['requirements'].values():
            if req['eAchvReqType'] not in (193, 194):
                continue
            parts = data['sets'][str(req['iAchvReqParam1'])]
            self.assertEqual(set(parts['parts']), set(parts['check_order']))
            self.assertEqual(len(parts['parts']), 4)
            if req['eAchvReqType'] == 193:
                self.assertIn(str(req['iAchvReqParam2']), data['ranges'])

    def test_saved_slots_require_all_parts_but_slot_numbers_can_differ(self):
        state = self.state(basic())
        self.assertEqual(self.value(state), 1)
        state.fashion_dyes[1319]['saved'] = [None] * 15 + [basic()]
        self.assertEqual(self.value(state), 1)
        del state.fashion_dyes[1321]
        self.assertEqual(self.value(state), 0)

    def test_current_color_and_partial_dye_never_replace_saved_whole_set(self):
        state = self.state(basic())
        state.fashion_dyes[1318]['saved'] = [None] * 16
        state.fashion_dyes[1318]['current'] = basic()
        self.assertEqual(self.value(state), 0)
        state.fashion_dyes[1318]['saved'][0] = basic(values=(0.7,0.687,0.5,0.25))
        self.assertEqual(self.value(state), 0)
        state.fashion_dyes[1318]['saved'][0] = basic()
        state.fashion_dyes[1321]['flag'] = 0
        self.assertEqual(self.value(state), 0)

    def test_original_basic_mask_and_active_components_are_exact(self):
        self.assertEqual(self.value(self.state(basic(bits=7))), 0)
        self.assertEqual(self.value(self.state(basic(bits=1))), 0)
        self.assertEqual(self.value(self.state(basic(values=(0.58,0.687,0.5,0.25)))), 0)
        state = self.state(basic())
        state.fashion_dyes[1318]['saved'][0] = basic(values=(0.566001,0.687,0.5,0.25))
        self.assertEqual(self.value(state), 0)

    def test_reversed_girl_range_endpoints_still_allow_original_target_color(self):
        self.assertLess(*dye_catalog()['ranges']['61'][0])
        state = self.state(basic(values=(0.566,0.612,0.5,0.25)))
        self.assertEqual(self.value(state, 24247), 1)
        state = self.state(basic(values=(0.56,0.612,0.5,0.25)))
        self.assertEqual(self.value(state, 24247), 0)
        state = self.state(basic(values=(0.566,0.62,0.5,0.25)))
        self.assertEqual(self.value(state, 24247), 0)

    def test_original_config_target_uses_last_part_after_common_palette_check(self):
        preset = lambda cid: (struct.pack('>Bi', 2, cid) + bytes(33)).hex()
        state = self.state(preset(285))
        self.assertEqual(self.value(state, 23716), 0)
        state.fashion_dyes[1318]['saved'][1] = preset(288)
        self.assertEqual(self.value(state, 23716), 0)
        state.fashion_dyes[1321]['saved'][15] = preset(288)
        self.assertEqual(self.value(state, 23716), 1)
        state.fashion_dyes[1320]['saved'] = [preset(286)] + [None] * 15
        self.assertEqual(self.value(state, 23716), 0)


class DyeTransactionAchievementTests(unittest.TestCase):
    def setUp(self):
        from mall import test_fashion_dye as fixture
        from native_items import NormalItem
        self.h = fixture.DyeTests()
        self.h.setUp()
        self.addCleanup(self.h.tearDown)
        self.h.store.state.fashion_owned.update({fid:0 for fid in PARTS})
        self.h.store.state.items = [NormalItem(2490091,1,1000,0),NormalItem(2490092,2,1000,1)]
        self.h.store._commit(self.h.store.state)
        self.h.mall._restore()

    def value(self, state=None):
        return Conditions(state or self.h.store.state, dict(career=5, level=150)).value(catalog()['requirements']['23686'])

    def test_real_dye_save_replay_and_cold_reload(self):
        self.h.apply(ids=PARTS, bits=3, values=(0.566,0.687,666,666))
        self.assertEqual(self.value(), 0)
        self.h.apply(ids=PARTS, bits=3, values=(0.566,0.687,666,666), save=1, callback=124)
        self.assertEqual(self.value(), 1)
        saved = self.h.path.read_bytes()
        self.h.apply(ids=PARTS, bits=3, values=(0.566,0.687,666,666), save=1, callback=124)
        self.assertEqual(self.h.path.read_bytes(), saved)
        cold = PurchaseStore(self.h.path, self.h.store.actor, self.h.policies).state
        self.assertEqual(self.value(cold), 1)

    def test_failed_dye_commit_cannot_publish_achievement_progress(self):
        saved = self.h.path.read_bytes()
        before = deepcopy(self.h.store.state)
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('disk full')):
            replies = self.h.apply(ids=PARTS, bits=3, values=(0.566,0.687,666,666), save=1)
            self.assertEqual(len(replies), 1)
            self.assertEqual(struct.unpack_from('>iBii', replies[0], 12), (-120008, 5, 0, 123))
        self.assertEqual(self.h.path.read_bytes(), saved)
        self.assertEqual(self.h.store.state, before)
        self.assertEqual(self.value(), 0)

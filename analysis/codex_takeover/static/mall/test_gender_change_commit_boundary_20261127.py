"""临时角色验证照性CD与角色、库存属于同一双档提交边界。"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from build_create_role_probe import records_from_file
from native_items import NormalItem
import native_inventory_store
from native_purchase_store import ItemPolicy, PurchaseStore, commit_role_edit, purchase_save_guard, transaction_lock
from native_role_protocol import decode_create_request
from native_role_store import encode_roles, load_roles, save_roles
from role_appearance_store import store_path


class GenderChangeCommitBoundary(unittest.TestCase):
    def test_current_config_and_item_fields_are_not_missing(self):
        source = Path(__file__).with_name('gender_change_commit_evidence_20261127.json')
        evidence = json.loads(source.read_bytes())
        cfg = evidence['tables']['current_sfc_config']
        self.assertEqual(cfg['cost_templates'], [2490231, 2490232])
        self.assertEqual(cfg['available_genders']['7'], [1, 2])
        self.assertEqual(cfg['available_genders']['10'], [0, 1])
        self.assertNotIn('6', cfg['available_genders'])
        self.assertNotIn('11', cfg['available_genders'])
        self.assertEqual(cfg['decoded_sha256'], hashlib.sha256(bytes.fromhex(cfg['decoded_hex'])).hexdigest())
        for tid, milliseconds in ((2490231, 1800000), (2490232, 200)):
            with self.subTest(template=tid):
                item = evidence['tables']['item_rows'][str(tid)]
                self.assertEqual(item['sha256'], hashlib.sha256(bytes.fromhex(item['raw_hex'])).hexdigest())
                self.assertEqual(item['fields']['fCDLength'], milliseconds)
                for field in ('nGCDGroupIDArray', 'fGCDFactorArray', 'fGCDLengthArray'):
                    self.assertEqual(item['fields'][field], [])

    def test_each_gender_cooldown_commits_with_role_and_inventory(self):
        captured = next(raw for mid, direction, raw in records_from_file(ROOT / 'player_speed_candidate.dat')
                        if mid == 0x2f8 and direction == 1)
        create = decode_create_request(captured)
        actor = 0x1000000001
        old_model = create['model']
        new_model = ((int.from_bytes(old_model[:4], 'big') + 1) % 3).to_bytes(4, 'big') + old_model[4:]
        for tid, seconds in ((2490231, 1800.0), (2490232, .2)):
            with self.subTest(template=tid), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                role = dict(actor_id=actor, name='照性取证', model=old_model.hex(), career=create['career'],
                            level=130, map_id=100, map_x=0, map_y=0, create_time=1795700000)
                roles_path = root / 'offline_roles.json'
                save_roles(roles_path, [role])
                store = PurchaseStore(store_path(root, actor), actor,
                                      {tid: ItemPolicy('normal', 9999)},
                                      initial_items=[NormalItem(tid, 0x700000000000001, 2, 0)],
                                      wall_clock=lambda: 1795700000., mono_clock=lambda: 5000.)
                store._commit(deepcopy(store.state))
                draft = deepcopy(store.state)
                store._consume_exchange_items(draft, tid, 1)
                draft.ready_at[tid] = store.mono_clock() + seconds
                proposed_role = dict(role, model=new_model.hex(), face_request='a' * 64)
                with transaction_lock(store), purchase_save_guard:
                    commit_role_edit(store, draft, encode_roles([proposed_role]))
                self.assertAlmostEqual(store.state.ready_at[tid], 5000. + seconds)
                self.assertEqual(sum(i.count for i in store.state.items if i.template_id == tid), 1)
                self.assertFalse(list(root.glob('*.pending.json')))
                reloaded = PurchaseStore(store.path, actor, store.policies,
                                         wall_clock=store.wall_clock, mono_clock=store.mono_clock)
                self.assertEqual(sum(i.count for i in reloaded.state.items if i.template_id == tid), 1)
                self.assertAlmostEqual(reloaded.state.ready_at[tid], 5000. + seconds, places=6)
                self.assertEqual(load_roles(roles_path), [proposed_role])

    def test_both_templates_use_the_existing_item_cooldown_owner(self):
        from gift_cooldowns import limits
        from native_item_cooldowns import ITEM_CD
        for tid, seconds in ((2490231, 1800.), (2490232, .2)):
            with self.subTest(template=tid):
                self.assertEqual(native_inventory_store.COOLDOWNS[tid], seconds)
                self.assertEqual(ITEM_CD[tid]['individual_ms'], round(seconds * 1000))
                self.assertEqual(ITEM_CD[tid]['groups'], ())
                self.assertNotIn(tid, limits())


if __name__ == '__main__':
    unittest.main(verbosity=2)

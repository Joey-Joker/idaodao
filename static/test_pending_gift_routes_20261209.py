"""批量实开phase282中已接入的随机、奇珍奖励和奇珍背包来源。"""
from pathlib import Path
from threading import RLock
from types import SimpleNamespace
import json
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gift_catalog import load_catalog
from gift_inventory_rules import resources as inventory_resources
from native_gifts import Gifts
from native_items import NormalItem
from native_mall import Mall
from native_mall_catalog import MallCatalog
from native_purchase_store import PurchaseStore

WORKLIST = ROOT / 'phase283_gift_route_acceptance_20261209/phase282_worklist_before_phase283.json'
REMAINING = ROOT / 'phase284_simple_gift_routes_20261209/worklist_before.json'
SOURCE_ROWS = ROOT / 'static/gifts/item_gift_rows.json'
ACTOR = 281475032260659
RANDOM_MODES = {'native_cached_random', 'local_role_controlled_cached_groups'}
EXPECTED_MODES = {
    'native_cached_random': 135,
    'local_role_controlled_cached_groups': 41,
    'native_charm_reward': 43,
    'native_rare_bag': 22,
}


def request(tick):
    body = struct.pack('>BBHBIHHHi', 3, 2, 7, 0, 0, 1, 0, 0, 77)
    return struct.pack('>IIIIQI', 28 + len(body), 0x3e80, 0, tick, ACTOR, 0x3e80) + body


def result_code(packets):
    return struct.unpack_from('>i', packets[-1], 13)[0]


def pool_ids(value):
    found = set()
    if isinstance(value, dict):
        if 'pool_id' in value:
            found.add(str(value['pool_id']))
        for child in value.values():
            found.update(pool_ids(child))
    elif isinstance(value, list):
        for child in value:
            found.update(pool_ids(child))
    return found


def family_context(mall):
    from gift_family_wine_rules import resources as wine_resources

    region = wine_resources()['region']
    point = (region['x'], region['y'])

    class Terrain:
        def player_sample(self, scene, actor, map_id):
            if map_id != region['map_id']:
                return None
            return {'position': (*point, 0, region['layer']), 'physical_position': point}

    terrain = Terrain()
    social = SimpleNamespace(lock=RLock(), mall=mall,
        family_for=lambda actor: {'id': region['instance_id']})

    def wine_scores(family_id, *, current_social=None):
        state = mall.store.state.social if current_social is None else current_social
        score = state['wine_scores'].get(f'{family_id:016x}', 0)
        return {ACTOR: score} if score else {}

    social.wine_scores = wine_scores
    return SimpleNamespace(
        social=social, role={'actor_id': ACTOR}, player_combat=None,
        active=[SimpleNamespace(entry_skills=None)], scene_ready=True,
        instances=SimpleNamespace(context={
            'map_id': region['map_id'], 'plane_id': region['plane'], 'phase': 'active'}),
        instance_id=0,
        travel=SimpleNamespace(deadline=None, terrain=terrain, location={'map_id': region['map_id']}),
        npcs=SimpleNamespace(scene=None, terrain=terrain),
    )


def region_context(row):
    required = row.get('required_region')
    if required is None:
        return None
    map_id = required['map_id']
    areas = inventory_resources()['region_areas'][f"{map_id}:{required['area_id']}"]
    area = areas[0]
    point = (area['x'], area['y'])

    class Terrain:
        def player_sample(self, scene, actor, requested_map):
            if requested_map != map_id:
                return None
            return {'position': point}

    terrain = Terrain()
    return SimpleNamespace(scene_ready=True, instance_id=0,
        travel=SimpleNamespace(deadline=None, terrain=terrain, location={'map_id': map_id}),
        npcs=SimpleNamespace(scene=None))


def consumable_context(mall, row, tick):
    from native_consumable_buffs import ConsumableBuffs

    rule = row.get('consumable_region')
    map_id = rule['map_id'] if rule else 1
    area = rule['areas'][0] if rule else None
    point = (area['x'], area['y']) if area else (0, 0)

    class Terrain:
        def player_sample(self, scene, actor, requested_map):
            if requested_map != map_id:
                return None
            return {'position': (*point, 0, 0), 'physical_position': point}

    entry = SimpleNamespace(state=None, actor=ACTOR, serial=0, clock=lambda: 100.0 + tick)
    session = SimpleNamespace(
        active=[SimpleNamespace(entry_skills=entry), None, mall],
        scene_ready=True, instance_id=0, profile={},
        travel=SimpleNamespace(deadline=None, location={'map_id': map_id}, terrain=Terrain()),
        npcs=SimpleNamespace(scene=None),
    )

    def prepare_profile(state):
        return dict(powers={0: 100, 1: 100}, fight=[]), []

    session.prepare_fybattle_profile = prepare_profile
    session.install_fybattle_profile = lambda profile: setattr(session, 'profile', profile)
    return ConsumableBuffs(session)


class PendingGiftRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worklist = json.loads(WORKLIST.read_bytes())['worklist']
        cls.rows = json.loads(SOURCE_ROWS.read_bytes())['items']
        cls.gifts = load_catalog()
        cls.mall_catalog = MallCatalog()
        from native_item_lifetime import rules as lifetime_rules
        cls.lifetimes = lifetime_rules()
        remaining = json.loads(REMAINING.read_bytes())['worklist']
        cls.targets = sorted(cls.worklist.keys()-remaining.keys(),key=int)

    def test_all_241_supported_pending_sources_open_and_replay_without_write(self):
        self.assertEqual(len(self.targets), sum(EXPECTED_MODES.values()))
        mode_counts = {}
        for key in self.targets:
            mode = self.gifts['items'][key]['mode']
            mode_counts[mode] = mode_counts.get(mode, 0) + 1
        self.assertEqual(mode_counts, EXPECTED_MODES)

        save_root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for tick, key in enumerate(self.targets, 1):
            with self.subTest(source_id=key):
                original = self.rows[key]
                row = self.gifts['items'][key]
                self.assertEqual(row['script'], original['other_effect'])
                if row['mode'] in RANDOM_MODES:
                    self.assertEqual(pool_ids(row), set(self.worklist[key]['pool_ids']))

                policy = self.mall_catalog.policies[int(key)]
                flags = policy.allowed_flags[0]
                level = max(1, original['min_level'])
                if original['max_level'] and level > original['max_level']:
                    level = original['max_level']
                career = next((value for value in original['careers'] if value != -1), 5)
                gender = row.get('charm_genders', [0])[0]
                model = f'{gender:08x}' + '00' * 12
                role = dict(actor_id=ACTOR, name='pending-gift-batch', career=career,
                            level=level, sex=next((v for v in original['sex'] if v in (1, 2, 3)), 1),
                            model=model)
                save_time = int(time.time()) + tick
                from native_item_lifetime import initial_fields
                expire_time, expire_duration = initial_fields(int(key), save_time)
                initial = NormalItem(int(key), 5, 1, 7, flags=flags,
                                     expire_time=expire_time, expire_duration=expire_duration)
                effect = SimpleNamespace(powers={0: (100, 280), 1: (100, 500)},
                                         ready_at={}, clock=lambda: 100.0 + tick)
                bag = SimpleNamespace(items={(2, 7): initial}, effect_handler=effect)
                items = SimpleNamespace(actor=ACTOR, save_path=save_root / f'{key}.json',
                                        bag=bag, transfers=SimpleNamespace(stack_limits={}))
                factory = lambda *args, **kwargs: PurchaseStore(*args, **kwargs, wall_clock=lambda: save_time)
                with patch('native_mall.PurchaseStore', side_effect=factory):
                    mall = Mall(items, f'pending-gift-{key}', lambda *args, **kwargs: None,
                                catalog=self.mall_catalog)
                events = []
                family = family_context(mall)
                handler = Gifts(mall, role, f'pending-gift-{key}',
                    lambda kind, **kwargs: events.append((kind, kwargs)), catalog=self.gifts,
                    clock=lambda: 100.0 + tick, randbelow=lambda upper: upper - 1,
                    power_inputs=lambda: dict(average=50000, highest_gongli=1000000, highest_zhanli=1000000),
                    child_profile_hooks=(
                        lambda state: (dict(powers={0: 100, 1: 100}, fight=[]), state.powers),
                        lambda profile: []),
                    consumable_buffs=consumable_context(mall, row, tick),
                    family_item_context=family, region_context=region_context(row))
                packet = request(tick)
                replies = handler.handle_request(0x3e80, packet)
                self.assertEqual(result_code(replies), 0, events[-1] if events else key)
                self.assertFalse(any(item.guid == initial.guid for item in mall.store.state.items))
                self.assertEqual(len(mall.store.state.receipts), 1)
                self.assertTrue(mall.store.path.exists())
                saved = mall.store.path.read_bytes()
                self.assertEqual(result_code(handler.handle_request(0x3e80, packet)), 0)
                self.assertEqual(saved, mall.store.path.read_bytes())


if __name__ == '__main__':
    unittest.main()

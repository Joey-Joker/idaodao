"""Verify the recovered wardrobe purchase conditions with temporary saves."""
import hashlib
import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'static'))

import native_inventory_store as inventory
import test_mall_combined_limits as combined
import test_mall_step_price as steps
import test_mall_wardrobe_conditions as wardrobe
import test_native_mall as mall
from native_purchase_store import VERSION


def digest(path):
    return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()


def main():
    rules_path = 'static/mall/wardrobe_purchase_rules_20261118.json'
    rules = json.loads((ROOT / rules_path).read_bytes())
    original = {'static/mall/' + name: sha for name, sha in rules['source_sha256'].items()}
    assert all(digest(n) == h for n, h in original.items())
    modes = Counter(row['source'] for row in rules['products'].values())
    assert dict(modes) == {'original_fashion': 8, 'original_set': 12, 'original_achievement_requirements': 1}
    requirements = json.loads((ROOT / 'static/mall/wardrobe_requirement_source_20261118.json').read_bytes())
    assert {k: set(row['fashion_ids']) for k, row in rules['products'].items()} == {
        k: set(fashion_ids) for k, fashion_ids in requirements['purchases'].items()}
    names = [
        rules_path, 'verify_mall_wardrobe_conditions.py', 'static/test_mall_wardrobe_conditions.py',
        'static/mall/decode_wardrobe_requirements_20261118.py',
        'static/test_native_mall.py', 'static/test_mall_step_price.py', 'static/test_mall_combined_limits.py',
        'static/test_career_session_integration.py', 'static/movement/test_mount_speed.py',
        'static/movement/test_timed_mount_fashion.py', 'native_mall.py', 'native_mall_catalog.py',
        'native_purchase_store.py', 'native_inventory_store.py', 'career_session.py',
        'native_fashion.py', 'fashion_protocol.py', 'role_fashion_projection.py',
        'native_fashion_mount.py', 'native_mount_status.py', 'native_mount_speed_resources.py',
        'static/movement/mount_equipment_catalog.json', 'native_skill_books.py', 'literal_skill_books.py',
        'static/mall/catalog.json', 'static/mall/item_catalog.json',
        'static/mall/commodity_promotions_20261112.json',
    ]
    sources = {**original, **{name: digest(name) for name in names}}
    temp = Path(tempfile.gettempdir()).resolve()
    original_replace = inventory.atomic_replace
    targets = set()

    def guard(source, target):
        destination = Path(target).resolve()
        if not destination.is_relative_to(temp):
            raise AssertionError(f'Non-temporary inventory target: {destination}')
        targets.add(str(destination))
        return original_replace(source, target)

    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m)
                               for m in (wardrobe, steps, combined, mall))
    with patch.object(inventory, 'atomic_replace', side_effect=guard):
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    assert all(digest(n) == h for n, h in sources.items())
    proof = dict(schema='mall-wardrobe-purchase-transaction-verification-v1', store_version=VERSION,
        tests=result.testsRun, purchase_conditions=rules['products'], products_by_source=modes,
        verified=['21个商城货号全部用天赏积分实测购买，核对原品与赠品，收藏并穿戴重登后投影仍在。',
                  '完整永久收藏拒绝重复扣款，缺少任意套装部件或仅有临时收藏仍可报价，旧已付款请求重放无重复发货。',
                  '三本附带动作书真实使用并学习，重登后技能保留。',
                  '两坐骑及赠马具走原骑乘链，核对属性和速度发布。'],
        remaining=['使用当前角色衣柜判断永久收藏，未验证跨角色成就同步、魅力值、称号或全部附加动画与动作施放。',
                   '游戏画面尚未验收。'],
        source_hashes=sources, real_role_written=False, game_window_verified=False,
        inventory_write_scope=dict(enforced_system_temp=True, destinations=sorted(targets)))
    (ROOT / 'static/mall/wardrobe_purchase_tingbing_verification_20261118.json').write_text(
        json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(dict(tests=result.testsRun, store_version=VERSION, final_temp_destinations=len(targets))))


if __name__ == '__main__':
    main()

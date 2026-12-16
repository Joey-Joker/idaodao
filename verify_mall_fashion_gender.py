"""Verify gender-gated checkout and the delivered outfits with temporary saves."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'static'))

import native_inventory_store as inventory
from native_purchase_store import VERSION
import test_mall_fashion_gender as tests


def main():
    paths = [
        'verify_mall_fashion_gender.py', 'static/test_mall_fashion_gender.py',
        'static/test_career_session_integration.py', 'static/test_native_mall.py',
        'career_session.py', 'native_mall.py', 'native_mall_catalog.py',
        'native_gifts.py', 'gift_catalog.py', 'native_fashion.py',
        'role_fashion_projection.py', 'native_purchase_store.py',
        'native_inventory_store.py', 'native_role_store.py', 'native_system_chat.py',
        'static/mall/catalog.json', 'static/mall/fashion_resources/fashion_catalog.json',
        'static/mall/item_catalog.json',
    ]
    def digest(name):
        return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()

    sources = {name: digest(name) for name in paths}
    original = inventory.atomic_replace
    temp = Path(tempfile.gettempdir()).resolve()
    targets = set()

    def guard(source, target):
        destination = Path(target).resolve()
        if not destination.is_relative_to(temp):
            raise AssertionError(f'Non-temporary inventory target: {destination}')
        targets.add(str(destination))
        return original(source, target)

    with patch.object(inventory, 'atomic_replace', side_effect=guard):
        suite = unittest.defaultTestLoader.loadTestsFromModule(tests)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    assert all(digest(name) == value for name, value in sources.items())
    report = dict(
        schema='mall-fashion-gender-transaction-verification-v1',
        store_version=VERSION, tests=result.testsRun, products=tests.PRODUCTS,
        successful_purchase_use_cases=8, male_mixed_cart_rejection_cases=4,
        verified='四货号分别用成女和少女走完整会话购买、开盒或直接收藏、穿戴投影及冷重登。'
                 '成男四个混合订单均扣前整体拒绝并显示原解释。保存失败和重复请求均不会多扣款。',
        game_window_verified=False, real_role_written=False, source_hashes=sources,
        inventory_write_scope=dict(enforced_system_temp=True, destinations=sorted(targets)),
    )
    path = ROOT / 'static/mall/fashion_gender_verification_20261118.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(dict(tests=result.testsRun, final_temp_destinations=len(targets))))


if __name__ == '__main__':
    main()

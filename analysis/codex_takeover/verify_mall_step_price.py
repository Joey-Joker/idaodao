"""Check 3514 pricing, checkout and use against the original local data."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'static'))

import current_listen_static as native
import native_inventory_store as inventory
import test_mall_combined_limits as combined
import test_mall_step_price as steps
import test_native_mall as mall_tests
from native_mall_catalog import STEP_PRICES, STEP_PRODUCT
from native_purchase_store import VERSION


def digest(name):
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


def main():
    table = 'static/mall/step_price_source_evidence_20261118.json'
    paths = [
        table, 'verify_mall_step_price.py', 'static/test_mall_step_price.py',
        'static/test_mall_combined_limits.py', 'static/test_native_mall.py',
        'static/test_career_session_integration.py', 'static/current_listen_static.py',
        'native_mall.py', 'native_mall_catalog.py', 'native_inventory_store.py',
        'native_purchase_store.py', 'native_shenbing.py', 'native_shenbing_catalog.py',
        'career_session.py', 'mall_period_policy.py', 'static/mall/catalog.json',
        'static/mall/item_catalog.json',
    ]
    hashes = {name: digest(name) for name in paths}
    original = json.loads((ROOT / table).read_bytes())
    config = next(r for r in original['rows'] if r['id'] == 3)
    assert tuple(zip(config['ends'], config['prices'])) == STEP_PRICES
    assert original['products'][0]['id'] == STEP_PRODUCT

    evidence = {}
    for label, (start, end) in {
        'catalog_id_and_quantity_dispatch': (0x342f830, 0x342f92a),
        'interval_overlap': (0x342f624, 0x342f6a6),
        'uncovered_quantity_uses_price_at_greatest_end': (0x342f6bd, 0x342f71d),
    }.items():
        data = native.rd(start, end - start)
        evidence[label] = dict(start=hex(start), end_exclusive=hex(end), byte_sha256=hashlib.sha256(data).hexdigest(),
            instructions=[f'{ins.address:08x} {ins.mnemonic} {ins.op_str}' for ins in native.MD.disasm(data, start)])

    writer = inventory.atomic_replace
    temp = Path(tempfile.gettempdir()).resolve()
    targets = set()

    def guard(source, target):
        destination = Path(target).resolve()
        if not destination.is_relative_to(temp):
            raise AssertionError(f'Non-temporary inventory target: {destination}')
        targets.add(str(destination))
        return writer(source, target)

    suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m)
                               for m in (steps, combined, mall_tests))
    with patch.object(inventory, 'atomic_replace', side_effect=guard):
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    assert all(digest(name) == value for name, value in hashes.items())
    proof = dict(schema='mall-step-price-transaction-verification-v1', store_version=VERSION,
        tests=result.testsRun, product=STEP_PRODUCT, template_id=steps.MATERIAL, decoded_price_tiers=config,
        source_hashes=hashes, original_calculation=evidence, verified=[
            '原报价入口以本周该货号已购数计算本行。各档按购买序号交集累加，区间外数量取最大档尾对应单价。',
            '购买11件扣3750绑定点券并发11份材料，实际神兵升级消耗1份，重登保留10份和升级。',
            '所有档边界及第50件后，9999周限，重登计数，UTC+8周一零点恢复首档。',
            '同一购物车重复货号跨行共享进度。报价偏低、偏高、旧周重放和保存失败均核对持久状态。',
        ], game_window_verified=False, real_role_written=False,
        inventory_write_scope=dict(enforced_system_temp=True, destinations=sorted(targets)))
    (ROOT / 'static/mall/step_price_verification_20261118.json').write_text(
        json.dumps(proof, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(dict(tests=result.testsRun, store_version=VERSION, final_temp_destinations=len(targets))))


if __name__ == '__main__':
    main()

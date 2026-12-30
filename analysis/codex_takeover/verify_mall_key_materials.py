"""重跑原钥匙盒完整事务用例，并生成带当前源身份的钥匙消费者证据。"""
from pathlib import Path
from unittest.mock import patch
import hashlib,json,sys,tempfile,unittest
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE/'static')]
import native_inventory_store as store_io
from static import test_key_boxes as tests
from key_box_catalog import load_catalog

if __name__=='__main__':
    names=['verify_mall_key_materials.py','static/test_key_boxes.py','native_key_boxes.py','key_box_catalog.py','key_box_protocol.py',
        'native_mall.py','native_mall_catalog.py','mall_sale_time.py','mall_promotions.py','static/mall/commodity_promotions_20261112.json','static/mall/sale_windows_20261112.json','native_purchase_store.py','native_inventory_store.py','native_items.py',
        'identity_vitality_items.py','gift_catalog.py','gift_simple_rules.py','native_item_lifetime.py','native_cultivation.py','native_langwen.py',
        'static/mall/catalog.json','static/mall/item_catalog.json','static/mall/original_resource_audit_20261111.json','static/gifts/item_gift_rows.json']
    hashes={name:hashlib.sha256((HERE/name).read_bytes()).hexdigest()for name in names}
    writes=set();writer=store_io.atomic_replace
    def guarded(source,target):
        dest=Path(target).resolve()
        if not dest.is_relative_to(Path(tempfile.gettempdir()).resolve()):raise AssertionError('Non-temporary key-box inventory write')
        writes.add(str(dest));return writer(source,target)
    suite=unittest.defaultTestLoader.loadTestsFromModule(tests)
    with patch.object(store_io,'atomic_replace',side_effect=guarded):result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    assert result.testsRun==11
    assert all(hashlib.sha256((HERE/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items())
    rules=load_catalog()['items'];keys={}
    for box_id,box in rules.items():
        for key in box['keys']:keys.setdefault(str(key['template_id']),[]).append(dict(box_id=int(box_id),cost=key['cost'],choices=key['choices']))
    assert set(keys)=={'180960','180965'}
    proof=dict(schema='mall-key-material-transaction-verification-v1',fixture_only=True,real_role_written=False,tests=result.testsRun,
        consumers=keys,source_hashes=hashes,inventory_write_scope=dict(enforced_system_temp=True,destinations=sorted(writes)),
        scope='9 boxes,2 keys,all4 weighted intervals both ends and0/1 binding; actual limit40,reload,replay,rollback,missing/wrong key,full104-slot role copy and actual Langwen mount chain. Game-window usage unverified.')
    (HERE/'static/mall/key_material_verification_20261112.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(keys=len(keys),boxes=len(rules),tests=result.testsRun,destinations=len(writes))))

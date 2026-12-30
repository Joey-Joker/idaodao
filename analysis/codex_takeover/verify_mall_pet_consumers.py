"""当前源码完整宠物回归；验证前后源一致，库存保存限系统临时目录。"""
from pathlib import Path
from unittest.mock import patch
from datetime import datetime,timezone,timedelta
import hashlib,json,sys,tempfile,unittest
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE/'static'),str(HERE/'static/mall')]
import native_inventory_store as store_io
from native_purchase_store import VERSION
from identity_pet_cage_catalog import catalog
from identity_hunting_pet_catalog import row

if __name__=='__main__':
    modules=['static.identity.'+name for name in ('test_native_identity_pet_items','test_native_identity_pets',
        'test_native_identity_pet_propagation','test_identity_pet_propagation_catalog','test_identity_pet_propagation',
        'test_native_identity_pet_management','test_identity_pet_management_protocol','test_identity_pet_talent_policy',
        'test_identity_pet_cage_extension','test_pet_variant_adoption')]
    names=['verify_mall_pet_consumers.py','native_identity_pet_items.py','identity_pet_item_protocol.py','pet_lifetime.py',
        'native_identity_pets.py','identity_pet_cage_catalog.py','identity_pet_cage_extension.py','identity_hunting_pet_protocol.py',
        'identity_pet_management_protocol.py','identity_hunting_pet_catalog.py','identity_pet_propagation_catalog.py',
        'native_identity_pet_propagation.py','identity_pet_propagation.py','identity_pet_talent_policy.py','native_identity_pet_management.py',
        'native_identity.py','identity_transaction.py','native_purchase_store.py','native_inventory_store.py','native_items.py','vitality_state.py',
        'static/identity/pet_item_native_audit_20261112.json','static/mall/item_catalog.json','static/mall/original_resource_audit_20261111.json',
        'static/gifts/item_gift_rows.json',*[module.replace('.','/')+'.py'for module in modules]]
    hashes={name:hashlib.sha256((HERE/name).read_bytes()).hexdigest()for name in names}
    writes=set();writer=store_io.atomic_replace
    def guarded(source,target):
        dest=Path(target).resolve()
        if not dest.is_relative_to(Path(tempfile.gettempdir()).resolve()):raise AssertionError('Non-temporary pet inventory write')
        writes.add(str(dest));return writer(source,target)
    suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromName(name)for name in modules)
    with patch.object(store_io,'atomic_replace',side_effect=guarded):result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    assert result.testsRun==99,result.testsRun
    assert all(hashlib.sha256((HERE/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items())
    recorded=datetime.now(timezone(timedelta(hours=8))).isoformat()
    native=json.loads((HERE/'static/identity/pet_item_native_audit_20261112.json').read_bytes())
    common=dict(recorded_at=recorded,fixture_only=True,real_role_written=False,game_window_verified=False,store_version=VERSION,
        tests_run_together=99,source_hashes=hashes,inventory_write_scope=dict(enforced_system_temp=True,destinations=sorted(writes)))
    pet=dict(common,schema='mall-pet-item-transaction-verification-v1',rules=native['rules'],clock_policy=native['clock'],
        tests=dict(pet_items=14,companion=85,total_distinct_methods=99),
        limitations=['Original food/life requests and parameters recovered; pause/resume transitions and life-item boundary remain explicit offline compatibility deductions.','Portable mail/shop books remain disabled pending actual consumers.'])
    (HERE/'static/mall/pet_item_verification_20261112.json').write_text(json.dumps(pet,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    items={}
    for tid,e in catalog()['cages'].items():
        if e.get('join')!='explicit_variant_script':continue
        a=row(e['pet_id'])['arrays'];items[str(tid)]=dict(pet_id=e['pet_id'],gender_rule=e['gender_rule'],
            canonical_associated_template=e['canonical_associated_template'],positive_skill_ids=[sid for sid,w in zip(a['mCommSkillArray'],a['mCommSkillWeightArray'])if w>0])
    assert len(items)==14
    variants=dict(common,schema='mall-pet-variant-adoption-verification-v1',items=items,tests=4,companion_methods=95,
        binding_adoption_cases=28,rollback_cases=14,scope='Adoption only. Exact original use scripts; canonical capture/propagation associations unchanged. Passive skill consumers and game visuals unverified.')
    (HERE/'static/mall/pet_variant_verification_20261112.json').write_text(json.dumps(variants,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(store_version=VERSION,tests=99,variant_items=14,pet_items=2,destinations=len(writes))))

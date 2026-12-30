"""Aggregate complete saved logs; never operate on a running game/save."""
from pathlib import Path
import copy,hashlib,json,re

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]

BUSINESS='''original_bag_layout.py native_purchase_store.py native_mall.py
native_inventory_transfer.py native_bag_sort.py native_gameplay.py native_bag_expansion.py
native_cultivation.py native_equipment.py gm_core.py native_lingshi_gold.py lingshi_equipment.py
identity_performance_atlas_runtime.py native_identity_atlas.py native_fashion.py
native_dungeon_runtime.py native_market.py native_npc_shops.py native_shenbing.py
native_identity.py native_identity_fishing.py native_identity_treasure.py
native_identity_capture.py native_identity_contracts.py native_identity_pets.py'''.split()
TESTS='''static/items/test_bag_expansion.py static/items/test_bag_expansion_catalog.py
static/test_native_equipment.py static/ling_jingwei/test_gold_refine.py
static/ling_jingwei/test_lingshi_equipment.py
static/identity/test_identity_performance_atlas_runtime.py
static/test_native_purchase_store.py static/items/test_original_bag_layout.py
static/identity/test_identity_store.py static/identity/test_identity_tool_uses.py
static/identity/test_identity_fish_items.py static/test_cultivation_state.py
static/test_longzhu_state_migration.py static/test_gm_tool.py static/test_native_travel.py
static/items/test_native_bag_sort.py static/test_shenbing_profile.py
static/test_native_shenbing.py'''.split()
AUDITS='''static/items/audit_bag_expansion_native_1101.py
static/items/bag_expansion_native_1101.txt static/items/bag_expansion_native_audit_1101.json
static/items/build_bag_expansion_catalog.py static/items/bag_expansion_catalog.json
static/items/audit_bag_use_ack_1101.py static/items/bag_use_ack_native_1101.txt
static/items/bag_use_ack_audit_1101.json static/items/run_bag_expansion_regression.py
static/items/finalize_bag_expansion_regression.py BAG_EXPANSION_REPAIR_CURRENT.txt'''.split()

def log_result(folder,pattern,path):
    text=path.read_text(encoding='utf8-sig',errors='replace')
    match=re.search(r'Ran (\d+) tests?',text)
    failures=re.findall(r'^(?:FAIL|ERROR): (.+)$',text,re.M)
    return dict(folder=folder,pattern=pattern,count=int(match.group(1)) if match else 0,
        returncode=0 if match and not failures and re.search(r'^OK\s*$',text,re.M) else 1,
        failures=failures,log=str(path.resolve()),log_sha256=hashlib.sha256(path.read_bytes()).hexdigest())

def main():
    original=HERE/'bag_expansion_regression_latest.json'
    doc=json.loads(original.read_text(encoding='utf8'))
    folder=Path(doc['results'][0]['log']).parent
    result=copy.deepcopy(doc)
    replacements={'test_gm_tool.py':'20_rerun_test_gm_tool.py.log',
        'test_shenbing_profile.py':'23_final_test_shenbing_profile.py.log'}
    for index,row in enumerate(result['results']):
        if row['pattern'] in replacements:
            result['results'][index]=log_result(row['folder'],row['pattern'],folder/replacements[row['pattern']])
            result['results'][index]['supersedes_log']=row['log']
    result['results'].append(log_result('static','test_native_shenbing.py',folder/'22_test_native_shenbing.py.log'))
    result.update(schema='offline-bag-expansion-final-regression-v1',
        total=sum(r['count'] for r in result['results']),passed=all(r['returncode']==0 for r in result['results']),
        initial_run=str(original.resolve()),initial_run_sha256=hashlib.sha256(original.read_bytes()).hexdigest(),
        note='Original green groups retained; failed groups rerun after fixture fixes. Counts are unique tests across groups, not retry executions.',
        manual_pending=['Right-click install then immediately use another bag/medicine: verify original action3 wait completion without invented3E84.',
                        'Original UI installed bag slots/capacity, drag replacement/removal, reconnect capacity and special-area positions.'])
    target=HERE/'bag_expansion_regression_final.json'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    paths=[('business',p) for p in BUSINESS]+[('test',p) for p in TESTS]+[('audit',p) for p in AUDITS]
    files=[]
    for kind,relative in paths:
        path=CORE/relative
        files.append(dict(kind=kind,path=str(path.resolve()),bytes=path.stat().st_size,
                          sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    manifest=dict(schema='bag-expansion-agent-file-manifest-v1',
        ownership='Files edited by bag_use_audit; shared existing modules contain other agents changes too. Do not replace from stale copies.',
        no_real_save_edits=True,no_game_operations=True,files=files,
        regression=str(target.resolve()),regression_sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    (HERE/'bag_expansion_modified_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(total=result['total'],passed=result['passed'],files=len(files),
                          failures=[failure for row in result['results'] for failure in row['failures']]),ensure_ascii=False))
    return 0 if result['passed'] else 1

if __name__=='__main__':raise SystemExit(main())

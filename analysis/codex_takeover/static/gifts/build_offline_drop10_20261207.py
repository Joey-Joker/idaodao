"""复用phase231成组冻结10源；只补解两条此前未解的完整原记录。"""
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from gift_offline_drop_rules import SOURCE_IDS, compile_source
from gift_simple_rules import bound_silver_capacity, qingmei_capacity
from static.gifts.build_offline_related68_20261207 import native_rows

DESTINATION = ROOT / 'static/gifts/offline_drop10_20261207.json'
EVIDENCE = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase231_drop_gift_review_20261206/evidence.json'
POLICY = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase280_offline_policy_design_20261206/offline_rules_646_policy.json'
ENABLED = tuple(tid for tid in SOURCE_IDS if tid not in (2491510, 2491521))


def main():
    if DESTINATION.exists():
        raise FileExistsError(DESTINATION)
    evidence_raw = EVIDENCE.read_bytes()
    if sha256(evidence_raw).hexdigest() != 'c567a85bf4391d5c237cefd5843ddf5c28fb443edee9656d6fffc6950c366d0c':
        raise ValueError('Phase231 frozen evidence changed')
    evidence = json.loads(evidence_raw)
    text = POLICY.read_text(encoding='utf-8-sig')
    approved, end = json.JSONDecoder().raw_decode(text)
    assert text[end:] == '\\n'
    scope = {key: row for key, row in approved['items'].items() if row['primary_mode'] == 'drop_reward_pool'}
    assert set(scope) == set(map(str, SOURCE_IDS))
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    controls = {str(c['id']): c for c in audit['controls']}
    drops = {d['id']: d for d in audit['drops']}
    decoded = native_rows(('2491510', '2491521'), policies)
    sources, wanted, cids = {}, set(scope), set()
    with (ROOT / 'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin').open('rb') as stream:
        for key in scope:
            old = evidence['sources'][key]
            assert rows[key] == old['normalized_original_row'], key
            original = old['original_233_record']
            if original is None:
                record = decoded[key]
                original = dict(row=record['fields'], source_offset=record['offset'],
                                source_size=record['size'], slice_sha256=record['raw_sha256'])
            stream.seek(original['source_offset'])
            assert sha256(stream.read(original['source_size'])).hexdigest() == original['slice_sha256'], key
            assert len(original['row']) == 233 and original['row']['OtherEffect'] == rows[key]['other_effect']
            assert original['row']['nRewardID'] == rows[key]['reward_id']
            ids = old['control_ids_in_original_script_order']
            sources[key] = dict(row=rows[key], approved=scope[key], native=original, control_ids=ids)
            cids.update(map(str, ids))
            wanted.update(map(str, old['direct_target_ids']))
    frozen_controls = {}
    for cid in sorted(cids, key=int):
        old = evidence['controls'][cid]
        assert old['original_control'] == controls[cid]
        for drop in old['original_drops']:
            assert drops[drop['id']] == drop
            assert audit['rewards'][str(drop['reward_id'])] == old['original_common_rewards'][str(drop['reward_id'])]
            wanted.update(map(str, old['original_common_rewards'][str(drop['reward_id'])]['item_ids']))
        frozen_controls[cid] = old
    extra = evidence['extra_item_nRewardID_common_rewards']
    for entry in extra.values():
        wanted.update(map(str, entry['decoded_original_20_fields']['m_nItemIdArray']))
    original_items = {key: dict(item=items[key], policy=policies[key]) for key in sorted(wanted, key=int)}
    for key, entry in original_items.items():
        p = entry['policy']
        assert not any(p[f] for f in ('expire_type', 'expire_type2', 'count_limit_id', 'expire_cron_bytes', 'expire_cron2_bytes')), key
    data = dict(schema='offline-original-drop10-v1', recorded_on='2026-12-07',
                approved_policy_sha256=sha256(POLICY.read_bytes()).hexdigest(),
                phase231_evidence_sha256=sha256(evidence_raw).hexdigest(),
                enabled_sources=list(map(str, ENABLED)), sources=sources, controls=frozen_controls,
                original_items=original_items, extra_common_rewards=extra,
                capacity_checks=dict(bound_silver=bound_silver_capacity(audit['money_limits']),
                                     qingmei_tokens=qingmei_capacity(audit['money_limits'])),
                local_execution_contract=(
                    '646批准的离线原池：沿gift_generic_rules.weight_at使用含右界、封顶、整除阶梯，'
                    '索引为原控制累计开启次数，不创造命中/重登后的阶梯重置。type2及type4 once按drop ID永久不放回；'
                    'once保底沿原generic使用控制累计次数；可重复保底沿现有pity的misses/hits与原cycle值。'
                    '原普通候选仍参与；一次只取一个原候选；多控制严格按原脚本各自N次顺序执行。'
                    '这是共用本地执行契约，不宣称恢复了原服务端算法。'),
                pending_sources={
                    '2491510': dict(reason='nRewardID与随机脚本共存的调用顺序/批量倍数未闭合',
                                    reward_id=1906359, control_id=1144,
                                    downstream_note='2490973仍须由父席当前权威用途清单确认；本席不重复load目录。'),
                    '2491521': dict(reason='nRewardID与随机脚本共存的调用顺序/批量倍数未闭合',
                                    reward_id=1908130, control_id=1150)},
                new_original_record_ids=['2491510', '2491521'], original_records_reused=8,
                runtime_installed=False, gameplay_tests_run=False)
    data['expected_rules'] = {key: compile_source(key, data) for key in data['enabled_sources']}
    DESTINATION.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(resource=str(DESTINATION), sha256=sha256(DESTINATION.read_bytes()).hexdigest(),
                         sources=len(sources), enabled=len(data['expected_rules']), pending=len(data['pending_sources']),
                         controls=len(frozen_controls), original_items=len(original_items)), ensure_ascii=False))


if __name__ == '__main__':
    main()

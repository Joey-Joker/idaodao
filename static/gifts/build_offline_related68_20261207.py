"""按已批准68项范围与既有索引成组冻结原记录；不修改生产注册。"""
import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
POLICY = ROOT.parent / 'mall_purchase_repair_nine_agents_20261127/phase280_offline_policy_design_20261206/offline_rules_646_policy.json'
DESTINATION = ROOT / 'static/gifts/offline_related68_20261207.json'
ITEM_ROOT = ROOT / 'static/mall/general_item_resources_20261112'
REWARD_ROOT = ROOT / 'static/mall/medal_resources'
sys.path.insert(0, str(ROOT))


def original_reader():
    source = ROOT / 'static/mall/decode_common_reward_ptt_20261112.py'
    tree = ast.parse(source.read_text(encoding='utf-8-sig'))
    node = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'Reader')
    namespace = {'struct': struct}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), namespace)
    return namespace['Reader']


def native_rows(ids, policies):
    reader_type = original_reader()
    fields = json.loads((ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json').read_bytes())
    result = {}
    with (ITEM_ROOT / 'ItemTable_Retail_plain.bin').open('rb') as source:
        for key in ids:
            policy = policies[key]
            source.seek(policy['source_offset'])
            raw = source.read(policy['source_size'])
            reader = reader_type(raw)
            assert reader.number('<H') == len(fields), key
            row = {}
            for field in fields:
                name, kind = field['name'], field['kind']
                if name in ('ExpireCronArray', 'ExpireCron2Array'):
                    value = [reader.field('qstring') for _ in range(reader.number('<I'))]
                elif kind == 'f32':
                    value = reader.number('<f')
                elif kind == 'fvector':
                    value = [reader.number('<f') for _ in range(reader.number('<I'))]
                else:
                    value = reader.field(kind)
                row[name] = value
            assert reader.pos == len(raw) and row['dwStringID'] == int(key), key
            result[key] = dict(fields=row, raw_sha256=sha256(raw).hexdigest(),
                               offset=policy['source_offset'], size=policy['source_size'])
    return result


def main():
    text = POLICY.read_text(encoding='utf-8-sig')
    policy, end = json.JSONDecoder().raw_decode(text)
    assert text[end:] == '\\n'
    scope = {key: row for key, row in policy['items'].items() if row['primary_mode'] == 'related_table_resolver'}
    assert len(scope) == 68
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ITEM_ROOT / 'all_item_policies_39654.json').read_bytes())
    decoded = native_rows(scope, policies)
    alias_tree = ast.parse((ITEM_ROOT / 'decode_normal_item_table.py').read_text(encoding='utf-8-sig'))
    aliases = next(ast.literal_eval(node.value) for node in alias_tree.body if isinstance(node, ast.Assign)
                   and any(isinstance(target, ast.Name) and target.id == 'ALIASES' for target in node.targets))
    reward_rows = json.loads((REWARD_ROOT / 'common_reward_ptt_decoded_20261112.json').read_bytes())
    reward, = (row for row in reward_rows if row['m_nId'] == rows['1002332']['reward_id'])
    assert (reward['m_nItemIdArray'], reward['m_nItemNumArray'], reward['m_nItemBindArray']) == ([180958, 180956], [1, 1], [1, 1])
    sources = {}
    for key, approved in scope.items():
        row, item = rows[key], items[key]
        assert all(row[name] == decoded[key]['fields'][native] for name, native in aliases.items()), key
        if row['use_num'] == 0:
            reason = 'original_use_num_zero_no_claim_consumer'
        elif item['ext_param_type'] == 33:
            reason = 'extent33_without_exact_related_row'
        elif row['reward_id']:
            assert key == '1002332' and row['reward_id'] == 1906377
            reason = 'exact_reward_found_career_transfer_consumer_pending'
        else:
            reason = 'no_exact_source_to_reward_reference'
        sources[key] = dict(approval=approved, row=row, item=item, policy=policies[key],
                            native_record=decoded[key], status='pending', reason=reason)
    counts = dict(Counter(row['reason'] for row in sources.values()))
    assert sorted(counts.values()) == [1, 11, 19, 37]
    index_path = ROOT / 'static/gifts/gift_xml_inventory.json'
    index = json.loads(index_path.read_bytes())
    pattern = re.compile(rb'(?<![0-9])(' + b'|'.join(key.encode() for key in scope) + rb')(?![0-9])')
    indexed_hits = []
    with (ROOT.parent / 'server_build/out/tablebin_decomp.bin').open('rb') as source:
        for entry in index:
            assert entry['end'] >= entry['start']
            source.seek(entry['start'])
            block = source.read(entry['end'] + 9 - entry['start'])
            for match in pattern.finditer(block):
                indexed_hits.append(dict(source_id=int(match[1]), table=entry['name'], offset=entry['start'] + match.start()))
    assert not indexed_hits
    transfer_path = ROOT / 'career_session.py'
    transfer_tree = ast.parse(transfer_path.read_text(encoding='utf-8-sig'))
    confirm = next(node for node in ast.walk(transfer_tree) if isinstance(node, ast.FunctionDef) and node.name == 'confirm_career_transfer')
    fallback, = (node for node in ast.walk(confirm) if isinstance(node, ast.BoolOp)
                  and isinstance(node.op, ast.Or) and isinstance(node.values[0], ast.Call)
                  and isinstance(node.values[0].func, ast.Name) and node.values[0].func.id == 'confirmation_issue')
    assert isinstance(fallback.values[1].elts[0], ast.Name) and fallback.values[1].elts[0].id == 'TRANSFER_REJECTED'
    assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'prepare_and_commit'
                   for node in ast.walk(confirm))
    audit = json.loads((ROOT / 'static/mall/original_resource_audit_20261111.json').read_bytes())
    key_box_ids = [row['box_id'] for row in audit['key_boxes']]
    assert not set(map(int, scope)).intersection(key_box_ids)
    from gift_catalog import load_catalog
    public = load_catalog()
    supported = sorted(set(scope).intersection(public['items']), key=int)
    assert not supported, supported
    from native_item_lifetime import rules as lifetime_rules
    lifetimes = lifetime_rules()
    lifetime_fields = ('expire_type', 'expire_duration', 'expire_type2', 'expire_duration2', 'expire_cron_bytes', 'expire_cron2_bytes')
    expected_lifetime = {key: {field: policies[key][field] for field in lifetime_fields} for key in ('180958', '180956')}
    assert lifetimes['180956'] == expected_lifetime['180956']
    required_paths = [POLICY, ROOT / 'static/gifts/item_gift_rows.json', ROOT / 'static/mall/item_catalog.json',
                      ITEM_ROOT / 'all_item_policies_39654.json', ITEM_ROOT / 'ItemTable_Retail_plain.bin',
                      ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json',
                      REWARD_ROOT / 'common_reward_ptt_decoded_20261112.json', REWARD_ROOT / 'common_reward_ptt_decoded_20261112.bin',
                      index_path, ROOT / 'static/mall/original_resource_audit_20261111.json',
                      ROOT / 'static/mall/career_transfer_original_tables_20261119.json']
    data = dict(schema='offline-related-table-resolver68-evidence-v1', scope_count=68, new_usable_sources=0,
                exact_reward_association_count=1, sources=sources, reason_counts=counts, enabled_sources=[],
                exact_relations={'1002332': dict(table='Data.Table.CommonRewardPttTable', reward=reward,
                    original_items={key: dict(item=items[key], policy=policies[key]) for key in ('180958', '180956')},
                    original_lifetimes=expected_lifetime, consumer_complete=False,
                    blocker='career_session.confirm_career_transfer rejects after confirmation_issue; prepare_and_commit is not called')},
                bounded_xml_lookup=dict(index_path=str(index_path.relative_to(ROOT)), indexed_objects=len(index),
                    indexed_bytes=sum(row['end'] + 9 - row['start'] for row in index), exact_numeric_hits=indexed_hits,
                    boundary='Only the 83 existing gift_xml_inventory object ranges; no filesystem or full TableBin scan'),
                key_box_table=dict(box_ids=key_box_ids, related68_matches=[]),
                runtime_snapshot=dict(supported_scope_ids=supported, unsupported={key: public['unsupported'].get(key) for key in scope},
                    confirmation_function_ast_sha256=sha256(ast.dump(confirm).encode()).hexdigest(),
                    confirmation_fallback=ast.unparse(fallback), public_return_pill_lifetime=lifetimes['180956']),
                source_sha256={str(path): sha256(path.read_bytes()).hexdigest() for path in required_paths})
    assert not DESTINATION.exists(), str(DESTINATION)
    DESTINATION.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(file=str(DESTINATION), sha256=sha256(DESTINATION.read_bytes()).hexdigest(),
        scope=68, usable=0, exact_reward_associations=1, pending=counts, indexed_objects=len(index),
        indexed_bytes=data['bounded_xml_lookup']['indexed_bytes'], public_supported_scope_ids=supported), ensure_ascii=False))


if __name__ == '__main__':
    main()

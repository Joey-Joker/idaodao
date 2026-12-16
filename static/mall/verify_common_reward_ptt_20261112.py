"""用既有独立原奖励快照验证二进制解码，并核对全部战令引用。"""
from pathlib import Path
import hashlib
import json
import re

from Crypto.Cipher import AES
from compression import zstd
from decode_common_reward_ptt_20261112 import CLASS, FIELDS, IV, SCHEMA_HASH, SOURCE, parse

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent / 'medal_resources'
PAIRS = {
    'id': 'm_nId', 'item_ids': 'm_nItemIdArray', 'item_counts': 'm_nItemNumArray',
    'item_bind': 'm_nItemBindArray', 'money_types': 'm_nMoneyTypeArray',
    'money_counts': 'm_nMoneyNumArray', 'title_ids': 'm_nTitleIdArray',
    'achievement_ids': 'm_nAchvIdArray', 'force_ids': 'm_nForceIdArray',
    'force_points': 'm_nForcePointArray', 'score_types': 'm_nScoreTypeArray',
    'score_counts': 'm_nScoreNumArray', 'friendly_value': 'm_nFriendlyValue',
    'friendly_op_type': 'm_eFriendlyValueOpType', 'friendly_op_id': 'm_iFriendlyValueOpId',
    'xiuwei': 'm_nXiuwei', 'tongxin_exp': 'm_nTongXinExp',
    'mentor_points': 'm_nMentorPointForAllMaster', 'need_notify': 'm_bNeedNotify',
}


if __name__ == '__main__':
    paths = [HERE/'common_reward_ptt_decoded_20261112.bin', HERE/'common_reward_ptt_decoded_20261112.json',
             HERE/'common_reward_ptt_decoding_20261112.json', ROOT/'static/mall/original_resource_audit_20261111.json',
             ROOT/'static/gifts/item_gift_rows.json',
             Path(__file__), Path(__file__).with_name('decode_common_reward_ptt_20261112.py')]
    seasons = [HERE/f'MedalSeasonCfgTable_{offset}.xml.rows.json' for offset in (599482751,673298318,1815586679)]
    levels_path = HERE/'MedalLevelCfgTable_1341133175.xml.rows.json'
    paths += seasons + [levels_path]
    encoded_path = HERE/'common_reward_ptt_indexed_20261112.bin'
    paths.append(encoded_path)
    schema_path = HERE/'common_reward_schema_hash_20261112.json'
    paths += [schema_path, Path(__file__).with_name('verify_resource_schema_hash_20261112.py')]
    before = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    plain = paths[0].read_bytes()
    metadata = json.loads(paths[2].read_bytes())
    schema_proof = json.loads(schema_path.read_bytes())
    assert schema_proof['schema_hash'] == metadata['schema_hash'] == SCHEMA_HASH
    assert schema_proof['iv_ascii'].encode('ascii') == IV
    encoded = encoded_path.read_bytes()
    assert hashlib.sha256(plain).hexdigest() == metadata['plain_sha256']
    assert hashlib.sha256(encoded).hexdigest() == metadata['encoded_sha256']
    with SOURCE.open('rb') as source:
        source.seek(metadata['sfc_offset']+4)
        compressed = source.read(metadata['compressed_size'])
    assert hashlib.sha256(compressed).hexdigest() == metadata['compressed_sha256']
    assert zstd.ZstdDecompressor().decompress(compressed, max_length=32*1024*1024) == encoded
    padding = 16 - len(plain)%16
    reciphered = AES.new(bytes.fromhex('ff1225f177f19236f266af72abf355bf'), AES.MODE_CBC,
                        iv=IV).encrypt(plain + bytes([padding])*padding)
    assert reciphered == encoded[1+len(CLASS)+metadata['signature_envelope_size']:]
    rows, records_end, tail = parse(plain)
    assert rows == json.loads(paths[1].read_bytes())
    decoded = {row['m_nId']: row for row in rows}
    old = json.loads(paths[3].read_bytes())['rewards']
    comparisons = 0
    for key, original in old.items():
        row = decoded[int(key)]
        for old_name, decoded_name in PAIRS.items():
            assert original[old_name] == row[decoded_name], (key, old_name)
            comparisons += 1
    original_items = json.loads(paths[4].read_bytes())['items']
    medal_items = [re.fullmatch(r'LuaUnlockMedal\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)', item.get('other_effect', ''))
                   for item in original_items.values()]
    medal_items = [match for match in medal_items if match is not None]
    assert len(medal_items) == 62
    pairs = {(int(match[1]), int(match[2])) for match in medal_items}
    required = set()
    for node in json.loads(levels_path.read_bytes())['rows']:
        attrs = node['attributes']
        if 'season_id' not in attrs or (int(attrs['season_id']), int(attrs.get('medal_id', 0))) not in pairs:
            continue
        for key in ('freeRewardId', 'payRewardId', 'eliteRewardId'):
            required.update(int(value) for value in attrs.get(key, '').split(';') if value and int(value) > 0)
    for path in seasons:
        for node in json.loads(path.read_bytes())['rows']:
            attrs = node['attributes']
            if 'seasonId' not in attrs or int(attrs['seasonId']) not in {pair[0] for pair in pairs}:
                continue
            for key in ('payMedalExtraRewardId', 'eliteMedayExtraRewardId'):
                required.update(int(value) for value in attrs.get(key, '').split(';') if value and int(value) > 0)
    required = sorted(required)
    assert len(required) == 81
    missing = [reward for reward in required if reward not in decoded]
    assert not missing
    payloads = {}
    for reward in required:
        row = decoded[reward]
        for names in [('m_nItemIdArray', 'm_nItemNumArray', 'm_nItemBindArray'),
                      ('m_nMoneyTypeArray', 'm_nMoneyNumArray'),
                      ('m_nForceIdArray', 'm_nForcePointArray'),
                      ('m_nScoreTypeArray', 'm_nScoreNumArray')]:
            assert len({len(row[name]) for name in names}) == 1, (reward, names)
        payloads[str(reward)] = {name: row[native] for name, native in PAIRS.items()}
        payloads[str(reward)]['remark'] = row['RemarkForArt']
        payloads[str(reward)]['source_offset'] = row['_offset']
    after = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    assert before == after
    payload_bytes = (json.dumps(payloads, ensure_ascii=False, indent=2)+'\n').encode('utf8')
    report = dict(schema='original-common-reward-ptt-independent-verification-v1',
                  runtime_enabled=False, source_hashes=before, decoded_records=len(rows),
                  record_fields=len(FIELDS), independent_snapshot_records=len(old),
                  independent_field_comparisons=comparisons, differences=[],
                  required_rewards=len(required), recovered_required_rewards=len(payloads), missing_required_rewards=missing,
                  record_end=records_end, complete_base_tail_parsed=True,
                  original_compressed_block_matched=True, encrypted_payload_roundtrip=True,
                  reward_payloads_sha256=hashlib.sha256(payload_bytes).hexdigest(),
                  signature_verified=False, schema_hash_independently_verified=True,
                  pending=['RSA签名包尚未独立验签；未假称签名有效。',
                           '奖励记录恢复不等于解锁、经验获取、领奖、持久化或到账消费者已实现。'],
                  inventory_writes=[], process_access=False, target_execution=False)
    (HERE/'common_reward_ptt_verification_20261112.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    (HERE/'medal_reward_payloads_20261112.json').write_bytes(payload_bytes)
    print(json.dumps({key: report[key] for key in ['decoded_records', 'independent_snapshot_records',
          'independent_field_comparisons', 'required_rewards', 'recovered_required_rewards', 'differences']}, ensure_ascii=False))

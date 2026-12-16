"""Read-only, offset-preserving readability probe for retained BuffLogical rows."""
from pathlib import Path
import hashlib
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
import extract_wood_buff_source_20261126 as source

EVIDENCE = HERE / 'wood_buff_source_evidence.json'
PLAIN = HERE / 'BuffLogical_YLG_S4.decrypted.bin'
EXPECTED_PLAIN_SHA256 = '6ba310b63bb75067a2738519a01a843d9998bb4276a1dec5eaf403bc7b270c16'

def readable_runs(raw, base_offset):
    runs = []
    chars = []
    start = None
    end = None

    def flush():
        if not chars:
            return
        value = ''.join(chars)
        useful = any('\u3400' <= c <= '\u9fff' for c in value) or len(value.strip()) >= 4
        if useful:
            runs.append({'offset': base_offset + start, 'end': base_offset + end, 'text': value})
        chars.clear()

    index = 0
    while index < len(raw):
        first = raw[index]
        width = (1 if 0x20 <= first <= 0x7e else
                 2 if 0xc2 <= first <= 0xdf else
                 3 if 0xe0 <= first <= 0xef else
                 4 if 0xf0 <= first <= 0xf4 else 0)
        if width and index + width <= len(raw):
            try:
                char = raw[index:index + width].decode('utf-8')
            except UnicodeDecodeError:
                char = ''
            if char and char.isprintable():
                if start is None:
                    start = index
                chars.append(char)
                index += width
                end = index
                continue
        flush()
        start = end = None
        index += 1
    flush()
    return runs

def main():
    evidence = json.loads(EVIDENCE.read_text(encoding='utf-8'))
    plain = PLAIN.read_bytes()
    actual_plain_sha = hashlib.sha256(plain).hexdigest()
    if actual_plain_sha != EXPECTED_PLAIN_SHA256:
        raise ValueError(f'YLG S4 plaintext identity mismatch: {actual_plain_sha}')

    result = {
        'probe': 'wood-buff-readable-runs-v1',
        'evidence_sha256': hashlib.sha256(EVIDENCE.read_bytes()).hexdigest(),
        'ylg_s4_plain_sha256': actual_plain_sha,
        'rows': [],
    }
    for row in evidence['target_row_candidates']:
        if not row.get('present_in_yulgong_s4'):
            continue
        start, end = row['row_offset'], row['row_end']
        raw = plain[start:end]
        row_sha = hashlib.sha256(raw).hexdigest()
        if row_sha != row['sha256']:
            raise ValueError(f'YLG S4 row identity mismatch for {row["id"]}: {row_sha}')
        result['rows'].append({
            'id': row['id'],
            'member': evidence['member']['path'],
            'offset': start,
            'end': end,
            'size': len(raw),
            'sha256': row_sha,
            'readable_runs': readable_runs(raw, start),
        })

    alien = evidence['id_982216_lookup']['matches']
    if len(alien) != 1:
        raise ValueError(f'Expected one retained 982216 candidate, got {len(alien)}')
    retained_row = alien[0]
    root_raw = (HERE / evidence['root']['file']).read_bytes()
    if hashlib.sha256(root_raw).hexdigest() != evidence['root']['sha256']:
        raise ValueError('BuffLogical root XML identity mismatch')
    member_path = 'Cache\\Data\\Table\\BuffLogical\\BuffLogical_AlienWorld.bin'
    object_name = 'Data.Table.BuffLogical.BuffLogical_AlienWorld'
    if object_name.encode('ascii') not in root_raw:
        raise ValueError('AlienWorld member is not declared in the retained BuffLogical root')
    with source.ARCHIVE.open('rb') as stream:
        if struct.unpack('<III', stream.read(12)) != (0x1a434653, 4, 11011):
            raise ValueError('Unexpected TableBin SFC header')
        index_raw = stream.read(11011 * 12)
        index_sha = hashlib.sha256(index_raw).hexdigest()
        if index_sha != source.INDEX_SHA:
            raise ValueError(f'TableBin index identity mismatch: {index_sha}')
        index = dict(struct.iter_unpack('<QI', index_raw))
        member_offset, compressed, encoded = source.read_member(stream, index, member_path)
    alien_plain, alien_rows, alien_footer = source.decrypt_table(encoded, object_name)
    candidates = [row for row in source.row_headers(alien_plain, alien_rows, alien_footer)
                 if row[2] == 982216]
    if len(candidates) != 1:
        raise ValueError(f'Expected one AlienWorld 982216 row, got {len(candidates)}')
    start, end, buff_id, group = candidates[0]
    raw = alien_plain[start:end]
    row_sha = hashlib.sha256(raw).hexdigest()
    if (buff_id != retained_row['id'] or start != retained_row['row_offset']
            or end != retained_row['row_end'] or row_sha != retained_row['row_sha256']
            or raw.hex() != retained_row['row_hex']):
        raise ValueError('Extracted AlienWorld row differs from the retained candidate evidence')
    result['rows'].append({
        'id': 982216,
        'member': member_path,
        'tablebin_member_offset': member_offset,
        'compressed_size': len(compressed),
        'compressed_sha256': hashlib.sha256(compressed).hexdigest(),
        'encoded_size': len(encoded),
        'encoded_sha256': hashlib.sha256(encoded).hexdigest(),
        'decrypted_size': len(alien_plain),
        'decrypted_sha256': hashlib.sha256(alien_plain).hexdigest(),
        'offset': start,
        'end': end,
        'size': len(raw),
        'sha256': row_sha,
        'group_candidate': group,
        'readable_runs': readable_runs(raw, start),
    })
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()

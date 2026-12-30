"""逐个小块复核本路证据原范围；负对照只改内存副本，不修改载体。"""
import json
from pathlib import Path

from partner_accessory_play_type_20261126_trace import OUT, sha, save


def collect(node, refs):
    if isinstance(node, list):
        for row in node:
            collect(row, refs)
    elif isinstance(node, dict):
        if isinstance(node.get('source'), dict) and 'path' in node['source'] and 'offset' in node['source']:
            if 'bytes' in node and isinstance(node['bytes'], str):
                refs.append((node['source'], bytes.fromhex(node['bytes']), node.get('sha256')))
            elif 'instruction' in node:
                refs.append((node['source'], bytes.fromhex(node['instruction']['bytes']), None))
        elif all(key in node for key in ('path', 'offset', 'bytes', 'sha256')) and isinstance(node['bytes'], str):
            refs.append((node, bytes.fromhex(node['bytes']), node['sha256']))
        for value in node.values():
            collect(value, refs)


def main():
    inputs, refs = [], []
    for path in sorted(OUT.glob('*.json')):
        if path.stem in ('audit', 'manifest'):
            continue
        raw = path.read_bytes()
        collect(json.loads(raw), refs)
        inputs.append(dict(path=str(path), length=len(raw), sha256=sha(raw)))
    unique = {(row['path'], row['offset'], len(raw)): (row, raw, digest) for row, raw, digest in refs}
    audited = []
    for row, expected, digest in unique.values():
        with Path(row['path']).open('rb') as stream:
            stream.seek(row['offset'])
            original = b''.join(stream.read(min(65536, len(expected)-p)) for p in range(0, len(expected), 65536))
        assert original == expected, (row, 'original byte mismatch')
        if digest:
            assert sha(original) == digest, (row, 'recorded SHA mismatch')
        audited.append(dict(path=row['path'], offset=row['offset'], length=len(original), sha256=sha(original)))
    assert audited
    reference = next(row for row in audited if row['length'] == 0x1AF)
    with Path(reference['path']).open('rb') as stream:
        stream.seek(reference['offset'])
        raw = stream.read(reference['length'])
    altered = bytearray(raw)
    altered[0] ^= 1
    negative_detected = sha(altered) != reference['sha256']
    restored_passed = sha(raw) == reference['sha256']
    assert negative_detected and restored_passed
    result = dict(verified_source_ranges=len(audited), verified_bytes=sum(row['length'] for row in audited),
                  max_source_read=65536, original_files_written=[],
                  negative_control=dict(kind='one bit changed only in in-memory enum-span copy',
                                        modified_rejected=negative_detected, original_passed_after=restored_passed),
                  scope='bytes and digests only; raw candidate coverage or disassembly boundary is not upgraded',
                  inputs=inputs, ranges=audited)
    save('audit', result)
    print('audit', len(audited), 'ranges; negative control rejected, original passed')
    artifacts = []
    for path in sorted(OUT.iterdir()):
        if path.is_file() and path.name != 'manifest.json':
            raw = path.read_bytes()
            artifacts.append(dict(path=str(path), length=len(raw), sha256=sha(raw)))
    for path in sorted(OUT.parent.glob('partner_accessory_play_type_20261126*.py')):
        raw = path.read_bytes()
        artifacts.append(dict(path=str(path), length=len(raw), sha256=sha(raw)))
    save('manifest', dict(artifacts=artifacts,
                          scope='only this independent prefix; concurrent main-session production files are not frozen or asserted unchanged'))


if __name__ == '__main__':
    main()

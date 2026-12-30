"""Inspect an existing native SavedPacket recording without executing client code.

Layout inferred from DX12 VA 0x38df890; grouping from 0x38dfe30.
This is a validator, not a generator of invented game/login responses.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import struct


def inspect(path):
    raw = path.read_bytes()
    records = []
    errors = []
    offset = 0
    while offset < len(raw):
        start = offset
        if len(raw) - offset < 7:
            errors.append(f'truncated record header at {offset:#x}')
            break
        msg_id, size, direction = struct.unpack_from('<hiB', raw, offset)
        offset += 7
        if size < 0 or size > len(raw) - offset:
            errors.append(f'invalid payload size {size} at {start:#x}')
            break
        if direction not in (0, 1):
            errors.append(f'unknown direction {direction} at {start:#x}')
            break
        records.append({'offset': start, 'id': msg_id, 'size': size,
                        'direction': 'ToSrv' if direction else 'ToCnt'})
        offset += size
    groups = []
    last_request = None
    replies = []
    for r in records:
        if r['direction'] == 'ToSrv':
            if replies:
                groups.append({'request': last_request, 'replies': replies})
                replies = []
            last_request = r['id']
        else:
            replies.append({'id': r['id'], 'size': r['size']})
    if replies:
        groups.append({'request': last_request, 'replies': replies})
    return {'path': str(path.resolve()), 'bytes': len(raw),
            'sha256': hashlib.sha256(raw).hexdigest(),
            'record_count': len(records), 'errors': errors,
            'directions': dict(collections.Counter(r['direction'] for r in records)),
            'reply_groups': groups,
            'note': 'Empty file is structurally valid but supplies no responses.' if not raw else None}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('path', type=Path)
    args = p.parse_args()
    print(json.dumps(inspect(args.path), ensure_ascii=False, indent=2))

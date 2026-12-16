"""Locate only UI.sfc frames containing Yulingong imprint identifiers."""
from pathlib import Path
import hashlib
import json
import struct
import sys

from compression import zstd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORKSPACE = ROOT.parents[1]
sys.path.insert(0, str(WORKSPACE / 'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames

ARCHIVE = WORKSPACE / 'SFC/UI.sfc'
TERMS = (b'Imprint', b'YLGImprint', b'iImprint', b'stImprint')
MAX_DECODED_FRAME = 128 * 1024 * 1024


def read_frame(stream, pos):
    stream.seek(pos)
    decoder = zstd.ZstdDecompressor()
    parts = []
    supplied = decoded = 0
    while not decoder.eof:
        chunk = stream.read(65536) if decoder.needs_input else b''
        if not chunk and decoder.needs_input:
            raise ValueError('source ended before zstd EOF')
        supplied += len(chunk)
        part = decoder.decompress(chunk, max_length=MAX_DECODED_FRAME - decoded)
        parts.append(part)
        decoded += len(part)
        if not decoder.eof and (supplied >= 16 * 1024 * 1024 or decoded >= MAX_DECODED_FRAME):
            raise ValueError('frame exceeds discovery size bound')
    return b''.join(parts), supplied - len(decoder.unused_data)


frames = scan_zstd_frames(ARCHIVE)
result = {
    'archive': 'SFC/UI.sfc',
    'archive_bytes': ARCHIVE.stat().st_size,
    'terms': [term.decode('ascii') for term in TERMS],
    'frame_count': len(frames),
    'processed_frame_count': 0,
    'failures': [],
    'candidates': [],
}

with ARCHIVE.open('rb') as stream:
    for ordinal, pos in enumerate(frames):
        try:
            data, compressed_len = read_frame(stream, pos)
        except (zstd.ZstdError, ValueError) as error:
            result['failures'].append({'ordinal': ordinal, 'frame_offset': pos,
                                       'reason': str(error)})
            result['processed_frame_count'] = ordinal + 1
            continue
        result['processed_frame_count'] = ordinal + 1
        lower = data.lower()
        hits = []
        for term in TERMS:
            offset = lower.find(term.lower())
            if offset >= 0:
                hits.append({'term': term.decode('ascii'), 'decoded_offset': offset,
                             'context_hex': data[max(0, offset - 24):offset + len(term) + 48].hex()})
        if hits:
            stream.seek(pos)
            compressed_bytes = stream.read(compressed_len)
            result['candidates'].append({
                'ordinal_zero_based': ordinal,
                'frame_offset': pos,
                'compressed_bytes': compressed_len,
                'compressed_sha256': hashlib.sha256(compressed_bytes).hexdigest(),
                'decoded_bytes': len(data),
                'decoded_sha256': hashlib.sha256(data).hexdigest(),
                'signature': data[:3].decode('ascii', 'replace'),
                'hits': hits,
            })

out = HERE / 'imprint_frame_candidates.json'
out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
print(json.dumps({key: result[key] for key in
                  ('archive', 'frame_count', 'processed_frame_count', 'failures', 'candidates')},
                 ensure_ascii=False))

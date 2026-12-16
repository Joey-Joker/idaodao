"""Find named Yulingong UI frame metadata; write no decoded archive resources."""
from pathlib import Path
from compression import zstd
import hashlib
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT.parents[1] / 'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames

archive = ROOT.parents[1] / 'SFC/UI.sfc'
terms = [b'YuLinGongMainPanel', b'YuLinGongFortress', b'YuLinGongNode', b'YuLinGongMap']
frames = scan_zstd_frames(archive)
index = {'archive': 'SFC/UI.sfc', 'archive_bytes': archive.stat().st_size,
         'frame_convention': 'absolute byte offset of zstd magic, not frame ordinal',
         'terms': [t.decode('ascii') for t in terms], 'frames': len(frames),
         'complete': False, 'processed_magic_positions': 0,
         'decoded_frames': 0, 'decoded_bytes': 0, 'failures': [],
         'declared_length_difference_count': 0, 'candidates': []}
index_path = HERE / 'frame_candidates.json'

def save_index():
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding='utf8')

def read_complete_frame(f, pos):
    f.seek(pos)
    dec = zstd.ZstdDecompressor()
    parts = []
    supplied = decoded = 0
    while not dec.eof:
        chunk = f.read(65536) if dec.needs_input else b''
        if not chunk and dec.needs_input:
            raise ValueError('source ended before zstd EOF')
        supplied += len(chunk)
        part = dec.decompress(chunk, max_length=128*1024*1024-decoded)
        parts.append(part)
        decoded += len(part)
        if not dec.eof and (supplied >= 16*1024*1024 or decoded >= 128*1024*1024):
            raise ValueError('frame exceeds discovery size bound')
    return b''.join(parts), supplied - len(dec.unused_data)

save_index()
with archive.open('rb') as f:
    for ordinal, pos in enumerate(frames):
        f.seek(pos-4)
        declared_len = struct.unpack('<I', f.read(4))[0]
        try:
            data, compressed_len = read_complete_frame(f, pos)
        except (zstd.ZstdError, ValueError) as error:
            index['failures'].append({'frame_offset': pos, 'reason': str(error)})
            index['processed_magic_positions'] = ordinal+1
            continue
        index['decoded_frames'] += 1
        index['decoded_bytes'] += len(data)
        index['processed_magic_positions'] = ordinal+1
        if compressed_len != declared_len:
            index['declared_length_difference_count'] += 1
        lower = data.lower()
        hits = []
        for term in terms:
            offset = lower.find(term.lower())
            if offset >= 0:
                hits.append({'term': term.decode('ascii'), 'decoded_offset': offset,
                             'context_hex': data[max(0,offset-8):offset+len(term)+72].hex()})
        if hits:
            index['candidates'].append({'frame_ordinal_zero_based': ordinal, 'frame_offset': pos,
                'declared_compressed_bytes': declared_len, 'compressed_bytes': compressed_len,
                'decoded_bytes': len(data), 'decoded_sha256': hashlib.sha256(data).hexdigest(),
                'signature': data[:3].decode('ascii','replace'), 'hits': hits})
            save_index()
        elif ordinal and ordinal % 1000 == 0:
            save_index()
index['complete'] = True
save_index()
print(json.dumps({'frames': len(frames), 'decoded_frames': index['decoded_frames'],
                  'decoded_bytes': index['decoded_bytes'], 'failures': index['failures'],
                  'declared_length_difference_count': index['declared_length_difference_count'],
                  'candidates': [{'frame_offset': x['frame_offset'], 'decoded_bytes': x['decoded_bytes'],
                                  'terms': [h['term'] for h in x['hits']]} for x in index['candidates']]}, ensure_ascii=False))

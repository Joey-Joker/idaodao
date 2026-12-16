"""Extract only confirmed imprint GFX frames, with source digest checks."""
from pathlib import Path
import hashlib
import json
from compression import zstd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORKSPACE = ROOT.parents[1]
ARCHIVE = WORKSPACE / 'SFC/UI.sfc'
CANDIDATES = HERE / 'imprint_frame_candidates.json'


def decode_frame(stream, offset):
    stream.seek(offset)
    decoder = zstd.ZstdDecompressor()
    chunks = []
    supplied = 0
    while not decoder.eof:
        chunk = stream.read(65536) if decoder.needs_input else b''
        if not chunk and decoder.needs_input:
            raise ValueError(f'truncated zstd frame at {offset}')
        supplied += len(chunk)
        part = decoder.decompress(chunk, max_length=128 * 1024 * 1024)
        chunks.append(part)
    return b''.join(chunks), supplied - len(decoder.unused_data)


index = json.loads(CANDIDATES.read_text(encoding='utf8'))
manifest = {'archive': 'SFC/UI.sfc', 'archive_bytes': ARCHIVE.stat().st_size,
            'candidate_index': CANDIDATES.name, 'frames': []}
with ARCHIVE.open('rb') as source:
    for candidate in index['candidates']:
        offset = candidate['frame_offset']
        decoded, compressed_len = decode_frame(source, offset)
        source.seek(offset)
        compressed = source.read(compressed_len)
        compressed_sha = hashlib.sha256(compressed).hexdigest()
        decoded_sha = hashlib.sha256(decoded).hexdigest()
        if compressed_len != candidate['compressed_bytes'] or compressed_sha != candidate['compressed_sha256']:
            raise ValueError(f'compressed source mismatch at {offset}')
        if len(decoded) != candidate['decoded_bytes'] or decoded_sha != candidate['decoded_sha256']:
            raise ValueError(f'decoded source mismatch at {offset}')
        if not decoded.startswith(b'GFX'):
            raise ValueError(f'not a GFX carrier at {offset}')
        name = f'GFX_{offset}.bin'
        (HERE / name).write_bytes(decoded)
        manifest['frames'].append({'frame_offset': offset, 'compressed_bytes': compressed_len,
            'compressed_sha256': compressed_sha, 'decoded_bytes': len(decoded),
            'decoded_sha256': decoded_sha, 'file': name})
(HERE / 'source_frames.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf8')
print(json.dumps(manifest, ensure_ascii=False))

from pathlib import Path
from compression import zstd
import hashlib
import json
import struct
import sys
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames

TERMS = (b'Alliance', b'ALLIANCE', b'alliance', '盟会'.encode('utf-8'))

result = []
for source in sys.argv[1:] or ('SFC/Common.sfc', 'SFC/UI.sfc'):
    path = ROOT / source
    decoded = bad = 0
    with path.open('rb') as stream:
        for frame in scan_zstd_frames(path):
            stream.seek(frame - 4)
            size = struct.unpack('<I', stream.read(4))[0]
            if not 0 < size < 16 * 1024 * 1024:
                bad += 1
                continue
            try:
                raw = zstd.ZstdDecompressor().decompress(stream.read(size), max_length=64 * 1024 * 1024)
            except zstd.ZstdError:
                bad += 1
                continue
            decoded += 1
            if raw[:3] in (b'CWS', b'CFX'):
                raw = b'FWS' + raw[3:8] + zlib.decompress(raw[8:])
            terms = [word.decode() for word in TERMS if word in raw]
            if terms:
                name = f'alliance_{path.stem}_{frame}.bin'
                (HERE / name).write_bytes(raw)
                result.append(dict(source=source, frame=frame, file=name, size=len(raw),
                                   sha256=hashlib.sha256(raw).hexdigest(), terms=terms))
                print(name, len(raw), terms, flush=True)
    print(source, decoded, bad, flush=True)
(HERE / 'alliance_ui_sources.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), 'utf-8')

"""查找周目标UI中exp_reward的原始使用点；不运行SWF。"""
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

def main():
    path = ROOT / 'SFC/UI.sfc'
    hits = []
    frames = bad = 0
    with path.open('rb') as stream:
        for frame in scan_zstd_frames(path):
            stream.seek(frame - 4)
            size = struct.unpack('<I', stream.read(4))[0]
            if not 0 < size <= 8 * 1024 * 1024:
                bad += 1
                continue
            try:
                raw = zstd.ZstdDecompressor().decompress(stream.read(size), max_length=64 * 1024 * 1024)
            except zstd.ZstdError:
                bad += 1
                continue
            frames += 1
            original_signature = raw[:3].decode('ascii', 'replace')
            if raw[:3] in (b'CWS', b'CFX'):
                raw = b'FWS' + raw[3:8] + zlib.decompress(raw[8:])
            terms = [t.decode() for t in (b'exp_reward', b'GetWeeklyBPData', b'GetBPRewards', b'GetWeeklyBPCommonInfo') if t in raw]
            if not terms:
                continue
            filename = f'resources_UI_{frame}.bin'
            (HERE / filename).write_bytes(raw)
            hits.append(dict(file=filename, frame=frame, size=len(raw), sha256=hashlib.sha256(raw).hexdigest(), terms=terms, original_signature=original_signature))
    result = dict(source='SFC/UI.sfc', frames=frames, bad=bad, hits=hits)
    (HERE / 'resources_weekly_ui_index.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()

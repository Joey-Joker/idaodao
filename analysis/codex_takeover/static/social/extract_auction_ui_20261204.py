"""提取原拍卖行界面，保留压缩块偏移与内容摘要。"""
from compression import zstd
from hashlib import sha256
from pathlib import Path
import json
import struct
import sys
import zlib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames

if __name__ == '__main__':
    rows = []
    path = ROOT / 'SFC/UI.sfc'
    with path.open('rb') as stream:
        for offset in scan_zstd_frames(path):
            stream.seek(offset - 4)
            size, = struct.unpack('<I', stream.read(4))
            if not 0 < size < 16 * 1024 * 1024:
                continue
            packed = stream.read(size)
            try:
                raw = zstd.decompress(packed)
            except zstd.ZstdError:
                continue
            if raw[:3] in (b'CWS', b'CFX'):
                raw = b'FWS' + raw[3:8] + zlib.decompress(raw[8:])
            if b'AuctionHouse' not in raw and b'AuctionListView.as' not in raw:
                continue
            file = HERE / f'auction_UI_{offset}.bin'
            file.write_bytes(raw)
            rows.append(dict(file=file.name, offset=offset, packed_bytes=size,
                             packed_sha256=sha256(packed).hexdigest(), sha256=sha256(raw).hexdigest()))
            print(rows[-1], flush=True)
    (HERE / 'auction_ui_sources_20261204.json').write_text(json.dumps(rows, indent=2), encoding='utf-8')

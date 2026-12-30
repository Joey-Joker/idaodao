"""提取每周目标BattlePass原脚本及原配置，独立保存证据索引。"""
from pathlib import Path
from compression import zstd
import hashlib
import json
import mmap
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames

def main():
    sources = []
    path = ROOT / 'SFC/Common.sfc'
    result = dict(source='SFC/Common.sfc', decoded=0, bad=0, hits=[])
    with path.open('rb') as stream:
        for frame in scan_zstd_frames(path):
            stream.seek(frame - 4)
            size = struct.unpack('<I', stream.read(4))[0]
            if not 0 < size <= 8 * 1024 * 1024:
                result['bad'] += 1
                continue
            try:
                raw = zstd.ZstdDecompressor().decompress(stream.read(size), max_length=64 * 1024 * 1024)
            except zstd.ZstdError:
                result['bad'] += 1
                continue
            result['decoded'] += 1
            terms = [t.decode() for t in (b'BattlePass', b'WeeklyBP') if t in raw]
            if not terms:
                continue
            filename = f'resources_Common_{frame}.bin'
            (HERE / filename).write_bytes(raw)
            result['hits'].append(dict(file=filename, frame=frame, size=len(raw), sha256=hashlib.sha256(raw).hexdigest(), terms=terms, head=raw[:100].decode('utf8', 'replace')))
    sources.append(result)
    path = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
    manifest = []
    with path.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for name in ('BattlePassClientTable', 'BattlePassGoodRewardClientTable', 'BattlePassFashionShowClientTable'):
            for i, match in enumerate(re.finditer(('<' + name + '>').encode(), data)):
                start = data.rfind(b'<NewObj', max(0, match.start() - 500), match.start())
                end = data.find(b'</NewObj>', match.end()) + len(b'</NewObj>')
                raw = data[start:end]
                filename = f'tables_{name}_{i}.xml'
                (HERE / filename).write_bytes(raw)
                manifest.append(dict(file=filename, offset=start, size=len(raw), sha256=hashlib.sha256(raw).hexdigest()))
    (HERE / 'resources_battlepass_index.json').write_text(json.dumps(dict(scripts=sources, tables=manifest), ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(dict(scripts=result['hits'], tables=manifest), ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()

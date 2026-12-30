"""限定读取 Common/UI 原包的 zstd 块，保留伙伴及师妹脚本命中证据。"""
import hashlib
import json
import struct
import sys
from compression import zstd
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames

TERMS = (b'SisterConfig', b'PartnerConfig', b'QSSister', b'QSPartner',
         b'init_lidao', b'nFightAttrTransRatio', b'GrowthDayNeed')


def main():
    evidence = []
    for name in sys.argv[1:] or ['Common.sfc', 'UI.sfc']:
        source = ROOT / 'SFC' / name
        positions = scan_zstd_frames(source)
        stats = dict(package=name, frames=len(positions), decoded=0, failed=0,
                     decoded_bytes=0, hits=[])
        with source.open('rb') as stream:
            for position in positions:
                stream.seek(position - 4)
                size, = struct.unpack('<I', stream.read(4))
                if not 0 < size <= 8 * 1024 * 1024:
                    stats['failed'] += 1
                    continue
                blob = stream.read(size)
                try:
                    data = zstd.ZstdDecompressor().decompress(blob, max_length=1 << 30)
                except zstd.ZstdError:
                    stats['failed'] += 1
                    continue
                stats['decoded'] += 1
                stats['decoded_bytes'] += len(data)
                terms = [term for term in TERMS if term in data]
                if not terms:
                    continue
                target = HERE / ('package_' + source.stem + '_' + str(position) + '.bin')
                target.write_bytes(data)
                row = dict(offset=position, compressed_size=size, size=len(data),
                           sha256=hashlib.sha256(data).hexdigest(), file=target.name,
                           terms=[term.decode() for term in terms], preview=[])
                for term in terms:
                    hit = data.find(term)
                    row['preview'].append(data[max(0, hit-160):hit+300].decode('utf-8', errors='replace'))
                stats['hits'].append(row)
        evidence.append(stats)
        print(json.dumps(stats, ensure_ascii=False), flush=True)
    target = HERE / 'companion_package_scan.json'
    target.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()

"""定点检查历史登记含服务端脚本的data_bas_0，只保存命中源码。"""
from pathlib import Path
import hashlib
import json
import mmap
import re
import zlib


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT.parents[1] / 'data_bas_0.vfs'
OUT = Path(__file__).with_name('server_source_probe_phase8_indexed_20261127')
LIMIT = 2 * 1024 * 1024
TERMS = (b'ItemGiftDropReward', b'LuaSlgGetLastAllianceRank', b'LuaSlgGetLastMerit',
         b'SealIsNowAfterDay', b'nInitGuarantee', b'nDefaultReward',
         b'575003', b'575004', b'INSTANCE50013', b'INSTANCE50014',
         b'INSTANCE50015', b'INSTANCE50020', b'DART_DELIVERY_MANOR',
         b'IDENTITY_DAILY_DART_DELIVERY', b'INSTANCE10047', b'INSTANCE10048', b'INSTANCE10049')


def main():
    OUT.mkdir(exist_ok=False)
    hits = []
    payload_index = []
    valid = errors = capped = candidates = screened = 0
    total_output = 0
    scan_completed = True
    with SOURCE.open('rb') as stream:
        source_hash = hashlib.file_digest(stream, 'sha256').hexdigest()
        with mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            assert mm[:8] == b'vfs \x02\x00\x00\x00'
            cursor = 0
            while (tag := mm.find(b'data', cursor)) >= 0:
                cursor = tag + 4
                start = tag + 16
                if mm[start:start + 2] not in (b'\x78\x01', b'\x78\x9c', b'\x78\xda', b'\x78\x5e'):
                    continue
                candidates += 1
                decoder = zlib.decompressobj()
                try:
                    prefix = decoder.decompress(mm[start:start + 65536], 4096)
                except zlib.error:
                    errors += 1
                    continue
                total_output += len(prefix)
                if not any(term in prefix for term in (b'module', b'function', b'require', b'Lua')):
                    continue
                screened += 1
                decoder = zlib.decompressobj()
                try:
                    decoded = decoder.decompress(mm[start:start + LIMIT], LIMIT)
                except zlib.error:
                    errors += 1
                    continue
                total_output += len(decoded)
                if total_output > 512 * 1024 * 1024:
                    scan_completed = False
                    break
                if not decoder.eof:
                    capped += 1
                    continue
                valid += 1
                modules = re.findall(rb'module\s*\(\s*[\x22\x27]([^\x22\x27]{1,100})', decoded)
                imports = re.findall(rb'(?:require|dofile|import)\s*\(?\s*[\x22\x27]([^\x22\x27]{1,200})', decoded)
                payload_index.append(dict(block_offset=tag, decoded_size=len(decoded),
                                          decoded_sha256=hashlib.sha256(decoded).hexdigest(),
                                          module_names=[m.decode('ascii', errors='replace') for m in modules],
                                          literal_imports=[m.decode('ascii', errors='replace') for m in imports]))
                matched = [term.decode('ascii') for term in TERMS if term in decoded]
                if not matched:
                    continue
                compressed_size = min(LIMIT, len(mm) - start) - len(decoder.unused_data)
                name = hex(tag) + '.bin'
                (OUT / name).write_bytes(decoded)
                hits.append(dict(block_offset=tag, compressed_start=start, compressed_size=compressed_size,
                                 decoded_size=len(decoded), decoded_sha256=hashlib.sha256(decoded).hexdigest(),
                                 file=name, terms=matched, module_names=[m.decode('ascii', errors='replace') for m in modules]))
    report = dict(schema='mall-server-source-probe-phase8-v1', source=str(SOURCE), source_sha256=source_hash,
                  script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  source_size=SOURCE.stat().st_size, candidates=candidates, valid_complete_zlib_blocks=valid,
                  invalid_zlib_candidates=errors, capped_or_incomplete_blocks=capped, total_decoded_bytes=total_output,
                  script_prefix_candidates=screened, scan_completed=scan_completed, last_scanned_offset=cursor,
                  previous_attempt=dict(result='512MiB decoded budget exceeded before report creation', saved_matches=0,
                                        directory='server_source_probe_phase8_20261127'),
                  limits=dict(compressed_bytes_per_block=LIMIT, decoded_bytes_per_block=LIMIT, total_decoded_bytes=512 * 1024 * 1024),
                  terms=[term.decode('ascii') for term in TERMS], matches=hits, payload_index=payload_index,
                  limitations=['Only zlib payloads immediately after data+16 are inspected; other encodings and noncontiguous files remain unknown.',
                               'Full payload is inspected only when first 4096 decoded bytes contain module/function/require/Lua; other payloads remain unknown.',
                               'Numeric text matches alone are not item-rule authority. A module name does not prove an archive pathname or server/client execution.',
                               'No script or native code is executed. No production source, catalog or role save is changed.'])
    destination = OUT / 'report.json'
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    assert json.loads(destination.read_bytes()) == report
    print(json.dumps({key: report[key] for key in ('candidates', 'valid_complete_zlib_blocks', 'capped_or_incomplete_blocks', 'matches')}, ensure_ascii=False))


if __name__ == '__main__':
    main()

"""只读核查文心鉴定概率表；仅将证据写入本脚本旁的 JSON。"""
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import zipfile


CORE = Path(__file__).resolve().parent
ROOT = CORE.parents[1]
REPORT = CORE / 'wenxin_probability_search_20261205.json'
SEED = 0x1712E27F4D2960DB
TABLES = ('WenxinXilianProbTable', 'WenxinXilianItemTable',
          'WenxinXilianTejiTable', 'WenxinXilianTable', 'WenxinXinjingTable')
PATHS = [f'{prefix}\\{name}.{suffix}' for name in TABLES
         for prefix, suffix in (('Cache\\Data\\Table\\WenxinTable', 'bin'),
                                ('Data\\Table\\WenxinTable', 'xml'))]
PATHS = [name.replace('\\\\', '\\') for name in PATHS]


def path_hash(name):
    value = SEED
    for byte in name.replace('/', '\\').upper().encode('ascii'):
        value = (value * 67 + byte) & 0xffffffffffffffff
    return value


def main():
    expected = {path_hash(name): name for name in PATHS}
    archives = []
    unsupported = []
    for path in sorted([*ROOT.glob('*.sfc'), *(ROOT / 'SFC').glob('*.sfc')]):
        with path.open('rb') as stream:
            header = stream.read(12)
            if len(header) != 12 or header[:4] != b'SFC\x1a':
                unsupported.append(dict(path=str(path.relative_to(ROOT)), header_hex=header.hex()))
                continue
            magic, version, count = struct.unpack('<4sII', header)
            if version != 4:
                unsupported.append(dict(path=str(path.relative_to(ROOT)), header_hex=header.hex(), version=version))
                continue
            if 12 + count * 12 > path.stat().st_size:
                raise ValueError(f'Unsupported SFC index: {path}')
            raw = stream.read(count * 12)
            hits = [dict(name=expected[key], ordinal=ordinal, offset=offset)
                    for ordinal, (key, offset) in enumerate(struct.iter_unpack('<QI', raw))
                    if key in expected]
            archives.append(dict(path=str(path.relative_to(ROOT)), rows=count,
                                 index_sha256=hashlib.sha256(raw).hexdigest(), hits=hits))
    binaries = []
    for path in (ROOT / 'XVersion/WuXia_Client_dx12.exe',
                 ROOT / 'analysis/protect/out/client_text_nr2.bin'):
        raw = path.read_bytes()
        pattern = rb'[A-Za-z0-9_.\\/:]*WenxinXilianProbTable[A-Za-z0-9_.\\/:]*'
        occurrences = [dict(offset=match.start(), text=match.group().decode('ascii'))
                       for match in re.finditer(pattern, raw)]
        binaries.append(dict(path=str(path.relative_to(ROOT)), bytes=len(raw),
                             sha256=hashlib.sha256(raw).hexdigest(), occurrences=occurrences))
    packages = []
    for path in sorted(ROOT.glob('tianya_re_assets_*.zip')):
        with zipfile.ZipFile(path) as archive:
            matches = [name for name in archive.namelist() if 'wenxin' in name.lower()]
            packages.append(dict(path=str(path.relative_to(ROOT)), entries=len(archive.infolist()),
                                 wenxin_names=matches))
    manifests = []
    for path in (ROOT / 'analysis/vfs/current_inventory_20261122/manifest.jsonl',
                 ROOT / 'analysis/vfs/out/manifest.jsonl'):
        raw = path.read_bytes()
        rows = [json.loads(line) for line in raw.splitlines()]
        hits = [row for row in rows if 'wenxinxilian' in row['name'].lower()]
        manifests.append(dict(path=str(path.relative_to(ROOT)), rows=len(rows), hits=hits,
                              sha256=hashlib.sha256(raw).hexdigest(), historical_partial_inventory=True))
    dump = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
    needles = ('WenxinXilianProbTable', 'attr_ratio', 'rand_weight')
    with dump.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        probes = [dict(text=text, encoding=encoding, first_offset=data.find(text.encode(encoding)))
                  for text in needles for encoding in ('ascii', 'utf-16le')]
    table_dump = dict(path=str(dump.relative_to(ROOT)), bytes=dump.stat().st_size, probes=probes)
    vfs_files = []
    forms = [(text, encoding, text.encode(encoding))
             for text in ('WenxinXilianProbTable', 'WENXINXILIANPROBTABLE', 'wenxinxilianprobtable')
             for encoding in ('ascii', 'utf-16le')]
    for ordinal, path in enumerate(sorted(ROOT.glob('*.vfs')), 1):
        with path.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
            hits = []
            for text, encoding, needle in forms:
                offset = data.find(needle)
                if offset >= 0:
                    hits.append(dict(text=text, encoding=encoding, first_offset=offset))
            vfs_files.append(dict(path=path.name, bytes=len(data), hits=hits))
        if ordinal % 8 == 0:
            print(f'VFS name probes complete: {ordinal}', flush=True)
    save = CORE / 'role_inventory_281475032260660.mall.json'
    saved = json.loads(save.read_bytes())
    selected = [row for row in saved['items'] if row['position'] == 108]
    session = CORE / 'offline_sessions/6314273e837a44c4a0cd6e001f2e3f33.server.jsonl'
    attempts = []
    for line in session.read_bytes().splitlines():
        row = json.loads(line)
        if row.get('kind') == 'request' and row.get('mid') == 0x1b3d:
            raw = bytes.fromhex(row['hex'])
            attempts.append(dict(time=row['time'], sequence=int.from_bytes(raw[8:16], 'big'),
                                 rows=list(struct.iter_unpack('>iii', raw[32:]))))
        elif row.get('kind') == 'response' and row.get('mid') == 0x1b3e:
            attempts[-1]['result'] = struct.unpack_from('>ii', bytes.fromhex(row['hex']), 12)
    result = dict(date='2026-12-05', policy='保留原服规则，不引入替代概率',
                  search_paths=PATHS, archives=archives, unsupported=unsupported,
                  binaries=binaries, packages=packages, vfs_manifests=manifests,
                  table_dump=table_dump, raw_vfs_name_probes=vfs_files,
                  runtime=dict(session=str(session.relative_to(ROOT)), attempts=attempts,
                               selected_slot_in_saved_inventory=selected),
                  scope='当前根目录及 SFC 目录的全部 SFC v4 路径哈希索引；两个已知客户端载体的 ASCII 表名；完整表转储；两份历史 VFS 名称清单；根目录全部 VFS 的 ASCII/UTF-16LE 大小写表名；两份 REA ZIP 的文件名。SFC v2 场景文件未解析；名称探测不排除改名、压缩或其他编码；历史 VFS 清单不完整；ZIP 文件名未命中不排除成员内部内容。',
                  production_modified=False, player_saves_modified=False)
    REPORT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    prob_hits = [(row['path'], hit) for row in archives for hit in row['hits']
                 if 'WenxinXilianProbTable' in hit['name']]
    print(json.dumps(dict(report=str(REPORT), archives=len(archives),
                          index_rows=sum(row['rows'] for row in archives),
                          probability_hits=prob_hits, unsupported_scene_v2=len(unsupported),
                          control_archives=[row['path'] for row in archives if row['hits']],
                          binary_occurrences=binaries, packages=packages, vfs_manifests=manifests,
                          table_dump=table_dump, vfs_files=len(vfs_files),
                          vfs_bytes=sum(row['bytes'] for row in vfs_files),
                          vfs_name_hits=[row for row in vfs_files if row['hits']],
                          runtime=result['runtime']),
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

"""读取本机魅力表与历史客户端代码；不执行游戏。"""
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / 'mall')]
import current_listen_static as m
from decode_common_reward_ptt_20261112 import Reader, SOURCE, path_hash
from compression import zstd


def tables():
    result = {}
    with SOURCE.open('rb') as stream:
        magic, version, count = struct.unpack('<4sII', stream.read(12))
        assert magic == b'SFC\x1a' and version == 4
        index = dict(struct.iter_unpack('<QI', stream.read(count * 12)))
        for name in ('CharmProgressRewardTable', 'CharmLevelTable'):
            path = f'Cache\\Data\\Table\\Charm\\{name}.bin'
            offset = index[path_hash(path)]
            stream.seek(offset)
            data = zstd.ZstdDecompressor().decompress(stream.read(struct.unpack('<I', stream.read(4))[0]), max_length=2**22)
            (HERE / (name + '.bin')).write_bytes(data)
            fields = [(field, 'qstring' if field in ('nName', 'nComment', 'nIcon') else 'i32')
                      for field in (('nId', 'nComment', 'nNeedCharmValue', 'nRewardItemId', 'nRewardItemNum')
                                    if name == 'CharmProgressRewardTable' else
                                    ('nId', 'nName', 'nComment', 'nIcon', 'nCharmType', 'nLevel',
                                     'nCharmValue', 'nSubCharmType', 'nSubCharmValue', 'nRewardId'))]
            reader = Reader(data)
            assert reader.qname() == reader.qname() == name and reader.number('<H') == 1
            rows = []
            for _ in range(reader.number('<I')):
                assert reader.number('<H') == len(fields)
                rows.append({field: reader.field(kind) for field, kind in fields})
            assert reader.qname() == 'GameObj' and reader.number('<H') == 2
            assert reader.field('qstring') == 'Data.Table.Charm.' + name
            assert reader.number('<I') == 1024 and reader.pos == len(data)
            (HERE / (name + '.json')).write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf8')
            print(name, len(rows))
            result[name] = dict(path=path, offset=offset, sha256=hashlib.sha256(data).hexdigest())
    rewards = json.loads((HERE.parent / 'mall/medal_resources/common_reward_ptt_decoded_20261112.json').read_bytes())
    rewards = [row for row in rewards if 1904050 <= row['m_nId'] <= 1904054]
    assert len(rewards) == 5
    (HERE / 'level_rewards.json').write_text(json.dumps(rewards, ensure_ascii=False, indent=2), encoding='utf8')
    (HERE / 'table_sources.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')


def xrefs():
    raw = m.EXE_PATH.read_bytes()
    targets = {}
    for match in re.finditer(rb'[ -~]{5,}', raw):
        s = match.group()
        if (b'CHARM_' in s or b'MeiLi' in s or b'Meili' in s or b'MEILI_ACHV_CHANGE' in s) and len(s) < 180:
            targets[m.IB + m.PE.get_rva_from_offset(match.start())] = s.decode()
    pattern = re.compile(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    lines = []
    for region in m.MAP['regions']:
        code = m.DUMP[region['off']:region['off'] + region['size']]
        for match in pattern.finditer(code):
            at = match.start()
            if at + 7 > len(code):
                continue
            va = region['va'] + at
            target = va + 7 + struct.unpack_from('<i', code, at + 3)[0]
            if target in targets:
                lines.append(f'{va:#x} -> {target:#x} {targets[target]}')
    (HERE / 'xrefs.txt').write_text('\n'.join(lines) + '\n', encoding='utf8')
    print('xrefs', len(lines))


if __name__ == '__main__':
    tables()
    xrefs()

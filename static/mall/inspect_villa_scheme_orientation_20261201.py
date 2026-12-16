"""从原SFC精确成员重建方案方向按钮索引和ApplyScheme参数链。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from decode_common_reward_ptt_20261112 import path_hash
from inspect_gfx_abc import abc
from dis_gfx_abc import dis

ROOT = Path(__file__).resolve().parents[4]
ARCHIVE = ROOT / 'SFC/UI.sfc'
OUTPUT = Path(__file__).with_name('villa_scheme_orientation_contract_20261201.json')


if __name__ == '__main__':
    members = []
    with ARCHIVE.open('rb') as stream:
        header = stream.read(24)
        index_data = stream.read(struct.unpack_from('<I', header, 8)[0]*12)
        index = dict(struct.iter_unpack('<QI', index_data))
        for member, methods in (
                ('Data/UI/VillaSchemePanel.swf', (249, 263, 285, 286, 306)),
                ('Data/UI/VillaTemplatePanel.swf', (170, 173))):
            offset = index[path_hash(member)]
            stream.seek(offset)
            size, = struct.unpack('<I', stream.read(4))
            packed = stream.read(size)
            raw = zstd.decompress(packed)
            n = raw[8] >> 3
            pos = 8+(5+4*n+7)//8+4
            blocks = []
            while pos+2 <= len(raw):
                tag, = struct.unpack_from('<H', raw, pos)
                pos += 2
                kind, size = tag >> 6, tag & 63
                if size == 63:
                    size, = struct.unpack_from('<I', raw, pos)
                    pos += 4
                start = pos
                pos += size
                if kind == 82:
                    abc_start = raw.index(0, start+4)+1
                    source = raw[abc_start:pos]
                    decoded = abc(source)
                    selected = []
                    for mid in methods:
                        body = next(row for row in decoded['bodies'] if row['method'] == mid)
                        selected.append(dict(method=mid, names=decoded['methods'][mid]['traits'],
                            gfx_offset=abc_start+body['offset'], bytes=body['length'],
                            sha256=sha256(bytes.fromhex(body['code'])).hexdigest(),
                            code_hex=body['code'], instructions=dis(decoded, mid).splitlines()))
                    blocks.append(dict(offset=abc_start, bytes=len(source),
                        sha256=sha256(source).hexdigest(), methods=selected))
                if kind == 0:
                    break
            if len(blocks) != 1:
                raise ValueError(f'方向面板ABC数量变化: {member}')
            members.append(dict(member=member, index_offset=offset,
                compressed_offset=offset+4, compressed_bytes=len(packed),
                compressed_sha256=sha256(packed).hexdigest(),
                decoded_bytes=len(raw), decoded_sha256=sha256(raw).hexdigest(), abc=blocks[0]))

    checks = []
    for member, mid, fields in (
            (members[0], 285, ((0xc2, '::button_south'), (0xce, '::button_west'),
                              (0xda, '::button_north'), (0xe6, '::button_east'))),
            (members[0], 286, ((0x45, "'orientation'"), (0x4c, '::selectedIndex'))),
            (members[0], 263, ((0x1f, "'orientation'"), (0x23, '::ori'))),
            (members[0], 306, ((0x1a, 'orientation'), (0x25, '::ApplyScheme'))),
            (members[1], 170, ((0xd8, '::button_south'), (0xe4, '::button_west'),
                              (0xf0, '::button_north'), (0xfc, '::button_east'))),
            (members[1], 173, ((0x11, "'orientation'"), (0x18, '::selectedIndex')))):
        method = next(row for row in member['abc']['methods'] if row['method'] == mid)
        for offset, symbol in fields:
            instruction, = [line for line in method['instructions'] if line.startswith(f'{offset:04x} ')]
            if not instruction.rstrip().endswith(symbol):
                raise ValueError(f'方向参数链变化: {member["member"]} method{mid} {offset:#x}')
            checks.append(dict(member=member['member'], method=mid, offset=hex(offset), symbol=symbol))

    report = dict(schema='villa-scheme-orientation-contract-v1', as_of='2026-12-01',
        archive=str(ARCHIVE), archive_header_hex=header.hex(),
        archive_index_sha256=sha256(index_data).hexdigest(),
        script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), members=members,
        checks=checks,
        observed=[
            '原单户方案和模板面板向ButtonGroup添加按钮的次序均为南、西、北、东；默认选择索引0。',
            '单户方案确认时，type0将button_group.selectedIndex作为orientation；其他type使用0。',
            'BuildDialog保留ori，OnApply将scheme、landIds、orientation作为ApplyScheme的三个参数。',
        ],
        local_policy=[
            '本地已保存方案仅应用到保存时的原地块；索引0保持捕获的世界坐标与朝向。',
            '本地索引1/2/3绕地块矩形中心顺时针旋转90/180/270度，Z保持；父子每个世界姿态只变换一次。',
        ],
        unresolved='UI按钮索引不证明原服务端的旋转中心、几何变换或跨地块高度映射；本报告无客户端运行或可视验收。')
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2)+chr(10), encoding='utf8')
    print(json.dumps(dict(output=str(OUTPUT), members=len(members), methods=7, checks=len(checks)), ensure_ascii=False))

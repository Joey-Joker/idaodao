"""核对原见闻3131的事件、地图和客户端状态协议；不写角色存档。"""
import hashlib
import json
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET

from compression import zstd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(HERE.parent), str(HERE.parent / 'mall')]
from decode_common_reward_ptt_20261112 import path_hash
import current_listen_static as native


def main():
    sources = []
    rows = {}
    archive = ROOT / 'SFC/TableBin.sfc'
    with archive.open('rb') as stream:
        magic, version, count = struct.unpack('<4sII', stream.read(12))
        assert (magic, version) == (b'SFC\x1a', 4)
        index = dict(struct.iter_unpack('<QI', stream.read(count * 12)))
        for path, attribute, value in (
                ('Data/Table/Plot/PlotTable_jianwen.xml', 'iPlotId', '3131'),
                ('Data/Table/EventSystemTable/EventConfigTable.xml', 'EventID', '13001')):
            offset = index[path_hash(path)]
            stream.seek(offset)
            size, = struct.unpack('<I', stream.read(4))
            raw = zstd.ZstdDecompressor().decompress(stream.read(size), max_length=2**24)
            output = HERE / Path(path).name
            assert output.read_bytes() == raw
            table = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
            row, = [dict(e.attrib) for e in table.iter() if e.get(attribute) == value]
            rows[attribute] = row
            sources.append(dict(archive='SFC/TableBin.sfc', path=path, offset=offset,
                size=len(raw), sha256=hashlib.sha256(raw).hexdigest(), extracted=output.name))
    assert rows['iPlotId']['iEventId'] == rows['EventID']['EventID'] == '13001'
    assert rows['EventID']['MapID'] == '10899'
    # 原消息名分发表：ecx先减0x4e22，字节二次索引后取得消息名分支。
    names = {}
    for mid in (0x4F6C, 0x4F6D, 0x4F6E, 0x4F6F):
        slot = native.rd(0x3D2FC94 + mid - 0x4E22, 1)[0]
        target = native.IB + int.from_bytes(native.rd(0x3D2F948 + slot * 4, 4), 'little')
        code = native.rd(target, 8)
        assert code[:3] == bytes.fromhex('488d05') and code[-1] == 0xC3
        names[hex(mid)] = native.string(target + 7 + struct.unpack_from('<i', code, 3)[0])
    assert names['0x4f6c'] == 'CS_MSGID_PLOT_STATUS_SET_EVENT'
    result = dict(sources=sources, original_plot=rows['iPlotId'], original_event=rows['EventID'],
        protocol_names=names, status_event=dict(mid=0x4F6C, decoder='0x38f3320',
            handler='0x1d242d0 -> 0x18eda30', fields=['iPlotId:i32be', 'iPlotStatus:i32be'], completed=2),
        static_provenance=dict(dump=str(native.DUMP_PATH.relative_to(ROOT)),
            dump_sha256=hashlib.sha256(native.DUMP).hexdigest(),
            limitation='历史客户端代码；未声称与当前运行进程字节一致。'),
        local_completion=dict(source='state.travel.dungeons.records[10899].clears',
            writer='dungeon_journal.death(final=True)，与击杀及通关同一存档事务',
            policy='沿用现有离线话本通关规则；未恢复原潜行全阶段或原服务端完成调度。',
            migration='直接读取已有通关记录，无新增存档字段或回填'))
    output = HERE / 'plot_3131_source.json'
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + chr(10), encoding='utf8')
    print(json.dumps(dict(output=str(output), plot=3131, event=13001, map=10899,
                          protocol_names=names), ensure_ascii=False))


if __name__ == '__main__':
    main()

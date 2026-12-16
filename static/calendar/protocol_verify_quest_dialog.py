"""原Quest谈话codec/资源目标对齐验证，不操作游戏。"""
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / 'mall')]
from emulate_empty_actor import CPU, OUTPUT, STREAM


def main():
    count = 0
    for quest_id in (45001, 45227, 45115):
        root = ET.fromstring((HERE / f'tables_force_dialog_{quest_id}.xml').read_bytes().replace(b'[XlsProp]', b'XlsProp'))
        q = next(x for x in root.findall('.//m_vecQuestDialog') if x.get('m_nQuestID') == str(quest_id))
        chains = [x for x in q.findall('.//m_RequestChain') if 'm_nArg' in x.attrib]
        for chain in chains:
            index = int(chain.attrib['m_nArg'])
            npc_template = int(chain.attrib['m_nNPCID'])
            # RID是会话实体，不能将原模板ID直接放RID字段。
            rid = (2 << 48) | npc_template
            body = struct.pack('>IQi', quest_id, rid, index)
            cpu = CPU(body)
            cpu.reg['rdx'] = 0x1bef
            cpu.reg['r8'] = STREAM
            assert cpu.run(0x3a8c960) == (0, 16)
            assert any(target == '0x39658c0' for _, target, *_ in cpu.calls)
            assert cpu.read(OUTPUT, 4) == quest_id
            assert cpu.read(OUTPUT + 4, 8) == rid
            assert cpu.read(OUTPUT + 12, 4) == index
            notify = struct.pack('>iBIBiB', 1, 1, quest_id, index, 1, 0)
            cpu = CPU(notify)
            assert cpu.run(0x3a89e10) == (0, len(notify))
            assert cpu.read(OUTPUT, 4) == 1
            assert cpu.read(OUTPUT + 4, 1) == 1
            assert cpu.read(OUTPUT + 5, 4) == quest_id
            assert cpu.read(OUTPUT + 9, 1) == index
            assert cpu.read(OUTPUT + 10, 4) == 1
            assert cpu.read(OUTPUT + 14, 1) == 0
            cpu = CPU(struct.pack('>Q', rid))
            assert cpu.run(0x39c7d00) == (0, 8)
            rsp = struct.pack('>QiBBBB', rid, 0, 0, 0, 0, 0)
            cpu = CPU(rsp)
            assert cpu.run(0x3af0c90) == (0, 16)
            assert cpu.read(OUTPUT, 8) == rid
            count += 1
    assert count == 7
    print('原QuestDialog7条资源链通过：1BEF16字节实际mux与目标Arg、1BE5绝对计数、CDC/CE5谈话外壳')


if __name__ == '__main__':
    main()

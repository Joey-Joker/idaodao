"""恢复原收藏室外观卡片与消息表；只读取历史客户端资料。"""
from contextlib import redirect_stdout
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / 'mall')]
import current_listen_static as m
from emulate_empty_actor import CPU


def xml_rows(name):
    text = (HERE / name).read_text(encoding='utf8')
    return ET.fromstring(re.sub(r' \[XlsProp\]="[^"]*"', '', text)).findall('./*/mItems/mItems')


def main():
    stages = {int(row.attrib['iStageId']): row.attrib for row in xml_rows('SumeruCollectStageTable.xml')}
    sets = {row['nFashionSetID']: row['szEquipsArray'] for row in json.loads((HERE / 'fashion_sets.json').read_bytes())}
    cards = {}
    for row in xml_rows('SumeruCollectCardTable.xml'):
        a = row.attrib
        if a.get('eSecondType') != 'E_SCCST_Fashion_Set':
            continue
        fashion = [int(v.attrib['v']) for v in row.findall('./iFashionSetIdArray/iFashionSetIdArray')]
        ids = [int(v.attrib['v']) for v in row.findall('./iCardStageArray/iCardStageArray')]
        assert all(fid in sets and sets[fid] for fid in fashion)
        assert [stages[s]['etype'] for s in ids] == ['E_SCST_Fashion_Own', 'E_SCST_Fashion_Snap']
        cards[a['iCardId']] = dict(sets={str(fid): sets[fid] for fid in fashion},
                                  stages=ids, xinli=[int(stages[s]['iXinliReward']) for s in ids])
    sources = {name: hashlib.sha256((HERE / name).read_bytes()).hexdigest() for name in (
        'SumeruCollectCardTable.xml', 'SumeruCollectStageTable.xml', 'fashion_sets.json')}
    (HERE / 'collector_fashion_cards.json').write_text(
        json.dumps(dict(sources=sources, cards=cards), ensure_ascii=False, indent=2), encoding='utf8')
    print('fashion cards', len(cards))
    messages = {}
    for mid in range(0x3553, 0x3591):
        cpu = CPU(b'')
        cpu.put('rcx', mid)
        cpu.run(0x3d1f0b0)
        messages[hex(mid)] = dict(name=m.string(cpu.get('rax')),
            decoder_case=hex(m.IB + struct.unpack('<I', m.rd(0x3b7554c + 4*(mid - 0x3553), 4))[0]))
    (HERE / 'collector_message_routes.json').write_text(json.dumps(messages, indent=2), encoding='utf8')
    with (HERE / 'collector_card_state_native.txt').open('w', encoding='utf8') as stream, redirect_stdout(stream):
        for va, size in ((0x3d1f0b0, 0x35), (0x3d22a20, 0x215), (0x3b74c50, 0x910),
                         (0x394ae40, 0x1b10), (0x27a0852, 0xf5)):
            m.dis(va, size)


if __name__ == '__main__':
    main()

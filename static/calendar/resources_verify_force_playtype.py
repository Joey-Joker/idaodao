"""保存的原RandomGroup decoder：0/17无额外union、6有DailyMenghui。"""
from pathlib import Path
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'mall'))
sys.path.insert(0, str(HERE.parents[1]))
from emulate_empty_actor import CPU, OUTPUT
from quest_protocol import _random


def main():
    base = dict(last_peek=101, period_end=202, uncommit_count=1,
                inherit_count=2, max_acceptable=3, last_replace=303,
                replaced_count=4, cur_committed=2, total_committed=99)
    cases = []
    for kind in (0, 17, 6):
        data = dict(base, play_type=kind)
        if kind == 6:
            data['round'] = dict(in_round=1, committed=(401, 402),
                                 accepted=(501,), accepted_level=150)
        wire = _random(data)
        cpu = CPU(wire)
        result = cpu.run(0x3a850b0)
        assert result == (0, len(wire)), result
        assert cpu.read(OUTPUT + 0x20, 1) == kind
        assert cpu.read(OUTPUT + 0xae, 4) == 99
        assert cpu.read(OUTPUT + 0x1c, 4) == 2
        assert len(wire) == (62 if kind == 6 else 37)
        if kind == 6:
            assert cpu.read(OUTPUT + 0x21, 1) == 1
            assert cpu.read(OUTPUT + 0x22, 4) == 2
        cases.append(dict(play_type=kind, wire_bytes=len(wire),
                          wire_hex=wire.hex(), result=result,
                          native_bType=cpu.read(OUTPUT + 0x20, 1),
                          native_cur_committed=cpu.read(OUTPUT + 0x1c, 4),
                          native_total_committed=cpu.read(OUTPUT + 0xae, 4)))
    (HERE / 'resources_force_playtype_verification.json').write_text(
        json.dumps(dict(decoder='0x3A850B0', cases=cases,
                        scope='Saved decoder instruction interpretation only'),
                   ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('原RandomGroup decoder 0/17各37B、6有union62B全部逐字段通过。')


if __name__ == '__main__':
    main()

"""用保存的原48A9 decoder验证13字段；不执行游戏二进制。"""
from pathlib import Path
import json
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'mall'))
from emulate_empty_actor import CPU, OUTPUT

FIELDS = [
    ('dwPrestige_cur_value', 0, 4),
    ('dwPrestige_cur_value_uplimit', 4, 4),
    ('dwPrestige_period_value', 8, 4),
    ('dwPrestige_period_value_uplimit', 12, 4),
    ('dwFame_cur_value', 16, 4),
    ('dwFame_period_value', 20, 4),
    ('dwFame_pre_period_value', 24, 4),
    ('dwFame_level', 28, 4),
    ('dwFame_level_maintance_cost', 32, 4),
    ('bFame_exceed_daily_limit', 36, 1),
    ('dwFame_exp_cur_value', 37, 4),
    ('dwFame_exp_period_value', 41, 4),
    ('dwFame_exp_pre_period_value', 45, 4),
]


def main():
    cases = [
        (101, 202, 303, 404, 505, 606, 707, 808, 909, 1, 1111, 1212, 1313),
        (0,) * 13,
        (0x80000001, 0xffffffff, 0xfedcba98, 0x12345678,
         0xfffffffe, 0x87654321, 0x10203040, 16, 150,
         255, 0xf0e0d0c0, 0xffffffff, 0x80000000),
    ]
    rows = []
    for values in cases:
        wire = struct.pack('>9IB3I', *values)
        cpu = CPU(wire)
        result = cpu.run(0x3c47620)
        decoded = [cpu.read(OUTPUT + offset, size) for _, offset, size in FIELDS]
        assert result == (0, 49), result
        assert decoded == list(values), (values, decoded)
        rows.append({'values': list(values), 'wire_hex': wire.hex(),
                     'decoder_result': result, 'decoded': decoded})
    result = {
        'schema': 'renown48a9-saved-decoder-verification-v2',
        'decoder': '0x3C47620', 'encoder': '0x3C47510',
        'wire_format': '>9IB3I', 'wire_bytes': 49,
        'fields': [{'name': n, 'body_offset': o, 'size': s} for n, o, s in FIELDS],
        'cases': rows,
        'scope': 'Pure instruction interpreter on saved generated decoder; no game execution',
    }
    (HERE / 'resources_jhfame_sync_verification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('48A9原decoder：3例、39字段全部匹配；每例49字节，无运行时访问。')


if __name__ == '__main__':
    main()

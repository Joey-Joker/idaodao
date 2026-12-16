"""Test-only original DEL decoder, interpreted from the saved client code.

This has no native process access. The field names are independently established
by 3BF0800 debug labels and 2F8DC00's comparisons, not the Python builder.
"""
from pathlib import Path
import struct
import sys

STATIC = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STATIC), str(STATIC / 'mall')]
from emulate_empty_actor import CPU, OUTPUT


def decode_remove(packet):
    if len(packet) < 24 or struct.unpack_from('>III', packet) != (len(packet), 0x162, 0x162):
        raise ValueError('DEL envelope')
    cpu = CPU(packet[12:])
    status, used = cpu.run(0x3BF0940)
    if status or used != len(packet) - 12:
        raise ValueError(('original DEL decode', status, used))
    count = cpu.read(OUTPUT + 8, 4)
    return {
        'target': cpu.read(OUTPUT, 8),
        'count': count,
        'records': [dict(instance=cpu.read(OUTPUT + 12 + i * 8, 4),
                         buff_id=cpu.read(OUTPUT + 16 + i * 8, 4))
                    for i in range(count)],
    }


def removed_pairs(packet):
    """Canonical public API order (buffID, instance), after original decode."""
    return [(row['buff_id'], row['instance']) for row in decode_remove(packet)['records']]

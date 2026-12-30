"""Verify imprint receive-handler branches against the retained static dump."""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
DUMP = HERE / 'node_count_config_writer_disassembly_20261127.txt'
SCHEMA = CORE / 'tmp' / 'ylg_scripts' / 'ylg_wire_schema.json'

dump_text = DUMP.read_text(encoding='utf-8')
assert '镜像 SHA256=f895a66e9952932d5ca2470227db61479f5d01046b15ec99db73c323a4b07ffd' in dump_text
schema = json.loads(SCHEMA.read_text(encoding='utf-8'))


def walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def fields(opcode):
    matches = [row for row in walk(schema) if row.get('op') == opcode]
    assert len(matches) == 1, (opcode, len(matches))
    return [field for handler in matches[0]['handlers'] for field in handler['fields']]


def function(name):
    start = re.search(r'^\{"name": "' + re.escape(name) + r'".*$', dump_text, re.M)
    assert start, name
    end = re.search(r'^\{"name": ', dump_text[start.end():], re.M)
    section = dump_text[start.start():start.end() + end.start()] if end else dump_text[start.start():]
    return {int(match.group(1), 16): line for line in section.splitlines()
            if (match := re.match(r'VA 0x([0-9a-fA-F]+) ', line))}


def has(instructions, address, fragment):
    line = instructions[address]
    assert fragment in line, f'{address:#x}: expected {fragment!r}; got {line!r}'


assert fields('0x43b2') == ['iLevel', 'iCamp_pos', 'iRet', 'iImprint_cnt', 'astImprint_arr']
assert fields('0x43b4') == ['iLevel', 'iCamp_pos', 'iIdx', 'iRet', 'stImprint_info']
assert fields('0x43b6') == ['iLevel', 'iCamp_pos', 'iRet']
for opcode, callback in (('0x43b2', '0x31c8ff0'),
                         ('0x43b4', '0x31c9000'),
                         ('0x43b6', '0x31c9010')):
    assert f'"opcode": "{opcode}"' in dump_text
    assert f'"callback_va": "{callback}"' in dump_text

get_thunk = function('imprint_get_43b2_thunk')
has(get_thunk, 0x31C8FF0, 'lea rdx, [rcx + 4]')
has(get_thunk, 0x31C8FFB, 'jmp 0x31a9ff0')
select_thunk = function('imprint_select_43b4_thunk')
has(select_thunk, 0x31C9000, 'lea rdx, [rcx + 4]')
has(select_thunk, 0x31C900B, 'jmp 0x31aa270')

get = function('imprint_get_handoff')
has(get, 0x31AA018, 'mov ecx, dword ptr [rdx + 8]')
has(get, 0x31AA01B, 'test ecx, ecx')
has(get, 0x31AA01D, 'je 0x31aa029')
has(get, 0x31AA01F, 'call 0x2660440')
has(get, 0x31AA024, 'jmp 0x31aa24a')
has(get, 0x31AA029, 'cmp dword ptr [rdx + 0xc], 2')
has(get, 0x31AA067, 'lea r9, [rdi + 0x10]')
has(get, 0x31AA0A2, 'lea r9, [rdi + 0x18]')

select = function('imprint_select_handoff')
has(select, 0x31AA29C, 'mov ecx, dword ptr [rdx + 0xc]')
has(select, 0x31AA29F, 'test ecx, ecx')
has(select, 0x31AA2A1, 'je 0x31aa2ad')
has(select, 0x31AA2A3, 'call 0x2660440')
has(select, 0x31AA2A8, 'jmp 0x31aa591')
has(select, 0x31AA2AD, 'xor esi, esi')
has(select, 0x31AA2AF, 'mov dword ptr [rdx + 4], esi')
has(select, 0x31AA2B2, 'mov eax, dword ptr [rdx + 0x10]')

reset = function('imprint_reset_43b6')
has(reset, 0x31C9016, 'mov ecx, dword ptr [rcx + 0xc]')
has(reset, 0x31C9020, 'test ecx, ecx')
has(reset, 0x31C9022, 'je 0x31c902e')
has(reset, 0x31C9029, 'jmp 0x2660440')
has(reset, 0x31C902E, 'mov word ptr [rbx + 0x3c50], 0')

print('PASS: imprint response field order and nonzero-iRet early-exit branches match the retained static dump.')

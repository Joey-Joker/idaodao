from collections import defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
FILES = {
    'codec': (ROOT / 'static/xinfa/tengxin_codec.txt',
              '2a2451dbe98c1808d38238453d4a7c821db778cf2b3d72bbec185ba4e9482316'),
    'learn': (ROOT / 'static/xinfa/tengxin_learn_logic.txt',
              '7d89e6da4d65758623d86d676fcf98d91581b1d66f23b7ac10ec77abfdc1997a'),
}
TARGET = Path(__file__).with_suffix('.json')
if TARGET.exists():
    raise FileExistsError('Do not overwrite this bounded phase11 evidence')

sources = {}
records = {}
for key, (path, expected) in FILES.items():
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected:
        raise ValueError(f'Saved disassembly identity changed: {path}')
    ranges = []
    instructions = []
    for line_number, line in enumerate(raw.decode('utf-8').splitlines(), 1):
        header = re.fullmatch(r'RANGE (0x[0-9a-fA-F]+) \.\. (0x[0-9a-fA-F]+)', line)
        if header:
            start, stop = (int(header[n], 16) for n in (1, 2))
            ranges.append(dict(start=hex(start), stop_exclusive=hex(stop),
                               header_line=line_number))
            continue
        match = re.match(r'^([0-9a-fA-F]{8})\s+([0-9a-fA-F]+)\s+(\S+)(?:\s+(.*))?$', line)
        if not match:
            continue
        address = int(match[1], 16)
        size = len(bytes.fromhex(match[2]))
        if not start <= address < address + size <= stop:
            raise ValueError(f'Instruction outside its recorded range: {path}:{line_number}')
        instructions.append(dict(line=line_number, address=hex(address),
                                 size=size, bytes=match[2], mnemonic=match[3],
                                 operands=(match[4] or '').strip(),
                                 range_index=len(ranges) - 1))
    direct = defaultdict(list)
    indirect = []
    for instruction in instructions:
        if instruction['mnemonic'] != 'call':
            continue
        if re.fullmatch(r'0x[0-9a-f]+', instruction['operands']):
            direct[instruction['operands']].append(
                dict(line=instruction['line'], address=instruction['address']))
        else:
            indirect.append(instruction)
    for index, window in enumerate(ranges):
        items = [i for i in instructions if i['range_index'] == index]
        window.update(instructions=len(items),
                      recorded_bytes=sum(i['size'] for i in items),
                      last_instruction=items[-1]['address'])
    sources[key] = dict(path=str(path), sha256=digest, ranges=ranges,
                        instruction_count=len(instructions),
                        direct_call_count=sum(map(len, direct.values())),
                        direct_targets=dict(direct), indirect_calls=indirect,
                        indirect_call_count=len(indirect))
    records[key] = instructions

proof_windows = [
    ('request_count_read', 'codec', 0x3985CE1, 0x3985D35),
    ('request_count_named_field', 'codec', 0x3985DB2, 0x3985DD5),
    ('response_count_limit', 'codec', 0x3985E68, 0x3985E91),
    ('response_count_named_field', 'codec', 0x398624B, 0x39862A2),
    ('string_allocation_not_identified_submit_callback', 'learn', 0x30403C9, 0x304043D),
    ('power_calculation_then_display', 'learn', 0x3040F06, 0x3040FE4),
    ('color_string_helper', 'learn', 0x30412B5, 0x30412F3),
]
excerpts = []
for label, key, start, stop in proof_windows:
    selected = [i for i in records[key] if start <= int(i['address'], 16) < stop]
    excerpts.append(dict(id=label, source=key, start=hex(start),
                         stop_exclusive=hex(stop), instructions=selected))

all_instructions = [i for items in records.values() for i in items]
immediates = [i for i in all_instructions
              if any(int(value, 16) == 0x456C
                     for value in re.findall(r'(?<!\w)0x([0-9a-f]+)(?!\w)', i['operands']))]
codec_entry_calls = {
    entry: [dict(source=key, **site)
            for key, value in sources.items()
            for site in value['direct_targets'].get(entry, [])]
    for entry in ('0x3985c50', '0x3985d40')
}
record = dict(
    schema='phase11-yanxin-ui-submit-bounded-v1',
    recorded_at=datetime.now().astimezone().isoformat(),
    authority='Two saved disassembly texts only; no target execution or new binary decode',
    question='Original UI 1/2/3/4 -> 0x456C iTengxin_num -> cost',
    sources=sources, excerpts=excerpts,
    bounded_observations=dict(
        instruction_count=len(all_instructions),
        direct_calls=sum(s['direct_call_count'] for s in sources.values()),
        indirect_calls=sum(s['indirect_call_count'] for s in sources.values()),
        literal_0x456c_operand_matches=immediates,
        direct_calls_to_saved_request_decoder_or_field_printer=codec_entry_calls,
        response_count_field='iXinfa2_num at response object +6',
        request_count_field='iTengxin_num at request object +6',
        same_offset_is_not_same_structure=True),
    decision=dict(
        status='no_evidence_anchored_submit_entry_in_supplied_slices',
        ui_choice_to_request_mapping_proven=False,
        request_count_to_original_cost_proven=False,
        submit_function_or_callback_identified=False,
        new_direct_edges_followed=0,
        historical_dump_or_map_read=False,
        snapshot_identity_not_revalidated=True,
        response_max_five_is_not_original_request_range=True,
        missing_edge='Original UI choice callback or concrete request-construction/send caller, with field assignment provenance',
        negative_scope='Only the three recorded ranges in these two files; indirect targets and outside callees remain unresolved',
        pending_changed=False, newly_supported_products=[]),
    operations=dict(rea_mcp_calls=0, binary_session_calls=0,
                    production_or_test_imports=0, tests_run=0,
                    game_launch_or_attach=False, production_writes=[]),
    command="& 'E:/Python315/python.exe' -B static/mall/phase11_yanxin_ui_submit_20261128.py")
TARGET.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps(dict(output=str(TARGET),
                      observations=record['bounded_observations'],
                      decision=record['decision']), ensure_ascii=False))

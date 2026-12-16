"""仅沿已存RDX=W取[0x729DE0,0x729FE0)历史静态直接流。"""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import capstone
from capstone.x86 import X86_OP_IMM

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).resolve().with_suffix('')
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
PRIOR = ROOT / 'static/mall/phase14_dual_w_dispatch_20261128.json'
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'
START, STOP = 0x729DE0, 0x729FE0


def main():
    prior_raw = PRIOR.read_bytes()
    prior = json.loads(prior_raw)
    anchors = [i for w in prior['windows'] for i in w['instructions']
               if i['va'] in ('0x71b8a8', '0x71bc4e')]
    if len(anchors) != 2 or any(i['mnemonic'] != 'call' or i['operands'] != hex(START) for i in anchors):
        raise ValueError('既有两个直接call种子不符')
    map_raw = MAP.read_bytes()
    map_sha = hashlib.sha256(map_raw).hexdigest()
    if map_sha != EXPECTED_MAP:
        raise ValueError('历史map完整SHA不符')
    mapping = json.loads(map_raw)
    region, = [r for r in mapping['regions'] if r['va'] <= START < STOP <= r['va'] + r['size']]
    offset = region['off'] + START - region['va']
    with DUMP.open('rb') as stream:
        dump_sha = hashlib.file_digest(stream, 'sha256').hexdigest()
        if dump_sha != EXPECTED_DUMP:
            raise ValueError('历史dump完整SHA不符')
        stream.seek(offset)
        raw = stream.read(STOP - START)
    if len(raw) != STOP - START:
        raise ValueError('固定窗口短读')
    if (prior['identity']['dump_sha256'], prior['identity']['map_sha256']) != (dump_sha, map_sha):
        raise ValueError('旧RDX=W证据身份不符')
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    todo, decoded, calls, branches, exits = [START], {}, [], [], []
    while todo:
        address = todo.pop(0)
        while address not in decoded:
            if not START <= address < STOP:
                exits.append({'site': hex(address), 'reason': '窗口边界，不扩窗'})
                break
            ins = next(decoder.disasm(raw[address - START:], address, count=1), None)
            if ins is None:
                exits.append({'site': hex(address), 'reason': '窗尾不能解码完整指令'})
                break
            read_regs, written_regs = ins.regs_access()
            decoded[address] = {'va': hex(address), 'bytes': ins.bytes.hex(),
                                'mnemonic': ins.mnemonic, 'operands': ins.op_str,
                                'registers_read': [ins.reg_name(r) for r in read_regs],
                                'registers_written': [ins.reg_name(r) for r in written_regs]}
            if ins.group(capstone.CS_GRP_RET) or ins.mnemonic in ('int3', 'ud2', 'hlt'):
                exits.append({'site': hex(address), 'reason': ins.mnemonic})
                break
            if ins.group(capstone.CS_GRP_CALL):
                calls.append({'site': hex(address), 'operand': ins.op_str,
                              'direct': ins.operands[0].type == X86_OP_IMM, 'followed': False})
            if ins.group(capstone.CS_GRP_JUMP):
                direct = ins.operands[0].type == X86_OP_IMM
                target = ins.operands[0].imm if direct else None
                inside = direct and START <= target < STOP
                branches.append({'site': hex(address), 'target': ins.op_str,
                                 'conditional': ins.mnemonic != 'jmp', 'inside_window': inside})
                if inside:
                    todo.append(target)
                else:
                    exits.append({'site': hex(address), 'target': ins.op_str,
                                  'reason': '窗外直接分支或间接分支，未跟随'})
                if ins.mnemonic == 'jmp':
                    break
            address += ins.size
    instructions = [decoded[a] for a in sorted(decoded)]
    data = {
        'schema': 'phase14-dual-w-copy-20261128-v1',
        'recorded_at': datetime.now().astimezone().isoformat(),
        'status': 'SINGLE_HISTORY_WINDOW_CAPTURED_PENDING_INTERPRETATION',
        'identity': {'dump': str(DUMP), 'dump_size': DUMP.stat().st_size,
                     'dump_sha256': dump_sha, 'map': str(MAP), 'map_sha256': map_sha,
                     'full_sha_verified': True, 'current_pe_read': False,
                     'decoder': 'Capstone ' + capstone.__version__ + ' x86_64'},
        'prior': {'path': str(PRIOR), 'sha256': hashlib.sha256(prior_raw).hexdigest(),
                  'old_call_anchors_not_redecoded': anchors,
                  'incoming_arguments': {'RCX': '新局部目标对象L', 'RDX': 'W'},
                  'old_w_plus8_a_evidence': '沿用此前报告，不重取旧helper/callback/dispatcher'},
        'window': {'va': hex(START), 'end_exclusive': hex(STOP), 'raw_size': len(raw),
                   'dump_file_offset': offset, 'region': region, 'raw_hex': raw.hex(),
                   'raw_sha256': hashlib.sha256(raw).hexdigest(), 'instructions': instructions,
                   'calls': calls, 'branches': branches, 'exits': exits,
                   'provider_function_boundary_claimed': False},
        'method': '入口直接流；条件两臂仅窗内跟随；call只记录并按返回建立续流；ret停止；不解邻接callee',
        'findings': [], 'unknowns': [],
        'scope': {'windows': 1, 'bytes_limit': 512, 'callee_followed': False,
                  'production_writes': [], 'old_test_writes': [], 'business_tests': 0,
                  'mcp_calls': 0, 'target_execute_or_attach': False,
                  'service_or_process_control': False, 'formal_save_access': False,
                  'agents_created_or_closed': 0},
        'commands': [{'command': "& 'E:/Python315/python.exe' -B 'static/mall/phase14_dual_w_copy_20261128.py'"}]
    }
    PREFIX.with_suffix('.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k:v for k,v in data['window'].items() if k not in ('raw_hex','instructions')},ensure_ascii=False,indent=2))
    for i in instructions:
        print(f"{i['va']} {i['bytes']:24} {i['mnemonic']:8} {i['operands']}")


if __name__ == '__main__':
    main()

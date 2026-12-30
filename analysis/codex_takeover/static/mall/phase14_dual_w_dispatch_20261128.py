"""沿保存的W传递直接边取至多两个0x200历史窗；不运行目标。"""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import sys
import capstone
from capstone.x86 import X86_OP_IMM

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).resolve().with_suffix('')
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'
PRIOR = ROOT / 'static/mall/phase11_dual_owner_edge_20261128.json'
FIRST, SIZE = 0x71B700, 0x200


def main():
    start = int(sys.argv[1], 0) if len(sys.argv) > 1 else FIRST
    out = PREFIX.with_suffix('.json')
    if out.exists():
        data = json.loads(out.read_bytes())
        if len(data['windows']) >= 2:
            raise ValueError('两个新窗口预算已用完')
        if start in [int(w['va'], 16) for w in data['windows']]:
            raise ValueError('不重复取已有窗口')
        first = data['windows'][0]
        direct_targets = [c['target'] for c in first['calls'] if c['direct']]
        direct_targets += [e['target'] for e in first['exits'] if e.get('direct')]
        if hex(start) not in direct_targets:
            raise ValueError('第二窗不是第一窗的已存直接目标')
    else:
        if start != FIRST:
            raise ValueError('首窗须为保存call 0x286614B的目标0x71B700')
        prior_raw = PRIOR.read_bytes()
        prior = json.loads(prior_raw)
        site = [i for w in prior['windows'] for i in w['instructions']
                if i['va'] == '0x286614b']
        if len(site) != 1 or site[0]['operands'] != hex(FIRST):
            raise ValueError('旧现场直接call记录不符')
        data = {
            'schema': 'phase14-dual-w-dispatch-20261128-v1',
            'recorded_at': datetime.now().astimezone().isoformat(),
            'status': 'BOUNDED_W_DIRECT_EDGE_CAPTURE_PENDING_INTERPRETATION',
            'prior': {'path': str(PRIOR), 'sha256': hashlib.sha256(prior_raw).hexdigest(),
                      'old_call_site': site[0], 'old_not_newly_decoded': [
                          '0x286612B call 0x2898050; 返回RAX=W',
                          '0x286613D [rsp+0x20]=P; 0x2866142 R9=W',
                          '0x2866145 R8=&[rbp-0x38]; 0x2866149 EDX=0',
                          '0x286614B call 0x71B700；RCX来自全局[0x67ED1B8]']},
            'identity': {}, 'windows': [], 'findings': [], 'commands': [],
            'scope': {'new_window_limit': 2, 'bytes_per_window_limit': SIZE,
                      'production_writes': [], 'old_test_writes': [], 'business_tests': 0,
                      'mcp_calls': 0, 'target_execute_or_attach': False,
                      'process_or_service_actions': False, 'formal_save_access': False,
                      'agents_created_or_closed': 0,
                      'old_callback_or_dispatcher_recaptured': False}}
    with DUMP.open('rb') as stream:
        dump_sha = hashlib.file_digest(stream, 'sha256').hexdigest()
        if dump_sha != EXPECTED_DUMP:
            raise ValueError('历史dump完整SHA不符')
        map_raw = MAP.read_bytes()
        map_sha = hashlib.sha256(map_raw).hexdigest()
        if map_sha != EXPECTED_MAP:
            raise ValueError('历史map完整SHA不符')
        mapping = json.loads(map_raw)
        regions = [r for r in mapping['regions']
                   if r['va'] <= start < start + SIZE <= r['va'] + r['size']]
        if len(regions) != 1:
            raise ValueError('窗口未完整处于单个历史region')
        region = regions[0]
        offset = region['off'] + start - region['va']
        stream.seek(offset)
        raw = stream.read(SIZE)
    if len(raw) != SIZE:
        raise ValueError('历史窗短读')
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    todo, decoded, calls, exits, branches = [start], {}, [], [], []
    stop = start + SIZE
    while todo:
        address = todo.pop(0)
        while address not in decoded:
            if not start <= address < stop:
                exits.append({'site': hex(address), 'reason': '到窗界，不追加字节'})
                break
            ins = next(decoder.disasm(raw[address-start:], address, count=1), None)
            if ins is None:
                exits.append({'site': hex(address), 'reason': '保存尾字节不能解码完整指令'})
                break
            decoded[address] = {'va': hex(address), 'bytes': ins.bytes.hex(),
                                'mnemonic': ins.mnemonic, 'operands': ins.op_str}
            if ins.group(capstone.CS_GRP_RET) or ins.mnemonic in ('int3', 'ud2', 'hlt'):
                exits.append({'site': hex(address), 'reason': ins.mnemonic})
                break
            if ins.group(capstone.CS_GRP_CALL):
                direct = ins.operands[0].type == X86_OP_IMM
                calls.append({'site': hex(address), 'target': ins.op_str,
                              'direct': direct, 'callee_followed_in_this_window': False})
            if ins.group(capstone.CS_GRP_JUMP):
                direct = ins.operands[0].type == X86_OP_IMM
                target = ins.operands[0].imm if direct else None
                branches.append({'site': hex(address), 'target': ins.op_str,
                                 'conditional': ins.mnemonic != 'jmp'})
                if direct and start <= target < stop:
                    todo.append(target)
                else:
                    exits.append({'site': hex(address), 'target': ins.op_str,
                                  'direct': direct, 'reason': '跳转窗外或间接目标，不跟随'})
                if ins.mnemonic == 'jmp':
                    break
            address += ins.size
    window = {'va': hex(start), 'end_exclusive': hex(stop), 'raw_size': SIZE,
              'dump_file_offset': offset, 'region': region, 'raw_hex': raw.hex(),
              'raw_sha256': hashlib.sha256(raw).hexdigest(),
              'instructions': [decoded[a] for a in sorted(decoded)],
              'calls': calls, 'branches': branches, 'exits': exits,
              'function_boundary_certified': False}
    data['windows'].append(window)
    data['identity'] = {'dump': str(DUMP), 'size': DUMP.stat().st_size,
                        'dump_sha256': dump_sha, 'map': str(MAP), 'map_sha256': map_sha,
                        'full_sha_checks_passed': True,
                        'current_pe_read': False, 'decoder': 'Capstone '+capstone.__version__}
    data['commands'].append({'command': "& 'E:/Python315/python.exe' -B 'static/mall/phase14_dual_w_dispatch_20261128.py' " + hex(start)})
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k:v for k,v in window.items() if k not in ('instructions','raw_hex')},ensure_ascii=False,indent=2))
    for i in window['instructions']:
        print(f"{i['va']} {i['bytes']:24} {i['mnemonic']:8} {i['operands']}")


if __name__ == '__main__':
    main()

"""仅跟随0x2898094->0x289B880；历史窗口内按可达直接流解码。"""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import json
import capstone
from capstone.x86 import X86_OP_IMM

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('')
DUMP_PATH = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP_PATH = DUMP_PATH.with_suffix('.map.json')
PRIOR_PATH = ROOT / 'static/mall/phase12_dual_capture_20261128.json'
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'
TARGET, WINDOW_SIZE = 0x289B880, 0x200


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    dump, map_raw = DUMP_PATH.read_bytes(), MAP_PATH.read_bytes()
    if digest(dump) != EXPECTED_DUMP or digest(map_raw) != EXPECTED_MAP:
        raise ValueError('历史dump/map SHA不符')
    mapping = json.loads(map_raw.decode('utf-8'))
    prior_raw = PRIOR_PATH.read_bytes()
    prior = json.loads(prior_raw.decode('utf-8'))

    def read(va, size):
        matches = [r for r in mapping['regions']
                   if r['va'] <= va and va + size <= r['va'] + r['size']]
        if len(matches) != 1:
            raise ValueError('窗口必须完整处于单个历史region')
        r = matches[0]
        offset = r['off'] + va - r['va']
        raw = dump[offset:offset + size]
        if len(raw) != size:
            raise ValueError('窗口短读')
        return raw, offset, r

    anchor_va, anchor_size = 0x2898094, 5
    anchor, anchor_offset, _ = read(anchor_va, anchor_size)
    old = prior['window']
    old_offset = anchor_va - int(old['va'],16)
    if anchor != bytes.fromhex(old['raw_hex'])[old_offset:old_offset + anchor_size]:
        raise ValueError('phase12原call锚点不符')
    raw, offset, region = read(TARGET, WINDOW_SIZE)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    pending, decoded, branches, calls, unresolved = [TARGET], {}, [], [], []
    rets = []
    while pending:
        at = pending.pop(0)
        while at not in decoded:
            if not TARGET <= at < TARGET + WINDOW_SIZE:
                unresolved.append({'va':hex(at),'reason':'直接可达目标位于本窗口外，未取字节'})
                break
            ins = next(md.disasm(raw[at-TARGET:],at,count=1),None)
            if ins is None:
                unresolved.append({'va':hex(at),'reason':'保存窗口不能解码完整指令'})
                break
            decoded[at] = {'va':hex(at),'bytes':ins.bytes.hex(),
                           'mnemonic':ins.mnemonic,'operands':ins.op_str}
            after = at + ins.size
            if ins.group(capstone.CS_GRP_RET):
                rets.append(hex(at))
                break
            if ins.mnemonic == 'int3':
                unresolved.append({'va':hex(at),'reason':'可达流到int3，不跨过填充猜下一函数'})
                break
            if ins.group(capstone.CS_GRP_CALL):
                target = hex(ins.operands[0].imm) if ins.operands[0].type == X86_OP_IMM else None
                calls.append({'site':hex(at),'target':target,'operands':ins.op_str,'followed':False})
            if ins.group(capstone.CS_GRP_JUMP):
                target = ins.operands[0].imm if ins.operands[0].type == X86_OP_IMM else None
                branches.append({'site':hex(at),'target':hex(target) if target is not None else None,
                                 'conditional':ins.mnemonic != 'jmp'})
                if target is None:
                    unresolved.append({'va':hex(at),'reason':'间接跳转目标未知'})
                elif TARGET <= target < TARGET + WINDOW_SIZE:
                    pending.append(target)
                else:
                    unresolved.append({'va':hex(target),'reason':'分支目标在本窗口外'})
                if ins.mnemonic == 'jmp':
                    break
            at = after
    instructions = [decoded[va] for va in sorted(decoded)]
    data = {
        'schema':'phase13-dual-capture-20261128-v1',
        'recorded_at':datetime.now(timezone(timedelta(hours=8))).isoformat(),
        'status':'ONE_REACHABLE_WINDOW_CAPTURED_PENDING_INTERPRETATION',
        'identity':{'dump':str(DUMP_PATH),'dump_size':len(dump),'dump_sha256':digest(dump),
                    'map':str(MAP_PATH),'map_sha256':digest(map_raw),'sha_checks_passed':True,
                    'current_pe_read':False,'provider_function_range_claimed':False},
        'prior_evidence':{'path':str(PRIOR_PATH),'sha256':digest(prior_raw),
                          'call_site':hex(anchor_va),'call_raw_hex':anchor.hex(),
                          'call_raw_sha256':digest(anchor),'dump_file_offset':anchor_offset,
                          'call_matches_phase12':True,
                          'incoming_arguments':{'RCX':'A','RDX':'P'}},
        'windows':[{'name':'primary_helper','va':hex(TARGET),'end_exclusive':hex(TARGET+WINDOW_SIZE),
                    'requested_bytes':WINDOW_SIZE,'dump_file_offset':offset,'region':region,
                    'raw_hex':raw.hex(),'raw_sha256':digest(raw),'instructions':instructions,
                    'reachable_instruction_bytes':sum(len(bytes.fromhex(i['bytes'])) for i in instructions),
                    'observed_rets':rets,'direct_branches':branches,'calls':calls,
                    'unresolved_flow':unresolved,'complete_function_proven':False}],
        'method':{'decoder':'Capstone '+capstone.__version__+' x86_64',
                  'flow':'入口出发，直接分支两臂；ret停止；call记录目标不进入；不线性解释邻接函数。',
                  'primary_max_bytes':'0x300','primary_actual_bytes':hex(WINDOW_SIZE),
                  'child_max_windows':1,'child_max_bytes':'0x180','child_windows_used':0,
                  'rea_calls':0,'native_execution':False},
        'observations':[],'remaining_direct_edges':[],
        'scope':{'production_writes':[],'existing_test_writes':[],'test_runs':0,
                 'wrapper_reanalysis':False,'broad_owner_search':False,
                 'game_or_service_actions':False,'formal_save_access':False,
                 'agents_created_or_closed':0}
    }
    PREFIX.with_suffix('.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'sha_checks_passed':True,'window_va':hex(TARGET),'raw_bytes':len(raw),
                      'raw_sha256':digest(raw),'observed_rets':rets,'calls':calls,
                      'unresolved_flow':unresolved},ensure_ascii=False))
    for i in instructions:
        print(f"{i['va']} {i['bytes']:24s} {i['mnemonic']:8s} {i['operands']}")


if __name__ == '__main__':
    main()


"""仅解码同SHA历史dump的[0x2866A50,0x2866BD0)可达直接流。"""
from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib
import json
import capstone
from capstone.x86 import X86_OP_IMM

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('')
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
PRIOR = ROOT / 'static/mall/phase13_dual_capture_20261128.json'
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'
START, END = 0x2866A50, 0x2866BD0


def main():
    map_raw = MAP.read_bytes()
    map_sha = hashlib.sha256(map_raw).hexdigest()
    if map_sha != EXPECTED_MAP:
        raise ValueError('历史map SHA不符，停止提取')
    mapping = json.loads(map_raw.decode('utf-8'))
    regions = [r for r in mapping['regions']
               if r['va'] <= START and END <= r['va'] + r['size']]
    if len(regions) != 1:
        raise ValueError('授权窗口未完整落在唯一历史region')
    region = regions[0]
    offset = region['off'] + START - region['va']
    with DUMP.open('rb') as stream:
        dump_sha = hashlib.file_digest(stream, 'sha256').hexdigest()
        if dump_sha != EXPECTED_DUMP:
            raise ValueError('历史dump SHA不符，停止提取')
        stream.seek(offset)
        raw = stream.read(END - START)
    if len(raw) != END - START:
        raise ValueError('授权窗口短读')
    prior_raw = PRIOR.read_bytes()
    prior = json.loads(prior_raw.decode('utf-8'))
    if (prior['identity']['dump_sha256'] != dump_sha
            or prior['identity']['map_sha256'] != map_sha):
        raise ValueError('上轮捕获报告的历史身份与本次不符')
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    queue, decoded, branches, calls, stops = [START], {}, [], [], []
    while queue:
        address = queue.pop(0)
        while address not in decoded:
            if not START <= address < END:
                stops.append({'site': hex(address), 'reason': '窗口边界；未取窗外字节'})
                break
            ins = next(md.disasm(raw[address - START:], address, count=1), None)
            if ins is None:
                stops.append({'site': hex(address), 'reason': '窗内剩余字节不能解码完整指令'})
                break
            read_regs, write_regs = ins.regs_access()
            decoded[address] = {
                'va': hex(address), 'bytes': ins.bytes.hex(),
                'mnemonic': ins.mnemonic, 'operands': ins.op_str,
                'registers_read': [ins.reg_name(r) for r in read_regs],
                'registers_written': [ins.reg_name(r) for r in write_regs],
            }
            if ins.group(capstone.CS_GRP_RET) or ins.mnemonic in ('int3', 'ud2', 'hlt'):
                stops.append({'site': hex(address), 'reason': ins.mnemonic})
                break
            if ins.group(capstone.CS_GRP_CALL):
                target = ins.operands[0].imm if ins.operands[0].type == X86_OP_IMM else None
                calls.append({'site': hex(address),
                              'target': hex(target) if target is not None else None,
                              'operand': ins.op_str, 'followed': False})
            if ins.group(capstone.CS_GRP_JUMP):
                target = ins.operands[0].imm if ins.operands[0].type == X86_OP_IMM else None
                conditional = ins.mnemonic != 'jmp'
                inside = target is not None and START <= target < END
                branches.append({'site': hex(address),
                                 'target': hex(target) if target is not None else None,
                                 'conditional': conditional, 'within_window': inside})
                if inside:
                    queue.append(target)
                else:
                    stops.append({'site': hex(address),
                                  'target': hex(target) if target is not None else None,
                                  'reason': '分支越界或间接目标未知；不跟随'})
                if not conditional:
                    break
            address += ins.size
    instructions = [decoded[a] for a in sorted(decoded)]
    occupied = {}
    for instruction in instructions:
        address = int(instruction['va'], 16)
        for byte in range(address, address + len(bytes.fromhex(instruction['bytes']))):
            if byte in occupied:
                raise ValueError('可达指令互相重叠，需人工核对')
            occupied[byte] = address
    data = {
        'schema': 'phase13-dual-callback-20261128-v1',
        'recorded_at': datetime.now(timezone(timedelta(hours=8))).isoformat(),
        'status': 'BOUNDED_WINDOW_EXTRACTED_PENDING_INTERPRETATION',
        'identity': {'dump': str(DUMP), 'dump_size': DUMP.stat().st_size,
                     'dump_sha256': dump_sha, 'map': str(MAP), 'map_sha256': map_sha,
                     'sha_checks_passed': True, 'current_pe_read': False,
                     'provider_function_range_claimed': False},
        'prior_evidence': {'path': str(PRIOR),
                           'sha256': hashlib.sha256(prior_raw).hexdigest(),
                           'recorded_not_newly_decoded': [
                               '0x289B8D5: [A+0x18] = 0x2866A50',
                               '0x289B8D9: [A+0x20] = P',
                               'W+8 -> H=A on observed normal return path'],
                           'callback_entry_rcx': '未知；不预设为A、P或调整后的指针'},
        'window': {'va': hex(START), 'end_exclusive': hex(END),
                   'requested_bytes': END - START, 'dump_file_offset': offset,
                   'region': region, 'raw_hex': raw.hex(),
                   'raw_sha256': hashlib.sha256(raw).hexdigest(),
                   'instructions': instructions, 'reachable_instruction_count': len(instructions),
                   'reachable_instruction_bytes': len(occupied),
                   'branches': branches, 'calls': calls, 'stops': stops,
                   'complete_function_proven': False},
        'method': {'decoder': 'Capstone ' + capstone.__version__ + ' x86_64',
                   'entry': hex(START), 'flow': '直接分支两臂；不跨窗；call仅记录，不进入callee；ret停止',
                   'call_fallthrough': '静态可达性按callee返回建模，不证明运行时返回或执行',
                   'window_count': 1, 'window_limit_bytes': '0x180',
                   'rea_calls': 0, 'target_execution': False},
        'observations': [], 'inferences': [], 'unknowns': [],
        'scope': {'production_writes': [], 'existing_test_writes': [], 'test_runs': 0,
                  'callee_windows': 0, 'out_of_window_decoding': False,
                  'game_or_service_actions': False, 'formal_save_access': False,
                  'agents_created_or_closed': 0},
        'commands': [
            {
                'command': "& 'E:/Python315/python.exe' -B 'static/mall/phase13_dual_callback_20261128.py'",
                'purpose': '同SHA历史单窗提取与递归直接流解码'
            }
        ]
    }
    PREFIX.with_suffix('.json').write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: data['window'][k] for k in [
        'va', 'end_exclusive', 'raw_sha256', 'dump_file_offset',
        'reachable_instruction_count', 'reachable_instruction_bytes', 'branches', 'calls', 'stops'
    ]}, ensure_ascii=False, indent=2))
    for instruction in instructions:
        print(f"{instruction['va']} {instruction['bytes']:24s} {instruction['mnemonic']:8s} {instruction['operands']}")


def finalize():
    data = json.loads(PREFIX.with_suffix('.json').read_text(encoding='utf-8'))
    window = data['window']
    raw = bytes.fromhex(window['raw_hex'])
    if hashlib.sha256(raw).hexdigest() != window['raw_sha256']:
        raise ValueError('保存窗口raw SHA不符')
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    for saved in window['instructions']:
        address = int(saved['va'], 16)
        code = bytes.fromhex(saved['bytes'])
        if not START <= address < address + len(code) <= END:
            raise ValueError('保存指令超出授权边界')
        if raw[address - START:address - START + len(code)] != code:
            raise ValueError('保存指令与raw字节不符')
        decoded = next(md.disasm(code, address, count=1))
        if (decoded.size != len(code) or decoded.mnemonic != saved['mnemonic']
                or decoded.op_str != saved['operands']):
            raise ValueError('保存指令与Capstone回读不符')
    data['status'] = 'BOUNDED_CALLBACK_WINDOW_ANALYZED_NO_PROVEN_OWNER_UNPACK_EDGE'
    data['observations'] = [
        {
            'id': 'NEW-1', 'sites': ['0x2866a64', '0x2866a67', '0x2866a70'],
            'fact': '入口RCX记为X；mov rbx,rcx保留X。读取byte[X+0x73D]、byte[X+0x758]；不是读取捕获字段+0x20。'
        },
        {
            'id': 'NEW-2', 'sites': ['0x2866a79', '0x2866a80'],
            'fact': 'X+0x73D非零且X+0x758非零的静态分支，将RCX=X+0x740直接call 0x2C36760。仅记录目标，未跟callee。'
        },
        {
            'id': 'NEW-3', 'sites': ['0x2866a8b', '0x2866a93', '0x2866a95', '0x2866a9c', '0x2866aa1'],
            'fact': '复读byte[X+0x758]；该分支非零时以RCX=X+0x740、RDX=0 call 0xA8EBC0，随后清零byte[X+0x758]。'
        },
        {
            'id': 'NEW-4', 'sites': ['0x2866aad', '0x2866ab1', '0x2866ab3', '0x2866ab8'],
            'fact': '另一个被递归流保留的AL条件分支，以RCX=栈局部rsp+0x28、RDX=0 call 0xA8EBC0。不将此条件流简化为已执行路径。'
        },
        {
            'id': 'NEW-5', 'sites': ['0x2866abd', '0x2866ac4', '0x2866ad3', '0x2866ad4', '0x2866adb', '0x2866aea'],
            'fact': '两条已解码正常返回路径均清零byte[X+0x73D]，mov eax,1后ret；仅是静态返回常量，不命名业务成功。'
        },
        {
            'id': 'NEW-6', 'sites': ['0x2866a56'],
            'fact': '窗口可达指令未读[X+0x20]，无A+0x20=P再读P+0x20=Q的解包指令。出现的[rsp+0x20]写入-2属于栈槽，不能混作对象捕获字段。'
        },
        {
            'id': 'NEW-7', 'sites': [call['site'] for call in window['calls']],
            'fact': '窗内直接call仅0x2C36760和0xA8EBC0，无直接call/jmp到0x28A30F0、0x28A3150或0x286A4D0。此结论不覆盖未跟随callee内部或其他调度路径。'
        }
    ]
    data['field_flow'] = [
        {'object': 'X=入口RCX，身份未知', 'offset': '0x73D', 'width': 1,
         'reads': ['0x2866a67'], 'zero_stores': ['0x2866abd', '0x2866ad4']},
        {'object': 'X=入口RCX，身份未知', 'offset': '0x758', 'width': 1,
         'reads': ['0x2866a70', '0x2866a8b'], 'zero_stores': ['0x2866aa1']},
        {'object': 'X=入口RCX，身份未知', 'offset': '0x740', 'use': '作为子地址参数，不是读取此处QWORD',
         'call_sites': ['0x2866a80', '0x2866a9c']},
        {'object': '栈rsp', 'offset': '0x20', 'use': '0x2866a56写入-2，不是A/P字段'}
    ]
    data['inferences'] = [
        '高偏移字段和X+0x740子地址的用法与较大对象布局相容；仅凭偏移不能将X等同候选P或三个sender的owner。',
        '本次未证实当前decode或owner校验存在实质错误，也未证实其业务正确性；没有取得Q来源或类型的新证据。'
    ]
    data['unknowns'] = [
        '0x2866A50实际调度处传入的RCX究竟是A、P、其他对象还是调整后的指针，仍未知。',
        'A+0x18保存该地址是旧静态store证据，不证明调度发生；本窗没有取[A+0x20]并准备RCX的调用点。',
        '候选P是否是三个sender的UI owner、P+0x20是否/怎样成为Q、Q是否playerRID或NPC/交互上下文，均未核实。',
        '两个callee内部未解码，不能以本窗无直接sender调用推断不存在间接连接。',
        'EAX=1的业务语义未知；不据此推断成功、费用/CD、9733槽位初始化或后续切换状态。'
    ]
    data['next_missing_edge'] = {
        'question': '调度A+0x18时如何设置RCX，是否由[A+0x20]取出P；随后是否出现P+0x20读取或sender捕获构造。',
        'dispatch_site': None, 'site_status': '当前旧证据和此窗未提供明确调度指令地址；本轮未扩大搜索',
        'calls_observed_but_not_followed': window['calls'],
        'further_decoding_performed': False
    }
    data['verification'] = {
        'saved_window_raw_sha_matches': True,
        'saved_instruction_bytes_and_disassembly_match': True,
        'instructions_verified': len(window['instructions']),
        'all_instructions_within_authorized_window': True,
        'reachable_stop_rets': [s['site'] for s in window['stops'] if s['reason'] == 'ret'],
        'unvisited_window_bytes_not_decoded': len(raw) - window['reachable_instruction_bytes'],
        'provider_function_boundary_verified': False,
        'business_tests_run': 0
    }
    data['commands'][0]['observed_exit_code'] = 0
    data['commands'][0]['observed_result'] = 'SHA匹配；0x180字节；37条/155字节可达指令；两个ret；未跟callee'
    data['commands'].append({
        'command': "@'\nimport runpy\nmodule = runpy.run_path('static/mall/phase13_dual_callback_20261128.py', run_name='phase13_artifact_finalize')\nmodule['finalize']()\n'@ | & 'E:/Python315/python.exe' -B -",
        'purpose': '只回读已存窗口，核对指令与raw，再生成同前缀报告；不再读取dump或增加窗口'
    })
    data['tooling_notes'] = [
        '一次只读合并查看命令末尾误带不存在路径而exit1；实际所需技能/旧脚本内容已返回，后续定点读取exit0。',
        '首次写脚本的relay JavaScript有语法错误，工具体未执行；纠正后apply_patch成功，提取脚本exit0。',
        '没有provider失败、长等待、REA会话查询、目标执行或生产/旧测试写入。'
    ]
    PREFIX.with_suffix('.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    listing = '\n'.join(
        f"{i['va']:12} {i['bytes']:24} {i['mnemonic']:8} {i['operands']}"
        for i in window['instructions'])
    report = f'''# phase13 双职业 callback 局部窗口：0x2866A50

## 本次结论

本次新取得37条、155字节静态可达指令。入口RCX记为未知对象X；没有读取对象+0x20，不能连成A+0x20=P、P+0x20=Q的解包链，也没有直接连接三个sender。RCX=A/P的调用约定仍未知。

本窗实际读写X+0x73D、X+0x758，并将X+0x740作为call参数；两条已见正常ret路径均返回EAX=1。该返回常量不等于已证明业务成功。没有取得可据以修正decode或owner校验的新证据。

## 原证据与本次新证据

旧报告：{PRIOR.as_posix()}，SHA256={data['prior_evidence']['sha256']}。旧指令0x289B8D5保存[A+0x18]=0x2866A50，0x289B8D9保存[A+0x20]=P；W+8在旧正常返回路径指向H=A。本次未重新解码旧wrapper/helper，也未把函数指针store当作实际调度。

本次仅新增窗口[0x2866A50,0x2866BD0)，0x180字节。按入口递归直接流，条件分支两臂均保留；call仅记录，不跟callee；ret停止。两个ret为0x2866AD3、0x2866AEA；其后窗内229字节未解码。不宣称provider已确认函数边界或运行时已执行。

## 历史身份与原字节

- dump：{DUMP.as_posix()}；大小{data['identity']['dump_size']}；SHA256={data['identity']['dump_sha256']}
- map：{MAP.as_posix()}；SHA256={data['identity']['map_sha256']}
- region：{json.dumps(window['region'], ensure_ascii=False)}
- 窗口file offset：{window['dump_file_offset']}（{hex(window['dump_file_offset'])}）；raw SHA256={window['raw_sha256']}
- 解码器：{data['method']['decoder']}。两份历史SHA均与指定值匹配；没有读取当前PE或宣称其身份。
- 原始0x180字节hex与每条指令字节保存在同前缀JSON。

## 新指令事实

| 指令点 | 静态事实 |
| --- | --- |
| 0x2866A64 / A67 / A70 | RBX=入口RCX=X；比较byte[X+0x73D]、byte[X+0x758]。 |
| 0x2866A79→A80 | 相应条件分支以RCX=X+0x740 call 0x2C36760；不跟callee。 |
| 0x2866A8B / A93..AA1 | 复读byte[X+0x758]；非零分支以RCX=X+0x740、RDX=0 call 0xA8EBC0，再清零byte[X+0x758]。 |
| 0x2866AAD..AB8 | AL条件分支以RCX=栈rsp+0x28、RDX=0 call 0xA8EBC0；仅保留静态流，不称已执行。 |
| 0x2866ABD / AD4 | 各正常返回臂清零byte[X+0x73D]。 |
| 0x2866AC4 / ADB | mov eax,1；随后分别ret。业务意义未知。 |
| 0x2866A56 | [rsp+0x20]=-2是栈槽写入，不是A+0x20/P+0x20。 |

三个旧sender为0x28A30F0、0x28A3150、0x286A4D0。新窗所有直接call目标仅0x2C36760、0xA8EBC0，没有直接call/jmp到三个sender。由于callee全部未跟随，此局部阴性结果不排除其他间接连接。

高偏移字段布局只说明入口被当作较大对象地址使用，不能因此认定X=P、给对象命名，或推断playerRID/NPC。

## 尚缺的直接边

缺A+0x18的真实调用点及其RCX准备指令，尤其是否从[A+0x20]取P；当前没有该调度点的明确地址。本窗本身不含A→P解包，不足以连接原UI owner捕获或Q来源。只记录已见callee，不扩窗、不追callee。

Q语义、费用/CD、9733权威槽位初始化及后续切换状态均未新增证据；本次没有将这些缺口改名为修复。

## 实际命令与核验

工作目录：{ROOT.as_posix()}

提取命令：& 'E:/Python315/python.exe' -B 'static/mall/phase13_dual_callback_20261128.py'

实际exit0；历史SHA匹配；提取384字节；递归解码37条/155字节，两个ret，所有分支目标在窗内。报告整理仅对已存raw回读，不追加历史dump读取；保存的37条指令均与raw切片及Capstone解码一致。

一次只读查看命令的无关尾项路径不存在导致exit1；一次relay脚本语法错误在文件工具执行前失败，均已纠正，未造成生产修改。无provider调用或等待。

## 独占写入与范围

仅写本前缀.py、.json、.md。生产、旧测试、正式角色档及旧报告均未写入；native_fitting_lottery.py未写。业务测试运行0次；无游戏/服务动作；无新增或关闭智能体/会话。

## 可达指令原字节

~~~asm
{listing}
~~~
'''
    PREFIX.with_suffix('.md').write_text(report, encoding='utf-8')
    reread = json.loads(PREFIX.with_suffix('.json').read_text(encoding='utf-8'))
    report_readback = PREFIX.with_suffix('.md').read_text(encoding='utf-8')
    if reread['window'] != window or window['raw_sha256'] not in report_readback:
        raise ValueError('报告回读不符')
    print(json.dumps({
        'finalize': 'saved_raw_verified_and_reports_read_back',
        'status': reread['status'], 'verified_instructions': len(window['instructions']),
        'json_sha256': hashlib.sha256(PREFIX.with_suffix('.json').read_bytes()).hexdigest(),
        'md_sha256': hashlib.sha256(PREFIX.with_suffix('.md').read_bytes()).hexdigest(),
        'paths': [str(PREFIX.with_suffix(s)) for s in ('.py', '.json', '.md')]
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
    finalize()

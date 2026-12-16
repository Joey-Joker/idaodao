"""三母礼包的限定直接锚点复核；只读历史字节，不执行原游戏。"""
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone

import capstone
from capstone.x86 import X86_OP_MEM, X86_OP_IMM


ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).with_suffix('.json')
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
BASE = 0x401000


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    raw = DUMP.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    assert digest == 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    spans = {}

    def take(label, start, end):
        code = raw[start - BASE:end - BASE]
        ins = list(md.disasm(code, start))
        assert ins and ins[-1].address + ins[-1].size == end
        spans[label] = {
            'start': hex(start), 'end_exclusive': hex(end),
            'sha256': hashlib.sha256(code).hexdigest(), 'raw_hex': code.hex(),
            'instructions': [dict(address=hex(i.address), bytes=bytes(i.bytes).hex(),
                                  mnemonic=i.mnemonic, operands=i.op_str) for i in ins],
        }
        return ins

    first = take('new_control_type_gate_1', 0x196CC0F, 0x196CC1F)
    second = take('new_control_type_gate_2', 0x196D080, 0x196D092)
    caller = take('new_direct_lookup_caller', 0x196CCB1, 0x196CCC3)
    lookup = take('new_cached_progress_lookup', 0x24782D0, 0x247833A)
    reply = take('reused_reply_copy_anchor', 0x1DCB0F0, 0x1DCB171)
    query = take('reused_query_anchor', 0x22FE4D3, 0x22FE5A8)
    assert spans['reused_reply_copy_anchor']['sha256'] == '6433d9fc97dfe9b5564ee96956c592828be7a7463b2bb68588162adf5e4e0b73'
    assert spans['reused_query_anchor']['sha256'] == 'e8a1080fb613b2418b19d6fc46926462fd6c395f307a4869c687c57c26054b20'
    by_address = {i.address: i for group in (first, second, caller, lookup, reply, query) for i in group}
    checks = []

    def checked(name, condition):
        assert condition, name
        checks.append(dict(id=name, passed=True))

    checked('type_gates_exact_original_bytes',
            bytes.fromhex(spans['new_control_type_gate_1']['raw_hex']) == bytes.fromhex('8b4004ffc8a9fbffffff0f8561040000')
            and bytes.fromhex(spans['new_control_type_gate_2']['raw_hex']) == bytes.fromhex('418b410483f802740983f8050f85c0020000'))
    # 原指令的两个判断；这里只用于验证分支，不是礼包概率/阶梯实现。
    first_accepts = [t for t in range(6) if (((t - 1) & 0xffffffff) & 0xfffffffb) == 0]
    second_accepts = [t for t in range(6) if t in (2, 5)]
    checked('type3_exits_before_both_tooltip_loops', first_accepts == [1, 5] and second_accepts == [2, 5]
            and by_address[0x196CC19].operands[0].imm == 0x196D080
            and by_address[0x196D08C].operands[0].imm == 0x196D352)
    checked('real_direct_call_to_lookup', by_address[0x196CCBE].mnemonic == 'call'
            and by_address[0x196CCBE].operands[0].imm == 0x24782D0)
    checked('lookup_complete_two_return_cfg', lookup[-1].mnemonic == 'ret'
            and [i.address for i in lookup if i.mnemonic == 'ret'] == [0x2478329, 0x2478339]
            and all(i.operands[0].imm in by_address for i in lookup if i.mnemonic.startswith('j')))
    checked('lookup_does_not_call_or_write_memory',
            not any(i.mnemonic == 'call' for i in lookup)
            and not any(o.type == X86_OP_MEM and o.access & capstone.CS_AC_WRITE
                        for i in lookup for o in i.operands))
    checked('lookup_exact_slots_stride_key',
            [(i.address, i.operands[-1].imm) for i in lookup
             if i.address in (0x24782D8, 0x24782E2, 0x24782E7, 0x247831E)]
            == [(0x24782D8, 0x12F0), (0x24782E2, 0x2110), (0x24782E7, 0x1A00), (0x247831E, 6)]
            and bytes(by_address[0x2478310].bytes).hex() == '0fb702')
    checked('upstream_reply_copies_fixed_block_only',
            bytes(by_address[0x1DCB13C].bytes).hex() == '41b810070000'
            and by_address[0x1DCB145].operands[0].imm == 0x40B0648)
    checked('original_query_wire_anchor',
            [i.operands[-1].imm for i in query if i.mnemonic == 'mov' and i.operands[-1].type == X86_OP_IMM
             and i.op_str.startswith('edx,')] == [0x514E, 0x514E, 0x514E])

    prior = {}
    for name in ('three_pending_gift_evidence.md', 'special_offer_direct_consumer_closure_20261126.json',
                 'zanhua_gift_and_emote_original_contract_20261120.json'):
        path = OUT.parent / name
        prior[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
    report = {
        'schema': 'three-pending-gift-bounded-direct-anchor-v1',
        'checked_at_utc': datetime.now(timezone.utc).isoformat(),
        'templates': [2491252, 2491253, 1801419],
        'status': 'bounded_direct_anchor_closed_original_draw_consumer_still_missing',
        'conclusion': '本次新查1010客户端类型判断与缓存查询的直接边：type=3未进入这两段tooltip循环；缓存查询只读，不生产阶梯进度或奖励。三母礼包继续保留原执行语义缺口。',
        'input': dict(path=str(DUMP), sha256=digest, mapping='historical file offset = VA - 0x401000'),
        'tool': dict(name='offline Capstone', version=capstone.__version__, target_executed=False),
        'reused_evidence': prior,
        'new_direct_anchor': {
            'why_new': '所复用三份native日志及gift_control_enum_native.txt未保存0x196cc12、0x196d080、0x24782d0的指令体；旧通用表查询窗口止于0x196cc0f。',
            'path': ['0x196cba1 -> 0x4bfd490 (reused generic control lookup)',
                     '0x196cc0f -> 0x196cc19 -> 0x196d080 -> 0x196d08c -> 0x196d352 (type=3 exits)',
                     '0x196ccbe -> 0x24782d0 (other type branch only)'],
            'first_gate_accepts_in_0_to_5': first_accepts,
            'second_gate_accepts_in_0_to_5': second_accepts,
            'qualification': '第二判断字面接受2/5，但5先进入第一分支；不声称这里覆盖该大函数内其他路径或所有客户端消费者。',
        },
        'cache_contract_observed': {
            'lookup_entry': '0x24782d0',
            'selector': {'1': 'owner+0x12f0', '2': 'owner+0x1a00', 'otherwise': 'owner+0x2110'},
            'count': 'signed int32 at slot+4; nonpositive returns null',
            'record': 'records start slot+8; stride=6; compares unsigned16 record key to incoming R8D; returns record pointer or null',
            'write_side': 'reused 0x1dcb0f0 selects the same three slots only for types 1/2/3, passes incoming RCX+4 and size 0x710 to 0x40b0648',
            'not_established': ['type3 record remaining 4 bytes layout and meaning', 'type3 producer key is control ID or drop ID',
                                'counter increment/reset producer', 'tier formula, probability denominator, saturation or remainder'],
        },
        'remaining_by_question': {
            'independent_528_538': '沿用旧闭环：typed node+0x40只复制；真实控制表、限额/归属/周期/耗尽及提交未恢复。未重扫。',
            'limitplay25': '沿用旧闭环：typed group+0x78只复制；没有值25到执行分支/分发表的数据流。未重扫。',
            'step1010': '原type3及7行配置/奖励已证；本次直接分支不执行type3，新增lookup也只读服务端缓存。原抽取/计数/失败提交消费者仍缺。',
            'special_batch': 'LuaActorUseRandomBox(pool,true,batch)的同版本名字注册、C封装及直接抽取实现仍缺。',
        },
        'nearest_unchecked_producer_anchors': [
            dict(priority=1, anchor='同版本原模块内 ItemGiftDropReward 名字注册 -> C封装 -> 控制1010/type3执行分支',
                 current_address=None, current_module_sha256=None,
                 minimum='只导出该注册项、封装、type3直接调用和读写计数/PRNG的直接依赖；不是重扫Common/UI。',
                 reason='这是决定能否实现母礼包的直接生产者；目前没有该模块或可验证的注册映射。'),
            dict(priority=2, anchor='原服务端0x514e请求的type=3分支 -> 生成0x710字节进度块的生产者',
                 current_address=None, current_module_sha256=None,
                 minimum='同版本handler注册与type3序列化函数，或请求body int32=3对应原回包的一条有身份记录；再定位6字节记录的key及其余4字节定义和写入处。',
                 reason='客户端已知请求/缓存/lookup现在可精确对接；单独进度回包仍不能证明阶梯概率和抽取提交。'),
        ],
        'scope': dict(new_native_ranges=4, reused_native_ranges=2, full_common_ui_scans=0,
                      original_game_runs=0, mall_transactions=0, production_modified=[],
                      main_reports_modified=[], pending_removed=False),
        'verification': dict(checks=checks, passed=len(checks), failed=0),
        'spans': spans,
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    loaded = json.loads(OUT.read_bytes())
    assert loaded == report
    print(json.dumps(dict(report=str(OUT), readback=True, passed=len(checks),
                          failed=0, status=report['status']), ensure_ascii=False))


if __name__ == '__main__':
    main()

"""雪衣范围框到服务器成功图的静态契约核对；不执行客户端或轮转。"""
import argparse
import ast
from collections import deque
from datetime import datetime
import hashlib
import json
import mmap
from pathlib import Path
import struct

import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM, X86_OP_MEM

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'static/story_xueyi_fresh_area_contract_audit.json'
PRIOR = ROOT / 'static/story_xueyi_fresh_summon_target_audit.json'
PRIOR_SHA = '4e0905d94fef6f525b93ebe8f0352f2e14ade7b8bc0fa00bf1c09fc49bb58ef4'
MEASURE_SHA = 'bfbb31189e787d52427f91f91f090d7f15ad7fdd6fee316c1d834c39411a908d'
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
EXE = ROOT.parents[1] / 'XVersion/WuXia_Client_dx12.exe'
SOURCES = ('native_entry_world.py', 'native_career_primary_batch.py',
           'native_career_area_owner.py', 'native_career_sister_owner.py',
           'native_skill_target_point.py', 'static/story_xueyi_fresh_rotation_probe.py',
           'native_dungeon_damage.py', 'story_opening.py',
           'static/story_school_openings.json', 'static/story_opening_progress.txt',
           'static/story_xueyi_fresh_area_contract_probe.py')


def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def audit():
    assert digest(PRIOR) == PRIOR_SHA, 'Retained evidence changed'
    prior = json.loads(PRIOR.read_bytes())
    original = prior['original_code_byte_checks']
    assert len(original['slices']) == 8 and all(r['bytes_verified'] for r in original['slices'])
    assert digest(DUMP.with_suffix('.map.json')) == original['map_sha256']
    assert DUMP.stat().st_size == original['dump_size']
    measurement = ROOT / 'static/story_xueyi_fresh_summon_target_probe.json'
    assert digest(measurement) == prior['measurement_sha256'] == MEASURE_SHA
    measured = json.loads(measurement.read_bytes())
    assert all(measured['validation'].values()) and len(measured['requests']) == 1
    assert measured['selection_calls'][0]['failure'] == 'Unresolved original method/model (3, 2)'
    assert measured['validation']['actual_sister_created'] and measured['validation']['hp_unchanged']
    before = {p: digest(ROOT / p) for p in SOURCES}
    regions = json.loads(DUMP.with_suffix('.map.json').read_bytes())['regions']
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    md.detail = True
    blocks = {}
    with DUMP.open('rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        def read(va, size):
            region = next(r for r in regions if r['va'] <= va and va + size <= r['va'] + r['size'])
            offset = region['off'] + va - region['va']
            return data[offset:offset + size], offset

        def block(label, va, size):
            raw, offset = read(va, size)
            instructions = list(md.disasm(raw, va))
            assert instructions and sum(i.size for i in instructions) == size, label
            blocks[label] = dict(va=hex(va), file_offset=offset, size=size,
                sha256=hashlib.sha256(raw).hexdigest(), instructions=[dict(va=hex(i.address),
                    bytes_hex=i.bytes.hex(), mnemonic=i.mnemonic, operands=i.op_str) for i in instructions])
            return {i.address: i for i in instructions}

        # 各块从已知指令边界开始；不把任意偏移反汇编结果当成有效分支。
        request = block('request_center_selection', 0x1a74c71, 0x1a74fbe - 0x1a74c71)
        frame = block('frame_center_selection', 0x1a7df70, 0x1a7e14b - 0x1a7df70)
        notify = block('attack_area_notify', 0x1a7ebe0, 0x1a7efd3 - 0x1a7ebe0)
        move = block('forbid_move_area_frame', 0x1a768a0, 0x1a76bbf - 0x1a768a0)
        sender = block('actual_request_sender', 0x1a765de, 0x1a7664a - 0x1a765de)
        block('same_skill_definition_lookup', 0x2cb8af0, 0x32)
        block('constructor_defaults_only', 0x49e613d, 0x24)
        block('random_flag_reflection', 0x49efff5, 7)
        block('random_flag_name', 0x49f001d, 7)
        block('target_flag_name', 0x49f0133, 7)
        block('forbid_move_flag_reflection', 0x49f062d, 7)
        block('forbid_move_flag_name', 0x49f0655, 7)

        def expect(seq, va, raw):
            assert seq[va].bytes.hex() == raw, hex(va)

        expect(request, 0x1a74db1, '4538ae0d020000')
        expect(frame, 0x1a7e016, '38980d020000')
        expect(notify, 0x1a7ed26, '80b80d02000000')
        expect(move, 0x1a769bf, '80b80e02000000')
        expect(sender, 0x1a76631, 'ba72010000')
        expect(sender, 0x1a7663d, 'e80e8b2d00')
        assert sender[0x1a7663d].op_str == '0x1d4f150'
        assert sender[0x1a76626].op_str == 'r9d, 0x6c'

        def path(seq, start, end):
            queue = deque([(start, [])])
            seen = set()
            while queue:
                at, visited = queue.popleft()
                if at == end:
                    return [hex(v) for v in visited + [at]]
                if at in seen or at not in seq:
                    continue
                seen.add(at)
                ins = seq[at]
                successors = []
                if ins.mnemonic.startswith('j'):
                    assert ins.operands[0].type == X86_OP_IMM
                    successors.append(ins.operands[0].imm)
                if ins.mnemonic != 'jmp' and not ins.mnemonic.startswith('ret'):
                    successors.append(at + ins.size)
                queue.extend((n, visited + [at]) for n in successors)
            raise AssertionError((hex(start), hex(end)))

        joins = []
        for seq, branch, merge in ((request, 0x1a74db8, 0x1a74e5f),
                (frame, 0x1a7e01c, 0x1a7e0e4), (notify, 0x1a7ed2d, 0x1a7ee0f)):
            ins = seq[branch]
            assert ins.mnemonic == 'je'
            joins.append(dict(branch=hex(branch), merge=hex(merge),
                taken_path=path(seq, ins.operands[0].imm, merge),
                fallthrough_path=path(seq, branch + ins.size, merge),
                semantics='structural reachability only;calls fall through,not a feasibility or server-success proof'))
        assert path(move, 0x1a76b94, 0x1a76b9c)
        assert move[0x1a76b9c].op_str == '0x1a7af00'
        assert notify[0x1a7ee67].mnemonic == 'lea'
        assert all(i.mnemonic != 'call' or i.op_str != '0x1d4f150' for i in notify.values())

        # 有限直接disp32扫描只列候选。相同偏移不能证明相同结构体。
        sites = []
        for region in regions:
            pos, limit = region['off'], region['off'] + region['size']
            while (pos := data.find(struct.pack('<I', 0x20d), pos, limit)) >= 0:
                va = region['va'] + pos - region['off']
                candidates = []
                for start in range(max(region['off'], pos - 6), pos):
                    ins = next(md.disasm(data[start:pos + 10], region['va'] + start - region['off'], count=1), None)
                    if (ins and ins.address + ins.disp_offset == va and ins.disp_size == 4
                            and any(o.type == X86_OP_MEM and o.mem.disp == 0x20d for o in ins.operands)):
                        candidates.append(dict(va=hex(ins.address), bytes_hex=ins.bytes.hex(),
                            mnemonic=ins.mnemonic, operands=ins.op_str))
                if candidates:
                    sites.append(dict(displacement_va=hex(va), candidates=candidates))
                pos += 4
        assert len(sites) == 42

    pe = pefile.PE(str(EXE), fast_load=True)
    strings = []
    for va, text in ((0x523d1c0, 'm_bRandomAreaFrame'),
            (0x523d1d8, 'm_bEnableTargetInAreaFrame'),
            (0x523d140, 'm_bFobidMoveInAreaFrame'), (0x54a5330, 'AttackAreaNotify')):
        raw = pe.get_data(va - pe.OPTIONAL_HEADER.ImageBase, len(text) + 1)
        assert raw == text.encode('ascii') + bytes([0]), hex(va)
        strings.append(dict(va=hex(va), file_offset=pe.get_offset_from_rva(va - pe.OPTIONAL_HEADER.ImageBase),
            bytes_hex=raw.hex(), value=text, source='current PE data;code comes from historical executable dump'))
    pe.close()
    assert len(prior['comparison']['normal']['saved_original']['words']) == 32
    flags = [dict(offset=hex(offset), symbol=name, original_11141068_value=None,
        original_11144068_value=None, constructor_default=0,
        note='default initializer is not either loaded skill row value') for offset, name in (
            (0x20c, 'm_bRandomAreaFrame'), (0x20d, 'm_bEnableTargetInAreaFrame'),
            (0x20e, 'm_bFobidMoveInAreaFrame'))]
    assert prior['rotation_provenance']['original_damage_claim'] is False
    assert prior['rotation_provenance']['all_distinct_quotes_mark_original_server_formula_false']
    rotation_path = ROOT / 'static/story_xueyi_fresh_rotation_probe.json'
    assert digest(rotation_path) == prior['rotation_provenance']['measurement_sha256']
    rotation = json.loads(rotation_path.read_bytes())
    distinct = {json.dumps(q, sort_keys=True): q for q in rotation['quotes']}
    assert len(distinct) == 23
    assert all(q['plan']['original_server_formula'] is False for q in distinct.values())
    tree = ast.parse((ROOT / 'static/story_xueyi_fresh_rotation_probe.py').read_text(encoding='utf8'))
    measure = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'measure')
    quote = next(n for n in ast.walk(measure) if isinstance(n, ast.FunctionDef) and n.name == 'quote')
    assert ast.unparse(quote.body[0]) == 'result = original_quote(skill, caster, target, **kwargs)'
    assert ast.unparse(quote.body[-1]) == 'return result'
    assert not {'transport', 'terrain_replies', 'peer', 'recv'} & {n.id for n in ast.walk(quote) if isinstance(n, ast.Name)}
    damage = (ROOT / 'native_dungeon_damage.py').read_text(encoding='utf8').replace(' ', '')
    assert "'original_fields':copy.deepcopy(f)" in damage
    after = {p: digest(ROOT / p) for p in SOURCES}
    result = dict(schema='story-xueyi-fresh-area-contract-audit-v1',
        audited_at=datetime.now().astimezone().isoformat(),
        prior_evidence=dict(path=str(PRIOR), sha256=PRIOR_SHA, reused_original_checks=original,
            reused_eight_slices=True, eight_slices_individually_reverified=False,
            measurement_sha256=MEASURE_SHA, new_measurements=0, new_rotation_runs=0),
        original_artifacts=dict(dump=str(DUMP), dump_sha256=digest(DUMP),
            map=str(DUMP.with_suffix('.map.json')), map_sha256=original['map_sha256'],
            exe=str(EXE), exe_sha256=digest(EXE), strings=strings,
            authority='historical saved client instructions and shipped PE data;not original server code'),
        analysis_tools=dict(rea_open_exe_sha256='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063',
            rea_provider='ida', containing_procedure='unsupported_provider', xrefs='execution_failure: fetch failed',
            rea_session_closed=True, fallback='read-only Capstone on saved dump;not REA decompilation or live observations'),
        byte_blocks=blocks, direct_disp20d_candidates=sites, branch_join_checks=joins,
        area_frame_flags=flags,
        findings=[
            '0x1a74c90/0x1a74cad与0x2cb8af0均先按skill ID查0x370c2f0，未命中再查0x49e7220；因此前三处0x20d读取有技能定义来源，不仅是同偏移猜测。',
            '0x20c先于0x20d：真分支取施法者位置。否则0x20d可启用所选对象位置；无可用对象时仍有地面点分支。请求准备的两路在0x1a74e5f汇合，范围中心刷新两路在0x1a7e0e4汇合。',
            '最有区分力的是0x1a7ed26..0x1a7ee0f：0x20d=0跳到0x1a7edc7，读取地面点有效位+0x10与layer/XYZ；0x20d!=0且存在有效对象则取对象layer/XYZ；两路均在0x1a7ee0f汇合，随后构造AttackAreaNotify，经0x71c990投递。此块没有0x1d4f150网络发送调用。',
            '0x20e并非纯显示：0x1a769bf在目标/范围检查未通过时若非零，则0x1a769c6跳0x1a76b94并调用Request: reset所在0x1a7af00。因此不能把所有范围框标志都当无关显示。此边不等同于已发送请求的原服务器伤害门槛。',
            '实际请求发送另在0x1a75d30内0x1a76631设opcode0x172，0x1a76626设结构长度0x6c，0x1a7663d调用0x1d4f150，随后置本地pending字节+0x3b95；pending不是服务器成功回调。',
            '0x1cf1bce也读取+0x20d，但其对象来自另一调用参数，未证明为FullSkill定义；不纳入技能flag消费者链。42处扫描结果均为有限候选，包含复制/别的类型/重叠解码，不能据此证明没有间接读取。',
        ],
        exact_chain=dict(client=[
            'FullSkill定义查找0x370c2f0 / 0x49e7220',
            '0x1a74b20请求准备：0x20c / 0x20d选择中心→0x1a74e5f汇合',
            '0x1a7df70中心刷新：0x20c / 0x20d→0x1a7e0e4；0x1a74eb3调用该函数',
            '0x1a768a0地面目标准备：0x1a76915..0x1a76942复制layer/XY/encoded-Z；0x20e可触发reset',
            '0x1a75d30→0x1a7663d:0x1d4f150(opcode0x172,结构长度0x6c)',
        ], parallel_local_notification='0x1a7ebe0→0x1a7ed26(+0x20d)→0x1a7ee0f→AttackAreaNotify→0x71c990；未证明它调用网络发送器，或是网络发送器的必要前驱',
            unproved_direct_call='本次不把各中心刷新/地面准备/AttackAreaNotify之间未恢复的调度关系伪写为直接调用。上述为具名边界链，各实际call地址单独保留。',
            local_offline='已保留单次正式入口中sister Cast/terrain/Store/sendall路径创建实体；后续DEFAULT→primary_batch→area.select_targets→(3,2)显式拒绝。两条离线路径共存不证明原服务器契约。'),
        unique_missing_edge=dict(
            source='原服务器接收11141068同次flow的type2地面请求',
            target='普通11141068成功LogicFunc0xa9d79d80图的实际首个落地/聚拢/敌方结算节点',
            missing='该接收→成功图分派边及其绑定操作数：原11141068完整已加载flags值(尤其0x20c/0x20d/0x20e)、成功条件与目标对象。现存128字节前缀和非空函数指针不含这条边；没有原服务器成功轨迹。',
            discriminator='确认这条边是否以范围内敌方集合成功为妹妹出生/落地回调的必要前提；如果只要求合法地面点，则通用选区失败不应阻断出生，仍须单独恢复是否有敌方伤害。',
            evidence_needed='同版本已保存原服务器接收/成功回调图及完整绑定行，或原服务器同次请求成功轨迹；不请求启动/注入游戏。'),
        rotation_provenance=dict(reused=prior['rotation_provenance'],
            read_only=True, client_output_promoted_to_original_damage=False,
            current_observer_ast_verified=True, retained_distinct_quote_snapshots=len(distinct),
            original_fields_still_come_from_calculator=True,
            note='重查当前quote观察器AST与保留23种快照，复用前次传输/逐输入HP核对；不是针对父级后来改动的新轮转实测。'),
        decision=dict(original_contract_error_proved=False, production_patch=None,
            reason='已隔离客户端范围框分支，尚无原服务器接收→普通召唤成功图边；不能复制融合support标记、伪造成功或修改method/系数。'),
        source_sha256_before=before, source_sha256_after=after,
        sources_changed_during_static_check=[p for p in SOURCES if before[p] != after[p]],
        boundary=dict(game_started=False, game_injected=False, real_save_accessed=False,
            store_created=False, simulation_run=False, none_buff_probed=False,
            production_written=False, shared_written=False, damage_numbers_changed=False))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write-new', action='store_true')
    args = parser.parse_args()
    result = audit()
    if args.write_new:
        with OUT.open('x', encoding='utf-8') as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
            handle.write('\n')
    print(json.dumps(dict(verified=True, output=str(OUT) if args.write_new else None,
        original_byte_blocks=len(result['byte_blocks']), branch_joins=len(result['branch_join_checks']),
        candidate_disp20d_sites=len(result['direct_disp20d_candidates']), reused_original_slices=8,
        original_contract_error_proved=False, production_patch=None, new_runtime_inputs=0,
        source_drift=result['sources_changed_during_static_check']), ensure_ascii=False))

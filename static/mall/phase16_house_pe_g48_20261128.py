from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

import capstone
import pefile

PREFIX = Path(__file__).with_suffix('')
ROOT = Path(__file__).resolve().parents[2]
CLIENT = ROOT.parent.parent / 'XVersion/WuXia_Client_dx12.exe'
PRIOR_BOUNDS = PREFIX.parent / 'phase13_house_writer_bounds_20261128.json'
PRIOR_FLOW = PREFIX.parent / 'phase13_house_writer_candidate_flow_20261128.json'
EXPECTED_PE = 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'
G = 0x67EF868
CANDIDATES = (0x2F7CFE7, 0x2F7D027)


def decode_function(raw, base_va):
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    decoder.detail = True
    rows = []
    offset = 0
    gaps = []
    while offset < len(raw):
        ins = next(decoder.disasm(raw[offset:], base_va + offset, count=1), None)
        if ins is None:
            gaps.append(dict(address=hex(base_va + offset), remaining_bytes=len(raw) - offset, bytes=raw[offset:].hex()))
            break
        operands = []
        for operand in ins.operands:
            if operand.type == capstone.x86.X86_OP_MEM:
                item = dict(kind='memory', base=ins.reg_name(operand.mem.base), index=ins.reg_name(operand.mem.index), scale=operand.mem.scale, displacement=operand.mem.disp, access=operand.access, size=operand.size)
                if operand.mem.base == capstone.x86.X86_REG_RIP:
                    item['rip_target'] = hex(ins.address + ins.size + operand.mem.disp)
            elif operand.type == capstone.x86.X86_OP_REG:
                item = dict(kind='register', register=ins.reg_name(operand.reg), access=operand.access, size=operand.size)
            elif operand.type == capstone.x86.X86_OP_IMM:
                item = dict(kind='immediate', value=operand.imm, hex_value=hex(operand.imm), size=operand.size)
            else:
                item = dict(kind='other', type=operand.type, size=operand.size)
            operands.append(item)
        rows.append(dict(address=hex(ins.address), offset=offset, bytes=ins.bytes.hex(), mnemonic=ins.mnemonic, operands=ins.op_str, operand_detail=operands))
        offset += ins.size
    return rows, gaps


def main():
    output, note = PREFIX.with_suffix('.json'), PREFIX.with_suffix('.md')
    if output.exists() or note.exists():
        raise FileExistsError('Preserve the exclusive Phase16 evidence')
    prior_bounds_raw = PRIOR_BOUNDS.read_bytes()
    prior_flow_raw = PRIOR_FLOW.read_bytes()
    prior_bounds = json.loads(prior_bounds_raw)
    prior_flow = json.loads(prior_flow_raw)
    assert prior_bounds['source']['pe_identity_matches']
    assert prior_bounds['source']['observed_pe_sha256'] == EXPECTED_PE
    assert prior_bounds['source']['dump_sha256_from_prior'] == EXPECTED_DUMP
    assert prior_bounds['source']['map_sha256_from_prior'] == EXPECTED_MAP
    assert prior_flow['source']['dump_sha256'] == EXPECTED_DUMP
    assert prior_flow['source']['map_sha256'] == EXPECTED_MAP
    saved = {int(row['candidate_va'], 16): row for row in prior_bounds['results']}
    store_row = next(row for row in prior_flow['windows'][0]['instructions']
                     if row['address'] == '0x2f7cfe7')
    saved[CANDIDATES[0]] = dict(saved_dump_bytes=store_row['bytes'],
                                saved_dump_bytes_sha256=sha256(bytes.fromhex(store_row['bytes'])).hexdigest(),
                                pe_bytes_match_saved_dump=False)
    assert set(CANDIDATES).issubset(saved)
    assert saved[CANDIDATES[1]]['pe_bytes_match_saved_dump'] is False
    client_raw = CLIENT.read_bytes()
    observed_pe = sha256(client_raw).hexdigest()
    assert len(client_raw) == 106055296 and observed_pe == EXPECTED_PE
    image = pefile.PE(data=client_raw, fast_load=True)
    try:
        assert image.FILE_HEADER.Machine == 0x8664
        base = image.OPTIONAL_HEADER.ImageBase
        directory_id = pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXCEPTION']
        image.parse_data_directories(directories=[directory_id])
        entries = image.__dict__.get('DIRECTORY_ENTRY_EXCEPTION')
        assert entries is not None
        selected = []
        for candidate_va in CANDIDATES:
            rva = candidate_va - base
            covering = []
            for ordinal, entry in enumerate(entries):
                begin, end = entry.struct.BeginAddress, entry.struct.EndAddress
                if begin <= rva < end:
                    item_offset = entry.struct.get_file_offset()
                    item_raw = client_raw[item_offset:item_offset + 12]
                    covering.append(dict(ordinal=ordinal, metadata_file_offset=item_offset, metadata_bytes=item_raw.hex(), metadata_sha256=sha256(item_raw).hexdigest(), begin_rva=hex(begin), end_rva_exclusive=hex(end), begin_va=hex(base + begin), end_va_exclusive=hex(base + end), length=end - begin, unwind_data_rva=hex(entry.struct.UnwindData), covers_candidate_seven_bytes=rva + 7 <= end))
            assert len(covering) == 1 and covering[0]['covers_candidate_seven_bytes']
            begin_va = int(covering[0]['begin_va'], 16)
            end_va = int(covering[0]['end_va_exclusive'], 16)
            begin_off = image.get_offset_from_rva(begin_va - base)
            end_off = image.get_offset_from_rva(end_va - base - 1) + 1
            assert end_off > begin_off
            body = client_raw[begin_off:end_off]
            rows, gaps = decode_function(body, begin_va)
            exact = next((row for row in rows if int(row['address'], 16) == candidate_va), None)
            rip_global_stores = []
            for row in rows:
                for operand in row['operand_detail']:
                    if operand.get('kind') == 'memory' and operand.get('access', 0) & capstone.CS_AC_WRITE and operand.get('rip_target') == hex(G):
                        rip_global_stores.append(row['address'])
            candidate_off = image.get_offset_from_rva(rva)
            candidate_bytes = client_raw[candidate_off:candidate_off + 7]
            selected.append(dict(candidate_va=hex(candidate_va), candidate_rva=hex(rva), runtime_function=covering[0], pe_file_offset=begin_off, body_length=len(body), body_sha256=sha256(body).hexdigest(), body_bytes=body.hex(), decoded_instruction_count=len(rows), decoded_byte_count=sum(len(bytes.fromhex(r['bytes'])) for r in rows), decode_gaps=gaps, exact_candidate_instruction=exact, exact_candidate_bytes=candidate_bytes.hex(), exact_candidate_bytes_sha256=sha256(candidate_bytes).hexdigest(), rip_relative_writes_to_G=[{'instruction': address, 'target': hex(G)} for address in rip_global_stores], saved_dump_bytes=saved[candidate_va]['saved_dump_bytes'], saved_dump_bytes_sha256=saved[candidate_va]['saved_dump_bytes_sha256'], pe_bytes_match_saved_dump=False))
    finally:
        image.close()
    report = dict(schema='phase16-house-pe-g48-candidate-authentication-v1', recorded_at_local=datetime.now().astimezone().isoformat(), source=dict(pe=CLIENT.as_posix(), pe_bytes=len(client_raw), expected_pe_sha256=EXPECTED_PE, observed_pe_sha256=observed_pe, pe_identity_matches=True, prior_bounds=PRIOR_BOUNDS.as_posix(), prior_bounds_sha256=sha256(prior_bounds_raw).hexdigest(), prior_flow=PRIOR_FLOW.as_posix(), prior_flow_sha256=sha256(prior_flow_raw).hexdigest(), historical_dump_sha256=EXPECTED_DUMP, historical_map_sha256=EXPECTED_MAP, dump_reopened_this_phase=False, map_reopened_this_phase=False, producer=Path(__file__).as_posix()), scope=dict(pe_parser='pefile', pefile_version=pefile.__version__, fast_load=True, parsed_directory='IMAGE_DIRECTORY_ENTRY_EXCEPTION', imports_or_xrefs_enumerated=False, pe_function_windows=2, disassembler='capstone', capstone_version=capstone.__version__, target_global_va=hex(G), candidate_addresses=[hex(a) for a in CANDIDATES]), candidates=selected, conclusion=dict(pe_runtime_function_boundaries_authenticated=True, pe_candidate_code_bytes_authenticated=True, dump_candidate_bytes_match_pe=False, same_G_plus_48_store_authenticated=False, same_global_writer_authenticated=False, dump_boundary_transfer_allowed=False, production_defect_or_fix=False, reason='The original PE has valid RuntimeFunction coverage and independently decoded bytes, but both candidate addresses contain bytes different from the saved dump. The PE decode does not establish that either PE location is the same dump instruction or that the PE store source is the same runtime G object. A same-build VA/map relation is missing.'), missing_mapping_evidence=dict(required_for_same_candidate='A verified same-build mapping from the historical dump VA/bytes to the original PE VA/bytes, or a matching client_text snapshot whose bytes and relocation/layout identity agree at the candidate function.', current_observation='PE RuntimeFunction metadata covers the candidate addresses, but exact seven-byte PE bytes differ from saved dump bytes at both 0x2F7CFE7 and 0x2F7D027.', prohibited_inference='Do not transplant PE function boundaries, PE decoded instructions, or PE global-store semantics to the dump.'), actions=dict(new_dump_windows=0, dump_disassembly=0, provider_calls=0, pe_reads=1, production_writes=[], existing_test_writes=[], tests_run=0, game_or_service_started=False, target_process_read_or_attached=False, pending_changed=False, agents_created_or_closed=0))
    lines = ['# Phase16 家园：原PE候选边界与 G+0x48 写入认证', '', '本轮只读取原PE一次，解析指定异常目录并解码覆盖两个既有候选地址的PE函数范围；没有重新打开dump/map、没有取新dump窗口。', '', f'- PE：{CLIENT.as_posix()}，{len(client_raw)}字节。', f'- PE SHA256：{observed_pe}，与固定身份匹配。', f'- 目标全局槽：0x{G:X}。', '', '## 结果', '', '- 原PE的RUNTIME_FUNCTION范围与PE函数字节可以认证为PE自身证据。', '- 0x2F7CFE7和0x2F7D027的PE七字节均与历史dump记录不一致；因此不能把PE范围或PE解码移植成dump已证边界/指令。', '- 在当前PE证据下，不能认证“同一个G对象的G+0x48写入”。缺的是同构建、同字节的dump↔PE映射证据。', '', '## 具体缺口', '', '需要同一构建的可验证映射：候选函数在dump与原PE的代码字节/布局一致，或新的client_text快照与当前PE在候选范围及映射关系上匹配。现有异常项只认证原PE范围，不能跨越字节不匹配。', '', '## 约束执行', '', '未改生产、既有测试或正式档；未启动/附加游戏、服务或进程；未调用provider；未重复954候选扫描。', '', '实际命令：', '', '~~~powershell', "& 'E:/Python315/python.exe' -B -X utf8 'static/mall/phase16_house_pe_g48_20261128.py'", '~~~', '']
    text = chr(10).join(lines)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8', newline=chr(10))
    note.write_text(text, encoding='utf-8', newline=chr(10))
    assert json.loads(output.read_text(encoding='utf-8')) == report
    assert note.read_text(encoding='utf-8') == text
    print(json.dumps(dict(identity_verified=True, pe_runtime_function_boundaries_authenticated=True, candidate_results=[dict(candidate=r['candidate_va'], pe_bytes=r['exact_candidate_bytes'], dump_bytes=r['saved_dump_bytes'], exact_instruction=r['exact_candidate_instruction'], g48_rip_writes=r['rip_relative_writes_to_G']) for r in selected], same_G_plus_48_store_authenticated=False, readback_verified=True, output=output.as_posix()), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

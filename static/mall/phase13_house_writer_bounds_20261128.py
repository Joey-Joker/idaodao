"""Read only pinned PE exception metadata and the two selected seven-byte slices."""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

import pefile


ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('')
CLIENT = ROOT.parent.parent / 'XVersion/WuXia_Client_dx12.exe'
PRIOR = PREFIX.parent / 'phase13_house_global_writer_20261128.json'
EXPECTED_PE = 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'
EXPECTED_DUMP = 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
EXPECTED_MAP = 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'
SELECTED = {'0x2f7d027': '48893d3a288703', '0x3318756': '4c892d0b714d03'}


def main():
    output, note = PREFIX.with_suffix('.json'), PREFIX.with_suffix('.md')
    if output.exists() or note.exists():
        raise FileExistsError('Preserve existing metadata evidence; do not repeat the PE read')
    prior_raw = PRIOR.read_bytes()
    prior = json.loads(prior_raw)
    assert prior['source']['dump_sha256'] == EXPECTED_DUMP
    assert prior['source']['map_sha256'] == EXPECTED_MAP
    candidates = prior['scan']['candidates']
    assert {c['address']: c['bytes'] for c in candidates} == SELECTED
    raw = CLIENT.read_bytes()
    observed_sha = sha256(raw).hexdigest()
    report = dict(
        schema='phase13-house-writer-pe-exception-metadata-v1',
        recorded_at_local=datetime.now().astimezone().isoformat(),
        source=dict(pe=CLIENT.as_posix(), pe_bytes=len(raw), expected_pe_sha256=EXPECTED_PE,
                    observed_pe_sha256=observed_sha, pe_identity_matches=observed_sha == EXPECTED_PE,
                    prior_candidate_evidence=PRIOR.as_posix(), prior_candidate_evidence_sha256=sha256(prior_raw).hexdigest(),
                    dump_sha256_from_prior=EXPECTED_DUMP, map_sha256_from_prior=EXPECTED_MAP,
                    dump_and_map_reopened_this_phase=False,
                    producer=Path(__file__).as_posix(), producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        scope=dict(pe_parser='pefile', pefile_version=pefile.__version__, fast_load=True,
                   requested_data_directories=['IMAGE_DIRECTORY_ENTRY_EXCEPTION'],
                   imports_or_xrefs_enumerated=False, selected_pe_code_slice_lengths=[7, 7],
                   new_dump_code_windows=0, disassembly_performed=False),
        results=[],
        actions=dict(production_writes=[], existing_test_writes=[], tests_run=0, provider_calls=0,
                     game_or_service_started=False, target_process_read_or_attached=False,
                     pending_changed=False, agents_created_or_closed=0))
    if observed_sha != EXPECTED_PE:
        report['status'] = 'pe_identity_mismatch_no_pe_parse_or_candidate_slice_read'
    else:
        image = pefile.PE(data=raw, fast_load=True)
        assert image.FILE_HEADER.Machine == 0x8664, 'Expected AMD64 RUNTIME_FUNCTION layout'
        base = image.OPTIONAL_HEADER.ImageBase
        directory_id = pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXCEPTION']
        directory = image.OPTIONAL_HEADER.DATA_DIRECTORY[directory_id]
        image.parse_data_directories(directories=[directory_id])
        entries = image.__dict__.get('DIRECTORY_ENTRY_EXCEPTION')
        report['pe_headers'] = dict(machine=hex(image.FILE_HEADER.Machine), image_base=hex(base))
        report['exception_directory'] = dict(index=directory_id, virtual_address=hex(directory.VirtualAddress),
                                             size=directory.Size, returned_runtime_entries=len(entries) if entries is not None else None,
                                             parse_result='runtime_entries_returned' if entries is not None else 'no_runtime_entries_returned')
        for candidate in candidates:
            va = int(candidate['address'], 16)
            rva = va - base
            row = dict(candidate_va=hex(va), candidate_rva=hex(rva),
                       saved_dump_bytes=candidate['bytes'], saved_dump_bytes_sha256=candidate['bytes_sha256'],
                       dump_comparison_source='seven bytes saved by the prior pinned dump scan; no new dump read',
                       covering_runtime_function_entries=[])
            if entries is not None:
                for ordinal, entry in enumerate(entries):
                    begin, end = entry.struct.BeginAddress, entry.struct.EndAddress
                    if begin <= rva < end:
                        item_offset = entry.struct.get_file_offset()
                        item_raw = raw[item_offset:item_offset + 12]
                        assert len(item_raw) == 12
                        row['covering_runtime_function_entries'].append(dict(
                            ordinal=ordinal, directory_entry_file_offset=item_offset,
                            metadata_bytes=item_raw.hex(), metadata_sha256=sha256(item_raw).hexdigest(),
                            begin_rva=hex(begin), end_rva_exclusive=hex(end),
                            begin_va=hex(base + begin), end_va_exclusive=hex(base + end),
                            range_length=end - begin, unwind_data_rva_raw=hex(entry.struct.UnwindData),
                            covers_candidate_start=True, covers_all_candidate_7_bytes=rva + 7 <= end))
            try:
                offset = image.get_offset_from_rva(rva)
                last_offset = image.get_offset_from_rva(rva + 6)
            except pefile.PEFormatError as error:
                row['pe_mapping'] = dict(status='not_mapped', error=str(error))
                row['pe_bytes_match_saved_dump'] = None
            else:
                assert last_offset == offset + 6, 'Selected seven-byte PE mapping is not contiguous'
                selected = raw[offset:offset + 7]
                assert len(selected) == 7
                row['pe_mapping'] = dict(status='mapped_contiguously', file_offset=offset, length=7)
                row['pe_bytes'] = selected.hex()
                row['pe_bytes_sha256'] = sha256(selected).hexdigest()
                row['pe_bytes_match_saved_dump'] = selected.hex() == candidate['bytes']
            usable = (row['pe_bytes_match_saved_dump'] is True
                      and len(row['covering_runtime_function_entries']) == 1
                      and row['covering_runtime_function_entries'][0]['covers_all_candidate_7_bytes'])
            row['metadata_boundary_candidate_retained'] = usable
            row['dump_function_boundary_proven'] = False
            row['dump_instruction_boundary_proven'] = False
            row['confirmed_writer'] = False
            row['limit'] = ('A PE exception-metadata boundary candidate only; no new dump body window or instruction analysis.'
                            if usable else 'No boundary transfer to the dump: absent/ambiguous coverage, mapping failure, or byte mismatch.')
            report['results'].append(row)
        image.close()
        report['status'] = 'metadata_and_selected_bytes_collected_no_new_code_window'
    report['conclusion'] = dict(
        retained_metadata_boundary_candidates=sum(r['metadata_boundary_candidate_retained'] for r in report['results']),
        dump_instruction_boundaries_proven=0, dump_function_boundaries_proven=0, confirmed_writers=0,
        global_initialization_or_table_population_proven=False, consumer_support_added=0,
        reason='Metadata candidates are retained only with unique full seven-byte coverage and equal PE/dump bytes; no context window is opened this phase.')
    lines = [
        '# 家园全局writer候选：原PE异常目录及精确7字节比对', '',
        '本轮仅保存PE异常目录元数据候选，不取新代码窗、不反汇编，不将字节模式直接认定为writer。', '',
        '## 原始身份', '',
        'PE：' + CLIENT.as_posix() + '，' + str(len(raw)) + '字节。',
        '完整SHA256：' + observed_sha + '；与指定身份' + ('匹配。' if observed_sha == EXPECTED_PE else '不匹配，已停止解析及7字节读取。'), '',
        '先对完整PE快照计算SHA，再以同一份bytes进行pefile fast_load和指定异常目录解析、候选7字节切片，避免两次文件状态混用。未枚举imports/xrefs，未读运行进程。', '',
        'dump候选来自' + PRIOR.as_posix() + '；其记录的固定dump/map SHA与既有身份一致。本轮未重新打开dump/map，仅对照已保存的候选7字节。', '',
        '## 逐项结果', '',
    ]
    if 'exception_directory' in report:
        d = report['exception_directory']
        lines += ['异常目录RVA ' + d['virtual_address'] + '，大小' + str(d['size']) + '；pefile返回RUNTIME_FUNCTION项数' + str(d['returned_runtime_entries']) + '。仅输出覆盖两个指定地址的项。', '']
    for row in report['results']:
        lines += ['### 候选' + row['candidate_va'], '',
                  '- RVA：' + row['candidate_rva'] + '；原PE映射：' + json.dumps(row['pe_mapping'], ensure_ascii=False) + '。',
                  '- 已存dump 7字节：' + row['saved_dump_bytes'] + '；原PE 7字节：' + row.get('pe_bytes', '未读取') + '。',
                  '- 同字节：' + str(row['pe_bytes_match_saved_dump']) + '；覆盖异常项数：' + str(len(row['covering_runtime_function_entries'])) + '。']
        for item in row['covering_runtime_function_entries']:
            lines += ['- RUNTIME_FUNCTION元数据范围VA [' + item['begin_va'] + ', ' + item['end_va_exclusive'] + ')；RVA [' + item['begin_rva'] + ', ' + item['end_rva_exclusive'] + ')；长度' + str(item['range_length']) + '，UnwindData原RVA值' + item['unwind_data_rva_raw'] + '；完整覆盖7字节：' + str(item['covers_all_candidate_7_bytes']) + '。']
        lines += ['- ' + ('仅保留为元数据候选边界，未证明dump中的函数或指令边界。' if row['metadata_boundary_candidate_retained'] else '不满足移植条件，不把原PE边界移植为dump已证边界。'), '']
    lines += [
        '## 实际命令及边界', '',
        '工作目录D:/天涯明月刀/analysis/codex_takeover：', '', '~~~powershell',
        "& 'E:/Python315/python.exe' -B -X utf8 'static/mall/phase13_house_writer_bounds_20261128.py'", '~~~', '',
        '输出JSON保留原PE映射、异常项原12字节、每处精确7字节及各自SHA；写入后回读。进程实际退出码由执行结果记录。', '',
        '本轮新代码窗0、provider调用0、业务测试0；生产与旧测试零写入，无游戏/服务启动、进程读取或附加，pending和会话不变。没有据元数据或7字节推断G的被写入值、初始化成功、表填充者或材料接受规则。', '',
    ]
    text = '\n'.join(lines)
    with output.open('x', encoding='utf-8', newline=chr(10)) as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write(chr(10))
    with note.open('x', encoding='utf-8', newline=chr(10)) as f:
        f.write(text)
    assert json.loads(output.read_text(encoding='utf-8')) == report
    assert note.read_text(encoding='utf-8') == text
    print(json.dumps(dict(status=report['status'], identity=report['source']['pe_identity_matches'],
                          exception_directory=report.get('exception_directory'), results=report['results'],
                          conclusion=report['conclusion'], readback_verified=True), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

"""Extract the fixed seal table and verify saved decoder/receiver evidence."""
from pathlib import Path
import hashlib
import json
import mmap
import re
import struct
import sys
import xml.etree.ElementTree as ET

from capstone import Cs, CS_ARCH_X86, CS_MODE_64

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT.parents[1]
OUT = Path(__file__).with_name('phase6_conditions')
sys.path.insert(0, str(ROOT))
from static.mall.emulate_empty_actor import CPU, OUTPUT, STREAM


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    outputs = ['LevelSealTable.xml', 'seal_direct_sync.log', 'seal_direct_sync.json']
    if any((OUT / name).exists() for name in outputs):
        raise FileExistsError('Preserve the existing evidence outputs: ' + str(OUT))
    source = GAME / 'analysis/server_build/out/tablebin_decomp.bin'
    dump = GAME / 'analysis/protect/out/client_text_nr2.bin'
    mapping = dump.with_suffix('.map.json')
    exe = GAME / 'XVersion/WuXia_Client_dx12.exe'
    assert digest(exe) == 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'
    assert digest(dump) == 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'
    assert digest(mapping) == 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638'
    with source.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        raw = bytes(mm[95542710:95553638])
    root = ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]', rb'\1', raw))
    assert root.attrib['ObjName'] == 'Data.Table.LevelSealTable'
    rows = [node.attrib for node in root.iter('stLevelSealRes') if 'iStage' in node.attrib]
    assert [int(row['iStage']) for row in rows] == list(range(1, 23))
    stage10 = rows[9]
    assert stage10 == dict(iStage='10', szStageName='东海移花', iSealLevel='101',
                          bLoginSeal='FALSE', bAutoSealTime='TRUE', iSealSeconds='86400',
                          iFixRelieveDate='2019;07;01;10;00')
    regions = json.loads(mapping.read_bytes())['regions']
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    windows = [(0x1d54083, 0x64), (0x3c47140, 0x26d), (0x3c473b0, 28),
               (0x3c46bc0, 0xe2), (0x395e4a0, 0x238), (0x395e6e0, 0xf2),
               (0x395e9d0, 0x63), (0x2c854e0, 0x5a),
               (0x1911770, 0x11f), (0x1911a00, 0x43), (0x1911b70, 0x52)]
    evidence, listing = {}, []
    with dump.open('rb') as stream:
        for va, size in windows:
            region = next(r for r in regions if r['va'] <= va and va + size <= r['va'] + r['size'])
            stream.seek(region['off'] + va - region['va'])
            code = stream.read(size)
            listing.append('WINDOW ' + hex(va) + ' ' + hex(size))
            if va == 0x3c473b0:
                targets = [0x400000 + x for x in struct.unpack('<7I', code)]
                assert targets == [0x3c4717f, 0x3c471cf, 0x3c4721f, 0x3c4726f,
                                   0x3c472bf, 0x3c4730f, 0x3c47354]
                evidence[hex(va)] = dict(kind='u32le_jump_table_data', size=size,
                                         sha256=hashlib.sha256(code).hexdigest(),
                                         raw_hex=code.hex(),
                                         image_base_relative_targets=[hex(x) for x in targets])
                listing.append('DATA u32le image-base-relative jump targets: ' +
                               ', '.join(hex(x) for x in targets))
            else:
                instructions = [(hex(i.address), i.mnemonic, i.op_str) for i in md.disasm(code, va)]
                evidence[hex(va)] = dict(kind='saved_code', size=size,
                                         sha256=hashlib.sha256(code).hexdigest(),
                                         instructions=instructions)
                listing.extend(' '.join(row) for row in instructions)
    registration = evidence['0x1d54083']['instructions']
    assert [op for _, mnemonic, op in registration if mnemonic == 'mov' and op.startswith('edx,')] == [
        'edx, 0x5176', 'edx, 0x5177', 'edx, 0x5178', 'edx, 0x517a', 'edx, 0x5179']
    receiver = evidence['0x1911770']['instructions']
    assert ('0x1911796', 'mov', 'byte ptr [rcx + 0x40], 1') in receiver
    assert ('0x191186e', 'mov', 'eax, dword ptr [rdi + 0x2c]') in receiver
    assert ('0x1911871', 'mov', 'dword ptr [rbx + 0x1c], eax') in receiver
    assert ('0x1911874', 'mov', 'eax, dword ptr [rdi + 0x28]') in receiver
    assert ('0x1911877', 'mov', 'dword ptr [rbx + 0x20], eax') in receiver
    fixtures = []
    name = b'fixture\0'
    record = struct.pack('>ii', 10, len(name)) + name + struct.pack('>iii', 1, 1000000, 2000000)
    for status in (0, 1, 2):
        body = struct.pack('>i', 1) + bytes([status]) + (struct.pack('>i', 10) if status == 0 else record)
        cpu = CPU(body)
        result, consumed = cpu.run(0x3c46bc0)
        assert result == 0 and consumed == len(body)
        assert cpu.read(OUTPUT, 4) == 1 and cpu.read(OUTPUT + 4, 1) == status
        assert cpu.read(OUTPUT + 5, 4) == 10
        if status:
            assert cpu.read(OUTPUT + 5 + 0x28, 4) == 1000000
            assert cpu.read(OUTPUT + 5 + 0x2c, 4) == 2000000
        fixtures.append(dict(kind='query_status_' + str(status), result=result, consumed=consumed))
    for count, expected in [(-1, 0xfffffffa), (65, 0xfffffff9)]:
        cpu = CPU(struct.pack('>i', count))
        result, consumed = cpu.run(0x3c46bc0)
        assert result == expected
        fixtures.append(dict(kind='invalid_count_' + str(count), result=result, consumed=consumed))
    for size in range(len(record)):
        cpu = CPU(record[:size])
        result, consumed = cpu.run(0x395e4a0)
        assert result != 0
        fixtures.append(dict(kind='record_truncation_' + str(size), result=result, consumed=consumed))
    cpu = CPU(record)
    assert cpu.run(0x395e4a0) == (0, len(record))
    assert cpu.read(STREAM + 8, 8) == len(record)
    source_names = [exe, dump, mapping, source, Path(__file__),
                    ROOT / 'static/mall/emulate_empty_actor.py', ROOT / 'static/current_listen_static.py']
    sources = []
    for path in source_names:
        entry = dict(path=str(path), size=path.stat().st_size)
        if path != source:
            entry['sha256'] = digest(path)
        else:
            entry['slice_offset'] = 95542710
            entry['slice_length'] = len(raw)
            entry['slice_sha256'] = hashlib.sha256(raw).hexdigest()
        sources.append(entry)
    report = dict(schema='mall-seal-direct-sync-evidence-v1',
                  authority='saved_historical_code_and_current_original_configuration',
                  original_configuration=dict(offset=95542710, size=len(raw), stage10=stage10, rows=rows),
                  direct_messages={'0x5174': 'query_stage_req', '0x5175': 'get_stage_reward_req',
                                   '0x5176': 'query_stage_rsp', '0x5177': 'seal_active_event',
                                   '0x5178': 'seal_already_event', '0x5179': 'stage_reward_sync',
                                   '0x517a': 'get_stage_reward_rsp'},
                  native_receiver=dict(singleton_slot='0x67ef748', query_handler='0x1911770',
                                       synchronized_flag='+0x40', row_stride='0x28', stage='+0',
                                       status='+4', actor_career='+0x18',
                                       relieve_date='+0x1c', seal_date='+0x20',
                                       synchronized_flag_set_before_row_processing=True),
                  decoder_fixtures=fixtures, decoder_fixture_count=len(fixtures), windows=evidence, sources=sources,
                  production_changes=False, newly_supported_products=[], live_sampling_verified=False,
                  missing=['本服阶段10实际已同步记录及归属/换服生命周期',
                           'SealIsNowAfterDay(10,30)真实计日、时钟、恰等边界实现',
                           '该权威状态到逐次购买报价的接线'],
                  exclusions=['静态最早日期不是本服突破事件',
                              '合成decoder夹具不是实服抓包或原生执行',
                              '同步标志先置位，不能单靠它推导stage10已接收',
                              '状态0只有stage，无relieve时间；不以残留字段作资格'])
    OUT.mkdir(exist_ok=True)
    (OUT / 'LevelSealTable.xml').write_bytes(raw)
    (OUT / 'seal_direct_sync.log').write_text('\n'.join(listing) + '\n', encoding='utf-8')
    (OUT / 'seal_direct_sync.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    saved = json.loads((OUT / 'seal_direct_sync.json').read_bytes())
    assert saved['original_configuration']['stage10'] == stage10
    assert saved['decoder_fixture_count'] == len(fixtures)
    print(json.dumps(dict(stage10=stage10, decoder_fixtures=len(fixtures), report=str(OUT / 'seal_direct_sync.json'),
                          new_products=0, live_sampling_verified=False), ensure_ascii=False))


if __name__ == '__main__':
    main()

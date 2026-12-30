"""原词缀分类取证：mmap原载体、解释原codec，只写本路独立前缀。"""
import importlib.util
import json
import mmap
import re
import struct
import sys
import types
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from capstone import CS_OP_MEM
from partner_accessory_play_type_20261126_trace import Image, OUT, ROOT, sha, save

BUSINESS = ROOT / 'analysis/codex_takeover'
HERE = Path(__file__).resolve().parent
TABLE_SOURCE = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
ENUM_NAMES = ['NONE', 'ATK', 'DEF', 'RECOVER', 'GENERAL', 'SUNSHINE', 'THUNDER', 'SNOW']
ENUM_VALUES = {f'ACCESSORY_TYPE_{name}': i for i, name in enumerate(ENUM_NAMES)}
EXECUTED = {}
CHECKS = []


def check(name, value):
    assert value, name
    CHECKS.append(name)


def parse(raw):
    return ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]', rb'\1', raw))


def source_range(data, meta, label):
    length = meta.get('length', meta.get('size'))
    offset = meta['offset']
    raw = b''.join(data[p:min(p + 65536, offset + length)] for p in range(offset, offset + length, 65536))
    check(label + ' retained digest', sha(raw) == meta['sha256'])
    return raw, dict(path=str(TABLE_SOURCE), offset=offset, length=length, sha256=sha(raw))


def resource_evidence():
    accessory = json.loads((HERE / 'accessory_resources.json').read_text(encoding='utf8'))
    equip_meta = next(row for row in json.loads((HERE / 'sources.json').read_text(encoding='utf8'))
                      if row['name'] == 'PartnerEquipTable_0')
    ling = json.loads((BUSINESS / 'static/ling_jingwei/catalog.json').read_text(encoding='utf8'))
    with TABLE_SOURCE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        acc_raw, acc_source = source_range(data, accessory, 'AccessoryTable')
        eq_raw, eq_source = source_range(data, equip_meta, 'PartnerEquipTable')
        pool_raw, pool_source = source_range(data, ling['sources']['RandomPoolTable'], 'RandomPoolTable')
        labels = []
        for i in (*range(8), 'ALL'):
            key = f'PARTNER_EQUIPMENTS_PANEL_EXPEDITE_TYPE_{i}'.encode('ascii')
            start = 0
            while (at := data.find(key, start)) >= 0:
                start = at + len(key)
                left = data.rfind(b'<', max(0, at-4096), at)
                right = data.find(b'>', at, at+4096)
                if left >= 0 and right >= 0:
                    raw = data[left:right+1]
                    if raw.startswith(b'<mItems key="' + key + b'" Value="'):
                        label = ET.fromstring(raw)
                        labels.append(dict(key=key.decode(), value=label.attrib['Value'], path=str(TABLE_SOURCE),
                                           offset=left, bytes=raw.hex(), sha256=sha(raw), text=raw.decode('utf8')))
    acc_root, eq_root, pool_root = map(parse, (acc_raw, eq_raw, pool_raw))
    acc_rows = [dict(tag=n.tag, **n.attrib) for n in acc_root.iter()
                if len(set(n.attrib) - {'IsStaticArray', 'ArrayCount', 'XlsProp'}) > 1]
    eq_rows = [dict(tag=n.tag, **n.attrib) for n in eq_root.iter()
               if len(set(n.attrib) - {'IsStaticArray', 'ArrayCount', 'XlsProp'}) > 1]
    check('accessory rows independently reparse', acc_rows == accessory['rows'])
    check('equipment rows independently reparse', eq_rows == json.loads(
        (HERE / 'PartnerEquipTable_0_rows.json').read_text(encoding='utf8')))
    acc = {int(r['iID']): r for r in acc_rows if 'iID' in r}
    eq = {int(r['nId']): r for r in eq_rows if 'nId' in r}
    pools = {int(n.attrib['iPoolId']): dict(n.attrib) for n in pool_root.iter() if 'iPoolId' in n.attrib}
    check('517 unique accessories', len(acc) == 517)
    check('208 unique equipment templates', len(eq) == 208)
    check('all resource eType values registered', all(r['eType'] in ENUM_VALUES for r in acc.values()))
    play_keys = sorted({key for root in (acc_root, eq_root, pool_root) for node in root.iter()
                        for key in node.attrib if 'play' in key.lower()})
    check('no play-named attribute in three original resource ranges', not play_keys)
    result = []
    used_candidates, used_selected = set(), set()
    for tid, row in eq.items():
        if row.get('bWithAccessory') != 'TRUE':
            continue
        entries = []
        for field in ('nBasicAccessRandomPoolId', 'nAdvanAccessRandomPoolId', 'nExpedAccessRandomPoolId'):
            pool_id = int(row.get(field, '0'))
            if not pool_id:
                entries.append(dict(field=field, pool_id=0, candidates=[], offline_selected=[]))
                continue
            pool = pools[pool_id]
            check(f'pool {pool_id} independently matches existing catalog',
                  pool == {k: v for k, v in next(r for r in ling['tables']['RandomPoolTable']
                                               if int(r['iPoolId']) == pool_id).items() if k != '_arrays'})
            check(f'pool {pool_id} original generator and element kind',
                  pool['eGenType'] == 'E_RPG_TYPE_WEIGHT' and pool['eElemType'] == 'E_RPE_TYPE_ACCESSORY_ID')
            ids = [int(v) for v in pool['iPoolElem'].split(';')]
            weights = [int(v) for v in pool['iWeight'].split(';')]
            check(f'pool {pool_id} weights aligned', len(ids) == len(weights))
            selected = [v for v, w in sorted(zip(ids, weights), key=lambda x: -x[1])[:int(pool['iOutputNum'])]]
            if field != 'nBasicAccessRandomPoolId':
                selected = [v for v in selected if '已失效' not in acc[v]['szName']]
            candidates = []
            for aid, weight in zip(ids, weights):
                a = acc[aid]
                candidates.append(dict(id=aid, weight=weight, name=a['szName'], eType=a['eType'],
                                       eType_value=ENUM_VALUES[a['eType']], nSubType=a.get('nSubType'),
                                       szSubTypeName=a.get('szSubTypeName'),
                                       offline_selected=aid in selected, bPlay_type=None))
            used_candidates.update(ids)
            used_selected.update(selected)
            entries.append(dict(field=field, pool_id=pool_id, output_count=int(pool['iOutputNum']),
                                eElemType=pool['eElemType'], candidates=candidates, offline_selected=selected))
        result.append(dict(template_id=tid, name=row['szName'], pools=entries, bPlay_type_source='unproved'))
    check('68 accessory templates / 140 legacy', len(result) == 68 and len(eq)-len(result) == 140)
    all_fields = sorted({key for r in acc.values() for key in r})
    malformed = [dict(id=aid, value=r['nSubType']) for aid, r in acc.items()
                 if 'nSubType' in r and not re.fullmatch(r'-?\d+', r['nSubType'])]
    sources = dict(accessories=acc_source, equipment=eq_source, pools=pool_source)
    report = dict(sources=sources, enum_scope='AccessoryTable.eType resource/UI classification; NOT bPlay_type enum',
                  resource_eType_counts=dict(Counter(r['eType'] for r in acc.values())),
                  all_accessory_fields=all_fields, play_named_attributes=play_keys,
                  malformed_subtype_rows=malformed, labels_from_original_table_stream=labels,
                  new_templates=len(result), legacy_templates=len(eq)-len(result),
                  proved_templates_requiring_bPlay_type_change=[],
                  candidate_accessory_ids=sorted(used_candidates), offline_selected_accessory_ids=sorted(used_selected),
                  templates=result)
    save('resource_classification', report)
    return report


def interpreter(image):
    backend = types.ModuleType('current_listen_static')
    backend.rd = lambda va, n: image.rd(va, n)[0]
    backend.MD = image.md
    # 只替换现有解释器的原字节读取后端，避免其旧模块整载约80MB历史映像。
    previous = sys.modules.get('current_listen_static')
    sys.modules['current_listen_static'] = backend
    path = BUSINESS / 'static/mall/emulate_empty_actor.py'
    spec = importlib.util.spec_from_file_location('accessory_offline_cpu', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if previous is None:
        del sys.modules['current_listen_static']
    else:
        sys.modules['current_listen_static'] = previous
    original_instruction = module.instruction

    def instruction(va):
        ins = original_instruction(va)
        EXECUTED[va] = bytes(ins.bytes)
        return ins

    module.instruction = instruction

    class EncoderCPU(module.CPU):
        def write(self, address, value, size):
            if module.INPUT <= address and address + size <= module.INPUT + len(self.wire):
                self.wire[address-module.INPUT:address-module.INPUT+size] = (
                    value & ((1 << (size*8))-1)).to_bytes(size, 'little')
            else:
                super().write(address, value, size)

    return module, EncoderCPU, dict(path=str(path), sha256=sha(path.read_bytes()),
        backend='only memory backend replaced with bounded mmap Image.rd; no interpreter instruction semantics patched')


def body(aid, primes, common, play):
    return (struct.pack('>ih', aid, len(primes)) + b''.join(struct.pack('>f', v) for v in primes)
            + struct.pack('>h', len(common)) + b''.join(struct.pack('>hf', i, v) for i, v in common)
            + bytes([play]))


def codec_evidence(image):
    module, EncoderCPU, cpu_source = interpreter(image)
    native_cases, invalid_cases = [], []
    for shape, primes, common in [('empty', [], []), ('capacity', [i-3.5 for i in range(8)],
                                                  [(i+1, i+0.25) for i in range(10)])]:
        for play in range(256):
            wire = body(366, primes, common, play)
            cpu = module.CPU(wire)
            code, consumed = cpu.run(0x3927C70)
            check(f'decode {shape} byte {play}', (code, consumed) == (0, len(wire)))
            check(f'tail stored without enum conversion {shape} byte {play}', cpu.read(module.OUTPUT+0x64, 1) == play)
            check(f'iTid retained {shape} byte {play}', cpu.read(module.OUTPUT, 4) == 366)
            check(f'counts retained {shape} byte {play}',
                  (cpu.read(module.OUTPUT+4, 2), cpu.read(module.OUTPUT+0x26, 2)) == (len(primes), len(common)))
            encoder = EncoderCPU(bytearray(len(wire)))
            for i, v in enumerate(cpu.bytes(module.OUTPUT, 0x65)):
                encoder.write(module.OUTPUT+i, v, 1)
            code2, written = encoder.run(0x3927AC0)
            check(f'original encode roundtrip {shape} byte {play}',
                  (code2, written, bytes(encoder.wire)) == (0, len(wire), wire))
            native_cases.append(dict(shape=shape, play_type=play, bytes=len(wire), decode_return=code,
                                     encode_return=code2, tail=cpu.read(module.OUTPUT+0x64, 1),
                                     decoder_steps=cpu.steps, encoder_steps=encoder.steps))
        wire = body(366, primes, common, 7)
        for length in range(len(wire)):
            cpu = module.CPU(wire[:length])
            code, consumed = cpu.run(0x3927C70)
            check(f'truncation rejected {shape} length {length}', code != 0)
            invalid_cases.append(dict(shape=shape, length=length, return_u32=code, consumed=consumed))
    malformed = [('prime_negative', struct.pack('>ih', 366, -1)),
                 ('prime_over8', struct.pack('>ih', 366, 9)),
                 ('common_negative', struct.pack('>ihh', 366, 0, -1)),
                 ('common_over10', struct.pack('>ihh', 366, 0, 11))]
    for name, wire in malformed:
        cpu = module.CPU(wire)
        code, consumed = cpu.run(0x3927C70)
        check('native capacity rejects ' + name, code != 0)
        invalid_cases.append(dict(shape=name, length=len(wire), return_u32=code, consumed=consumed))
    save('codec_verification', dict(scope='synthetic in-memory original x64 codec interpretation, NOT observed server values',
                                    interpreter=cpu_source, successful_roundtrips=native_cases, rejected_inputs=invalid_cases,
                                    no_native_execution=True, server_assignment_or_enum_proved=False))
    return dict(roundtrips=len(native_cases), rejected=len(invalid_cases), cpu=cpu_source)


def static_evidence(image):
    enum = image.instructions(0x4821EF0, 0x1AF)
    rows = enum['instructions']
    registrations = []
    for i, ins in enumerate(rows):
        if ins['mnemonic'] == 'call' and ins['operands'] == '0x70f390':
            prev = rows[i-3:i]
            name = next(ref['string']['text'] for r in prev for ref in r['refs']
                        if ref.get('string') and ref['string']['text'].startswith('ACCESSORY_TYPE_'))
            value_ins = next(r for r in prev if (r['mnemonic'], r['operands']) == ('xor', 'edx, edx')
                             or r['mnemonic'] == 'mov' and r['operands'].startswith('edx, '))
            value = 0 if value_ins['mnemonic'] == 'xor' else int(value_ins['operands'].split(', ')[1], 0)
            registrations.append(dict(name=name, value=value, call_va=ins['va'], value_va=value_ins['va']))
    check('eight explicit original eType enum registrations', {r['name']: r['value'] for r in registrations} == ENUM_VALUES)
    raw, source = image.rd(0x5830930, 16)
    ui_values = [*struct.unpack('<4i', raw), 0]
    check('UI five local categories', ui_values == [4, 5, 6, 7, 0])
    critical = [
        (0x3927DFA, 'movzx', 'ecx, byte ptr [rcx + rax]'),
        (0x3927DFE, 'mov', 'byte ptr [r11 + 0x64], cl'),
        (0x3927C16, 'movzx', 'eax, byte ptr [rbx + 0x64]'),
        (0x392804B, 'movzx', 'eax, byte ptr [rsi + 0x64]'),
        (0x4814C18, 'add', 'rax, 0x28'),
        (0x4814D70, 'add', 'rcx, 0x2c'),
        (0x4814E80, 'add', 'rcx, 0x30'),
        (0x3588A5B, 'cmp', 'dword ptr [rax + 0x28], edi'),
        (0x3588ADE, 'mov', 'edi, dword ptr [rax + 0x2c]'),
        (0x3588B29, 'lea', 'rdx, [rbx + 0x30]'),
        (0x334F10D, 'mov', 'ecx, dword ptr [r14 + 0x3cc]'),
        (0x334F1B0, 'mov', 'ecx, dword ptr [r14 + 0x3d0]'),
        (0x3589865, 'call', '0x33381b0'),
        (0x3589922, 'mov', 'edi, dword ptr [rsi + 0x28]'),
        (0x3589953, 'mov', 'edi, dword ptr [rsi + 0x2c]'),
        (0x358A46D, 'call', '0x33381b0'),
        (0x358A515, 'mov', 'edi, dword ptr [r12 + 0x28]'),
        (0x358A53C, 'mov', 'edi, dword ptr [r12 + 0x2c]'),
    ]
    critical_rows = []
    for va, mnemonic, operands in critical:
        record = image.instructions(va, 15)
        ins = record['instructions'][0]
        check(f'critical original instruction {va:#x}', (ins['mnemonic'], ins['operands']) == (mnemonic, operands))
        critical_rows.append(dict(source=record['source'], instruction=ins))
    consumers = []
    for start, size in [(0x334C7F0, 0x3E47), (0x33381B0, 0xE3), (0x3345060, 0x52E2),
                        (0x358D1E0, 0x2874), (0x3589310, 0xCB1), (0x3589FD0, 0x875)]:
        record = image.instructions(start, size)
        hits = []
        for ins in image.md.disasm(bytes.fromhex(record['bytes']), start):
            if any(op.type == CS_OP_MEM and op.size == 1 and op.mem.disp in (0x64, 0x75)
                   for op in ins.operands):
                hits.append(dict(va=ins.address, text=ins.mnemonic + ' ' + ins.op_str))
        check(f'selected complete consumer no direct tail byte read {start:#x}', not hits)
        consumers.append(dict(source=record['source'], length=size, sha256=record['sha256'],
                              decoded_bytes=record['decoded_bytes'], direct_byte_64_or_75_accesses=hits,
                              scope='selected function only; rebased alias, callees, indirect graph not exhaustively proved'))
    result = dict(eType_enum=registrations, enum_source={k:v for k,v in enum.items() if k != 'instructions'},
                  ui_types=ui_values, ui_array_source=source, ui_array_bytes=raw.hex(),
                  critical_instructions=critical_rows, consumers=consumers,
                  carrier_boundary='historical client_text_nr2 code and current PE rdata/pdata are separate carriers; same-build identity not asserted',
                  bPlay_type_enum_proved=False, static_eType_to_bPlay_type_assignment_proved=False)
    result['final_direct_caller_edge'] = dict(
        callee='0x33381b0', callers=['0x3589865', '0x358a46d'],
        proof='pool nExpedAccessRandomPoolId -> iTid match -> AccessoryTable row -> expediteSkillType/SubType',
        first_caller_condition='0x3589919 compares template+0x3dc with [rbp+0xe0]; unequal emits type0, equal emits row.eType; meaning of comparator not inferred',
        second_caller='0x358a515/0x358a53c emits row.eType/nSubType after non-null row',
        missing_edge='server producer assigning actual accessory+0x64 / bPlay_type before serialization; no identified local eType->tail store')
    save('verified_static_boundaries', result)
    return result


def main():
    image = Image()
    try:
        resources = resource_evidence()
        static = static_evidence(image)
        codec = codec_evidence(image)
        executed = []
        for va, raw in sorted(EXECUTED.items()):
            original, source = image.rd(va, len(raw))
            check(f'executed original byte audit {va:#x}', raw == original)
            executed.append(dict(source=source, bytes=raw.hex(), sha256=sha(raw)))
        save('executed_original_bytes', executed)
        summary = dict(checks_passed=len(CHECKS), roundtrips=codec['roundtrips'],
                       rejected_inputs=codec['rejected'], executed_instruction_sites=len(executed),
                       new_templates=resources['new_templates'], legacy_templates=resources['legacy_templates'],
                       enum_scope='resource eType only', bPlay_type_assignment_proved=False,
                       production_patch_supported=False, production_files_written=[], checks=CHECKS)
        save('verification', summary)
        print(json.dumps({k:v for k,v in summary.items() if k != 'checks'}, ensure_ascii=False, indent=2))
    finally:
        image.close()


if __name__ == '__main__':
    main()

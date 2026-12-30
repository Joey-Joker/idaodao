"""离线解码原始地图表，保留表变换、字段和别业地图的可重建证据。"""
from compression import zstd
from Crypto.Cipher import AES
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.decode_common_reward_ptt_20261112 import Reader, path_hash
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, function_evidence, native)


def map_fields():
    evidence = function_evidence(0x4B3D7B2)
    start, end = (int(value, 16) for value in evidence['range'])
    fields = []
    current = None
    for instruction in native.MD.disasm(native.rd(start, end-start), start):
        if instruction.address < 0x4B3D7B2:
            continue
        if instruction.mnemonic == 'lea' and instruction.op_str.startswith('rdx, [rip'):
            address = instruction.address + instruction.size + instruction.operands[1].mem.disp
            name = native.string(address)
            if name and name.startswith('m') and (current is None or name != current['name']):
                current = dict(name=name, registration=hex(instruction.address),
                               string_address=hex(address), calls=[])
                fields.append(current)
        if current is not None and instruction.mnemonic == 'call' and instruction.op_str.startswith('0x'):
            current['calls'].append(instruction.op_str)
    for field in fields:
        calls = {int(address, 16) for address in field['calls']}
        if 0x76BAC0 in calls:
            kind, marker = 'vector', 612 if 0x745510 in calls else 61
        elif 0x70CB30 in calls:
            kind, marker = 'i32', 612
        elif 0x70BF50 in calls:
            kind, marker = 'i32', 61
        elif 0x70C440 in calls:
            kind, marker = 'qstring', 97
        elif 0x70C1C0 in calls:
            kind, marker = 'bool', 613
        else:
            raise ValueError(f'未识别的MapConfig字段: {field}')
        field.update(kind=kind, marker=marker)
    if len(fields) != 70 or len({field['name'] for field in fields}) != 70:
        raise ValueError('原MapConfig字段集合变化')
    return fields, evidence


def explicit_window(start, end):
    code = native.rd(start, end-start)
    current = native.PE.get_data(start-native.IB, end-start)
    instructions = [dict(address=hex(item.address), bytes=item.bytes.hex(),
                         asm=(item.mnemonic+' '+item.op_str).rstrip())
                    for item in native.MD.disasm(code, start)]
    if len(code) != end-start or sum(len(bytes.fromhex(row['bytes'])) for row in instructions) != len(code):
        raise ValueError('显式历史指令窗口不完整')
    return dict(range=[hex(start), hex(end)], historical_sha256=sha256(code).hexdigest(),
                current_pe_sha256=sha256(current).hexdigest(),
                historical_equals_current_pe=code == current, instructions=instructions)


def main():
    fields, metadata = map_fields()
    windows = [function_evidence(address) for address in (
        0x6DDEB0, 0x6DDFA0, 0x6DF480, 0x6DF9C0, 0x6E52E0, 0x6E53C0, 0x6FF100)]
    hash_window = explicit_window(0x6DDC40, 0x6DDEB0)
    asm = {row['address']: row['asm'] for window in [*windows, hash_window]
           for row in window['instructions']}
    checks = {
        '0x6de001': 'mov dword ptr [rsp + 0x30], 0xf12512ff',
        '0x6de009': 'mov dword ptr [rsp + 0x34], 0x3692f177',
        '0x6de011': 'mov dword ptr [rsp + 0x38], 0x72af66f2',
        '0x6de019': 'mov dword ptr [rsp + 0x3c], 0xbf55f3ab',
        '0x6de075': 'cmp ecx, 0x10',
        '0x6de081': 'call 0x6ddeb0',
        '0x6de1cb': 'call 0x6e52e0',
        '0x6de1de': 'mov r8d, 0x10',
        '0x6de1ed': 'call 0x47a27b0',
        '0x6ddeec': 'mov rbx, qword ptr [rax + 0x110]',
        '0x6ddeff': 'call 0x6ddc40',
        '0x6ddf16': 'call 0x6e9100',
        '0x6ddf43': 'mov eax, 0x10',
        '0x6ddf4a': 'cmovl eax, ecx',
        '0x6ddcf4': 'imul rdi, rax',
        '0x6ddcfb': 'and edi, 0x3fffffff',
        '0x6dfb9c': 'call 0x6df480',
        '0x6dfc2c': 'mov byte ptr [rsp + 0x20], 0',
        '0x6dfc3e': 'call 0x6ddfa0',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(f'原表变换指令变化: {address}: {asm[address]}')
    vtables = [current_vtable_evidence(address, 4) for address in
               (0x51DCAE8, 0x51DCB68, 0x5357350, 0x53573E0,
                0x5357008, 0x5357088, 0x5357468, 0x53572C8)]
    names = [row['complete_object_locator']['type_name'] for row in vtables]
    if not all('Rijndael' in name for name in names):
        raise ValueError('原密码实现RTTI变化')
    if not all('CBC_Encryption' in name for name in names[2:4]) or not all(
            'CBC_Decryption' in name for name in names[6:8]):
        raise ValueError('原CBC模式RTTI变化')
    format_address = 0x6DDF0A + 7 + 0x4C7C9A3
    if native.string(format_address) != '%llu%s':
        raise ValueError('原IV格式字符串变化')
    logical = 'Cache/Data/Table/MapConfig.bin'
    archive = native.ROOT/'SFC/TableBin.sfc'
    with archive.open('rb') as stream:
        header = stream.read(12)
        if header[:4] != b'SFC\x1a' or struct.unpack_from('<I', header, 4)[0] != 4:
            raise ValueError('原SFC头变化')
        count = struct.unpack_from('<I', header, 8)[0]
        index = stream.read(count*12)
        matches = [offset for key, offset in struct.iter_unpack('<QI', index)
                   if key == path_hash(logical)]
        if matches != [160573603]:
            raise ValueError('原MapConfig索引变化')
        stream.seek(matches[0])
        size, = struct.unpack('<I', stream.read(4))
        packed = stream.read(size)
    if sha256(packed).hexdigest() != 'c6a201d1325189af3fa94b3267c699678423bee897a4f8df11932609f2124106':
        raise ValueError('原MapConfig资源身份变化')
    encoded = zstd.decompress(packed)
    prefix = b'\x0eMapConfigTable'
    if not encoded.startswith(prefix):
        raise ValueError('原MapConfig信封类名变化')
    schema_hash = math.prod(field['marker'] for field in fields) & 0x3fffffff
    if schema_hash != 993124928:
        raise ValueError('原MapConfig字段类型哈希变化')
    key = struct.pack('<4I', 0xF12512FF, 0x3692F177, 0x72AF66F2, 0xBF55F3AB)
    iv = (str(schema_hash)+'MapConfigTable').encode('ascii')[:16]
    ciphertext = encoded[len(prefix)+384:]
    known_iv = bytes(left ^ right for left, right in zip(
        AES.new(key, AES.MODE_ECB).decrypt(ciphertext[:16]), (prefix*2)[:16]))
    if known_iv != iv:
        raise ValueError('字段类型独立推导的IV与原始QName不符')
    padded = AES.new(key, AES.MODE_CBC, iv).decrypt(ciphertext)
    padding = padded[-1]
    if not 1 <= padding <= 16 or padded[-padding:] != bytes([padding])*padding:
        raise ValueError('原MapConfig填充错误')
    if AES.new(key, AES.MODE_CBC, iv).encrypt(padded) != ciphertext:
        raise ValueError('原MapConfig密文回算不一致')
    plain = padded[:-padding]
    reader = Reader(plain)
    if (reader.qname(), reader.qname(), reader.number('<H')) != ('MapConfigTable', 'MapConfigTable', 1):
        raise ValueError('原MapConfig明文头变化')
    row_count = reader.number('<I')
    rows = []
    for ordinal in range(row_count):
        offset = reader.pos
        if reader.number('<H') != len(fields):
            raise ValueError(f'原MapConfig行{ordinal}字段数量变化')
        row = {field['name']: reader.field(field['kind']) for field in fields}
        row.update(_offset=offset, _size=reader.pos-offset)
        rows.append(row)
    if row_count != 1487 or len({row['m_dwMapId'] for row in rows}) != row_count:
        raise ValueError('原MapConfig地图ID集合变化')
    records_end = reader.pos
    if (reader.qname(), reader.number('<H'), reader.field('qstring')) != ('GameObj', 2, 'Data.Table.MapConfig'):
        raise ValueError('原MapConfig对象尾变化')
    flags = reader.number('<I')
    if flags != 0x200400 or reader.pos != len(plain):
        raise ValueError('原MapConfig存在未消费数据或标志变化')
    selected = [row for row in rows if row['m_dwMapId'] in (10019, 260007)]
    if len(selected) != 2 or selected[1]['m_strConfigSubDir'] != 'planes_517315':
        raise ValueError('原别业地图路径变化')
    output = Path(__file__).with_name('villa_encoded_map_contract_20261201.json')
    report = dict(schema='villa-original-encoded-map-contract-v1', as_of='2026-12-01',
        scope=dict(offline=True, game_started=False, character_saves_modified=False, production_code_modified=False),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
                      historical_dump=str(native.DUMP_PATH), historical_sha256=sha256(native.DUMP).hexdigest(),
                      map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        source=dict(archive=str(archive), member=logical, index_count=count, index_sha256=sha256(index).hexdigest(),
                    entry_offset=matches[0], compressed_bytes=size, compressed_sha256=sha256(packed).hexdigest(),
                    encoded_bytes=len(encoded), encoded_sha256=sha256(encoded).hexdigest()),
        transform=dict(cipher='Rijndael/AES-128-CBC', key_hex=key.hex(), iv_hex=iv.hex(),
                       schema_hash=schema_hash, iv_from_field_types=True, known_qname_iv_equal=True,
                       ciphertext_roundtrip_equal=True, padding=padding, format_address=hex(format_address),
                       format_string='%llu%s', signature_envelope_bytes=384, signature_verified=False,
                       signature_boundary_basis='Existing original-table decoders plus independently derived IV, two QNames, all records, EOF and exact CBC roundtrip; no public-key verification claimed.'),
        decode=dict(plain_bytes=len(plain), plain_sha256=sha256(plain).hexdigest(), row_count=row_count,
                    fields_per_row=len(fields), records_end=records_end, tail_hex=plain[records_end:].hex(),
                    object_flags=flags, read_to_eof=True, selected_rows=selected),
        field_schema=fields, metadata_initializer=metadata, transform_functions=windows,
        hash_function_explicit_window=hash_window, cipher_vtables=vtables, instruction_checks=checks,
        finding='The original map rows establish level_021JY/planes_517315, physics/editability and shared-static flags. These rows contain no default villa entity manifest or root RID/XYZ/quaternion.',
        limits=['Instruction bytes come from a historical decrypted dump and are hashed separately from the current packed PE.',
                'Resource signature has not been verified; successful structural decoding is not RSA verification.',
                'This establishes map configuration only; default templates 1/5/6/7 and roots 501/509/510 remain unresolved.'],
        producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), rows=row_count, fields=len(fields), schema_hash=schema_hash,
                          read_to_eof=True, instruction_checks=len(checks), signature_verified=False), ensure_ascii=False))


if __name__ == '__main__':
    main()

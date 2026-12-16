"""只读原SFC指定成员，以小段原生注册证据恢复两个伙伴效果定义。"""
import argparse
import ctypes
import hashlib
import json
import mmap
from pathlib import Path
import struct
import sys

sys.dont_write_bytecode = True
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_MEM, X86_REG_RIP
from compression import zstd
from Crypto.Cipher import AES

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
BUSINESS = HERE.parents[1]
STEM = HERE / 'partner_effect_source_recovery_20261126'
ARCHIVE = ROOT / 'SFC/TableBin.sfc'
DUMP = ROOT / 'analysis/protect/out/client_text_nr2.bin'
EXE = ROOT / 'XVersion/WuXia_Client_dx12.exe'
INDEX_SHA = '73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21'
KEY = struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab)
MEMBERS = (
    ('buff', 'Cache/Data/Table/BuffLogical/BuffLogical_PartnerEquip.bin', 'stBuffTable', 26623186, 312),
    ('deco_partner', 'Cache/Data/Table/SkillLogical/SkillDecorator/SkillDecoTablePartnerEquip.bin', 'stSkillDecoTable', 11300013, 178),
    ('deco_retail', 'Cache/Data/Table/SkillLogical/SkillDecorator/SkillDecoTable_Retail.bin', 'stSkillDecoTable', 11300013, 3296),
)
RANGES = {'buff': (0x48c2c90, 0x48c4ce4), 'deco': (0x49d88d0, 0x49da9de)}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class Native:
    def __init__(self):
        self.max_read_bytes = 0
        self.handles = [DUMP.open('rb'), EXE.open('rb')]
        self.dump, self.pe = [mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) for f in self.handles]
        self.regions = json.loads(DUMP.with_suffix('.map.json').read_text(encoding='utf8'))['regions']
        peoff = struct.unpack_from('<I', self.pe, 0x3c)[0]
        assert self.pe[peoff:peoff+4] == b'PE\0\0'
        count = struct.unpack_from('<H', self.pe, peoff+6)[0]
        size = struct.unpack_from('<H', self.pe, peoff+20)[0]
        self.ib = struct.unpack_from('<Q', self.pe, peoff+48)[0]
        self.exception_rva, self.exception_bytes = struct.unpack_from('<II', self.pe, peoff+24+112+3*8)
        self.sections = []
        for i in range(count):
            at = peoff+24+size+i*40
            vs, rva, rs, off = struct.unpack_from('<4I', self.pe, at+8)
            self.sections.append((rva, rs, off))
        self.md = Cs(CS_ARCH_X86, CS_MODE_64)
        self.md.detail = True

    def location(self, va, size):
        for r in self.regions:
            at = va-r['va']
            if 0 <= at and at+size <= r['size']:
                return self.dump, DUMP, r['off']+at
        for rva, rs, off in self.sections:
            at = va-self.ib-rva
            if 0 <= at and at+size <= rs:
                return self.pe, EXE, off+at
        raise ValueError(f'No saved bytes {va:#x}+{size:#x}')

    def rd(self, va, size):
        self.max_read_bytes = max(self.max_read_bytes, size)
        carrier, _, off = self.location(va, size)
        return carrier[off:off+size]

    def instructions(self, start, end):
        raw = self.rd(start, end-start)
        ins = list(self.md.disasm(raw, start))
        assert sum(i.size for i in ins) == len(raw), (hex(start), 'incomplete decode')
        return ins

    def span(self, label, start, end):
        raw = self.rd(start, end-start)
        _, path, off = self.location(start, len(raw))
        ins = self.instructions(start, end)
        strings = []
        for i in ins:
            for op in i.operands:
                if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                    va = i.address+i.size+op.mem.disp
                    try:
                        text = self.rd(va, 120).split(b'\0', 1)[0]
                    except ValueError:
                        continue
                    if text and all(32 <= b < 127 for b in text):
                        _, carrier, offset = self.location(va, len(text)+1)
                        strings.append(dict(instruction=hex(i.address), va=hex(va), text=text.decode('ascii'),
                            carrier=str(carrier), file_offset=offset, raw_hex=(text+b'\0').hex()))
        return dict(label=label, va=hex(start), end=hex(end), carrier=str(path),
                    file_offset=off, bytes=len(raw), sha256=sha(raw), raw_hex=raw.hex(),
                    rip_strings=strings,
                    instructions=[f'{i.address:08x} {i.bytes.hex():24} {i.mnemonic} {i.op_str}' for i in ins])

    def owner(self, va):
        carrier, _, at = self.location(self.ib+self.exception_rva, self.exception_bytes)
        lo, hi = 0, self.exception_bytes//12
        while lo < hi:
            mid = (lo+hi)//2
            start, end, _ = struct.unpack_from('<III', carrier, at+mid*12)
            if va-self.ib < start:
                hi = mid
            elif va-self.ib >= end:
                lo = mid+1
            else:
                return self.ib+start, self.ib+end
        raise ValueError(f'No original unwind owner for {va:#x}')

    def close(self):
        self.dump.close()
        self.pe.close()
        for f in self.handles:
            f.close()


def native_schema(native, start, end):
    out = []
    last_name = last_call = None
    for i in native.instructions(start, end):
        if i.mnemonic == 'lea' and i.op_str.startswith('rdx,'):
            for op in i.operands:
                if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                    va = i.address+i.size+op.mem.disp
                    try:
                        raw = native.rd(va, 180).split(b'\0', 1)[0]
                    except ValueError:
                        # LEA还会取未保存的可写全局地址；它不是字段字符串。
                        continue
                    if raw and all(32 <= b < 127 for b in raw):
                        _, path, off = native.location(va, len(raw)+1)
                        last_name = (i.address, raw.decode('ascii'), dict(va=hex(va), carrier=str(path),
                            offset=off, bytes=len(raw)+1, raw_hex=(raw+b'\0').hex(), sha256=sha(raw+b'\0')))
        if i.mnemonic == 'call':
            if i.op_str.startswith('0x') and i.op_str not in ('0x714ea0', '0x745510'):
                last_call = (i.address, i.op_str)
            if i.op_str == 'qword ptr [rax + 0x1b8]':
                out.append(dict(field=last_name[1], field_va=hex(last_name[0]),
                                field_name_evidence=last_name[2],
                                constructor=last_call[1], constructor_va=hex(last_call[0]),
                                registration_va=hex(i.address)))
    return out


def path_hash(path):
    value = 0x1712e27f4d2960db
    for b in path.replace('/', '\\').upper().encode('ascii'):
        value = (value*67+b) & 0xffffffffffffffff
    return value


def field_hash(name):
    value = 0xdada5151
    for b in name.upper().encode('ascii'):
        value = (value*0x47+b) & 0xffffffff
    return value


def schemas(native):
    result = {}
    for kind, (start, end) in RANGES.items():
        raw_fields = native_schema(native, start, end)
        fields = []
        wrappers = []
        for field in raw_fields[2:]:
            if fields and fields[-1]['field'] == field['field']:
                continue
            f = dict(field)
            if f['constructor'] == '0x6dadf0':
                a, b = int(f['field_va'], 16), int(f['constructor_va'], 16)+5
                ins = native.instructions(a, b)
                calls = [i.op_str for i in ins if i.mnemonic == 'call']
                if '0x70c770' in calls:
                    f['underlying_constructor'] = '0x70c770'
                else:
                    assert '0x70cb30' in calls and '0x70c600' in calls
                    assert any(i.mnemonic == 'mov' and i.op_str == 'eax, 4' for i in ins)
                    f['underlying_constructor'] = 'enum_clone_4bytes'
                wrappers.append(native.span(kind+'_'+f['field']+'_codec', a, b))
            fields.append(f)
        assert len(fields) == (34 if kind == 'buff' else 31)
        registration_fields = [dict(f, ordinal=i) for i, f in enumerate(fields)]
        if kind == 'buff':
            assert len({field_hash(f['field']) for f in fields}) == len(fields)
            fields.sort(key=lambda f: field_hash(f['field']))
        for i, f in enumerate(fields):
            f['ordinal'] = i
            f['name_hash'] = f'{field_hash(f["field"]):08x}'
        result[kind] = dict(fields=fields, registration_fields=registration_fields,
                            raw_registrations=raw_fields, wrappers=wrappers,
                            registration=native.span(kind+'_registration', start, end))
    return result


sys.path.insert(0, str(BUSINESS / 'static/mall/fashion_resources'))
from parse_skill_logical_source import Reader as BaseReader


class Reader(BaseReader):
    def value(self, field):
        ctor = field.get('underlying_constructor', field['constructor'])
        if ctor == 'enum_clone_4bytes':
            return self.scalar('i')
        if ctor == '0x73afd0':
            return self.vector(self.string)
        return super().value(field)


SCALARS = {'0x70bb60': 'f', '0x70be90': 'B', '0x70bf50': 'i',
           '0x70c1c0': 'B', '0x70c2a0': 'I', 'enum_clone_4bytes': 'i'}


def compact_string(value):
    raw = value.encode('utf8')
    n = len(raw)
    extra = max(0, (max(0, n.bit_length()-6)+7)//8)
    assert extra <= 3
    return bytes([((3-extra)<<6) | (n & 63)])+(n>>6).to_bytes(extra, 'little')+raw


def prefix(name):
    raw = name.encode('ascii')
    return bytes([len(raw)])+raw


def vector(values, encode):
    return struct.pack('<I', len(values))+b''.join(encode(v) for v in values)


def encode_cell(cell):
    def argument(v):
        return struct.pack('<HI', 2, v['flag'])+compact_string(v['value'])
    return (struct.pack('<H', 3)+compact_string(cell['operation_name'])+
            struct.pack('<I', cell['word8'])+vector(cell['arguments'], argument))


def encode_expression(expr):
    if expr is None:
        return compact_string('None')
    def frame(v):
        return struct.pack('<H', 2)+vector(v['conditions'], encode_cell)+vector(v['operations'], encode_cell)
    return (compact_string('EmbeddedObj')+compact_string('QSCompiledExpression')+
            prefix('QSCompiledExpression')*2+struct.pack('<H', 1)+vector(expr['frames'], frame)+
            prefix('GameObj')+struct.pack('<H', 2)+compact_string('None')+
            struct.pack('<I', expr['source_flags']))


def encode_value(field, value):
    ctor = field.get('underlying_constructor', field['constructor'])
    if ctor in SCALARS:
        return struct.pack('<'+SCALARS[ctor], value)
    if ctor in ('0x70c440', '0x70c4e0'):
        return compact_string(value)
    if ctor == '0x70c770':
        return encode_expression(value)
    if ctor in ('0x76bac0', '0x76aa70'):
        code = 'f' if ctor == '0x76aa70' else 'i'
        return vector(value, lambda v: struct.pack('<'+code, v))
    assert ctor == '0x73afd0', (field['field'], ctor)
    return vector(value, compact_string)


def encode_row(fields, values):
    return struct.pack('<H', len(fields))+b''.join(encode_value(f, values[f['field']]) for f in fields)


def parse_table(raw, label, class_name, target, count, fields):
    reader = Reader(raw, 24 if label == 'buff' else 0)
    if label != 'buff':
        reader.prefix(class_name)
        reader.prefix(class_name)
    reader.count(1)
    assert reader.scalar('I') == count
    key = 'dwBuffID' if label == 'buff' else 'm_nSkillDecoID'
    matches = []
    for i in range(count):
        row = reader.record(fields)
        assert encode_row(fields, row['fields']) == raw[row['offset']:reader.offset], (label, i, 'row roundtrip')
        if row['fields'][key] == target:
            row['row_index'] = i
            row['raw_hex'] = raw[row['offset']:reader.offset].hex()
            matches.append(row)
    assert len(matches) == 1, (label, len(matches))
    at = reader.offset
    reader.prefix('QSSplitTableBase')
    reader.count(1)
    assert reader.scalar('I') == 0
    reader.prefix('GameObj')
    reader.count(2)
    name = reader.string()
    flags = reader.scalar('I')
    assert reader.offset == len(raw), (label, reader.offset, len(raw))
    assert flags == (0x1400800 if label == 'deco_retail' else 0x400)
    assert name == dict((x[0], x[1][6:-4].replace('/', '.')) for x in MEMBERS)[label]
    return dict(row=matches[0], rows_parsed=count, rows_roundtripped=count,
                footer=dict(offset=at, bytes=reader.offset-at, name=name, flags=flags,
                            raw_hex=raw[at:reader.offset].hex(), sha256=sha(raw[at:reader.offset])))


def stamp_file(path):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    return dict(path=str(path), bytes=path.stat().st_size, sha256=digest)


def reject(label, operation):
    try:
        operation()
    except (AssertionError, ValueError, UnicodeDecodeError, struct.error) as error:
        return dict(case=label, rejected=True, exception=type(error).__name__, message=str(error))
    raise AssertionError('Negative case unexpectedly accepted: '+label)


def row_checks(label, row, fields, registration_fields):
    raw = bytes.fromhex(row['raw_hex'])
    def decode(data, layout=fields):
        r = Reader(data)
        result = r.record(layout)
        assert r.offset == len(data)
        return result
    assert decode(raw)['fields'] == row['fields']
    results = [reject(label+'_wrong_field_count', lambda: decode(struct.pack('<H', len(fields)-1)+raw[2:])),
               reject(label+'_truncated_row', lambda: decode(raw[:-1]))]
    if label == 'buff':
        results.append(reject('buff_registration_order_is_wrong', lambda: decode(raw, registration_fields)))
        wrong = [dict(f) for f in fields]
        next(f for f in wrong if f['field'] == 'PersistFunc')['underlying_constructor'] = 'enum_clone_4bytes'
        results.append(reject('buff_callback_as_scalar_is_wrong', lambda: decode(raw, wrong)))
        assert row['fields']['PersistFunc']['frames'] == [dict(conditions=[], operations=[dict(
            operation_name='ModifyProperty', word8=0,
            arguments=[dict(flag=1, value='DmgEnhanceLvl'), dict(flag=1, value='Add'), dict(flag=0, value='680')])])]
        assert all(v is None for k, v in row['fields'].items() if k.endswith('Func') and k != 'PersistFunc')
    else:
        assert all(row['fields'][k] is None for k in ('NeedsCostExtraFunc', 'NeedsStatusFunc', 'PreCastFunc', 'LogicFunc'))
        at, end = row['spans']['m_kSkillTips']
        at -= row['offset']
        results.append(reject(label+'_truncated_tip_string', lambda: decode(raw[:at+6])))
    return results


def original_links(old, definitions):
    table = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
    with table.open('rb') as stream:
        source = old['accessory_xml_range']
        stream.seek(source['offset'])
        xml = stream.read(source['length'])
        assert sha(xml) == source['sha256']
        links = []
        for key in (348, 486):
            tag = f'<m_Items iID="{key}"'.encode('ascii')
            at = xml.index(tag)
            end = xml.index(b'/>', at)+2
            fragment = xml[at:end]
            links.append(dict(accessory_id=key, table_offset=source['offset']+at, bytes=len(fragment),
                              sha256=sha(fragment), xml=fragment.decode('utf8'), raw_hex=fragment.hex()))
        stream.seek(1334520300)
        window = stream.read(9000)
        start = window.index(b'<[NewObj] ObjName="Data.Table.BuffLogical"')
        end = window.index(b'</[NewObj]>', start)+len(b'</[NewObj]>')
        root = window[start:end]
        name = b'Data.Table.BuffLogical.BuffLogical_PartnerEquip'
        at = root.index(name)
        begin = root.rfind(b'<mRefTable', 0, at)
        stop = root.index(b'\n', at)+1
        parent = dict(offset=1334520300+start, bytes=len(root), sha256=sha(root),
                      ref_offset=1334520300+start+begin, ref_xml=root[begin:stop].decode('utf8'))
        comparisons = []
        for old_prefix, key in zip(old['decorator_prefixes'], ('deco_retail', 'deco_partner'), strict=True):
            p = Path(old_prefix['path'])
            retained = p.read_bytes()
            raw = Path(definitions[key]['source']['recovered_artifact']).read_bytes()
            assert raw[:len(retained)] == retained
            stream.seek(old_prefix['source_row_offset']-old_prefix['slice_row_offset'])
            carrier = stream.read(len(raw))
            assert carrier == raw
            row = definitions[key]['row']
            assert row['offset']+2 == old_prefix['slice_row_offset']
            assert bytes.fromhex(row['raw_hex'])[:90].hex() == old_prefix['raw_with_tag_hex']
            comparisons.append(dict(label=key, retained_slice=stamp_file(p),
                original_table_offset=old_prefix['source_row_offset']-old_prefix['slice_row_offset'],
                complete_member_matches_original_table=True, old_slice_is_exact_prefix=True,
                omitted_bytes_hex=raw[len(retained):].hex(), omitted_from=len(retained),
                target_row_tag_offset=row['offset'], target_row_id_offset=row['offset']+2))
    return dict(carrier=str(table), accessory_source=source, accessory_links=links,
                buff_parent=parent, decorator_comparisons=comparisons)


def memory_usage():
    class Counters(ctypes.Structure):
        _fields_ = [('cb', ctypes.c_ulong), ('PageFaultCount', ctypes.c_ulong)]+[
            (name, ctypes.c_size_t) for name in ('PeakWorkingSetSize', 'WorkingSetSize',
             'QuotaPeakPagedPoolUsage', 'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
             'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage')]
    info = Counters()
    info.cb = ctypes.sizeof(info)
    call = ctypes.windll.psapi.GetProcessMemoryInfo
    call.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong]
    call.restype = ctypes.c_int
    assert call(ctypes.c_void_p(-1), ctypes.byref(info), info.cb)
    return dict(peak_working_set_bytes=info.PeakWorkingSetSize,
                working_set_bytes=info.WorkingSetSize, peak_private_commit_bytes=info.PeakPagefileUsage)


def recover():
    watched = [HERE/(name+suffix) for name in ('partner_effect_runtime_20261125', 'partner_effect_consumer_20261126')
               for suffix in ('.py', '.json', '.txt', '.log')]
    before = [stamp_file(p) for p in watched]
    old = json.loads((HERE/'partner_effect_runtime_20261125.json').read_bytes())
    definitions, negatives, artifacts = {}, [], [Path(__file__)]
    native = Native()
    try:
        layouts = schemas(native)
        extra_ranges = [
            ('struct_property_factory', 0x70c6b0, 0x70c770),
            ('struct_ctor_sort_whitelist', 0x710230, 0x71049a),
            ('struct_member_append', 0x711230, 0x711335),
            ('struct_binary_selector', 0x7104e0, 0x7105b6),
            ('struct_finalize_sort', 0x7105c0, 0x710986),
            ('field_hash_comparator', *native.owner(0x710990)),
            ('field_sort_entry', *native.owner(0x723ba0)),
            ('field_sort_partition', *native.owner(0x729100)),
            ('field_sort_small_hash', *native.owner(0x726c20)),
            ('scalar_property_binary', 0x70c590, 0x70c5ff),
            ('int_property_size', 0x70c600, 0x70c605),
        ]
        extra_ranges.append(('sfc_decrypt_key_owner', *native.owner(0x6de001)))
        code = [native.span(label, a, b) for label, a, b in extra_ranges]
        buff_strings = {v['text'] for v in layouts['buff']['registration']['rip_strings']}
        deco_strings = {v['text'] for v in layouts['deco']['registration']['rip_strings']}
        whitelist = {v['text'] for v in code[1]['rip_strings']}
        assert 'stBuff' in buff_strings and 'stBuff' in whitelist
        assert 'stSkillDecoPtt' in deco_strings and 'stSkillDecoPtt' not in whitelist
        ins = native.instructions(0x6de001, 0x6de021)
        assert [int(i.op_str.rsplit(', ', 1)[1], 16) for i in ins] == list(struct.unpack('<4I', KEY))
        with ARCHIVE.open('rb') as stream:
            for label, member, class_name, target, count in MEMBERS:
                packed, source = member_bytes(stream, member)
                if label == 'buff':
                    header = prefix(class_name)
                    assert packed.startswith(header)
                    ciphertext = packed[len(header)+384:]
                    assert len(ciphertext) % 16 == 0
                    padded = AES.new(KEY, AES.MODE_CBC, iv=bytes(16)).decrypt(ciphertext)
                    pad = padded[-1]
                    assert 1 <= pad <= 16 and padded[-pad:] == bytes([pad])*pad
                    raw = padded[:-pad]
                    assert raw[16:24] == (header*2)[16:]
                    source['decryption'] = dict(mode='AES-CBC', signature_bytes=384,
                        signature_authentication_performed=False, ciphertext_offset_in_decompressed=len(header)+384,
                        key_source='0x6de001..0x6de021 four original mov dword immediates',
                        known_plaintext_start=16, unknown_iv_first_block=True, padding=pad,
                        ciphertext_sha256=sha(ciphertext), known_body_sha256=sha(raw[16:]))
                    artifact = HERE/(STEM.name+'_buff_known_from_0x10.bin')
                    artifact.write_bytes(raw[16:])
                    source['artifact_original_offset'] = 16
                else:
                    raw = packed
                    artifact = HERE/(STEM.name+'_'+label+'_member.bin')
                    artifact.write_bytes(raw)
                    source['artifact_original_offset'] = 0
                artifacts.append(artifact)
                source['recovered_artifact'] = str(artifact)
                layout = layouts['buff' if label == 'buff' else 'deco']
                out = parse_table(raw, label, class_name, target, count, layout['fields'])
                definitions[label] = dict(source=source, **out)
                negatives.extend(row_checks(label, out['row'], layout['fields'], layout['registration_fields']))
                print(f'{label}: parsed/roundtripped={count}, target={target}, row={out["row"]["offset"]}+{out["row"]["length"]}')
        assert definitions['deco_partner']['row']['raw_hex'] == definitions['deco_retail']['row']['raw_hex']
        links = original_links(old, definitions)
        after = [stamp_file(p) for p in watched]
        assert before == after, 'Earlier deliverables changed during this read-only run'
        report = dict(schema='partner-effect-original-source-recovery-20261126-v1',
            method='REA证据要求；仅三个已命名SFC成员、原表定点读取、保存的原生代码及PE；mmap和小段读取。',
            definitions=definitions, schemas=layouts, native_code=code, original_source_links=links,
            order_proof=[
                '48C2E18传stBuff给70C6B0；7103B2将stBuff加入固定排序白名单。',
                '49D8A6A传stSkillDecoPtt给70C6B0；它不在该固定白名单，使用原注册序。',
                '711230追加注册序；7105C0在Struct+80为真时复制并排序；7104E0按+80选择+68或+50。',
                '原710990/726C20：seedDADA5151、ASCII大写、乘47(hex)加字节、u32无符号升序；34字段无碰撞。',
                '13个函数wrapper均直接调用70C770；4个枚举wrapper按原clone size=4解码，未把6DADF0当通用scalar。'],
            findings=dict(
                buff_definition_recovered=True, buff_callback='PersistFunc', buff_callback_source_span=[93870, 94045],
                buff_operation='ModifyProperty(DmgEnhanceLvl, Add, 680)',
                buff_other_eight_callbacks_are_serialized_none=True,
                decorator_full_definitions_equal=True, decorator_four_callbacks_are_serialized_none=True,
                decorator_server_effect_recovered=False),
            first_party_gaps=[
                dict(target='Buff26623186 lifecycle', observed_boundary='Accessory486 nBuffIdAdd=26623186 -> original BuffLogical_PartnerEquip row299 -> PersistFunc',
                     missing='进入关卡/换装/退场时从accessory+c50向谁附加、何时移除、实例/时长；以及运行层何时调用PersistFunc。',
                     next='只取原装备/关卡运行处理函数中+c50数组到AddBuff/RemoveBuff及原PersistFunc(row+28)调用；不重查已排除UI或资源复制链。'),
                dict(target='Decorator11300013 field72', observed_boundary='Accessory348 -> two identical full31-field rows -> field72/type3/scope1/categories318,322,316,320; four QS funcs None',
                     missing='原客户端370BC52..370BCFF派发在已保存19键中无72；本行不包含概率/伤害公式或风袭Buff/技能ID；缺field72的原处理器/服务端消费者及运行触发。',
                     next='取得原field72处理器注册(key72->callback)及完整回调，或原服务端对应消费者；在此之前不从提示10%/162%/10秒生成算法。'),
                dict(target='encrypted member first block', observed_boundary='AES-CBC ciphertext offset396, known plaintext offsets16..97823; target row93773..94071',
                     missing='首16字节所需原IV；未宣称零IV解出的首块为原文，也未认证384字节签名。',
                     next='本次目标与全部记录在第二块以后，恢复本体不需要补猜首块。')],
            validation=dict(rows_parsed=3786, rows_roundtripped=3786, exact_target_row_count=3,
                matching_decorator_replicas=2, full_footer_consumption=True, negative_cases=negatives,
                preserved_deliverables=before, original_deliverables_unchanged=True,
                memory_strategy='原native dump/PE mmap；最大成员810356B；逐行解析/重编码，除目标外不保留row对象。',
                largest_native_read_bytes=native.max_read_bytes, process_memory=memory_usage(),
                production_test_runs=0, target_process_starts=0),
            parser_development_observations=[
                '最初误要求Retail表尾flags=0x400，解析至末尾后断言失败；原尾4字节为00084001，现单独校验0x1400800。',
                '本阶段只修独立取证解析器；未修改生产及既有测试，未把旧定义None当作实际运行nullptr。'],
            source_identity=dict(archive=dict(path=str(ARCHIVE), bytes=ARCHIVE.stat().st_size, index_sha256=INDEX_SHA),
                native_dump=dict(path=str(DUMP), bytes=DUMP.stat().st_size, identity='所用span逐段SHA256'),
                exe=dict(path=str(EXE), bytes=EXE.stat().st_size, identity='所用span逐段SHA256'),
                native_map=stamp_file(DUMP.with_suffix('.map.json')),
                reused_reader=stamp_file(BUSINESS/'static/mall/fashion_resources/parse_skill_logical_source.py')))
        report_path = STEM.with_suffix('.txt')
        report_path.write_text(text_report(report), encoding='utf8')
        artifacts.append(report_path)
        report['artifacts'] = [stamp_file(p) for p in artifacts]
        STEM.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
        summary = dict(json=str(STEM.with_suffix('.json')), rows_roundtripped=3786,
                       negative_cases_rejected=len(negatives), **report['validation']['process_memory'])
        STEM.with_suffix('.log').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
        print(json.dumps(summary, ensure_ascii=False))
    finally:
        native.close()


def text_report(r):
    buff = r['definitions']['buff']['row']
    deco = r['definitions']['deco_partner']['row']
    retail = r['definitions']['deco_retail']['row']
    return '\n'.join([
        '伙伴效果原来源恢复（2026-11-26）', '',
        '结论：Buff26623186原定义已恢复；Decorator11300013两份完整定义已恢复，四个函数字段均为原序列化None。',
        '本阶段只新增同名前缀取证脚本、原字节、JSON、报告和日志；不接入生产效果。', '',
        '1. Buff26623186',
        '原SFC成员：'+r['definitions']['buff']['source']['member'],
        'SFC长度字段offset278671181；原parent RefObj来源及SHA见JSON original_source_links。',
        f'312行中第{buff["row_index"]}行（0起）；解密坐标{buff["offset"]}..{buff["offset"]+buff["length"]}，{buff["length"]}字节，SHA256 '+buff['sha256'],
        '唯一非None回调是PersistFunc，原解密坐标93870..94045（175字节）。',
        'PersistFunc编译表达式：一个frame，conditions=[]；ModifyProperty的三个参数依次为',
        '  flag1 DmgEnhanceLvl / flag1 Add / flag0 680；word8=0，source_flags=0x200010。',
        '原sName=破伤增加680点，sDesc为空；Group=26623186、Level=1、MaxStack=1、dwBehaviorID=0。',
        'BuffInFunc/BuffOutFunc/SkillOutFunc/ShowBehaviorFunc/ShowIconFunc/CanUseItemFunc/',
        'SetDisapperableFunc/BreakSkillBehaviorFunc均为None；不是由文案猜出的入场回调。',
        '该原定义足以证实持久属性表达式；不证明装备何时附加/移除，也未证明原运行层何时调用PersistFunc。', '',
        '2. Decorator11300013',
        '原SFC成员：'+r['definitions']['deco_partner']['source']['member'],
        '以及：'+r['definitions']['deco_retail']['source']['member'],
        f'Partner完整行offset{deco["offset"]}、Retail完整行offset{retail["offset"]}；各{deco["length"]}字节，逐字节相同。',
        '完整行SHA256 '+deco['sha256'],
        'field=[72]，type=3，scope=1，skill_categories=[318,322,316,320]；基础数值均0。',
        'NeedsCostExtraFunc、NeedsStatusFunc、PreCastFunc、LogicFunc均为原字符串None。',
        'm_kSkillTips仅含吹风/风袭描述；全31字段没有具体概率、伤害公式或引用的风袭Buff/技能ID。',
        '旧两切片是完整SFC成员的精确前缀，各少3字节：仅截断表尾GameObj flags，目标行完全未截断。',
        '原成员没有缺失；现在最小缺口是field72原处理器/服务端消费者，而非继续搜索这两行的QS尾部。', '',
        '3. 证据与验证',
        'Buff34字段按原stBuff固定白名单哈希排序；Deco31字段按stSkillDecoPtt注册序。',
        '字段原名、构造函数、原生注册VA、原始代码、carrier offset、SHA和字段字节范围均在JSON。',
        '三个指定成员312+178+3296=3786行，逐行解码并重编码与原字节相同；全表footer/name/flags/末端校验通过。',
        f'{len(r["validation"]["negative_cases"])}个负例实际拒绝：字段数、截断、错误Buff字段序和错误回调scalar解码等，异常细节见JSON。',
        '先失败后通过：Retail尾flags误套Partner的0x400被原字节否定，修为明确观测的0x1400800后全表通过；仅修本独立解析器。',
        '原8份effect runtime/consumer交付前后SHA一致；生产及既有测试未修改，未重跑完整目录。',
        '内存：native dump/PE只mmap和小段读取；最大原成员810356字节；非目标行即时释放。',
        '本进程峰值工作集字节：'+str(r['validation']['process_memory']['peak_working_set_bytes']),
        'Buff首16字节IV未恢复，保存件从原解密offset16起；目标记录和312行全在已知区间。',
        '384字节签名未进行密码学校验；不宣称全客户端/整份dump身份等同于当前运行版本。', '',
        '4. 精确剩余与下一步',
        'Buff：取原关卡/装备处理函数中accessory+c50到AddBuff/RemoveBuff及PersistFunc(row+28)的运行调用；',
        '需明确目标归属、实例、生存期、换装和退出移除。已排除UI/提示/资源复制链无需重复。',
        'Deco：原客户端370BC52..370BCFF在已保存19键中无72；需key72->callback注册和完整回调，',
        '或原服务端对应消费者，才能确定概率、伤害、风袭子效果与施法触发。不按词缀描述生成算法。',
        '未启动游戏/客户端、服务、GM、Ghidra或任何其他目标进程；未改环境、未操作他人进程。', '',
        '复跑：E:/Python315/python.exe -B '+str(Path(__file__)),
        '完整证据：'+str(STEM.with_suffix('.json')), '',
    ])


def member_bytes(stream, member):
    stream.seek(0)
    magic, version, count = struct.unpack('<III', stream.read(12))
    assert (magic, version, count) == (0x1a434653, 4, 11011)
    index = stream.read(count*12)
    assert sha(index) == INDEX_SHA
    matches = [(i, off) for i, (h, off) in enumerate(struct.iter_unpack('<QI', index)) if h == path_hash(member)]
    assert len(matches) == 1
    ordinal, off = matches[0]
    stream.seek(off)
    size, = struct.unpack('<I', stream.read(4))
    frame = stream.read(size)
    assert len(frame) == size
    raw = zstd.decompress(frame)
    return raw, dict(member=member, path_hash=f'{path_hash(member):016x}', index_ordinal=ordinal,
                     index_offset=12+ordinal*12, length_offset=off, compressed_bytes=size,
                     compressed_sha256=sha(frame), decompressed_bytes=len(raw), decompressed_sha256=sha(raw))


def probe():
    native = Native()
    try:
        for kind, (start, end) in RANGES.items():
            fields = native_schema(native, start, end)
            print(kind, json.dumps(fields, ensure_ascii=False))
            for f in fields[2:]:
                if f['constructor'] == '0x6dadf0':
                    a, b = int(f['field_va'], 16), int(f['constructor_va'], 16)+5
                    print(f['field'])
                    for i in native.instructions(a, b):
                        print(f'{i.address:x} {i.mnemonic} {i.op_str}')
            print('STRUCT_CTOR', kind)
            for i in native.instructions(start, int(fields[2]['field_va'], 16)):
                if i.mnemonic in ('lea', 'call'):
                    print(f'{i.address:x} {i.mnemonic} {i.op_str}')
    finally:
        native.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--probe', action='store_true')
    args = parser.parse_args()
    if args.probe:
        probe()
    else:
        recover()

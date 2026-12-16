"""Extract the declared YLG S4 BuffLogical source and perform a targeted ID lookup."""
from pathlib import Path
import hashlib, json, re, struct, sys
CORE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(CORE))
from compression import zstd
from Crypto.Cipher import AES
from static.mall.decode_common_reward_ptt_20261112 import path_hash
from static.mall.fashion_resources.parse_skill_logical_source import Reader
ARCHIVE = CORE.parents[1] / 'SFC/TableBin.sfc'
OUT = Path(__file__).resolve().parent
INDEX_SHA = '73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21'
ROOT_PATH = r'Data\Table\BuffLogical.xml'
OBJECT = 'Data.Table.BuffLogical.BuffLogical_YLG_S4'
TARGET_PATH = r'Cache\Data\Table\BuffLogical\BuffLogical_YLG_S4.bin'
PREFIX = b'\x0bstBuffTable'
KEY = struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab)
IV = b'168058976stBuffT'
QS = b'\xcbEmbeddedObj\xd4QSCompiledExpression'
TARGET_IDS = (764001, 764002, 764017, 769356, 982216)

def read_member(stream, index, source_path):
    offset = index[path_hash(source_path)]
    stream.seek(offset)
    compressed_size, = struct.unpack('<I', stream.read(4))
    if not 0 < compressed_size <= 64 * 1024 * 1024:
        raise ValueError('SFC compressed member bound: ' + source_path)
    compressed = stream.read(compressed_size)
    if len(compressed) != compressed_size:
        raise ValueError('truncated SFC member: ' + source_path)
    raw = zstd.decompress(compressed)
    return offset, compressed, raw

def decrypt_table(encoded, object_name):
    if not encoded.startswith(PREFIX):
        raise ValueError('BuffLogical prefix mismatch: ' + object_name)
    encrypted = encoded[len(PREFIX) + 384:]
    if not encrypted or len(encrypted) % AES.block_size:
        raise ValueError('CBC payload boundary mismatch: ' + object_name)
    padded = AES.new(KEY, AES.MODE_CBC, iv=IV).decrypt(encrypted)
    padding = padded[-1]
    if not 1 <= padding <= AES.block_size or padded[-padding:] != bytes([padding]) * padding:
        raise ValueError('strict CBC padding mismatch: ' + object_name)
    plain = padded[:-padding]
    reader = Reader(plain)
    reader.prefix('stBuffTable'); reader.prefix('stBuffTable'); reader.count(1)
    row_count = reader.scalar('I')
    footer_start = plain.rindex(b'\x10QSSplitTableBase')
    footer = Reader(plain, footer_start)
    footer.prefix('QSSplitTableBase'); footer.count(1)
    if footer.scalar('I') != 0:
        raise ValueError('split footer mismatch: ' + object_name)
    footer.prefix('GameObj'); footer.count(2)
    if footer.string() != object_name or footer.scalar('I') != 0x400 or footer.offset != len(plain):
        raise ValueError('object footer mismatch: ' + object_name)
    return plain, row_count, footer_start

def row_headers(plain, row_count, end, strict=False):
    offsets = [m.start() for m in re.finditer(b'\x22\x00', plain[:end])]
    if strict and len(offsets) != row_count:
        raise ValueError('row marker count mismatch: ' + str(len(offsets)) + ' != ' + str(row_count))
    if not strict:
        offsets = [offset for offset in offsets if offset + 38 <= end and struct.unpack_from('<H', plain, offset)[0] == 34]
    rows = []
    for i, offset in enumerate(offsets):
        if offset + 38 > end or struct.unpack_from('<H', plain, offset)[0] != 34:
            raise ValueError('row marker field count mismatch at ' + str(offset))
        buff_id, = struct.unpack_from('<I', plain, offset + 25)
        group, = struct.unpack_from('<I', plain, offset + 34)
        rows.append((offset, offsets[i+1] if i+1 < len(offsets) else end, buff_id, group))
    return rows

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with ARCHIVE.open('rb') as stream:
        if struct.unpack('<III', stream.read(12)) != (0x1a434653, 4, 11011):
            raise ValueError('unexpected TableBin SFC header')
        index_raw = stream.read(11011 * 12)
        index_sha = hashlib.sha256(index_raw).hexdigest()
        if index_sha != INDEX_SHA:
            raise ValueError('TableBin index SHA256 mismatch')
        index = dict(struct.iter_unpack('<QI', index_raw))
        root_offset, root_comp, root = read_member(stream, index, ROOT_PATH)
        refs = [raw.decode('ascii') for raw in re.findall(rb'\[RefObj\]="([^"]+)"', root)]
        if len(refs) != 88 or len(refs) != len(set(refs)) or OBJECT not in refs:
            raise ValueError('BuffLogical root references differ from verified inventory')
        (OUT / 'BuffLogical.root.xml').write_bytes(root)
        src = dict(path=ROOT_PATH, path_hash=f'{path_hash(ROOT_PATH):016x}', offset=root_offset,
            compressed_size=len(root_comp), compressed_sha256=hashlib.sha256(root_comp).hexdigest(),
            size=len(root), sha256=hashlib.sha256(root).hexdigest())
        member_offset, member_comp, encoded = read_member(stream, index, TARGET_PATH)
        plain, row_count, footer_start = decrypt_table(encoded, OBJECT)
        rows = row_headers(plain, row_count, footer_start, strict=True)
        if row_count != 1160:
            raise ValueError('YLG S4 row count differs from prior scan')
        (OUT / 'BuffLogical_YLG_S4.original.bin').write_bytes(encoded)
        (OUT / 'BuffLogical_YLG_S4.decrypted.bin').write_bytes(plain)
        selected = []
        for buff_id in TARGET_IDS:
            found = [(a,z,rid,group) for a,z,rid,group in rows if rid == buff_id]
            if len(found) > 1:
                raise ValueError('duplicate YLG S4 row marker for ' + str(buff_id))
            if not found:
                selected.append(dict(id=buff_id, present_in_yulgong_s4=False))
                continue
            start, stop, rid, group = found[0]
            row = plain[start:stop]
            selected.append(dict(id=buff_id, present_in_yulgong_s4=True, group_candidate=group,
                row_offset=start, row_end=stop, bytes=len(row), sha256=hashlib.sha256(row).hexdigest(), row_hex=row.hex(),
                decoded=False, boundary='34-field marker to next 34-field marker; no field-order schema available'))
        expr_count, expr_refs = 0, []
        for match in re.finditer(re.escape(QS), plain[:footer_start]):
            expr_count += 1
            reader = Reader(plain, match.start())
            value = reader.expression()
            operations=[]; values=[]
            for frame in value['frames']:
                for cell in (*frame['conditions'], *frame['operations']):
                    args=[arg['value'] for arg in cell['arguments']]
                    values.extend(args)
                    operations.append(dict(name=cell['operation_name'], arguments=args))
            hits=sorted({int(v) for v in values if v.isdigit() and int(v) in TARGET_IDS})
            if hits: expr_refs.append(dict(offset=match.start(), ids=hits, operations=operations))
        lookup=[]; checked=[]
        for name in refs:
            if name == OBJECT:
                other_plain, other_rows, other_end, headers = plain, row_count, footer_start, rows
            else:
                pth='Cache\\' + name.replace('.', '\\') + '.bin'
                _, _, other_encoded=read_member(stream,index,pth)
                other_plain,other_rows,other_end=decrypt_table(other_encoded,name)
                headers=row_headers(other_plain,other_rows,other_end)
            checked.append(name)
            for start,stop,rid,group in headers:
                if rid == 982216:
                    rb=other_plain[start:stop]
                    lookup.append(dict(object=name,path='Cache\\'+name.replace('.', '\\')+'.bin',
                        row_offset=start,row_end=stop,id=rid,group_candidate=group,
                        row_sha256=hashlib.sha256(rb).hexdigest(),row_hex=rb.hex()))
        result=dict(schema='targeted-original-bufflogical-ylg-s4-evidence-v1',archive='SFC/TableBin.sfc',
            tablebin_index_sha256=index_sha,
            root=dict(file='BuffLogical.root.xml',references=len(refs),contains_yulgong_s4=OBJECT in refs,
                offset=root_offset,compressed_size=len(root_comp),compressed_sha256=hashlib.sha256(root_comp).hexdigest(),
                size=len(root),sha256=hashlib.sha256(root).hexdigest()),
            member=dict(path=TARGET_PATH,path_hash=f'{path_hash(TARGET_PATH):016x}',offset=member_offset,
                compressed_size=len(member_comp),compressed_sha256=hashlib.sha256(member_comp).hexdigest(),
                size=len(encoded),sha256=hashlib.sha256(encoded).hexdigest(),file='BuffLogical_YLG_S4.original.bin'),
            decrypted=dict(file='BuffLogical_YLG_S4.decrypted.bin',size=len(plain),sha256=hashlib.sha256(plain).hexdigest(),
                row_count=row_count,expression_count=expr_count,footer_offset=footer_start,footer_object=OBJECT,footer_flags='0x400'),
            target_row_candidates=selected,expression_references=expr_refs,
            id_982216_lookup=dict(scope='all exact BuffLogical.xml declared members',members_checked=len(checked),
                matches=lookup,field_schema_decoded=False),
            notes=['384-byte CBC header skip, fixed key, IV 168058976stBuffT, strict PKCS#7 padding and GameObj footer were checked. The decrypted S4 SHA256 is compared with the previously recorded digest.',
                'Candidate row spans are bounded by repeated 34-field markers and next-marker offsets; they are preserved raw and not represented as decoded BuffLogical fields.',
                'No numerical Buff effects, refresh/reset cost amount, reset-item ID, or untyped field meaning is inferred.'])
        if hashlib.sha256(plain).hexdigest() != '6ba310b63bb75067a2738519a01a843d9998bb4276a1dec5eaf403bc7b270c16':
            raise ValueError('decrypted YLG S4 digest differs from prior scan')
        (OUT/'wood_buff_source_evidence.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(dict(out=str(OUT),rows=row_count,expressions=expr_count,
            target_ids={str(x['id']):x['present_in_yulgong_s4'] for x in selected},
            id_982216_members=[x['object'] for x in lookup],members_checked=len(checked),
            root_sha256=src['sha256'],decrypted_sha256=hashlib.sha256(plain).hexdigest()),ensure_ascii=False))

if __name__=='__main__': main()

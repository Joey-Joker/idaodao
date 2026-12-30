"""Verify the installed source of the independent PK protection status."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from compression import zstd
from Crypto.Cipher import AES
from static.mall.decode_common_reward_ptt_20261112 import path_hash
from static.mall.fashion_resources.parse_skill_logical_source import Reader


HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parents[3] / 'SFC/TableBin.sfc'
KEY = struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab)
QS = b'\xcbEmbeddedObj\xd4QSCompiledExpression'


def scan(stream, index, table, class_name, iv, flags):
    def read(path):
        offset = index[path_hash(path)]
        stream.seek(offset)
        size, = struct.unpack('<I', stream.read(4))
        return offset, zstd.decompress(stream.read(size))

    root_offset, root = read(f'Data\\Table\\{table}.xml')
    names = [raw.decode('ascii') for raw in re.findall(rb'\[RefObj\]="([^"]+)"', root)]
    assert len(names) == len(set(names))
    prefix = bytes([len(class_name)]) + class_name.encode('ascii')
    members, matches = [], []
    operations = Counter()
    for name in names:
        path = 'Cache\\' + name.replace('.', '\\') + '.bin'
        offset, encoded = read(path)
        assert encoded.startswith(prefix), name
        cipher = AES.new(KEY, AES.MODE_CBC, iv=iv)
        plain = cipher.decrypt(encoded[len(prefix) + 384:])
        padding = plain[-1]
        assert 1 <= padding <= 16 and plain[-padding:] == bytes([padding]) * padding, name
        raw = plain[:-padding]
        reader = Reader(raw)
        reader.prefix(class_name)
        reader.prefix(class_name)
        reader.count(1)
        rows = reader.scalar('I')
        end = raw.rindex(b'\x10QSSplitTableBase')
        footer = Reader(raw, end)
        footer.prefix('QSSplitTableBase')
        footer.count(1)
        assert footer.scalar('I') == 0, name
        footer.prefix('GameObj')
        footer.count(2)
        assert footer.string() == name and footer.scalar('I') in flags and footer.offset == len(raw), name
        offsets = [match.start() for match in re.finditer(re.escape(QS), raw)]
        assert raw.count(b'QSCompiledExpression') == 3 * len(offsets), name
        for at in offsets:
            expression = Reader(raw, at)
            value = expression.expression()
            assert expression.offset <= end, name
            for frame in value['frames']:
                for cell in (*frame['conditions'], *frame['operations']):
                    operation = cell['operation_name']
                    args = [arg['value'] for arg in cell['arguments']]
                    operations[operation] += 1
                    status_reference = any('pkprotect' in re.sub('[^a-z0-9]', '', arg.lower()) for arg in args)
                    numeric_status = 'status' in operation.lower() and any(arg in ('34', '0x22') for arg in args)
                    escort_reference = any(re.search(r'(?<![0-9])3108(?![0-9])', arg)
                                           or 'cartnopk' in arg.lower() for arg in args)
                    if ((status_reference or numeric_status) if table == 'BuffLogical' else escort_reference):
                        matches.append(dict(member=name, archive_offset=offset, expression_offset=at,
                                            operation=operation, arguments=args, expression=value))
        members.append(dict(name=name, offset=offset, sha256=sha256(raw).hexdigest(),
                            records=rows, expressions=len(offsets)))
        if table == 'BuffLogical' and name == 'Data.Table.BuffLogical.BuffLogicalOTHER':
            assert sha256(raw).hexdigest() == 'f7cddd1be2c26817ead586cb498a6ed2dde0b3f214bc3b6ac520eab6b8e32513'
            row = Reader(raw, 8628)
            row.count(34)
            buff, = struct.unpack_from('<I', raw, 8653)
            group, = struct.unpack_from('<I', raw, 8662)
            text, icon = Reader(raw, 8683), Reader(raw, 8919)
            description, title = text.string(), text.string()
            assert struct.unpack_from('<H', raw, 8962)[0] == 34
            escort = dict(id=buff, group=group, title=title, description=description, icon=icon.string(),
                          row_offset=8628, row_end=8962, row_sha256=sha256(raw[8628:8962]).hexdigest())
    return dict(root_offset=root_offset, root_sha256=sha256(root).hexdigest(), members=members,
                operations=dict(sorted(operations.items())), matches=matches), (escort if table == 'BuffLogical' else None)


def main():
    with ARCHIVE.open('rb') as stream:
        assert struct.unpack('<III', stream.read(12)) == (0x1a434653, 4, 11011)
        index_raw = stream.read(11011 * 12)
        assert len(index_raw) == 11011 * 12
        index = dict(struct.iter_unpack('<QI', index_raw))
        buffs, escort = scan(stream, index, 'BuffLogical', 'stBuffTable', b'168058976stBuffT', (0x400,))
        skills, _ = scan(stream, index, 'SkillLogical', 'stSkillLogicalTable', b'0stSkillLogicalT', (0x400, 0x401))
    row, = buffs['matches']
    assert (row['expression_offset'], row['operation'], row['arguments']) == (8755, 'ModifyStatus', ['StatusPkProtect', '1'])
    assert (escort['id'], escort['group'], escort['title'], escort['icon']) == (3108, 3105, '押镖', 'BUFF_Gen_CartNoPk')
    membership = HERE.parent / 'combat/shared_buff_resources.json'
    original = json.loads(membership.read_bytes())['membership_index']
    assert [entry for entry in original if entry['id'] == escort['id']] == [{'id': 3108, 'group': 3105}]
    assert len(original) == sum(member['records'] for member in buffs['members'])

    from native_buff_protocol import build_buff_add, build_buff_remove
    from static.mall.emulate_empty_actor import CPU, OUTPUT
    from static.protocol.buff_codec_oracle import decode_remove

    actor, instance, status = 281475032260659, 303, 34
    sample = build_buff_add(actor, escort['id'], actor, instance, 1000, statuses=((status, 1),))
    cpu = CPU(sample[12:])
    assert cpu.run(0x3bf05b0) == (0, len(sample) - 12)
    record = OUTPUT + 12
    assert (cpu.read(OUTPUT, 8), cpu.read(record, 4), cpu.read(record + 0xc, 4)) == (actor, 3108, instance)
    selector = (cpu.read(record + 0x18, 1), cpu.read(record + 0x19, 1), cpu.read(record + 0x1a, 2))
    assert selector == (1, status, 1)
    removal = decode_remove(build_buff_remove(actor, escort['id'], instance))
    assert removal == dict(target=actor, count=1, records=[dict(instance=instance, buff_id=3108)])

    output = dict(archive='SFC/TableBin.sfc', index_sha256=sha256(index_raw).hexdigest(), status=34,
                  membership_path=str(membership.relative_to(HERE.parent.parent).as_posix()),
                  membership_sha256=sha256(membership.read_bytes()).hexdigest(), escort=escort,
                  buffs=buffs, skills=skills, simulated_wire=dict(selector=selector, removal=removal),
                  application_trigger_verified=False)
    path = HERE / 'player_pk_escort_source_20261119.json'
    path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(escort)
    print('Buff tables:', len(buffs['members']), 'Skill tables:', len(skills['members']),
          'literal skill references:', len(skills['matches']))
    print('Original add decoder:', selector, 'Original remove decoder:', removal['records'])


if __name__ == '__main__':
    main()

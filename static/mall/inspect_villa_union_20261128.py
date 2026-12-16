"""保留原共建面板和历史协议代码的有界证据；不执行客户端。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inspect_gfx_abc import abc
from dis_gfx_abc import dis
import current_listen_static as native
from capstone.x86 import X86_OP_MEM, X86_REG_RIP

ROOT = Path(__file__).resolve().parents[4]
OUTPUT = Path(__file__).with_name('villa_union_contract_20261128.json')


def panel(name, offset, methods):
    archive = ROOT / 'SFC/UI.sfc'
    with archive.open('rb') as stream:
        stream.seek(offset)
        size = struct.unpack('<I', stream.read(4))[0]
        packed = stream.read(size)
    raw = zstd.decompress(packed)
    pos = 8 + (5 + 4 * (raw[8] >> 3) + 7) // 8 + 4
    while pos + 2 <= len(raw):
        tag = struct.unpack_from('<H', raw, pos)[0]
        pos += 2
        code, size = tag >> 6, tag & 63
        if size == 63:
            size = struct.unpack_from('<I', raw, pos)[0]
            pos += 4
        start = pos
        pos += size
        if code not in (72, 82):
            continue
        abc_offset = raw.index(0, start + 4) + 1 if code == 82 else start
        source = raw[abc_offset:pos]
        decoded = abc(source)
        return dict(archive=str(archive), member=name, offset=offset,
            packed_bytes=len(packed), packed_sha256=sha256(packed).hexdigest(),
            decoded_bytes=len(raw), decoded_sha256=sha256(raw).hexdigest(),
            abc_offset=abc_offset, abc_sha256=sha256(source).hexdigest(),
            strings=decoded['strings'], methods=[dict(id=mid, identity=decoded['methods'][mid],
                instructions=dis(decoded, mid).splitlines()) for mid in methods])
    raise ValueError('原共建面板缺少ABC')


def window(va, size):
    raw = native.rd(va, size)
    rows = []
    for ins in native.MD.disasm(raw, va):
        strings = []
        for operand in ins.operands:
            if operand.type == X86_OP_MEM and operand.mem.base == X86_REG_RIP:
                value = native.string(ins.address + ins.size + operand.mem.disp)
                if value:
                    strings.append(value)
        rows.append(dict(va=hex(ins.address), bytes=ins.bytes.hex(),
                         asm=ins.mnemonic + ' ' + ins.op_str, strings=strings))
    return dict(va=hex(va), bytes=size, sha256=sha256(raw).hexdigest(), instructions=rows)


if __name__ == '__main__':
    table_path = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'
    with table_path.open('rb') as stream:
        stream.seek(460851273)
        comm_table = stream.read(600)
        stream.seek(13421000)
        descriptions = stream.read(16000)
    rules = []
    for key in (b'HOME_LAND_COWORK_CREATE_DESC', b'HOME_LAND_COWORK_CONFIRM_DESC',
                b'HOME_LAND_AUCTION_COWORK_TIMEOUT_NTF', b'HOME_LAND_COWORK_DETAIL',
                b'HOME_LAND_COWORK_CREATE_PLUS_DESC', b'HOME_LAND_COWORK_MANAGE_INVITE_BTN',
                b'HOME_LAND_COWORK_PLUS_PART_VALUE_1', b'HOME_LAND_COWORK_PLUS_PART_VALUE_2',
                b'HOME_LAND_COWORK_PLUS_PART_VALUE_3', b'HOME_LAND_COWORK_PLUS_DETAIL',
                b'VILLA__HOME_COWORK_CONFIRM_DESC', b'VILLA_COWORK_EXIT_CONFIRM'):
        start = descriptions.index(key)
        end = descriptions.index(b'\x02\x00', start)
        raw = descriptions[start:end]
        rules.append(dict(key=key.decode(), offset=13421000+start, bytes=len(raw),
                          sha256=sha256(raw).hexdigest(), hex=raw.hex(), decoded=raw.decode('utf8', 'replace')))
    report = dict(schema='villa-union-contract-20261128-v3',
        source_identity='Shipped compressed UI and saved historical native code. Native capture is not verified against current running PE. No live UI execution.',
        facts=dict(pre_union_type=0, held_land_union_type=1, members_min=2, members_max=5,
            confirmation_seconds=180, phases={'none': 0, 'confirming': 1, 'formed': 2},
            confirm_result={'refresh': 0, 'declined': 1, 'timeout': 2},
            same_district_bidding=True, expansion_requires_every_member_to_confirm=True),
        local_policy=['Pending confirmations use monotonic time and actual connection leases, are cancelled on changes to team membership, and are not restored after restart.',
            'Kind1 signing currently uses the same 180-second local deadline as pre-union signing; only the pre-union duration is explicit in VillaCommTable.',
            'Established pre-union and formal membership share the atomic auction world ledger; exits and the district-close decision commit with the relationship update.',
            'A pre-union bidding anchor stores grand instance, sub instance, district, and auction round, including when members already have an active bid at signing; a later-round relationship is not settled by an earlier round.',
            'The local adjacency test uses the original land rectangles and their observed 400-unit edge gap, then requires the members’ land graph to be connected.',
            'Pre-union and formal exit letters are durable shared-ledger mail, so offline members can read them after reconnecting.',
            'A formal exit dissolves the remaining relationship if its land graph becomes disconnected. Formal ledger entries must have owned, connected land in the same full district instance.',
            'A completed land sale removes the seller from formal membership and the buyer from pre-union membership in the same transaction. Both groups receive durable exit notices with the membership change; formal notices use the persisted seller name and describe whether the remaining relationship survives.'],
        remaining=['Formal partners can enter and move existing furniture on each other’s land. Changes persist in the owner save and are delivered through each loaded scene connection’s poll, with versions, replay protection, queue capacity and journal recovery verified in temporary stores. Shared placement/recycling awaits the previously asked inventory ownership choice. Union-surface geometry and the land root EntityCreate anchor remain unresolved.',
            'No live UI clicks or rendering acceptance in this increment.'],
        resources=dict(table_path=str(table_path), comm=dict(offset=460851273, bytes=len(comm_table),
            sha256=sha256(comm_table).hexdigest(), source=comm_table.decode('utf8')), descriptions=rules),
        panels=[panel('Data/UI/HomeCowork.swf', 33318877, (7, 8, 9, 10, 14, 18, 19, 20, 27, 32, 33, 34)),
                panel('Data/UI/HomeCoworkContract.swf', 526605521, (11, 12, 22, 23, 35, 37, 38, 39, 40, 41, 42))],
        native=[window(va, size) for va, size in (
            (0x3BA1A30, 0x90), (0x3BA1D00, 0x180), (0x391E500, 0x84),
            (0x3BA2E10, 0x5C0), (0x3BA33D0, 0x4D0), (0x3BA38A0, 0x4A0),
            (0x3BA3D40, 0x550), (0x3BA4320, 0x630), (0x3BA4950, 0x570),
            (0x3BAE4EF, 0x3F0), (0x3BAF576, 0x7D),
            (0x1D521E3, 0xA0), (0x2C43340, 0x60), (0x2C433A0, 0x120),
            (0x2C434C0, 0xE0), (0x2C435A0, 0x230), (0x2C437D0, 0x20),
            (0x2C43AF0, 0xA0), (0x2C43BE0, 0x170),
            (0x3577170, 0x41C), (0x3577590, 0x931), (0x3577ED0, 0x292),
            (0x3578170, 0x2B5), (0x35784C0, 0x30), (0x35784F0, 0x54),
            (0x3578980, 0x2F6), (0x3575380, 0x170),
            (0x3575680, 0x464), (0x2C43DD0, 0x1A0))])
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    for item in report['panels']:
        print(item['member'], item['packed_sha256'])
        for method in item['methods']:
            print('METHOD', method['id'], method['identity']['traits'])
            for row in method['instructions']:
                if any(key in row for key in ('pushbyte', 'pushshort', 'pushtrue', 'pushfalse', 'pushstring', 'callprop', 'end_time', 'confirm', 'timeLeft', '1000')):
                    print(row)

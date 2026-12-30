"""区分别业水池网格资源与尚未确证的普通土地底板。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from capstone.x86 import X86_OP_MEM, X86_REG_RIP
from static import current_listen_static as native
from static.mall.decode_common_reward_ptt_20261112 import path_hash

ROOT = Path(__file__).resolve().parents[4]
OUTPUT = Path(__file__).with_name('villa_water_grid_contract_20261128.json')


if __name__ == '__main__':
    member = 'Data/Script/Logic/GamePlay/Villa/MergeConfig.lua'
    archive = ROOT / 'SFC/Common.sfc'
    with archive.open('rb') as stream:
        header = stream.read(24)
        index = stream.read(struct.unpack_from('<I', header, 8)[0] * 12)
        offset = dict(struct.iter_unpack('<QI', index))[path_hash(member)]
        stream.seek(offset)
        packed = stream.read(struct.unpack('<I', stream.read(4))[0])
    raw = zstd.decompress(packed)
    source = raw.decode('utf8')
    assert 'WaterTypeId = 1' in source and 'WaterBottomTypeId = 1054' in source
    functions = []
    for start, end in ((0x140A300, 0x140A48B), (0x2E1B590, 0x2E1B6BA),
                       (0x2E30130, 0x2E3026F), (0x2E2EB50, 0x2E2EF2E),
                       (0x2E2F7E0, 0x2E2FF12), (0x2E30A40, 0x2E30C59),
                       (0x2E30C60, 0x2E31026)):
        code = native.rd(start, end - start)
        assert len(code) == end - start
        instructions = []
        for ins in native.MD.disasm(code, start):
            strings = []
            for op in ins.operands:
                if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                    target = ins.address + ins.size + op.mem.disp
                    value = native.string(target)
                    if value:
                        strings.append(dict(va=hex(target), text=value))
            instructions.append(dict(va=hex(ins.address), bytes=ins.bytes.hex(),
                                     asm=ins.mnemonic + ' ' + ins.op_str, strings=strings))
        assert sum(len(bytes.fromhex(ins['bytes'])) for ins in instructions) == len(code)
        functions.append(dict(start=hex(start), end=hex(end), sha256=sha256(code).hexdigest(),
                              instructions=instructions))
    constants = {hex(va): struct.unpack('<f', native.rd(va, 4))[0]
                 for va in (0x582FD18, 0x582FCB4, 0x582E698)}
    assert list(constants.values()) == [400.0, 200.0, 0.5]
    report = dict(schema='villa-water-grid-contract-v1', as_of='2026-11-28',
        source_identity='Original compressed Lua plus historical saved native code; no live-byte equivalence or UI execution claimed.',
        lua=dict(archive=str(archive), member=member, path_hash=hex(path_hash(member)),
                 index_sha256=sha256(index).hexdigest(), entry_offset=offset,
                 compressed_sha256=sha256(packed).hexdigest(), decoded_sha256=sha256(raw).hexdigest(),
                 source=source),
        functions=functions, constants=constants,
        observed=[
            'Original MergeConfig.lua sets WaterTypeId=1 and WaterBottomTypeId=1054. At 0x2e2eee7 the native constructor stores WaterBottomTypeId in object+0x104.',
            '0x2e30c60 requires bitmap_bytes*8 >= 2209 and reads input bits at (x*47+y)//8, bit (x*47+y)%8; marked cells enter the water-grid renderer.',
            '0x2e2f7e0 renders a marked cell at origin + x*400*basis_u + y*400*basis_v + (200,200,0); it passes object+0x104 to 0x2e30130.',
            '0x2e30130 resolves the entity through 0x2e1b590 and calls 0x140a300, whose existing constructor is 0x1745270.',
            'This path explains a consumer of the 277-byte bitmap and a layout resource constructor; it does not establish an ordinary land-surface EntityCreate.'
        ],
        limits=[
            'Ordinary 501/509 entity RID, parent, XYZ and quaternion remain unresolved.',
            'Keep the empty-land bitmap zero. Do not fill it to create a hypothetical ordinary floor.',
            'No production packet changes or game-client run in this investigation.'
        ])
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(dict(output=str(OUTPUT), functions=len(functions),
                         lua_member=member, lua_sha256=sha256(raw).hexdigest(),
                         lua_grid_settings=[line for line in source.splitlines()
                                            if 'WaterTypeId' in line or 'WaterBottomTypeId' in line]),
                     ensure_ascii=False))

"""记录背包家具映射的原始表与历史客户端缓存路径。"""
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_catalog as catalog
from native_items import NormalItem, item_wire
from static import current_listen_static as native
from static.mall.emulate_empty_actor import CPU, OUTPUT


if __name__ == '__main__':
    functions = []
    for start, end in ((0x2747E20, 0x2747EA0), (0x27487D0, 0x2748DD8),
                       (0x2748EB0, 0x2748F67), (0x274A090, 0x274A0E0),
                       (0x274A0E0, 0x274A1B3), (0x274A1C0, 0x274A21F),
                       (0x2476340, 0x24763DD), (0x24764C0, 0x24764CF),
                       (0x392B0E0, 0x392B29C), (0x392B2A0, 0x392B451)):
        code = native.rd(start, end-start)
        instructions = [dict(va=hex(row.address), bytes=row.bytes.hex(),
                             asm=row.mnemonic+' '+row.op_str)
                        for row in native.MD.disasm(code, start)]
        assert sum(len(bytes.fromhex(row['bytes'])) for row in instructions) == len(code)
        functions.append(dict(start=hex(start), end=hex(end),
                              sha256=sha256(code).hexdigest(), instructions=instructions))
    mappings = [dict(item=int(row['iItemRewardId']), entity=tid, name=row['szName'])
                for tid, row in catalog.furniture().items() if int(row.get('iItemRewardId', 0))]
    assert len(mappings) == len({row['item'] for row in mappings}) == 23
    assert catalog.bag_furniture()[183001] == 151
    instructions = {row['va']: row['asm'] for function in functions for row in function['instructions']}
    assert instructions['0x2748841'] == 'mov edi, dword ptr [r12 + 0xc]'
    assert instructions['0x2748920'] == 'cmp dword ptr [rax], edi'
    assert instructions['0x2748c2f'] == 'mov dword ptr [rax + 0x28], ecx'
    assert instructions['0x2748a4a'] == 'mov r14d, dword ptr [r15 + 0x90]'
    assert instructions['0x2748d21'] == 'call qword ptr [rax + 0x60]'
    assert instructions['0x2476343'] == 'lea r8, [rcx + 0x78]'
    assert instructions['0x2476347'] == 'lea rax, [rdx + 0x47]'
    assert instructions['0x24764ca'] == 'movzx eax, word ptr [rcx + 0x78]'
    assert instructions['0x392b3a6'] == 'mov eax, dword ptr [rsi + 0x10]'
    assert native.string(0x57b51b8) == '[iFurniture_fs]'
    base_probes = []
    for subtype in (0, 14):
        for base_value in (-2**31, 0, 70, 90, 2**31-1):
            item = NormalItem(183001, 77, 2, 0, subtype=subtype, furniture_fs=base_value,
                villa_furniture={'fs_value': 90} if subtype == 14 else None)
            wire = item_wire(item)[39:]
            cpu = CPU(wire)
            result = cpu.run(0x392b0e0)
            assert result == (0, 28 if subtype == 14 else 24)
            assert cpu.read(OUTPUT+16, 4) == base_value & 0xffffffff
            assert cpu.read(OUTPUT+2, 1) == subtype
            if subtype == 14:
                assert cpu.read(OUTPUT+24, 4) == 90
            base_probes.append(dict(subtype=subtype, value=base_value, wire=wire.hex(), result=result,
                decoded_base=int.from_bytes(cpu.bytes(OUTPUT+16, 4), 'little', signed=True),
                decoded_extension=cpu.read(OUTPUT+24, 4) if subtype == 14 else None))
    codec = []
    for fs_value in (0, 70, 90, 255):
        item = NormalItem(183001, 77, 2, 0, subtype=14, villa_furniture={'fs_value': fs_value})
        wire = item_wire(item)[39:]
        cpu = CPU(wire)
        result = cpu.run(0x392b0e0)
        assert result == (0, len(wire))
        assert (cpu.read(OUTPUT+2, 1), cpu.read(OUTPUT+24, 4)) == (14, fs_value)
        codec.append(dict(value=fs_value, wire=wire.hex(), result=result,
                          decoded_subtype=cpu.read(OUTPUT+2, 1), decoded_fs=cpu.read(OUTPUT+24, 4)))
    output = Path(__file__).with_name('villa_bag_source_contract_20261130.json')
    report = dict(schema='villa-bag-source-contract-v1', as_of='2026-11-30',
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
                      dump=str(native.DUMP_PATH), dump_sha256=sha256(native.DUMP).hexdigest(),
                      furniture_source=str(catalog.SOURCE.with_name('villa_furniture_original_20261128.json')),
                      furniture_sha256=sha256(catalog.SOURCE.with_name('villa_furniture_original_20261128.json').read_bytes()).hexdigest()),
        mappings=mappings, functions=functions,
        normal_item_base=dict(field_name=native.string(0x57b51b8), field_printer='0x392b2a0',
            offset=16, width=4, probes=base_probes,
            estate_consumer='not established; preserved independently, never substituted for subtype14'),
        villa_furniture_extension=dict(decoder='0x392b0e0', field_printer='0x392a650',
            field_name=native.string(0x57b4b78),
            printer_code_sha256=sha256(native.rd(0x392a650, 0x39)).hexdigest(),
            probes=codec),
        observed=[
            '0x2747e20 enumerates 0x190-byte furniture table rows and passes each row to 0x27487d0.',
            '0x27487d0 reads row+0xc and matches it against the first dword of inventory item table rows; matching items populate the cache at manager+0x58.',
            'The original furniture table has 23 distinct nonzero iItemRewardId values. The implementation uses that field, including item183001 to entity151, without name matching.',
            'At 0x2748c2b..0x2748c2f the furniture row ID is written to cache node+0x28; 0x2748eb0 reads that cache payload and 0x274a090 returns its first word.',
            'GeGoodsData copies the decoded normal union at input+0x47 to this+0x78; its virtual+0x60 at 0x24764c0 returns word this+0x78 (wStack_count), and 0x2748d21 stores that count at cache node+0x34. This is not the fengshui getter.',
            'The normal union base iFurniture_fs at offset0x10 is distinct from subtype14 iFs_value at extension offset0x18. The estate consumer of the base field is not established.',
            '0x2748a4a reads inventory item+0x90 for the furniture cache. In the documented GeGoodsData normal-union copy this corresponds to extension offset0x18, whereas the base field is at object+0x88.'
        ],
        implemented=[
            'Source1 accepts container2 items with a matching iItemRewardId: base subtype0 requires fengshui0; subtype14 carries fs_value 0..255. Lifetime, use-count and other extensions remain unsupported.',
            'Subtype14 appends the signed big-endian fs_value field; offline decoding at 0x392b0e0 recovered distinct values 70 and 90.',
            'Persist each placed bag item original template and flags; placement, recycling and sale restore the original bag source atomically.',
            'Warehouse and bag sources may be mixed in one request; warehouse placement counts exclude bag-backed entities.',
            'Online Mall polling restores externally changed authoritative inventory; stale bag persistence is rejected before overwriting returned items.',
            'The independent base furniture_fs signed32 field now survives wire encoding, purchase saves, bag split/swap/sort and rewards without mixing distinct values. Nonzero base fields remain unsupported for villa placement and are rejected without consumption.'
        ],
        limits=[
            'Native code is retained historical code. Current PE and live instruction equivalence are not asserted.',
            'The subtype14 field is preserved as supplied; the client-side calculation or generation of fengshui values is not established.',
            'No client or graphical acceptance run in this report.'
        ])
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), mappings=len(mappings), functions=len(functions)), ensure_ascii=False))

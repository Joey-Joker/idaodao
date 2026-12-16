"""核对原别业界面入口、Lua调用及融合缓存初始化的顺序。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.inspect_villa_entity_create_transform_20261130 import current_vtable_evidence, function_evidence, native

HERE = Path(__file__).resolve().parents[2]
OUT = Path(__file__).with_name('villa_ui_lifecycle_contract_20261203.json')


def main():
    bindings = []
    for address, expected, handler in ((0x53306C0, 'EnterCollectorRoom', 0x22447F0),
            (0x532FF90, 'EnterVilla', 0x223EAE0), (0x532FFA0, 'LeaveVilla', 0x223EB30)):
        raw = native.PE.get_data(address-native.IB, 16)
        name, function = struct.unpack('<QQ', raw)
        label = native.string(name)
        assert (label, function) == (expected, handler), (address, label, function)
        bindings.append(dict(address=hex(address), bytes=raw.hex(), name=label,
                             wrapper=hex(function)))
    functions = [function_evidence(va) for va in (0x223EAE0, 0x223EB30, 0x22447F0,
        0x2994DE0, 0x3683E50, 0x1C2D670, 0x1A6A200, 0x36D9EB0,
        0x3683080, 0x3683B90, 0x3683BFD, 0x3684670, 0x36DE2F0, 0x36BE210, 0x3702B40)]
    # 此回调在PE异常表中分成多个连续的unwind片段，边界从已解码ret取得。
    callback_parts = [function_evidence(va) for va in (0x3702B60, 0x3702B86, 0x3702BA5,
                                                       0x3702BAC, 0x3702C08)]
    functions.extend({row['range'][0]: row for row in callback_parts}.values())
    asm = {row['address']: row['asm'] for f in functions for row in f['instructions']}
    checks = {
        '0x223eaf9': 'call 0x1c2d670',
        '0x223eb01': 'call 0x3683e50',
        '0x2244809': 'call 0x1a6a200',
        '0x2244811': 'call 0x2994de0',
        '0x3683e7a': 'cmp byte ptr [rcx + 8], 0',
        '0x3683e7e': 'jne 0x368464b',
        '0x3683e84': 'mov byte ptr [rcx + 8], 1',
        '0x3683f76': 'call 0x1ab6a10',
        '0x3683f7e': 'call 0x36d9eb0',
        '0x3683f8b': 'call 0x36de2f0',
        '0x36844c2': 'call 0x19a2350',
        '0x368459a': 'mov byte ptr [rax + 0x183], 1',
        '0x223eb51': 'call 0x3684670',
        '0x3683c2e': 'cmp edi, 0x3f7a7',
        '0x3683c4d': 'mov byte ptr [rsi + 9], al',
        '0x368469a': 'cmp byte ptr [rcx + 8], 0',
        '0x36846a4': 'mov byte ptr [rcx + 8], 0',
        '0x36be295': 'lea rdx, [rip + 0x20745e4]',
        '0x36be2a6': 'lea rax, [rip + 0x20d566b]',
        '0x36be2d1': 'call 0x1906d40',
        '0x3702c10': 'lea rax, [rip + 0x2090be9]',
        '0x3702c2b': 'call 0x3766f20',
        '0x3702b44': 'call 0x1c2d670',
        '0x3702b50': 'jmp 0x3683e50',
    }
    for address, expected in checks.items():
        assert asm[address] == expected, (address, expected, asm[address])
    archive = native.ROOT/'SFC/Common.sfc'
    terms = [b'EnterVilla', b'LeaveVilla', b'VillaEnteredCallBack',
             b'EnterCollectorRoom', b'GetVillaPanelWhiteListConfig']
    selected = []
    output_dir = HERE/'tmp/villa_ui_lifecycle_20261203'
    output_dir.mkdir(parents=True, exist_ok=True)
    with archive.open('rb') as stream:
        header = stream.read(12)
        assert header[:4] == b'SFC\x1a'
        count, = struct.unpack_from('<I', header, 8)
        index = stream.read(count*12)
        for ordinal, (key, offset) in enumerate(struct.iter_unpack('<QI', index)):
            stream.seek(offset)
            size, = struct.unpack('<I', stream.read(4))
            if not size:
                continue
            packed = stream.read(size)
            assert len(packed) == size
            raw = zstd.decompress(packed)
            matches = [term for term in terms if term in raw]
            if not matches:
                continue
            saved = output_dir/f'common_{ordinal}.lua'
            saved.write_bytes(raw)
            lines = raw.decode('utf-8-sig').splitlines()
            excerpts = []
            for no, line in enumerate(lines):
                if any(term.decode() in line for term in matches):
                    first, last = max(0, no-8), min(len(lines), no+10)
                    excerpts.append(dict(first_line=first+1, last_line=last,
                                         source='\n'.join(lines[first:last])))
            selected.append(dict(ordinal=ordinal, key=hex(key), offset=offset,
                compressed_sha256=sha256(packed).hexdigest(), decoded_sha256=sha256(raw).hexdigest(),
                saved=str(saved), terms=[term.decode() for term in matches], excerpts=excerpts))
    from static.mall.inspect_villa_level_acquisition_20261202 import blocks, resource
    from dis_gfx_abc import dis
    ui_archive = native.ROOT/'SFC/UI.sfc'
    ui_hits = []
    ui_terms = [b'EnterVilla', b'LeaveVilla', b'EnterCollectorRoom']
    with ui_archive.open('rb') as stream:
        header = stream.read(12)
        assert header[:4] == b'SFC\x1a'
        ui_count, = struct.unpack_from('<I', header, 8)
        ui_index = stream.read(ui_count*12)
        for ordinal, (key, offset) in enumerate(struct.iter_unpack('<QI', ui_index)):
            stream.seek(offset)
            size, = struct.unpack('<I', stream.read(4))
            if not size:
                continue
            packed = stream.read(size)
            assert len(packed) == size
            raw = zstd.decompress(packed)
            matches = [term for term in ui_terms if term in raw]
            if not matches:
                continue
            saved = output_dir/f'ui_{ordinal}.swf'
            saved.write_bytes(raw)
            methods = []
            for block in blocks(raw):
                data = block['parsed']
                for body in data['bodies']:
                    decoded = dis(data, body['method'])
                    if any(term.decode() in decoded for term in matches):
                        methods.append(dict(id=body['method'], traits=data['methods'][body['method']]['traits'],
                            code_sha256=sha256(bytes.fromhex(body['code'])).hexdigest(),
                            abc_offset=block['abc_offset'], instructions=decoded))
            ui_hits.append(dict(ordinal=ordinal, key=hex(key), offset=offset,
                compressed_sha256=sha256(packed).hexdigest(), decoded_sha256=sha256(raw).hexdigest(),
                saved=str(saved), terms=[term.decode() for term in matches], methods=methods))
    start_identity, start_raw = resource('UI.sfc', member='Data/UI/VillaStartPanel.swf')
    start_block, = blocks(start_raw)
    start_data = start_block['parsed']
    start_methods = [dict(id=mid, traits=start_data['methods'][mid]['traits'],
                         instructions=dis(start_data, mid)) for mid in (23, 26)]
    assert '::buttonShow' in start_methods[1]['instructions']
    assert 'EnterBuildingMode' in start_methods[1]['instructions']
    ui_task = current_vtable_evidence(0x5793918, 6)
    delayed_task = current_vtable_evidence(0x5793800, 6)
    assert ui_task['entries'][2] == '0x3702b60'
    assert delayed_task['entries'][2] == '0x3702b40'
    placement_identity, placement_raw = resource('UI.sfc', member='Data/UI/FurnitureListPanel.swf')
    placement_block, = blocks(placement_raw)
    placement_data = placement_block['parsed']
    placement_code = dis(placement_data, 122)
    assert 'PlaceFurniture' in placement_code and 'SWITCH_2_PLANE_MODEL' in placement_code
    assert all(field in placement_code for field in ('entityId', 'fengshuiValue', 'clientObjectId',
                                                     'buildingEntityType', 'brushId'))
    result = dict(schema='villa-original-ui-lifecycle-v1', as_of='2026-12-03',
        producer=dict(path=str(Path(__file__)), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            historical_map=str(native.MAP_PATH), map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        bindings=bindings, functions=functions, instruction_checks=checks,
        lua_search=dict(archive=str(archive), index_count=count, index_sha256=sha256(index).hexdigest(),
                        terms=[term.decode() for term in terms], hits=selected),
        ui_search=dict(archive=str(ui_archive), index_count=ui_count, index_sha256=sha256(ui_index).hexdigest(),
                       terms=[term.decode() for term in ui_terms], hits=ui_hits),
        actual_start_button=dict(resource=start_identity, methods=start_methods,
            handler='0x36be210', ui_task=ui_task, delayed_task=delayed_task,
            delayed_seconds=struct.unpack('<f', native.rd(0x582E434, 4))[0]),
        next_placement_boundary=dict(resource=placement_identity, method=122,
            traits=placement_data['methods'][122]['traits'], instructions=placement_code,
            ordinary_arguments=['SWITCH_2_PLANE_MODEL', 'entityId:int', 'fengshuiValue:int',
                                'clientObjectId:int', 'buildingEntityType:int'],
            brush_arguments=['SWITCH_2_BRUSH', 'entityId:int', 'fengshuiValue:int',
                             'clientObjectId:int', 'buildingEntityType:int', 'brushId:int'],
            native_binding='PlaceFurniture -> 0x3660920', runtime_preview_verified=False),
        findings=[
            '当前PE注册表将EnterVilla绑定到223EAE0；该零参数wrapper经1C2D670取得VillaMode并调用3683E50。',
            'EnterCollectorRoom走不同对象与2994DE0；虽然共享缓存入口，不能混称普通别业入口。',
            '原EnterVilla在mode+8已置位时直接退出，否则置1，调用完整缓存初始化，再建立原交互状态。',
            '原OnEnterMap延续片段以map260007设置mode+9；原LeaveVilla清除mode+8并退出交互状态。',
            'Common.sfc所查ASCII入口名仅找到VillaMainConfig回调；UI.sfc的直接EnterVilla字符串命中属于HomeSimulator。',
            '真实VillaStartPanel.OnButton在buttonShow为真时发送EnterBuildingMode；36BE210经1906D40提交5793918任务，3702B60再经3766F20提交5793800延迟任务，3702B40尾跳原EnterVilla。'],
        scope=dict(production_modified=False, game_started=False, overall_goal_complete=False),
        limitations=['历史解密指令与当前PE分别记录hash；尚无本轮运行时完整函数体等价证明。',
                    '静态入口和Lua调用不代表已操作实际界面或已完成GPU画面验收。'])
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    saved = json.loads(OUT.read_bytes())
    assert saved['producer']['sha256'] == sha256(Path(__file__).read_bytes()).hexdigest()
    print(json.dumps(dict(report=str(OUT), checks=len(checks),
        lua_hits=[dict(ordinal=r['ordinal'], saved=r['saved'], terms=r['terms']) for r in selected],
        ui_hits=[dict(ordinal=r['ordinal'], saved=r['saved'], terms=r['terms'], methods=r['methods'])
                 for r in ui_hits]),
        ensure_ascii=False))


if __name__ == '__main__':
    main()

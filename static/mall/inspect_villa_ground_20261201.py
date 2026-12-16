"""地面71C0/71C1/71C2字段、默认层和原密度读取边界。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import housing_villa_catalog as catalog
import housing_villa_ground as ground
from static.mall import emulate_empty_actor as interpreter
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import native
from static.mall.inspect_villa_grass_20261201 import original_resources
from static.mall.test_housing_placement_protocol import native_decode


def density_probe(values):
    land = 0x7300000000000001
    payload = struct.pack('>Qi', land, len(values))+b''.join(
        struct.pack('>i', 17672)+bytes((value,))+bytes(17671) for value in values)
    cpu = interpreter.CPU(payload); cpu.reg.update(rdx=0x71C2, r8=interpreter.STREAM)
    if cpu.run(0x3BB73C0) != (0, len(payload)):
        raise ValueError('original ground snapshot did not decode completely')
    frame, output = interpreter.STACK+0x60000, interpreter.OUTPUT+0x100000
    cpu.write(frame+0x6F, interpreter.OUTPUT, 8)
    cpu.reg.update(rbp=frame, rsi=output+6, r12=0)
    run_window(cpu, 0x2E141FE, {0x2E14286})
    low = list(cpu.bytes(output, 5))
    cpu.reg.update(rsi=output+6); cpu.write(cpu.get('rsp')+0x30, 0, 8)
    run_window(cpu, 0x2E143B9, {0x2E14446})
    high = list(cpu.bytes(output, 5))
    expected_low = [value & 15 for value in values]+[0]*(5-len(values))
    expected_high = [value>>4 for value in values]+[0]*(5-len(values))
    if not values:
        expected_low[0] = expected_high[0] = 15
    if (low, high) != (expected_low, expected_high):
        raise ValueError(('original ground density defaults', values, low, high))
    return dict(channel_bytes=list(values), low=low, high=high, interpreted_instructions=cpu.steps)


def slot_probe(values, initial):
    cpu = interpreter.CPU(b'')
    frame, slot, output = interpreter.STACK+0x60000, interpreter.OUTPUT+0x100000, interpreter.OUTPUT+0x101000
    source = bytes((3,4,len(values)))+bytes(values)
    for index, value in enumerate(source): cpu.write(slot+index,value,1)
    for index in range(10): cpu.write(output+index,initial,1)
    cpu.write(frame+0x77,5,4);cpu.write(frame+0x83,0,2)
    cpu.reg.update(rbp=frame,rsi=output+10,r14=slot+2,r13=0,rbx=0)
    run_window(cpu,0x2E1503D,{0x2E150C9})
    got=list(struct.unpack('<HH5B',cpu.bytes(output,9)))
    expected=list(values)+[0]*(5-len(values)) if values else list(ground.DEFAULT)
    if got != [3,4,*expected]: raise ValueError(('native ground absolute slot',values,initial,got))
    local=ground.edited([],ground.GroundLand(0,0,((3,4,tuple(values)),)))
    if local != ([] if tuple(expected)==ground.DEFAULT else [got]):
        raise ValueError(('production ground slot differs from native',values,local,got))
    return dict(values=list(values),initial_output_byte=initial,native_point=got,production_sparse_rows=local)


def sender_probe(x,y,values):
    cpu=interpreter.CPU(b'');frame=interpreter.STACK+0x60000;point=interpreter.OUTPUT+0x100000
    source=struct.pack('<HH5Bx',864+x,3168+y,*values)
    for index,value in enumerate(source):cpu.write(point+index,value,1)
    cpu.write(frame+0x4570,0,4);cpu.write(frame-0x50,0,4)
    cpu.write(cpu.get('rsp')+0x28,864,4);cpu.write(cpu.get('rsp')+0x2C,3168,4)
    cpu.reg.update(rbp=frame,r12=point,r15=0)
    run_window(cpu,0x2E147A5,{0x2E147AB})
    # 有界解释器尚无cdqe；本探针唯一土地行索引为0，显式建模该符号扩展。
    if cpu.get('eax')!=0:raise ValueError('ground sender fixture land index changed')
    cpu.put('rax',0)
    run_window(cpu,0x2E147AD,{0x2E14819})
    got=list(cpu.bytes(frame-0x4C,8))
    if got != [x,y,5,*values] or cpu.read(frame-0x50,4)!=1:
        raise ValueError(('native ground sender density copy',x,y,values,got))
    return dict(global_point=[864+x,3168+y,*values],land_grid_origin=[864,3168],native_slot=got)


def dimensions_probes():
    dimensions={(int(catalog.lands()[tid]['iLengthX']),int(catalog.lands()[tid]['iLengthY']))
                for _,_,tid in catalog.local_lands().values()}
    result=[]
    for width,height in sorted(dimensions):
        cpu=interpreter.CPU(b'');shape=interpreter.OUTPUT+0x100000;frame=interpreter.STACK+0x60000
        cpu.write(shape+8,width,4);cpu.write(shape+12,height,4);cpu.reg.update(rsi=shape,rbp=frame)
        # 显式建模解释器尚无的一操作数有符号imul；商的移位/校正仍运行原指令。
        for start,multiply,resume,stop,extent in ((0x2E13AEE,0x2E13AF3,0x2E13AF6,0x2E13B11,width),
                (0x2E13B11,0x2E13B16,0x2E13B19,0x2E13B2A,height)):
            run_window(cpu,start,{multiply})
            product=cpu.get('eax')*extent
            cpu.put('eax',product & 0xFFFFFFFF);cpu.put('edx',product>>32)
            run_window(cpu,resume,{stop})
        got=cpu.read(frame-0x61,8),cpu.read(frame-0x59,8)
        if got!=(ground.SIDE,ground.SIDE) or got[0]*got[1]//2!=ground.BITMAP_BYTES:
            raise ValueError(('native ground dimensions',width,height,got))
        result.append(dict(resource_extent=[width,height],native_grid=list(got),pixel_step=ground.STEP))
    return result


if __name__ == '__main__':
    windows = [window(a, b) for a, b in ((0x2E14500, 0x2E14A59),
        (0x1D52693, 0x1D526BB), (0x2E2AF90, 0x2E2AFB7),
        (0x3BB6190, 0x3BB6275), (0x3BB5E50, 0x3BB5FA0),
        (0x39174F0, 0x391757E), (0x3BB64C0, 0x3BB65F1),
        (0x38F5FD0, 0x38F603A), (0x3917260, 0x3917345),
        (0x3917010, 0x39170A0), (0x2E141FE, 0x2E14286), (0x2E143B9, 0x2E14446),
        (0x2E13AEE,0x2E13B2A),(0x2E147A5,0x2E14819),(0x2E1503D,0x2E150C9),(0x2E155A0,0x2E156B6))]
    asm = {r['address']: r['asm'] for w in windows for r in w['instructions']}
    checks = {
        '0x2e14978': 'mov edx, 0x71c0',
        '0x2e147c3': 'mov byte ptr [rbp + rdx*8 - 0x4a], 5',
        '0x2e148bd': 'call 0x36d7e10',
        '0x3bb6209': 'cmp eax, 0xb',
        '0x3bb5f2f': 'cmp eax, 0xc8',
        '0x391755e': 'cmp al, 5',
        '0x39172d9': 'cmp eax, 5',
        '0x3917306': 'imul rcx, rax, 0x450c',
        '0x3917075': 'cmp eax, 0x4508',
        '0x2e2afac': 'jmp 0x2e13a10',
        '0x2e14234': 'and al, 0xf',
        '0x2e143f4': 'shr al, 4',
        '0x2e14264': 'mov r9d, 0xf',
        '0x2e14275': 'cmove eax, r9d',
        '0x2e14425': 'mov r9d, 0xf',
        '0x2e14435': 'cmove eax, r9d',
        '0x2e14601': 'imul ecx, eax, 0x64',
        '0x2e14610': 'imul ecx, eax, 0x64',
        '0x2e15087': 'mov byte ptr [rdx], al',
        '0x2e150b8': 'cmove eax, r8d',
        '0x2e1565e': 'mov ebp, 0xc8',
        '0x2e1566b': 'call 0x2e14500',
        '0x2e147ab': 'cdqe',
        '0x2e13af3': 'imul dword ptr [rsi + 8]',
        '0x2e13b16': 'imul dword ptr [rsi + 0xc]',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError((address, expected, asm[address]))
    land = 0x7300000000000001; probes = []
    requests = [struct.pack('>iiQi3B5B', 1, 7, land, 1, 3, 4, 5, 5, 4, 3, 2, 1),
        struct.pack('>i', 11)+b''.join(struct.pack('>iQi', i, land+i, 200)+bytes((3,4,5,5,4,3,2,1))*200
        for i in range(11))]
    packets = [(0x71C0, p) for p in requests]
    packets += [(0x71C1, struct.pack('>ii', 0, n)+b''.join(struct.pack('>iQ', i+1, land+i) for i in range(n)))
                for n in (0, 1, 11)]
    packets += [(0x71C2, struct.pack('>Qi', land, n)+(struct.pack('>i', 17672)+bytes(17672))*n)
                for n in (0, 1, 5)]
    for mid, payload in packets:
        result = native_decode(mid, payload)
        if result != (0, len(payload)):
            raise ValueError(('native ground packet', hex(mid), result))
        probes.append(dict(mid=hex(mid), body_bytes=len(payload), body_sha256=sha256(payload).hexdigest(),result=result))
    density = [density_probe(())]+[density_probe(tuple(((i*3+1)<<4 | i+1) for i in range(count)))
                for count in range(1, 6)]
    slots=[slot_probe(tuple((value+i*3)%16 for i in range(count)),initial)
           for initial in (0,255) for count in range(6) for value in range(16)]
    senders=[sender_probe(x,y,tuple((value+i*3)%16 for i in range(5)))
             for x in (0,1,187) for y in (0,1,187) for value in range(16)]
    dimensions=dimensions_probes()
    material_resource=next(r for r in original_resources() if r['member'].endswith('TerrainMatConfig.lua'))
    if tuple(material_resource['styles'][i] for i in range(5))!=ground.MATERIALS:
        raise ValueError('production ground materials differ from original TerrainMatConfig')
    report = dict(schema='villa-ground-contract-v2', as_of='2026-12-01',
        status='native-fields-absolute-density-and-188-grid-verified-production-implemented',
        scope=dict(offline_only=True,game_started=False,production_saves_modified=False),
        identity=dict(exe=str(native.EXE_PATH),exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH),historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),resources=[material_resource],
        windows=windows,instruction_checks=checks,native_protocol_probes=probes,density_probes=density,
        native_slot_probes=slots,native_sender_probes=senders,native_dimensions_probes=dimensions,
        protocol=dict(request='0x71C0',reply='0x71C1',snapshot='0x71C2',
            request_body='land_count:i32 <=11; rows(version:i32,land:u64,slot_count:i32 <=200; slots(x:u8,y:u8,channel_count:u8 <=5,values:channel_count bytes))',
            reply_body='error:i32; land_count:i32 <=11; rows(new_version:i32,land:u64)',
            snapshot_body='land:u64; channel_count:i32 <=5; each channel has byte_count:i32 <=17672 then bitmap bytes; no style ID',
            native_sender_channels_per_slot=5,nibble_order='low then high',
            zero_channels_default=[15,0,0,0,0],bitmap_bytes=17672,grid=[188,188],pixel_step=100,
            production_sync='full 71C2 to editor and observers; original 7219 partial notify path retained as evidence'),
        observations=['地面槽逐点携带五个通道值，没有草皮增减标志；71C1每行版本在RID前，与71BD顺序相反。',
            '原读取窗口对缺失层补零；完全没有层时补第一层15、其他0，可用于原默认地面恢复。',
            '不能用五层全零替代默认层；五层全零被原指令读成五个零。',
            '原7219逐点应用直接覆盖五个通道，不依赖旧输出；零通道回默认、部分通道后补零。生产按同一绝对值保存。',
            '原发送器以100为像素步长，并从全局u16格坐标减地块网格原点；原资源18800单位经原整数除法得到188格。'],
        limitations=['仅离线解释历史指令，不等于原客户端渲染或原服务端收费证明。',
            '发送槽及逐点应用窗口使用显式fixture网格原点/输出内存；未运行上游GPU或整个渲染器。',
            '发送槽探针显式建模解释器尚不支持的cdqe：唯一fixture土地行索引0扩展为64位0，其他槽指令仍解释原字节。',
            '尺寸探针显式建模两处一操作数imul的正整数64位乘积，后续商移位和校正解释原字节；没有修改共享解释器。',
            '原服务端收费、解锁和密度合法性错误号未知；本地五种原材质免费，四位密度超15拒绝，不臆造总和约束。'],
        producer=dict(path=str(Path(__file__).resolve()),sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        source_hashes={str(Path(ground.__file__).resolve()):sha256(Path(ground.__file__).read_bytes()).hexdigest()})
    path=Path(__file__).with_name('villa_ground_contract_20261201.json')
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),encoding='utf8')
    print(json.dumps(dict(output=str(path),windows=len(windows),checks=len(checks),native_protocol_probes=len(probes),density_probes=len(density),
        slot_probes=len(slots),sender_probes=len(senders),dimensions_probes=dimensions),ensure_ascii=False))

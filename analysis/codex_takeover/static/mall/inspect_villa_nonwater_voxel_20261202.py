"""非水体素位图的原解码、处理器读取边界与三维清位原语；不运行游戏。"""
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from static.mall import emulate_empty_actor as interpreter
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence,native
import housing_villa_voxel_protocol as wire


def payload(mid, dig, land):
    if mid==0x71B6:
        return (struct.pack('>QQiiii',land,0x10000034FA031,7,260007,1,len(dig))+dig
                +struct.pack('>i',277)+bytes(277)+struct.pack('>Hfi',0,50117.375,0))
    return (struct.pack('>Qii',land,0,len(dig))+dig+struct.pack('>i',277)+bytes(277)
            +struct.pack('>Hi',0,0))


def consume(mid, dig, *, matched=True):
    land=0x7300000000000001
    owner_context,profile,manager,resource,table,rows,buckets,node,version,voxel_manager=(
        interpreter.OUTPUT+n for n in (0x100000,0x101000,0x102000,0x103000,0x105000,
            0x106000,0x107000,0x108000,0x109000,0x10A000))
    class ProbeCPU(interpreter.CPU):
        def bytes(self,address,size):
            if address==0x6EE5058 and size==8:return struct.pack('<Q',owner_context)
            if self.watching and address<self.watch_end and address+size>self.watch_start:
                self.dig_reads.append([address-interpreter.OUTPUT,size])
            return super().bytes(address,size)
    body=payload(mid,dig,land)
    cpu=ProbeCPU(body);cpu.watching=False;cpu.dig_reads=[]
    cpu.reg.update(rdx=mid,r8=interpreter.STREAM)
    result=cpu.run(0x3BB73C0)
    if result!=(0,len(body)):raise ValueError(('native voxel packet decode',mid,len(dig),result))
    count_offset,data_offset,end=(0x1C,0x20,0x1100) if mid==0x71B6 else (0xC,0x10,0x10F0)
    if cpu.read(interpreter.OUTPUT+count_offset,4)!=len(dig):raise ValueError('native dig count')
    if cpu.bytes(interpreter.OUTPUT+data_offset,len(dig))!=dig:raise ValueError('native dig bytes')
    cpu.watch_start=interpreter.OUTPUT+count_offset;cpu.watch_end=interpreter.OUTPUT+end;cpu.watching=True
    cpu.write(profile+0x18,manager,8)
    cpu.write(owner_context+0x1D70,table if matched else 0,8)
    cpu.write(manager+0x68,buckets,8);cpu.write(manager+0x70,4,4)
    cpu.write(buckets+(land%4)*8,node,8);cpu.write(node,land,8)
    # 资源表一条匹配记录；其余地块元数据沿用已有原72F6字段fixture。
    cpu.write(rows+4,260007,4);cpu.write(rows+8,1,4);cpu.write(rows+0x20,1,4)
    for i,value in enumerate((76800,297600,18800,18800)):cpu.write(rows+0x34+4*i,value,4)
    cpu.reg.update(rcx=interpreter.OUTPUT-4,rsp=interpreter.STACK+0x80000)
    cpu.write(cpu.get('rsp'),0,8)
    modeled=[]
    if mid==0x71B6:
        start=0x2E27070;finish=0x2E2720C
        boundaries={0x2E27090,0x2E270BC,0x2E270C8,0x36FC682,
                    0x2E27177,0x2E2717B,0x2E27187,0x2E271B4,0x2E271C2,finish}
    else:
        start=0x2E2A8B0;finish=0x2E2A90E
        boundaries={0x2E2A8C4,finish}
    while True:
        site=run_window(cpu,start,boundaries)
        if site==finish:break
        if site==0x2E27090:
            cpu.put('rax',profile);start=site+5;operation='current-player singleton fixture'
        elif site in (0x2E270BC,0x2E270C8):
            cpu.put('rax',rows if site==0x2E270BC else rows+0x70);start=site+5;operation='resource vector begin/end fixture'
        elif site==0x36FC682:
            q,r=divmod((cpu.get('rdx')<<64)|cpu.get('rax'),cpu.get('r10'))
            cpu.put('rax',q);cpu.put('rdx',r);start=0x36FC685;operation='unsigned RDX:RAX / R10 at generic scene-cache lookup'
        elif site in (0x2E27177,0x2E27187):
            imm=0xD2 if site==0x2E27177 else 0xC9
            value=cpu.get('xmm1');lanes=[value>>(32*i)&0xFFFFFFFF for i in range(4)]
            cpu.put('xmm1',sum(lanes[imm>>(2*i)&3]<<(32*i) for i in range(4)))
            start=site+4;operation='SHUFPS lane permutation '+hex(imm)
        elif site==0x2E2717B:
            cpu.put('xmm1',(cpu.get('xmm1')&~0xFFFFFFFF)|(cpu.get('xmm6')&0xFFFFFFFF))
            start=0x2E2717F;operation='MOVSS register low lane; preserve upper lanes'
        elif site==0x2E271B4:
            cpu.put('rax',version);start=site+5;operation='version-cache entry fixture'
        else:
            cpu.put('rax',voxel_manager);start=site+5;operation='voxel manager singleton fixture'
        modeled.append(dict(site=hex(site),operation=operation))
    stack=cpu.get('rsp')
    args=dict(land=cpu.get('rdx'),pool_bitmap_bytes=cpu.get('r9'),
        pool_bitmap_sha256=sha256(cpu.bytes(cpu.get('r8'),cpu.get('r9'))).hexdigest(),
        pool_count=cpu.read(stack+0x28,8),border_count=cpu.read(stack+0x38,8))
    if cpu.dig_reads:raise ValueError(('handler consumed dig field',mid,cpu.dig_reads))
    if args!=dict(land=land,pool_bitmap_bytes=277,pool_bitmap_sha256=sha256(bytes(277)).hexdigest(),pool_count=0,border_count=0):
        raise ValueError(('water-only renderer argument boundary',mid,args))
    cache=cpu.bytes(node,0x40) if mid==0x71B6 and matched else b''
    return dict(mid=hex(mid),dig_bytes=len(dig),dig_sha256=sha256(dig).hexdigest(),
        resource_matched=matched if mid==0x71B6 else None,decoded=result,
        handler_dig_reads=cpu.dig_reads,renderer_arguments=args,scene_cache_sha256=sha256(cache).hexdigest(),
        instructions=cpu.steps,modeled=modeled)


def clear_primitive(x,y,z):
    cpu=interpreter.CPU(b'');voxel=interpreter.OUTPUT+0x100000;bitmap=voxel+0x10000;styles=voxel+0x12000
    size=(47*47*15+7)//8
    for i in range(size):cpu.write(bitmap+i,255,1)
    cpu.write(voxel+0x30,bitmap,8);cpu.write(voxel+0x50,47,8);cpu.write(voxel+0x58,47,8)
    cpu.write(voxel+0x68,styles,8);cpu.write(voxel+0xF8,47,4);cpu.write(voxel+0xFC,47,4)
    cpu.write(styles+y*47+x,2,1)
    cpu.reg.update(rcx=voxel,rdx=x,r8=y,r9=z)
    start=0x2E30010;modeled=[];dirty=None
    while True:
        site=run_window(cpu,start,{0x2E30048,0x2E3005D,0x2E300B2,0x2E300CB})
        if site==0x2E300CB:break
        if site==0x2E30048:
            number,divisor=cpu.get('rcx'),cpu.get('edx');q,r=divmod(number,divisor)
            cpu.put('rax',q|(r<<32));start=0x2E3004E
            modeled.append(dict(site=hex(site),operation='protected division ABI quotient low32/remainder high32',number=number,divisor=divisor))
        elif site==0x2E3005D:
            cpu.put('ecx',cpu.get('ecx')&~(1<<(cpu.get('eax')&31)));start=0x2E30060
            modeled.append(dict(site=hex(site),operation='BTR ecx,eax; carry unused before TEST'))
        else:
            dirty=cpu.read(cpu.get('r8'),4);start=0x2E300B7
            modeled.append(dict(site=hex(site),operation='dirty-index insertion boundary',index=dirty))
    index=(z*47+y)*47+x;expected=bytearray(b'\xff'*size);expected[index//8]&=~(1<<(index%8))
    actual=cpu.bytes(bitmap,size);style=cpu.read(styles+y*47+x,1)
    if (actual,dirty,style)!=(expected,index,0 if z==0 else 2):raise ValueError(('3D clear primitive',x,y,z,dirty,style))
    return dict(point=[x,y,z],bit_index=index,packed_bytes=size,bitmap_sha256=sha256(actual).hexdigest(),
        dirty_index=dirty,pool_style_after=style,instructions=cpu.steps,modeled=modeled)


def cube_apply_probe(cubes, *, known_land=0x7300000000000001):
    packet=wire.sync(cubes)
    cpu=interpreter.CPU(packet[12:]);cpu.reg.update(rdx=wire.SYNC,r8=interpreter.STREAM)
    result=cpu.run(0x3BBA900)
    if result!=(0,len(packet)-12):raise ValueError(('7216 decoder',result))
    decoded=[struct.unpack('<Q5B',cpu.bytes(interpreter.OUTPUT+4+13*i,13)) for i in range(len(cubes))]
    if decoded!=list(cubes):raise ValueError(('7216 row order',decoded,cubes))
    voxel=interpreter.OUTPUT+0x100000;bitmap=voxel+0x10000;styles=voxel+0x12000
    size=(47*47*15+7)//8
    cpu.write(voxel+0x30,bitmap,8);cpu.write(voxel+0x50,47,8);cpu.write(voxel+0x58,47,8)
    cpu.write(voxel+0x68,styles,8);cpu.write(voxel+0xF8,47,4);cpu.write(voxel+0xFC,47,4)
    modeled=[];dirty=[];lookups=[]
    for index in range(len(cubes)):
        cpu.reg.update(r15=interpreter.OUTPUT,rbx=interpreter.OUTPUT+13+13*index,
                       r12=interpreter.OUTPUT+0x140000,r13=0,rsi=index)
        start=0x2E281EF
        while True:
            site=run_window(cpu,start,{0x2E281F6,0x2E2FFB8,0x2E30048,0x2E2FFD2,0x2E3005D,
                0x2E2FF68,0x2E2FFEF,0x2E300B2,0x2E28280})
            if site==0x2E28280:break
            if site==0x2E281F6:
                land=cpu.get('rdx');lookups.append(land)
                cpu.put('rax',voxel if land==known_land else 0);start=0x2E281FB
                modeled.append(dict(site=hex(site),operation='known current voxel lookup fixture',land=land))
            elif site in (0x2E2FFB8,0x2E30048):
                value,divisor=cpu.get('rcx'),cpu.get('edx');q,r=divmod(value,divisor)
                cpu.put('rax',q|(r<<32));start=site+6
                modeled.append(dict(site=hex(site),operation='protected division ABI quotient low32/remainder high32'))
            elif site in (0x2E2FFD2,0x2E3005D):
                mask=1<<(cpu.get('eax')&31)
                cpu.put('ecx',cpu.get('ecx')|mask if site==0x2E2FFD2 else cpu.get('ecx')&~mask)
                start=site+3
                modeled.append(dict(site=hex(site),operation='BTS' if site==0x2E2FFD2 else 'BTR'))
            else:
                value=cpu.read(cpu.get('r8'),4);dirty.append(value);start=site+5
                modeled.append(dict(site=hex(site),operation='dirty-index insertion boundary',index=value))
    bitmap_bytes=cpu.bytes(bitmap,size)
    active=[8*i+bit for i,value in enumerate(bitmap_bytes) if value for bit in range(8) if value&(1<<bit)]
    active_styles=[[i%47,i//47,cpu.read(styles+i,1)] for i in range(47*47) if cpu.read(styles+i,1)]
    return dict(cubes=[list(row) for row in cubes],decoder_result=list(result),voxel_bits=active,
        pool_styles=active_styles,dirty_indices=dirty,lookups=lookups,instructions=cpu.steps,modeled=modeled,
        scope='original single-row application branch and real set/clear/water primitives; TLS/outer loop and dirty-set allocation are fixtures')


def reset_probe():
    cpu=interpreter.CPU(b'');voxel=interpreter.OUTPUT+0x100000;bitmap=voxel+0x10000;size=4142
    cpu.write(voxel+0x30,bitmap,8);cpu.write(voxel+0x38,bitmap+size,8)
    for index in range(size):cpu.write(bitmap+index,255,1)
    cpu.reg.update(rcx=voxel)
    run_window(cpu,0x2E30606,{0x2E3061B})
    if any(cpu.bytes(bitmap,size)):raise ValueError('original water reset did not clear voxel bitmap')
    return dict(reset='0x2e305e0',window=['0x2e30606','0x2e3061b'],cleared_bytes=size,
        called_by_full_water_snapshot='0x2e30cad',instructions=cpu.steps)


def dirty_filter_probe(x,y,z):
    cpu=interpreter.CPU(b'');entry=interpreter.OUTPUT+0x100000
    cpu.write(entry,(z*47+y)*47+x,4)
    cpu.reg.update(r12=entry,rbp=interpreter.STACK+0x60000)
    start=0x2E2F2D1;divisions=[]
    while True:
        site=run_window(cpu,start,{0x2E2F2E0,0x2E2F2F5,0x2E2F30D,0x2E2F43D})
        if site in (0x2E2F30D,0x2E2F43D):break
        number,divisor=cpu.get('ecx'),cpu.get('edx');q,r=divmod(number,divisor)
        cpu.put('rax',q|(r<<32));divisions.append(dict(site=hex(site),number=number,divisor=divisor))
        start=site+6
    got=(cpu.get('r13d'),cpu.get('edi'),cpu.get('ebx'))
    if got!=(x,y,z) or (site==0x2E2F30D)!=(z==0):raise ValueError(('dirty z geometry filter',got,site))
    return dict(point=[x,y,z],geometry_group_branch=z==0,exit=hex(site),instructions=cpu.steps,
        modeled_divisions=divisions)


if __name__=='__main__':
    probes=[]
    for mid in (0x71B6,0x71BF):
        for matched in ((False,True) if mid==0x71B6 else (True,)):
            rows=[consume(mid,data,matched=matched) for data in (b'',b'\xff',bytes(4142),b'\xff'*4142)]
            if len({json.dumps([r['renderer_arguments'],r['scene_cache_sha256']],sort_keys=True) for r in rows})!=1:
                raise ValueError('dig-only mutation changed renderer arguments or cache')
            probes.extend(rows)
    capacities=[]
    for mid in (0x71B6,0x71BF):
        for size in (4142,4320,4321):
            body=payload(mid,bytes(size),0x7300000000000001);cpu=interpreter.CPU(body)
            cpu.reg.update(rdx=mid,r8=interpreter.STREAM);status,consumed=cpu.run(0x3BB73C0)
            if (status==0)!=(size<=4320):raise ValueError(('dig protocol capacity',mid,size,status))
            capacities.append(dict(mid=hex(mid),dig_bytes=size,status=status,consumed=consumed))
    clears=[clear_primitive(x,y,z) for x,y in ((0,0),(3,4),(46,46)) for z in (0,1,14)]
    land=0x7300000000000001
    apply_cases=[[(land,3,4,z,2,0)] for z in (0,1,14)]
    apply_cases.extend([[(land,3,4,z,2,0),(land,3,4,z,0,0)] for z in (0,1,14)])
    apply_cases.extend(([(land,3,4,0,1,2),(land,3,4,1,2,0),(land,3,4,1,0,0)],
                       [(land,3,4,0,1,2),(land,3,4,0,0,0)],
                       [(land,3,4,0,3,255)],[(land+1,3,4,0,2,0)]))
    applications=[cube_apply_probe(rows) for rows in apply_cases]
    for index,probe in enumerate(applications):
        expected=[(((0,1,14)[index]*47+4)*47+3)] if index<3 else []
        if probe['voxel_bits']!=expected:raise ValueError(('7216 primitive application',index,probe))
        if probe['pool_styles']!=([[3,4,2]] if index==6 else []):raise ValueError(('7216 water style',index,probe))
    registration=window(0x1D524DB,0x1D524EF)
    if registration['instructions'][1]['asm']!='mov edx, 0x7216':raise ValueError('voxel notification id changed')
    lea=next(native.MD.disasm(native.rd(0x1D524DB,7),0x1D524DB))
    if lea.address+lea.size+lea.operands[1].mem.disp!=0x2E28180:raise ValueError('7216 handler changed')
    reset=reset_probe()
    dirty_filters=[dirty_filter_probe(x,y,z) for x,y in ((0,0),(3,4),(46,46)) for z in (0,1,14)]
    windows=[window(a,b) for a,b in ((0x2E27070,0x2E2722A),(0x36FC660,0x36FC8A1),
        (0x2E2A8B0,0x2E2A92C),(0x2E316CC,0x2E31744),(0x2E2EAA0,0x2E2EB41),
        (0x2E30010,0x2E300CC),(0x2E2FF80,0x2E30009),(0x2E28180,0x2E28484),
        (0x2E30606,0x2E3061B),(0x36DA5D6,0x36DA5F0))]
    functions=[function_evidence(a) for a in (0x2E30890,0x2E30A40,0x2E2F1B0)]
    functions.extend(function_evidence(a) for a in (0x3BB9AE0,0x3916480,0x39167A0,0x2E305E0,0x2E2F200))
    report=dict(schema='villa-nonwater-voxel-contract-v2',as_of='2026-12-02',
        scope=dict(offline_only=True,game_started=False,production_character_saves_modified=False,
                   production_handlers_modified=False,protocol_codec_added=True),
        identity=dict(exe=str(native.EXE_PATH),exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump_sha256=sha256(native.DUMP).hexdigest(),map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        windows=windows,functions=functions,handler_differential_probes=probes,wire_capacity_probes=capacities,
        primitive_3d_clear_probes=clears,
        notification_registration=registration,notification_application_probes=applications,full_water_reset=reset,
        dirty_layer_filter_probes=dirty_filters,
        observed=['原71B6和71BF解码器可完整保留非零dig位图，最大4320字节；47x47x15原内存网格需要4142字节。',
            '对空/1字节FF/4142字节全0/全FF，在完整地块资源命中与未命中、增量三种路径的12组探针中，处理器未读取dig计数或数据，交给2e30c60的水池参数和场景缓存一致。',
            '完整71B6资源命中路径实际解释36fc660现有键查找；其传入的完整消息指针只读取RID键，没有复制dig数据。',
            '原2e30010原语按((z*47+y)*47+x)清除4142字节网格的一位；z0同时清水样式，z1/14保留平面水样式；脏索引同一三维公式。',
            '既有2e31480在internal0调用水格标记，internal2按z0调用清位，internal1/3不调用这两项修改。',
            '原7216注册到2e28180，3bba900→3bb9ae0解码最多1000条Q5B格子和1000条iQBQ边界映射。操作0清三维位/低层水，1写二维水样式，2置三维位。',
            '7216格子应用可调用2e2ff80置位；非零Z清位保留已有平面水样式。通知处理器只登记脏索引，36da060循环在36da5eb调用2e2f200更新。',
            '2e2f200解码脏索引后只在z0进入几何分组分支，z1/14直接跳过；不能把高层位可置清等同于已证明高差渲染。',
            '2e30c60在2e30cad调用2e305e0，其开头确实清空整个4142字节体素位图；因此以后每次完整水池快照都会抹掉已有非水体素位。'],
        implications=['仅让服务器保存dig位图并在71B6/71BF回送，不能据此声称原客户端会恢复非水地形。',
            '已证的非水置清位通知应使用7216在当前水池全量初始化之后重放；不能仅新增dig字段持久化或忽略后续水池同步对体素的清空。',
            '本轮只接通并验证7216编解码；现有type2/非零Z请求处理与存档尚未开放。'],
        next_evidence_needed=['接入私地/公摊状态、7216差量与水池同步后重放，并覆盖进场/查询/失权/方案事务；另继续确认非零Z消费和几何，不因能存位就开放成功回执。'],
        limitations=['仅解释列明的原历史指令；原始字节与当前PE分别留hash，不声称实时等价。',
            'singleton/资源向量/版本缓存为显式fixture；场景缓存实际执行现有键查找，未覆盖分配新键分支。',
            '原SHUFPS与寄存器MOVSS高位保留、普通无符号除法、保护除法ABI和BTR均在列明边界显式建模，不修改共享解释器。',
            '在2e30c60调用前停止参数探针，没有运行渲染器、GPU、SWF或整个游戏；有界路径未读取不能证明所有其他消息均不消费dig。'],
        protocol_codec=dict(path=str(Path(wire.__file__).resolve()),sha256=sha256(Path(wire.__file__).read_bytes()).hexdigest()),
        producer=dict(path=str(Path(__file__).resolve()),sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    out=Path(__file__).with_name('villa_nonwater_voxel_contract_20261202.json')
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(output=str(out),handler_probes=len(probes),capacity_probes=len(capacities),
        clear_probes=len(clears),notification_applications=len(applications),full_water_reset=reset,
        dirty_layer_filters=len(dirty_filters)),ensure_ascii=False))

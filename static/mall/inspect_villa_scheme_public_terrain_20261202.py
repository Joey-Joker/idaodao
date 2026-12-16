"""原方案UI私地选择、原形状公共区域及本地隐式捕获边界。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(Path(__file__).resolve().parent))
import housing_villa_catalog as catalog
from housing_villa_scheme_terrain import shared_lands
from inspect_gfx_abc import abc
from dis_gfx_abc import dis
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence,native
from static.mall.emulate_empty_actor import CPU,STREAM


if __name__=='__main__':
    reference=json.loads(Path(__file__).with_name('villa_scheme_orientation_contract_20261201.json').read_bytes())
    member=reference['members'][0]
    with Path(reference['archive']).open('rb') as stream:
        header=stream.read(24);index=stream.read(struct.unpack_from('<I',header,8)[0]*12)
        if sha256(index).hexdigest()!=reference['archive_index_sha256']:
            raise ValueError('原UI成员索引变化')
        stream.seek(member['compressed_offset']);packed=stream.read(member['compressed_bytes'])
    raw=zstd.decompress(packed)
    if (sha256(packed).hexdigest()!=member['compressed_sha256']
            or sha256(raw).hexdigest()!=member['decoded_sha256']):
        raise ValueError('原方案面板成员变化')
    block=member['abc'];data=abc(raw[block['offset']:block['offset']+block['bytes']])
    methods=[]
    for mid in (118,278,336):
        body=next(row for row in data['bodies'] if row['method']==mid)
        methods.append(dict(method=mid,names=data['methods'][mid]['traits'],
            bytecode_sha256=sha256(bytes.fromhex(body['code'])).hexdigest(),
            bytecode_hex=body['code'],instructions=dis(data,mid).splitlines()))
    ui_checks=[]
    for mid,offset,term in ((118,'009b','[3]'),(118,'00a4','[3]'),
                            (278,'0137','landId'),(278,'0191','getlocal'),
                            (336,'0027','GetSelectedSlots'),(336,'0053','lands'),
                            (336,'0088','landId'),(336,'00bc',"'SaveScheme'"),(336,'00c9','getlocal3')):
        lines=next(row for row in methods if row['method']==mid)['instructions']
        line,=[line for line in lines if line.startswith(offset+' ')]
        if term not in line:raise ValueError(('scheme UI boundary',mid,offset,line))
        ui_checks.append(dict(method=mid,offset=offset,instruction=line))
    functions=[function_evidence(address) for address in (0x3688230,0x3685200)]
    asm={row['address']:row['asm'] for fn in functions for row in fn['instructions']}
    checks={'0x3688263':'lea rcx, [rsi + 0x1ffe8]',
        '0x3688295':'call 0xa41560','0x36882aa':'mov dword ptr [rsp + 0x28], eax',
        '0x368831c':'mov edx, 0x728f','0x3685280':'call 0x36d55f0',
        '0x3685375':'cmp dword ptr [r8 + 0x2c], 0','0x368537a':'je 0x3685390',
        '0x368537c':'add r8, 0x28','0x3685462':'mov r12d, dword ptr [rbp + 0x88]',
        '0x3685e58':'mov rdi, qword ptr [rax + 0x20]','0x3685e78':'mov qword ptr [rbx], rdi'}
    for address,expected in checks.items():
        if asm[address]!=expected:raise ValueError(('scheme native boundary',address,asm[address]))
    source=catalog.SOURCE.with_name('villa_union_shapes_original_20261201.json')
    shapes=json.loads(source.read_bytes())['patterns'];closure=[]
    for shape in shapes:
        for grand in range(4):
            private=[0x7300000000000000 | grand<<32 | slot for slot in shape['slots']]
            expected=sorted(0x7300000000000000 | grand<<32 | slot for slot in shape['shared_slots'])
            actual=shared_lands(private)
            if actual!=expected:raise ValueError(('original implicit shared closure',shape,grand))
            closure.append(dict(pattern=shape['pattern_type'],grand=grand,private=private,shared=actual))
    probes=[]
    client=struct.pack('>II',0,1)+b'\0'+struct.pack('>ii',1795840000,0)
    for count in (2,5):
        lands=tuple(0x7300000000000000 | n for n in range(1,count+1))
        for mid,body in ((0x728F,struct.pack('>iii',0,0,count)+struct.pack(f'>{count}Q',*lands)+client),
                         (0x7291,struct.pack('>iQi',0,1,count)+struct.pack(f'>{count}Q',*lands)+struct.pack('>I',1)+b'\0'+struct.pack('>i',2))):
            cpu=CPU(body);cpu.reg.update(rdx=mid,r8=STREAM)
            result=cpu.run(0x3BAC610)
            if result!=(0,len(body)):raise ValueError(('private-only scheme wire',mid,count,result))
            probes.append(dict(mid=hex(mid),private_count=count,body_hex=body.hex(),result=list(result)))
    report=dict(schema='villa-scheme-public-terrain-contract-v1',as_of='2026-12-02',
        scope=dict(offline_only=True,game_started=False,production_character_saves_modified=False),
        identity=dict(exe=str(native.EXE_PATH),exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump_sha256=sha256(native.DUMP).hexdigest(),historical_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        ui=dict(archive=reference['archive'],index_sha256=sha256(index).hexdigest(),member=member['member'],
            compressed_offset=member['compressed_offset'],compressed_bytes=len(packed),compressed_sha256=sha256(packed).hexdigest(),
            decoded_sha256=sha256(raw).hexdigest(),abc_offset=block['offset'],methods=methods,checks=ui_checks),
        functions=functions,instruction_checks=checks,original_shape_source=dict(path=str(source),sha256=sha256(source.read_bytes()).hexdigest()),
        shared_closure_probes=closure,wire_probes=probes,
        observed=['原GetSelectedSlots遍历3x3选中land按钮的x/y；SaveScheme随后按所选x/y在my_union_type.lands取landId列表，Apply确认采用同样的landId映射。',
            '原52形状各有独立私地iSlotId和公摊iShareSlotId；四坊208组公摊依赖闭包逐项一致，最大5私地与6公摊共11区域。',
            '原728F发送器复制传入列表到土地数组，不据照片内容构造几何。原方案形状提取还跳过场景+0x2c为0的记录。'],
        local_policy=['本地保持既有私地请求和详情数组，保存方案时隐式冻结形状内全部公摊，包括空白状态。',
            '只冻结公摊水格/高度、草皮和地面；实时holders/版本/回执/GUID及派生包边不进入方案。',
            '旋转与跨地块中心/实测高度映射沿用本地既有规则；公摊所有者0，世界与角色档共同原子提交。'],
        limitations=['没有执行SWF、GPU、原游戏或原服务端；字节检查和原协议CPU解码不计为应用测试。',
            'UI字节和原配置支持私地选择加隐式公摊的实现方向，不证明原服数据库方案格式、持久生命周期或家具扣料规则。',
            '0x3684d40异常表区间存在不能完整解码的字节，本轮没有以截断反汇编作完整函数证据，未恢复该被调函数。'],
        producer=dict(path=str(Path(__file__).resolve()),sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    output=Path(__file__).with_name('villa_scheme_public_terrain_contract_20261202.json')
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(output=str(output),ui_methods=len(methods),ui_checks=len(ui_checks),native_checks=len(checks),
        closure_probes=len(closure),wire_probes=len(probes)),ensure_ascii=False))

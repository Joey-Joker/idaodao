"""原公摊矩形、窄网格、关联依赖与当前跨地块邻格实现的离线核对。"""
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import housing_villa_catalog as catalog
from static.mall import emulate_empty_actor as interpreter
from static.mall.decode_common_reward_ptt_20261112 import path_hash
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_entity_create_transform_20261130 import native


DIRECTIONS={1:(1,0),2:(1,1),4:(0,1),8:(-1,1),16:(-1,0),32:(-1,-1),64:(0,-1),128:(1,-1)}


class Boundary(Exception):
    pass


def resources():
    archive=Path(__file__).resolve().parents[4]/'SFC/TableBin.sfc';result={}
    with archive.open('rb') as stream:
        header=stream.read(24);raw_index=stream.read(struct.unpack_from('<I',header,8)[0]*12)
        offsets=dict(struct.iter_unpack('<QI',raw_index))
        for name in ('VillaUnionBuildTable',):
            member='Data/Table/Villa/'+name+'.xml';key=path_hash(member);offset=offsets[key]
            stream.seek(offset);packed=stream.read(struct.unpack('<I',stream.read(4))[0]);raw=zstd.decompress(packed)
            tree=ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"',b'',raw))
            field='iId'
            rows=[dict(row.attrib) for row in tree.iter() if field in row.attrib]
            result[name]=dict(archive=str(archive),member=member,index_key=hex(key),offset=offset,
                index_sha256=sha256(raw_index).hexdigest(),compressed_sha256=sha256(packed).hexdigest(),
                decoded_sha256=sha256(raw).hexdigest(),rows=rows)
    source=Path(__file__).resolve().parents[4]/'analysis/server_build/out/tablebin_decomp.bin'
    record=catalog.original()['LandResTable']
    with source.open('rb') as stream:
        stream.seek(record['offset']);raw=stream.read(record['length'])
    if sha256(raw).hexdigest()!=record['sha256']:raise ValueError('original LandResTable source range changed')
    tree=ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"',b'',raw))
    result['LandResTable']=dict(source=str(source),offset=record['offset'],length=record['length'],
        decoded_sha256=sha256(raw).hexdigest(),rows=[dict(row.attrib) for row in tree.iter() if 'iLandID' in row.attrib])
    fields=('iLandID','iSlotID','iPosX','iPosY','iLengthX','iLengthY')
    extracted={int(r['iLandID']):tuple(int(r[k]) for k in fields)+(r.get('bIsShared')=='TRUE',)
               for r in result['LandResTable']['rows']}
    current={key:tuple(int(row[k]) for k in fields)+(row.get('bIsShared')=='TRUE',) for key,row in catalog.lands().items()}
    if extracted!=current:raise ValueError('production area catalog differs from current original LandResTable')
    return result


def adjacent(source,target,direction):
    dx,dy=DIRECTIONS[direction]
    sx,sy,sw,sh=(int(source[k]) for k in ('iPosX','iPosY','iLengthX','iLengthY'))
    tx,ty,tw,th=(int(target[k]) for k in ('iPosX','iPosY','iLengthX','iLengthY'))
    return 2*tx+tw-(2*sx+sw)==dx*(sw+tw) and 2*ty+th-(2*sy+sh)==dy*(sh+th)


def native_neighbor(source,target,direction,x,y,*,registered=True):
    cpu=interpreter.CPU(b'')
    manager,source_voxel,target_voxel,world,descriptor,output=(interpreter.OUTPUT+i for i in
        (0x100000,0x101000,0x102000,0x103000,0x104000,0x105000))
    sw,sh=int(source['iLengthX'])//400,int(source['iLengthY'])//400
    tw,th=int(target['iLengthX'])//400,int(target['iLengthY'])//400
    source_rid,target_rid=0x7400000000000000|int(source['iLandID']),0x7400000000000000|int(target['iLandID'])
    cpu.write(source_voxel+0xF8,sw,4);cpu.write(source_voxel+0xFC,sh,4);cpu.write(source_voxel+0xF0,source_rid,8)
    cpu.write(target_voxel+0xF8,tw,4);cpu.write(target_voxel+0xFC,th,4)
    cpu.write(world+0x18,manager,8);cpu.write(descriptor+0x20,target_rid,8)
    stack=cpu.get('rsp');cpu.write(stack+0x28,direction,4)
    for offset,pointer in ((0x30,output),(0x38,output+8),(0x40,output+12)):cpu.write(stack+offset,pointer,8)
    cpu.reg.update(rcx=manager,rdx=source_voxel,r8=x,r9=y)
    original=interpreter.instruction;boundaries={0x2E31235,0x2E31263,0x2E312AD};lookups=[]
    def instruction(address):
        if address in boundaries:raise Boundary(address)
        return original(address)
    interpreter.instruction=instruction;start=0x2E31140
    try:
        while True:
            try:
                value,_=cpu.run(start);found=bool(value&255);break
            except Boundary as stop:
                site=stop.args[0]
                if site==0x2E31235:
                    cpu.put('rax',world);start=0x2E3123A
                elif site==0x2E31263:
                    query=cpu.get('rdx'),cpu.get('r8d');lookups.append(dict(source_rid=query[0],direction=query[1]))
                    if query!=(source_rid,direction):raise ValueError(('native neighbor query',query,source_rid,direction))
                    cpu.put('rax',descriptor if registered else 0);start=0x2E31268
                else:
                    if cpu.get('rdx')!=target_rid:raise ValueError('native target voxel lookup changed land')
                    cpu.put('rax',target_voxel);start=0x2E312B2
    finally:
        interpreter.instruction=original
    if found:
        got=cpu.read(output,8),cpu.read(output+8,4),cpu.read(output+12,4)
        dx,dy=DIRECTIONS[direction];nx,ny=x+dx,y+dy
        nx=0 if nx>=sw else tw-1 if nx<0 else nx
        ny=0 if ny>=sh else th-1 if ny<0 else ny
        if got!=(target_rid,nx,ny):raise ValueError(('native narrow-grid remap',got,target_rid,nx,ny))
    else:got=None
    if found!=registered:raise ValueError(('native registered/missing neighbor',found,registered,lookups))
    return dict(source_slot=int(source['iSlotID']),target_slot=int(target['iSlotID']),direction=direction,
        source_grid=[sw,sh],target_grid=[tw,th],point=[x,y],registered=registered,found=found,
        remapped=None if got is None else list(got[1:]),lookup_arguments=lookups,interpreted_instructions=cpu.steps)


if __name__=='__main__':
    original=resources();areas=original['LandResTable']['rows']
    shared={int(r['iSlotID']) for r in areas if r.get('bIsShared')=='TRUE'}
    links=[]
    for source in areas:
        for target in areas:
            if source is target:continue
            for direction in DIRECTIONS:
                if adjacent(source,target,direction):links.append((source,target,direction))
    probes=[]
    for source,target,direction in links:
        width,height=int(source['iLengthX'])//400,int(source['iLengthY'])//400;dx,dy=DIRECTIONS[direction]
        xs=(width-1,) if dx>0 else (0,) if dx<0 else tuple(sorted({0,width//2,width-1}))
        ys=(height-1,) if dy>0 else (0,) if dy<0 else tuple(sorted({0,height//2,height-1}))
        for x in xs:
            for y in ys:probes.append(native_neighbor(source,target,direction,x,y))
    missing=[native_neighbor(s,t,d,0 if DIRECTIONS[d][0]<=0 else int(s['iLengthX'])//400-1,
        0 if DIRECTIONS[d][1]<=0 else int(s['iLengthY'])//400-1,registered=False) for s,t,d in links[:8]]
    union_checks=[]
    for relation in original['VillaUnionBuildTable']['rows']:
        slot=int(relation['iShareBuildSlotId'])
        members=[int(value) for key,value in relation.items() if re.fullmatch('iSlotId[1-4]',key) and int(value)>0]
        linked={int(t['iSlotID']) for s,t,d in links if int(s['iSlotID'])==slot}
        if not set(members)<=linked:raise ValueError(('original shared slots not geometrically adjacent',slot,members,linked))
        union_checks.append(dict(shared_slot=slot,required_slots=members,native_geometry_neighbor_slots=sorted(linked)))
    if {r['shared_slot'] for r in union_checks}!=shared:raise ValueError('original public area relation coverage incomplete')
    required={row['shared_slot']:row['required_slots'] for row in union_checks}
    def expand(slot):
        return [slot] if slot not in required else [private for near in required[slot] for private in expand(near)]
    for row in union_checks:
        private=sorted(set(expand(row['shared_slot'])))
        if set(private)&shared or not set(private)<=set(row['native_geometry_neighbor_slots']):
            raise ValueError(('shared slot dependency does not expand to adjacent private areas',row,private))
        row['resolved_private_slots']=private
    if catalog.shared_slots()!=dict((slot,tuple(slots)) for slot,slots in required.items()):
        raise ValueError('production public slot dependencies differ from original table')
    if catalog.shared_private_slots()!={r['shared_slot']:tuple(r['resolved_private_slots']) for r in union_checks}:
        raise ValueError('production expanded public slot dependencies differ from original table')
    windows=[window(a,b) for a,b in ((0x2E31140,0x2E3134A),(0x36D74C0,0x36D7716),
        (0x2962CF0,0x2962D64),(0x2E30CC7,0x2E30D78))]
    asm={i['address']:i['asm'] for w in windows for i in w['instructions']}
    checks={'0x2e31263':'call 0x36d74c0','0x2e312ad':'call 0x2e252f0',
        '0x2e312e7':'mov r9d, dword ptr [rax + 0xf8]','0x2e31301':'mov r8d, dword ptr [r10 + 0xfc]',
        '0x2e30d2e':'imul edx, ebx, 0x2f','0x36d754a':'movd xmm8, dword ptr [rbp + 8]'}
    for address,expected in checks.items():
        if asm[address]!=expected:raise ValueError((address,expected,asm[address]))
    report=dict(schema='villa-public-neighbor-contract-v2',as_of='2026-12-02',
        scope=dict(offline_only=True,game_started=False,production_saves_modified=False,production_code_changed_by_inspector=False),
        identity=dict(exe=str(native.EXE_PATH),exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH),historical_dump_sha256=sha256(native.DUMP).hexdigest(),map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        original_resources=original,windows=windows,instruction_checks=checks,union_geometry_checks=union_checks,
        native_neighbor_probes=probes,missing_neighbor_probes=missing,
        confirmed=['32个住宅之外另有26块公摊：10块47x1、14块1x47和2块1x1水格。',
            '原36d74c0按矩形中心和双方半尺寸查找相邻已登记区域；住宅之间400单位公摊不能跳过。',
            '原2e31140跨区后按目标真实宽高映射负边到末格、正边到0；不是所有邻区都按47x47循环。',
            '原池bitmap的wire和内存槽距仍固定47；窄网格实际宽高与277字节容量是两个概念。',
            '57/58两处单格公摊的原表依赖36+39和49+52两对条带，展开后分别需要四块私地。'],
        remaining=['原服退出/转让后的公摊水体持久清理规则仍未证实；本地共同权属保留策略另见public-water修复报告。',
            '本脚本不执行游戏、界面或完整渲染器；原客户端可视验收仍由用户最后执行。'],
        limitations=['邻格探针只显式提供singleton、已登记邻地描述及其voxel对象，原2e31140坐标/方向/映射继续解释历史字节。',
            '36d74c0的矩形选择按原静态算式与原表做一致性核对，未执行整个浮点哈希遍历或证明真实服务端公摊归属。',
            '0x7400前缀RID仅是探针fixture身份，不是生产公摊RID分配方案；探针不计应用单元测试。'],
        producer=dict(path=str(Path(__file__).resolve()),sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    path=Path(__file__).with_name('villa_public_neighbors_contract_20261201.json')
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),encoding='utf8')
    print(json.dumps(dict(output=str(path),relations=len(links),union_checks=len(union_checks),native_neighbor_probes=len(probes),missing_neighbor_probes=len(missing),instruction_checks=len(checks)),ensure_ascii=False))

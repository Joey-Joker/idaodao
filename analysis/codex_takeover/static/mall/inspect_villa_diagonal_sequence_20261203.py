"""合法45度斜向墙的完整Add/Modify/Delete；复用既有控制器与明确外部边界。"""
from copy import deepcopy
from hashlib import sha256
import json
from math import cos,pi,sin
from pathlib import Path
import struct

import housing_villa_placement as placement
from static.mall import inspect_villa_wall_edit_sequence_20261203 as previous


add = previous.add
OUTPUT,STACK = previous.OUTPUT,previous.STACK
HERE = Path(__file__).resolve().parent
REPORT = HERE/'villa_diagonal_sequence_contract_20261203.json'
ROTATION = struct.unpack('<4f',struct.pack('<4f',0.,0.,sin(pi/8),cos(pi/8)))


class DiagonalSession(previous.EditSession):
    def __init__(self,*,root=add.ROOT,family=801,height=50117.375):
        self.diagonal = False
        super().__init__(root=root,family=family,height=height)
        # 原Add建立的可复用控制器先经原Delete清空；以下测试从空场景再Add。
        self.run(2,tuple(self.scene),name='setup_delete')
        self.setup_phases = deepcopy(self.phases)
        if self.scene:
            raise ValueError('controller setup did not leave an empty scene')
        self.phases = []
        self.diagonal = True
        self.input_tid = add.REAL_TIDS[family][1]
        self.add_diagonal()

    def apply(self,actions):
        if not self.diagonal:
            return super().apply(actions)
        for row in actions:
            rid,kind = row['rid'],row['kind']
            if kind==2:
                del self.scene[rid]
            elif kind in (0,1):
                self.scene[rid]=bytes.fromhex(row['bytes'])[8:0x78]
            elif kind==4:
                raw=bytearray(self.scene[rid])
                struct.pack_into('<i4f',raw,0x4C,row['template'],*row['quaternion'])
                self.scene[rid]=bytes(raw)
            else:
                raise ValueError(('unexpected diagonal action kind',kind))
        for rid,raw in self.scene.items():
            if (struct.unpack_from('<Q',raw)[0]!=rid or struct.unpack_from('<i',raw,8)[0]!=self.input_tid
                    or struct.unpack_from('<Q',raw,0x20)[0]!=self.root
                    or struct.unpack_from('<4f',raw,0x3C)!=ROTATION or raw[0x60:0x62]!=bytes((1,1))):
                raise ValueError('diagonal scene changed invariant source fields')
            x,y,z=struct.unpack_from('<3f',raw,0x2C)
            if z!=self.height:
                raise ValueError('diagonal sequence changed source Z')
            neighbors={}
            for other,info in self.scene.items():
                if other!=rid:
                    ox,oy,_=struct.unpack_from('<3f',info,0x2C)
                    neighbors[(int((ox-x)/100.),int((oy-y)/100.))]=1
            shape=add.intersection_reference(1,neighbors)
            wanted=0
            if shape in add.SHAPES:
                group,degrees=add.SHAPES[shape]
                wanted=add.VARIANTS[self.family][group]
                expected=(0.,0.,sin(degrees*pi/360),cos(degrees*pi/360))
                relative=struct.unpack_from('<4f',raw,0x50)
                actual=placement._rotation_product(ROTATION,relative)
                if any(abs(a-b)>.000003 for a,b in zip(actual,expected)):
                    raise ValueError(('diagonal relative quaternion differs',rid,actual,expected))
            actual=struct.unpack_from('<i',raw,0x4C)[0]
            if actual!=wanted:
                raise ValueError(('diagonal Lua-grid reference differs',rid,actual,wanted,shape))

    def add_diagonal(self):
        cpu=self.cpu
        inputs=[]
        for index in range(3):
            rid=add.RID+index
            raw=bytearray(0xA8)
            struct.pack_into('<Q',raw,0,rid)
            info=add.info_bytes(add.entity(rid,template=self.input_tid,parent=self.root,
                position=(1100.+100.*index,1850.+100.*index,self.height),rotation=ROTATION))
            info[0x60:0x62]=bytes((1,1))
            raw[8:0x78]=info
            previous.put_bytes(cpu,self.buffer+index*0xA8,raw)
            inputs.append(raw.hex())
        previous.put_bytes(cpu,self.vector,struct.pack('<3Q',self.buffer,self.buffer+3*0xA8,self.buffer+3*0xA8))
        fixtures=dict(self.fixtures)
        fixtures[0x2E22A0A]=self.enumerate_scene
        decoder=previous.interpreter.instruction
        start_steps,start_calls=cpu.steps,len(cpu.calls)
        start_allocations,start_frees=len(self.allocations),len(self.frees)
        entries={hex(a):0 for a in (0x2E26110,0x2E223C0,0x2E220C0,0x2E269C6)}
        def adapter(address):
            row=decoder(address)
            if hex(address) in entries:
                entries[hex(address)]+=1
            if row.mnemonic in ('call','jmp'):
                target=cpu.value(row.operands[0],row)
                if target==OUTPUT+0x192000:
                    size,alignment=cpu.get('rdx'),cpu.get('r8')
                    result=self.base_adapter(address)
                    self.allocations.append(dict(address=cpu.get('rax'),size=size,alignment=alignment))
                    return result
                if target==OUTPUT+0x192010:
                    self.frees.append(cpu.get('rdx'))
                elif target==0x40AE590:
                    self.frees.append(cpu.get('rcx'))
            return self.base_adapter(address)
        previous.interpreter.instruction=adapter
        try:
            cpu.put('rsp',STACK+0x80000)
            cpu.write(STACK+0x80000,0,8)
            cpu.reg.update(rcx=self.controller,rdx=self.vector)
            add.interpreted(cpu,0x2E26110,fixtures)
            if cpu.get('rsp')!=STACK+0x80008 or cpu.tail[-1][0]!='0x2e269c6':
                raise ValueError('diagonal Add did not reach original dispatcher epilogue')
            begin,end=(cpu.read(self.vector+x,8) for x in (0,8))
            output=[dict(rid=cpu.read(at,8),kind=cpu.read(at+0x78,4),template=cpu.read(at+0x54,4),
                quaternion=struct.unpack('<4f',cpu.bytes(at+0x58,16)),changed=bool(cpu.read(at+0xA0,1)),
                bytes=cpu.bytes(at,0xA8).hex()) for at in range(begin,end,0xA8)]
            dispatcher_steps=cpu.steps-start_steps
            if (previous.tree_rows(cpu,self.controller+0x30) or previous.tree_rows(cpu,self.controller+0x58)
                    or cpu.read(OUTPUT+0x140010,8)):
                raise ValueError('diagonal Add did not clear pools and root cache')
            cpu.put('rsp',STACK+0x80000)
            cpu.write(STACK+0x80000,0,8)
            cpu.put('rcx',self.vector)
            add.interpreted(cpu,0x2E4CAF0,fixtures)
            if cpu.get('rsp')!=STACK+0x80008:
                raise ValueError('diagonal Add caller cleanup did not return')
        finally:
            previous.interpreter.instruction=decoder
        allocated=self.allocations[start_allocations:]
        freed=self.frees[start_frees:]
        owned={a['address'] for a in allocated}
        if not allocated or (allocated[0]['size'],allocated[0]['alignment'])!=(0x98,4):
            raise ValueError('diagonal Add did not allocate original builder')
        if len(owned)!=len(allocated) or any(freed.count(a)!=1 for a in owned):
            raise ValueError('diagonal Add model allocations not freed exactly once')
        external=[a for a in freed if a not in owned]
        if any(a not in (self.buffer,OUTPUT+0x1A0000,OUTPUT+0xA1000) for a in external):
            raise ValueError(('diagonal Add released unknown fixture buffer',external))
        if [(r['rid'],r['kind']) for r in output]!=[(add.RID+i,0) for i in range(3)]:
            raise ValueError('diagonal Add changed primary identities or action kinds')
        self.apply(output)
        self.phases.append(dict(name='add_diagonal',kind=0,input_bytes=inputs,output=output,
            scene=self.scene_summary(),dispatcher_steps=dispatcher_steps,total_steps=cpu.steps-start_steps,
            entries=entries,calls=cpu.calls[start_calls:],allocations=allocated,frees=freed,
            external_fixture_frees=external))


def probe(scenario='shift_cycle',*,root=add.ROOT,family=801,height=50117.375):
    session=DiagonalSession(root=root,family=family,height=height)
    for index,(kind,ids,move_x) in enumerate(previous.SCENARIOS[scenario],1):
        session.run(kind,tuple(add.RID+i for i in ids),move_x=move_x,name=f'{scenario}_{index}')
    if session.scene:
        raise ValueError('diagonal sequence left unrecycled entities')
    return dict(scenario=scenario,root=root,family=family,input_tid=session.input_tid,height=height,
        rotation=ROTATION,same_cpu_and_controller=True,setup_phases=session.setup_phases,
        phases=session.phases,final_scene=[])


def main():
    decoder,rows,adapter=previous.interpreter.instruction,previous.world.ROWS,add.interpreted
    parent_path=HERE/'villa_diagonal_eligibility_contract_20261203.json'
    parent=json.loads(parent_path.read_bytes())
    paths={str(Path(__file__).resolve()),str(parent_path),str(Path(previous.__file__).resolve()),
           str(Path(placement.__file__).resolve()),*(s['path'] for s in parent['sources'])}
    before={p:sha256(Path(p).read_bytes()).hexdigest() for p in sorted(paths)}
    for source in parent['sources']:
        if before[source['path']]!=source['sha256']:
            raise ValueError(('parent source drift',source['path']))
    cases=[probe(scenario,family=family,height=height) for family in add.REAL_TIDS
           for height in (50117.375,1000000.) for scenario in previous.SCENARIOS]
    restored=(previous.interpreter.instruction is decoder and previous.world.ROWS is rows
              and add.interpreted is adapter)
    if not restored:
        raise ValueError('diagonal sequence leaked shared adapters')
    after={p:sha256(Path(p).read_bytes()).hexdigest() for p in sorted(paths)}
    if before!=after:
        raise ValueError('diagonal sequence sources changed during execution')
    report=dict(schema='villa-diagonal-sequence-contract-v1',as_of='2026-12-03',goal_status='active',
        sources=[dict(path=p,sha256=h) for p,h in after.items()],sources_stable=True,
        cases=cases,case_count=len(cases),dispatcher_count=sum(len(c['phases']) for c in cases),
        setup_dispatcher_count=sum(len(c['setup_phases']) for c in cases),adapters_restored=restored,
        observations=['45度原姿态、第二真实墙模板、对角网格；从空场景完整Add后连续Modify/Delete。',
                      '比较source_rotation乘原输出relative_quaternion后的有效融合姿态，不将相对姿态当世界姿态。'],
        boundaries=['历史原指令解释执行；同根plane2、单位根姿态、grid step2、资源/Lua/场景/物理边界仍为fixture。',
                    '先复用已验证的轴向Add/Delete建立空控制器，再完整执行实际测试的45度斜向Add/Modify/Delete；准备分派单列。',
                    '原allocator按既有模型继续分配，逐步检查模型所有权与析构；不是真实堆内存检测。',
                    '高Z仅为fixture下数据保持，跨版本CRT绑定条件不变；不是实时鼠标/网络/Flash/GPU验收。'],
        scope=dict(production_changed=False,game_started=False,production_role_saves_modified=False))
    REPORT.write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+chr(10)).encode('utf-8'))
    if json.loads(REPORT.read_bytes())!=json.loads(json.dumps(report)):
        raise ValueError('diagonal sequence report readback differs')
    print(json.dumps(dict(path=str(REPORT),cases=len(cases),dispatchers=report['dispatcher_count'],
        setup_dispatchers=report['setup_dispatcher_count'],adapters_restored=restored),ensure_ascii=False))


if __name__=='__main__':
    main()

"""自身时装圆柱条件：固定6原行/原代码静态事实，不访问进程。"""
from pathlib import Path
import hashlib,json,struct,sys

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static')]
import current_listen_static as s
from literal_skill_books import CAPTURE,material

EXPECTED={20200709:('300','0','0.4','0'),20200714:('300','0','0.4','0'),
    20162407:('350','1506','0.4','0'),20182872:('240','500','0.2','0'),
    20200902:('150','500','0.2','0'),20200914:('150','500','0.2','0')}


def main():
    sources={}
    for path in [Path(__file__),Path(s.__file__),CAPTURE,HERE/'pendant_spatial_native_20261111.txt',
        HERE/'pendant_spatial_native_20261111.asm.txt']:
        raw=path.read_bytes();sources[str(path)]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    rows=[]
    for sid,params in EXPECTED.items():
        row=material()['rows'][sid];f=row['functions']['SelectPositionFunc'];frames=f['frames']
        assert row['selection']['method']==5 and row['selection']['identity']==4
        assert len(frames)==1
        frame=frames[0];conds=frame['conditions'];ops=frame['operations']
        assert [v['operation_name']for v in conds]==['CheckBoundingCylinder','Not']
        assert [(a['flag'],a['value'])for a in conds[0]['arguments']]==[(0,v)for v in params]
        assert not conds[1]['arguments']
        assert len(ops)==1 and ops[0]['operation_name']=='BlockEvent'
        assert [(a['flag'],a['value'])for a in ops[0]['arguments']]==[(1,'All')]
        rows.append(dict(id=sid,raw_hex=row['raw_hex'],raw_sha256=row['raw_sha256'],selection=row['selection'],
            expression=f,parameters=params,required_predicates=['CheckBoundingCylinder']))
    ranges=[('SM_SELF reflected enum5',0x49ecb52,0x27),('SelectPosition original context initializer',0x1b1e1f0,0x12b),
        ('SelectPosition with explicit caller vector',0x1a7e430,0x86),('CheckBoundingCylinder complete',0x1b24350,0x764),
        ('Constant positive Z vector',0x101a560,0x74),('Physics shape query backend',0x1b250f0,0x1c1),
        ('Positive-height terrain segment checks',0x1b252c0,0x33a),('Height receiver dereference',0x1812650,0xb0),
        ('Segment receiver dereferences',0x1811f00,0x130),('Physical pivot selector',0x1a8e7d0,0x25),
        ('Physics pivot getter',0x182d240,0x10)]
    guards=[];asm=[]
    for name,va,size in ranges:
        raw=s.rd(va,size);guards.append(dict(name=name,va=hex(va),size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),raw_hex=raw.hex()))
        asm.append('\n'+name+' '+hex(va))
        asm.extend(f'{i.address:08x} {i.bytes.hex():28} {i.mnemonic:8} {i.op_str}'for i in s.MD.disasm(raw,va))
    assert s.rd(0x1b1e24c,6).hex()=='c70301000000'
    assert struct.unpack('<f',s.rd(0x582e8bc,4))[0]==1.
    result=dict(schema='self-fashion-original-cylinder-contract-v1',method='Existing fixed captured rows plus historical supplied native code; no process/RPM/native invocation or production changes',
        sources=sources,original_identity=dict(exe_sha256='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063',historical_text_sha256='f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'),rows=rows,guards=guards,
        abi=dict(callback='0x1b24350',return_type='uint8/AL',arguments=['eventCtx pointer/RCX','original condition cell pointer/RDX'],
            kind=1,scratch_size=0x48,skill_pointer_offset=8,xyz_float32_offsets=[0x28,0x2c,0x30],
            original_initializer='1B1E1F0 resolves per-actor370C2F0 row, otherwise World+190/49E7220 FullSkill definition; stores that result inctx+8 at1B1E28E, copies caller R8 XYZ at1B1E292..2A3 and uses definition+120.',
            query_skill_null='ctx+8=null skips only explicit selector-param writes; callback still parses actual args and performs its complete terrain predicate.',
            explicit_writes='1B244B8..1B2450C: parameters7/8/9=trunc(radius),trunc(height),trunc(offset), via1A80670(current main player, definitionID, parameter, value). Slope is not among these three writes.'),
        direction=dict(actor_heading_consumed=False,proof='101A560 initializes and returns static(0,0,1);1B247B0 calls it and1B247C1/D2/DD flips signs to(0,0,-1). No player-facing or context heading input is read by CheckBoundingCylinder.'),
        parameters=dict(order=['radius','height','slope','offset'],units='radius/height/offset use native physical XYZ units; slope is a dimensionless ratio, not degrees or percent',
            height_zero='provider flag0 uses the complete original grid+circle slope predicate; provider flag1 uses the original shape backend.',
            height_positive='provider flag0 additionally performs original1B252C0 vertical segment tests ->1811E60. h1506/500 cannot be replaced by one height sample. Provider flag1 passes the original span/shape parameters to1B250F0.'),
        anchor=dict(recommended='For this fixed SM_SELF family use the actual owned player physical_position, float32, without ground-projection or wire-Z scaling; bind the exact source point to the pending query and the final Store authorization.',
            established='The callback itself never selects its point; original1B1E1F0 copies its caller R8 XYZ. Existing1A8E7D0->182D240 physical pivot chain and matching terrain sample identify current own physical coordinates.',
            remaining='Not every original SM_SELF selector caller was exhausted; the inspected initializer does not itself imply every caller passes the source player. Do not claim a full selector-server reconstruction.'),
        resource_guards=dict(common='Module/build/callback ABI; current scoped actor/scene/map; world and skill manager; requested fixed skillID/selection; original expression vtable556FBF8; exact1-frame2-condition/BlockEventAll graph; actual four flag0 literal args; snapshots stable before/after.',
            cylinder_only='No IsSummonPosLegally call, NPC-table readiness or entity-list predicate is required by these six original graphs. Do not invent summon_ok=true: it is not applicable.',
            flag0='Snapshot provider67EF350, flag+225, alt67EF348; actual terrain receiver=alt?*[alt+38]:*[provider+98]. Readable/current receiver and relevant fields/vtable must be established before native calls.1B254B3 dereferences receiver vtable and1812650 dereferences receiver+10 without a null guard.',
            flag1='Snapshot nonnull *67EF578, its scene vector+68/+70 and first scene.1B25128 dereferences this global before any null test; empty scene vector/first null returns false natively, but a missing source should be rejected as unknown by the bridge.',
            inflight='Retain scope/sender/deadline/requestID and exact skillID/float32 point echo. A source/definition/context change discards the observation. For self anchors additionally retain position generation/current physical point; actor movement cannot reuse a successful test of the old point.'),
        result_contract=dict(self_known=dict(known=True,cylinder_ok='bool, exact native AL',summon_ok=None),
            self_unknown=dict(known=False,cylinder_ok=None,summon_ok=None,reason='nonempty bounded reason'),
            panda='Keep existing independent cylinder_ok and summon_ok booleans; require both only where the actual original two-condition graph requires both.'),
        limits=['Native false remains knownfalse and blocks the original SelectPosition frame. A missing/stale source is unknown and cannot grant a cast.',
            'skill=null does not erase original InvalidSlope/InvalidHeight notifications, allocator activity or possible engine caches. It only skips the observed explicit selection-parameter writes.',
            'This evidence does not verify new live self callbacks or client animations. Existing Panda runtime evidence is separate and does not certify these six branches.',
            'Generic skill NeedsStatus/PreCast/Logic, gender behavior override, real Entry cancel lifecycle and Store transactions remain necessary beyond the spatial query.'])
    base=HERE/'self_cylinder_native_contract_20261112'
    base.with_suffix('.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    base.with_suffix('.asm.txt').write_text('\n'.join(asm),encoding='utf8')
    base.with_suffix('.txt').write_text('''自身时装圆柱条件原契约

固定6技能的原SelectPosition均为一帧CheckBoundingCylinder(4个flag0字面参数),Not→BlockEvent(All)，没有IsSummonPosLegally。
20200709/20200714：(300,0,0.4,0)；20162407：(350,1506,0.4,0)；20182872：(240,500,0.2,0)；20200902/20200914：(150,500,0.2,0)。
原selection method5在49ECB52/59注册为SM_SELF。必须借各自真实原cell，不沿用Panda的半径600或两帧结构。

原SelectPosition初始化1B1E1F0：kind1，+8为370C2F0/49E7220返回的FullSkill行，+28/2C/30复制调用方R8浮点XYZ，表达式来自该定义+120。
直接回调1B24350的ABI仍是uint8(eventCtx*,conditionCell*)。查询scratch0x48可令kind1、skill=null。
skill=null跳过7/8/9参数写入，值分别为trunc(radius/height/offset)，不会跳过坡度/高度检查；不能把cell或args地址当skill指针。
原方向不是角色朝向：101A560固定返回(0,0,1)，回调按位取负形成负Z扫掠。没有朝向参数需要补进scratch。

自身动作桥采用实际当前玩家physical_position、float32，不以wire_z/普通height结果覆盖；查询与最终Store授权必须绑定同一位置事实，移动后重查或拒绝。
原初始化器只复制调用者XYZ；本调查没有穷尽所有SM_SELF客户端caller，不把上述位置来源说成完整原服务器选择器恢复。

原flag0的height>0分支必须保留1B252C0→1811E60全竖向检查，不能只看脚下高度。
flag0 receiver=*(67EF348)?*(*67EF348+38):*(*67EF350+98)，调用前后应有非空、可读、稳定的真实receiver链。
flag1的1B25128直接解引用*67EF578，然后检查其+68/+70当前物理场景；全局缺失不能发起原生调用。有效原空场景与缺少资源事实应明确区分。
仅圆柱技能不应再要求NPC表/实体vector就绪，也不应发IsSummonPosLegally。knowntrue时cylinder_ok是原bool，summon_ok=null；unknown时均null附reason。
保留请求ID、原技能/参数/图结构、sender/actor/scene/map、时限与前后资源快照。原false严格阻止，未知不得放行。

原失败提示、分配器和引擎缓存仍可能发生；skill=null不是“完全无副作用”。本项只读静态，未做新RPM、原生调用、进程写入、客户端启停或生产修改。
''',encoding='utf8')
    print(json.dumps(dict(path=str(base.with_suffix('.json')),sha256=hashlib.sha256(base.with_suffix('.json').read_bytes()).hexdigest(),skills=list(EXPECTED)),ensure_ascii=False))


if __name__=='__main__':main()

"""Bounded supplied-code/table evidence; no process or native execution."""
from pathlib import Path
import hashlib,json,re,struct,sys,xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[2]
sys.path.insert(0,str(CORE/'static'))
import current_listen_static as s


def sha(raw):return hashlib.sha256(raw).hexdigest()


def main():
    sources={}
    def read(path):
        raw=path.read_bytes();sources[str(path)]=dict(bytes=len(raw),sha256=sha(raw));return raw
    def xml(path):
        raw=read(path)
        return ET.fromstring(re.sub(rb'\s+\[XlsProp\]="[^"]*"',b'',raw))
    groups=json.loads(read(CORE/'static/npc/NpcFuncEventGroupTable.json'))
    conditions=json.loads(read(CORE/'static/npc/NpcFuncCondTable.json'))
    condition=next(x for x in conditions['rows']if x['id']==949)
    group=next(x for x in groups['rows']if x['id']==745)
    assert condition['attributes']['iType']=='81'and condition['arrays']['data']==[0]*4
    plane_rows={}
    for path in sorted((CORE/'static/dungeons').glob('Data.Table.Plane.PlaneTable*.xml')):
        for node in xml(path).iter():
            if 'dwPlaneId'in node.attrib:
                plane_rows.setdefault(int(node.get('dwPlaneId')),[]).append(dict(path=str(path),attributes=dict(node.attrib)))
    events=[int(e['arrays']['param'][0]['v'])for row in groups['rows']
        for e in row['arrays']['astEvent']if e['attributes']['iType']=='3']
    assert len(events)==385 and len(set(events))==375 and all(v in plane_rows for v in events)
    target=plane_rows[700256]
    assert all(r['attributes']['dwMapId']=='240170'for r in target)
    transfers=[dict(n.attrib)for n in xml(CORE/'static/dungeons/Data.Table.TransferTable_91935823.xml').iter()
        if n.get('MapId')=='240170']
    assert transfers==[dict(TransferId='2154',TransferIdName='TRANSFER_ID_2154',MapId='240170',RegionId='0',PosX='14768',PosY='17604',Description='芦苇荡位面')]
    owner=HERE/'npc_owner_lord_relations_20261112.json';read(owner)
    read(HERE/'white_egret_dependency_facts_20261112.json')
    sources[str(s.EXE_PATH)]=dict(sha256='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063',identity='existing original source identity; not rehashed by this builder')
    sources[str(s.DUMP_PATH)]=dict(sha256='f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061',identity='existing historical source identity; retained bytes below')
    read(Path(__file__));read(Path(s.__file__))
    ranges=[('condition registration',0x245c903,0x2f),('condition dispatch',0x245cef0,0xe6),
        ('IsSummon predicate',0x245ee70,0x95),('u64 vector begin',0x77e8d0,0xe),('u64 vector end',0x77ed80,0xf),('function50 registration',0x2460cb7,0x30),
        ('function executor dispatch',0x2462cb0,0xa0),('SendReq wrapper',0x2460880,0x20),
        ('SendReq and conditional type3 raid warning',0x2469620,0x173),
        ('1519 consumer',0x2570e90,0xd7),('type50 success client events',0x2570ba0,0x2f0)]
    guards=[];assembly=[]
    for name,va,size in ranges:
        raw=s.rd(va,size);guards.append(dict(name=name,va=hex(va),bytes=len(raw),sha256=sha(raw),raw_hex=raw.hex()))
        assembly.append('\n'+name+' '+hex(va))
        for i in s.MD.disasm(raw,va):
            notes=[]
            for op in i.operands:
                if op.type==s.X86_OP_MEM and op.mem.base==s.X86_REG_RIP:
                    at=i.address+i.size+op.mem.disp;notes.append(hex(at)+' '+str(s.string(at)or''))
            assembly.append(f'{i.address:08x} {i.bytes.hex():28} {i.mnemonic:8} {i.op_str:44} '+ '; '.join(notes))
    vt=0x55d9000;col=struct.unpack('<Q',s.rd(vt-8,8))[0];td=s.IB+struct.unpack('<I',s.rd(col+12,4))[0]
    assert s.string(td+16)=='.?AVAxNPCFuncIsSummon@@'
    assert struct.unpack('<Q',s.rd(vt+8,8))[0]==0x245ee70
    for name,va,size in [('IsSummon vtable',vt-8,24),('IsSummon RTTI COL',col,24),('IsSummon RTTI name',td,48)]:
        raw=s.rd(va,size);guards.append(dict(name=name,va=hex(va),bytes=len(raw),sha256=sha(raw),raw_hex=raw.hex()))
    result=dict(schema='white-egret-original-interaction-semantics-v1',method='Read-only existing XML and historical original native code; no native execution, RPM, process writes, client restart or production modification',
        sources=sources,condition=condition,event_group=group,guards=guards,
        predicate=dict(type=81,registration='245c91d: key0x51 / vtable55d9000',rtti='AxNPCFuncIsSummon',callback='245ee70',
            parameter_consumption='Does not read the four condition parameters or the passed condition ID',
            algorithm='World=*[6ee5058]; context=*[World+24d0]; null context returns false. selectedRID=*[context+98]. Search u64 entries in mainPlayer(World+130)+0c38; return entry found.',
            lord_relation='Existing 1A5CC50/58D stLord_info proof appends child RID into the same lordActor+0C38 vector. owner_info is a separate domain.'),
        execution=dict(function_type=50,registered_executor='AxNPCFuncSendReqExe / vtable54d5e10 / execute2460880 ->2469620',
            request='246975e sends151A using NPC RID+function ID and ext_param_len0; no plane ID is sent as an extra parameter on this ordinary route.',
            acknowledgement='2570e90 accepts error0 or special-7778051, resolves function; type50 calls2570ba0.',
            client_events='2570ba0 loops5 event entries and acts only on type41/EventSetLoadingImage; group745/type3 is skipped. This is not a recovered server plane-enter executor.',
            conditional_preflight='246968a..2469725 optionally scans type3 param0 in manager7166658+4f30 and compares an associated value to6ee5060+6bc only when +344!=0 and +6b8==4. This branch may display STR_DROP_AUCTION_RAID_ID_NOT_MATCH_WARNING; it is not a universal portal condition.'),
        event_parameter_domain=dict(type=3,param0='Original PlaneID: structural cross-table evidence, not a recovered server enum label',events=len(events),unique_param0=len(set(events)),matching_plane_ids=len(events),unmatched=[]),
        original_plane_rows=target,independent_transfer_rows=transfers,
        established=['Condition81 requires the current interaction RID in the local player summoned-child list. All-zero data are unused by this specific original predicate, not a generic unconditional rule.',
            '700256 is original PlaneID; targetMap240170 / normalMap10036 / fenceRegion700256 / FRIEND / invite1 / maxPlayer40 / enterCheck0 are literal original table fields.',
            'Function selection is151A;1519 success processes limited client events and cannot itself implement server transfer.'],
        unknown=['Original server event-type3 executor and exact build/reuse/ownership/invite/capacity/lifecycle checks have not been recovered.',
            'No direct link from event745 to Transfer2154 or its XY has been proved. Transfer2154 independently targets the same map, but original portal landing selection is unknown.',
            'dwEnterCheckIndex0 does not remove IsSummon or general scene entry requirements; DestroyTime60 has not been assigned a unit or deletion trigger here.',
            'This evidence does not prove original friend-plane invitation behavior, a full room/group protocol, original server authority or live client acceptance.'])
    base=HERE/'white_egret_interaction_semantics_20261112'
    base.with_suffix('.asm.txt').write_text('\n'.join(assembly),encoding='utf8')
    base.with_suffix('.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    base.with_suffix('.txt').write_text('''召白鹭原交互语义

条件81：245c91d把0x51注册到vtable55d9000，原RTTI为AxNPCFuncIsSummon，判断函数245ee70。
它不读取条件的4个data参数，也不使用传入条件ID。World=*6ee5058，交互上下文=World+24D0；空上下文返回false。
它取上下文+98的RID，在主玩家World+130的+0C38 u64向量内查找，命中才true；77e8d0/77ed80分别返回向量begin/end。
此前1A5CC50/58D stLord_info证据已证明同一+0C38由lord_rid登记子实体。此条件不是零参无条件，也不使用owner_info类型8。

功能50：2460cca注册AxNPCFuncSendReqExe/vtable54d5e10；2460880跳2469620，246975e发送151A。
普通请求只包含NPC RID、功能ID与ext_param_len0，不在extra参数中另传位面ID。
1519消费者2570e90允许error0或原特殊值-7778051，按原功能type50调用2570ba0。
2570ba0遍历5个事件项，只对type41执行EventSetLoadingImage；本组745/type3被跳过，没有由该回应分支产生的后续进入C2S。
246968a..2469725还有受当前+344/+6B8状态控制的type3警告检查，可能显示STR_DROP_AUCTION_RAID_ID_NOT_MATCH_WARNING，不能扩成无条件通用门禁。

事件参数域：现存原NpcFuncEventGroupTable全部385条type3事件、375个唯一param0，全部精确命中原PlaneTable.dwPlaneId，零不匹配。
700256精确行：原PlaneID700256→地图240170，普通地图10036，围栏区域700256，E_PLANETYPE_FRIEND，最多40人，允许邀请1，EnterCheckIndex0。
原行同时有DestroyTime60、bLoginDoNotEnterNew/NoEnterPlane TRUE；本调查不为DestroyTime猜单位或触发时刻。
独立原Transfer2154也指向地图240170、XY(14768,17604)；尚未证明事件745实际消费此Transfer或使用其XY。

边界：已恢复原条件、151A/1519链及原PlaneID参数域；没有恢复原服务端type3执行函数、创建/复用/房间归属/邀请与容量实现。
EnterCheckIndex0不取消IsSummon或通用进入限制。1519成功不能代替服务端真实场景事务；独立Transfer也不能冒称原入口落点。
此处是现存文件及历史原代码静态证据，没有新RPM、原生调用、进程写入、客户端启停、生产修改或实际客户端验收。
''',encoding='utf8')
    print(json.dumps(dict(path=str(base.with_suffix('.json')),sha256=sha(base.with_suffix('.json').read_bytes()),events=385,unique_plane_ids=375,condition_callback='0x245ee70'),ensure_ascii=False))


if __name__=='__main__':main()

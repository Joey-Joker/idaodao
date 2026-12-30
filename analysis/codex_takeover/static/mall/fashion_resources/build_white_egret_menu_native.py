"""召白鹭静态根与CE5补充项的有界原代码证据；不读取进程。"""
from pathlib import Path
import hashlib,json,struct,sys

HERE=Path(__file__).resolve().parent
CORE=HERE.parents[2]
sys.path.insert(0,str(CORE/'static'))
import current_listen_static as s


def main():
    sources={}
    for path in [Path(__file__),Path(s.__file__),HERE/'white_egret_interaction_semantics_20261112.json',
        *sorted(HERE.glob('white_egret_NpcFunc*20186031*.original.xml'))]:
        raw=path.read_bytes();sources[str(path)]=hashlib.sha256(raw).hexdigest()
    assert sources[str(HERE/'white_egret_interaction_semantics_20261112.json')]=='958d09c819b543e22891ee4bb3dda4a638aca0461b26d7164b8f97f2d588b5fe'
    ranges=[('CE5 fields to original dialog context',0x1d1bdb4,0x7e),
        ('NPC template getter',0x2666f40,0x26),('Menu invocation',0x246cd77,0xa3),
        ('Static menu roots and supplemental menu loops',0x2468530,0x9c9),
        ('Original static roots getter',0x2469de0,0xb8),('Leaf predicate',0x245a3d0,0x123),
        ('Original leaf execute',0x245a500,0xb1),('Original common leaf init',0x2459cf0,0x62)]
    guards=[];asm=[]
    for name,va,size in ranges:
        raw=s.rd(va,size);guards.append(dict(name=name,va=hex(va),size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),raw_hex=raw.hex()))
        asm.append('\n'+name+' '+hex(va))
        asm.extend(f'{i.address:08x} {i.bytes.hex():28} {i.mnemonic:8} {i.op_str}'for i in s.MD.disasm(raw,va))
    assert struct.unpack('<Q',s.rd(0x55d9478+0x10,8))[0]==0x245a3d0
    result=dict(schema='white-egret-original-ce5-menu-contract-v1',sources=sources,guards=guards,
        original_source_identity=dict(exe_sha256='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063',historical_text_sha256='f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'),
        facts=['CE5 consumer1D1BDB4 stores native response fields, then1D1BE22..2D invokes246CBE0 with response NPC RID.',
            '246CD92 calls2666F40: target RID -> NPC actor+118 template ID.246CDF9 obtains the CE5 supplemental function vector at dialog state+20.',
            '246CE15 invokes2468530(context,templateID,NpcRID,supplementalVector,otherOutput).246856D stores NpcRID in context+98 before evaluating predicates.',
            '2468592 calls2469DE0 to obtain original static roots.24685C6..E7 resolves each node and tests virtual10. Ordinary leaf vtable55D9478+10 is245A3D0, whose positive conditions invoke the original condition manager.',
            'Original Entry20186031 and Config20186031 contain root2018603100; tree firstLevelTrue and condition949/type81. With valid player lord relation the original IsSummon predicate succeeds.',
            '24689F3 begins a second independent loop over supplementalVector.2468A20..41 resolves and tests the node again;2468A87 skips only function type3, not this type50. No comparison/deduplication against first-loop root IDs occurs.',
            'Therefore sending2018603100 again as a CE5 supplement adds a duplicate visible menu entry. Send successful CE5 with functions=() for this original fixed NPC; the static root remains available.',
            'Original leaf245A500 calls2459CF0 then tests function row+94 eventGroup. The nonzero745 branch at245A53A skips pre-execution panel hiding and continues to the executor at245A58F. No universal CDC-success requirement or CF0-before151A requirement was established.'],
        recommendation='For this fixed portal, CE5 functions=(); accept exact owned current portal151A after original source/scene/range/permission checks without adding a CDC talking-state prerequisite.',
        limits=['Static supplied original code and fixed original XML only. No actual UI capture, native invocation, RPM, process writes, client restart or production modification.',
            'This does not change every NPC CE5 response; eligibility and supplemental content of unrelated NPCs remain outside this finding.',
            'The extra talking-state prerequisite is unproved by the inspected original sender. No claim that every possible native caller has been exhaustively traced.'])
    base=HERE/'white_egret_menu_native_20261112'
    base.with_suffix('.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    base.with_suffix('.asm.txt').write_text('\n'.join(asm),encoding='utf8')
    base.with_suffix('.txt').write_text('召白鹭原CE5菜单契约\n\n原静态根2018603100由2468530第一轮构建，条件81在lord子实体关系成立时通过。\n第二轮独立处理CE5补充向量，不按ID去重，本叶type50也不会被type3专用跳过分支排除。\n因此本固定入口CE5应发空functions，保留原静态根；重复发FUNCTION会出现重复菜单。\n\n246856D在条件执行前写入当前NPC RID到上下文+98，进一步闭合IsSummon的交互目标来源。\n原sender没有CDC成功状态校验；本叶非零eventGroup745也跳过发起前隐藏面板。未证明原所有触发必经CDC或CF0固定顺序。\n本项只读静态，不改其他NPC、不调用原生、不做RPM或客户端操作。\n',encoding='utf8')
    print(json.dumps(dict(path=str(base.with_suffix('.json')),sha256=hashlib.sha256(base.with_suffix('.json').read_bytes()).hexdigest()),ensure_ascii=False))


if __name__=='__main__':main()

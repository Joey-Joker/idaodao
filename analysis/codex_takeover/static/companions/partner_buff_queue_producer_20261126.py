"""只读已保存原生字节，追行为Buff待处理队列的直接生产者。"""
import argparse
import json
from pathlib import Path
import struct
import sys

sys.dont_write_bytecode = True
import partner_buff_persist_consumer_20261126 as prior

HERE = Path(__file__).resolve().parent
STEM = HERE / 'partner_buff_queue_producer_20261126'
source = prior.source
FUNCTIONS = {
    0x1a13410: 'Man基类构造：主/次基类vptr及实例计数器、队列初始化',
    0x1a33540: '次基类VT+1D0：遍历行为+E0条目并调用直接队列生产者',
    0x1a337b0: '完整对象：从类型2行为节点生成Buff，写删除/添加队列',
    0x1a33e80: '次基类VT+1D8：先删除，后取Persist并添加，最后清空两队列',
    0x744910: '通用C记录vector追加；删除队列生产者实际写入helper',
    0x1a980e0: '通用B0记录vector追加；自身不决定装备/行为来源',
    0x4a02890: '按输入byte类型在聚合节点索引中取指针列表；不是装备表getter',
    0x3716220: '有非空行为节点时：预处理、VT+1D0、VT+1D8顺序调用',
    0x3713520: 'ManPuppet/ManPlayer次基类VT+260：Local behavior入口',
    0x3712b60: '原日志Begin/End rebuild behaviors by replace及相邻两次虚调用',
    0x37171c0: 'normal preprocessor，传所持完整对象+20到3716220',
    0x37173a0: 'chant preprocessor，传所持完整对象+20到3716220',
    0x3719900: '批次对象/行为集合，先全体VT+1D0，再全体VT+1D8；不据此命名为收包',
    0x2ca6d00: '追加helper反例：目标是输入对象+C18，不是本次待添加队列',
    0x2f8e840: '追加helper反例：组件+3B8有效记录集合',
    0x2f8f340: '追加helper反例：组件+3A0当前记录；复用原五片CHAININFO',
    0x2f8d4e0: '外来9B记录对账，区别于本地行为队列生产者',
    0x1d3a3a0: '同+3378反例：输入大记录写入按key树节点；不沿其UI后继扩张',
    0x29cdc40: '同偏移反例的helper：树左右子链及key比较，返回节点+24',
}


def line(body, va):
    return next(s for s in body['instructions'] if int(s.split()[0], 16) == va)


def require(condition, label):
    assert condition, label


def build(native):
    old_json = HERE / 'partner_buff_persist_consumer_20261126.json'
    old = json.loads(old_json.read_text(encoding='utf8'))
    watched = [Path(v['path']) for v in old['preserved_deliverables']]
    watched += [HERE / ('partner_buff_persist_consumer_20261126' + s)
                for s in ('.py', '.json', '.txt', '.log')]
    before = [source.stamp_file(p) for p in watched]
    bodies = {}
    for va, purpose in FUNCTIONS.items():
        body = native.function(va)
        body['purpose'] = purpose
        body['unwind_evidence'] = []
        for fragment in body['fragments']:
            entry = native.runtime_entry(int(fragment['va'],16))
            root, chain = native.chain_root(entry)
            at = native.ib + entry[2]
            header = native.rd(at,4)
            flags = header[0] >> 3
            size = 4 + 2*((header[2]+1)&~1)
            size += 12 if flags&4 else 4 if flags&3 else 0
            body['unwind_evidence'].append(dict(
                entry=[hex(v) for v in entry], flags=flags,
                root=[hex(v) for v in root],chain=[[hex(v) for v in e] for e in chain],
                raw=prior.data_span(native,'原UNWIND_INFO含CHAININFO或handler尾',at,size)))
        bodies[va] = body
    vtables = [prior.vtable_evidence(native, vt, [0x1d0, 0x1d8, 0x260])
               for vt in (0x54ae7b8, 0x54af540, 0x54b17f8)]
    refs = prior.references(native, {v: hex(v) for v in
        (0x1a337b0, 0x1a33540, 0x1a33e80, 0x1a980e0, 0x3716220)}, rip=False)
    checks = []

    def check(label, condition):
        require(condition, label)
        checks.append(dict(check=label, passed=True))

    check('三种原RTTI次基类偏移20，三个相邻运行槽有一致原指针', all(
        v['complete_object_offset'] == 0x20 and
        [s['target'] for s in v['slots']] == ['0x1a33540', '0x1a33e80', '0x3713520']
        for v in vtables))
    check('构造函数确实安装Man主/次基类vptr',
        0x1a13445+7+struct.unpack('<i',native.rd(0x1a13448,4))[0] == 0x54b1110 and
        0x1a1344f+7+struct.unpack('<i',native.rd(0x1a13452,4))[0] == 0x54b17f8 and
        'mov qword ptr [rdi + 0x20], rax' in line(bodies[0x1a13410],0x1a13456))
    for at, token in ((0x1a13a5d,'mov dword ptr [rdi + 0x3358], ebx'),
                      (0x1a13a63,'mov qword ptr [rdi + 0x3360], rbx'),
                      (0x1a13a78,'mov qword ptr [rdi + 0x3378], rbx')):
        check('构造字段 '+hex(at),token in line(bodies[0x1a13410],at))
    check('VT+1D0明确把次基类this减20再调用生产者',
        'lea rcx, [r15 - 0x20]' in line(bodies[0x1a33540],0x1a335da) and
        'call 0x1a337b0' in line(bodies[0x1a33540],0x1a335e4))
    check('行为来源：+E0条目stride18，条目+10作为R8输入', all(
        any(t in s for s in bodies[0x1a33540]['instructions']) for t in
        ('mov r9, qword ptr [rdi + 0xe0]', 'mov r8, qword ptr [r9 + rcx*8 + 0x10]',
         'lea rcx, [rax + rax*2]')))
    check('原日志直接限定behavior buff，非按中文描述命名',
        {s['text'] for s in bodies[0x1a33540]['rip_strings']} == {
        "Buff: Begin preprocess player %llu's behavior buff",
        "Buff: End preprocess player %llu's behavior buff"})
    check('类型2在原节点聚合索引中过滤，不等于装备表类型',
        'mov edx, 2' in line(bodies[0x1a337b0],0x1a33808) and
        'call 0x4a02890' in line(bodies[0x1a337b0],0x1a33810) and
        'movzx eax, byte ptr [rax]' in line(bodies[0x4a02890],0x4a0290c))
    check('BuffID来自节点+14，实例号来自完整对象dword+3358',
        'mov eax, dword ptr [r13 + 0x14]' in line(bodies[0x1a337b0],0x1a338a1) and
        'mov dword ptr [rbp - 0x70], eax' in line(bodies[0x1a337b0],0x1a338a5) and
        'inc dword ptr [rdi + 0x3358]' in line(bodies[0x1a337b0],0x1a338a8))
    check('删除生产者写完整对象+3360，按C记录追加',
        'lea rbx, [rdi + 0x3360]' in line(bodies[0x1a337b0],0x1a33b8d) and
        'call 0x744910' in line(bodies[0x1a337b0],0x1a33cb6) and
        'add rdi, 0xc' in line(bodies[0x1a337b0],0x1a33cbe))
    check('删除helper快慢两分支均复制8+4字节并推进end加C',
        'lea rax, [rdi + 0xc]' in line(bodies[0x744910],0x744929) and
        'movsd qword ptr [rdi], xmm0' in line(bodies[0x744910],0x744935) and
        'mov dword ptr [rdi + 8], eax' in line(bodies[0x744910],0x74493c) and
        'lea rdi, [rcx + 0xc]' in line(bodies[0x744910],0x7449f2) and
        'mov qword ptr [rbx + 8], rdi' in line(bodies[0x744910],0x744a28))
    check('添加生产者把栈上本次记录追加到完整对象+3378',
        'lea rcx, [rdi + 0x3378]' in line(bodies[0x1a337b0],0x1a33cd5) and
        'lea rdx, [rbp - 0x70]' in line(bodies[0x1a337b0],0x1a33cdc) and
        'call 0x1a980e0' in line(bodies[0x1a337b0],0x1a33ce0))
    check('添加helper快慢两路径均为B0记录vector，不是Buff语义决定者',
        'lea rax, [rbx + 0xb0]' in line(bodies[0x1a980e0],0x1a980f8) and
        'imul rdx, rax, 0xb0' in line(bodies[0x1a980e0],0x1a981d0) and
        'mov qword ptr [rsi + 8], rbx' in line(bodies[0x1a980e0],0x1a982bd))
    check('有实际预处理到提交的相邻运行调用，顺序1D0然后1D8',
        'call qword ptr [rax + 0x1d0]' in line(bodies[0x3716220],0x3716281) and
        'call qword ptr [rax + 0x1d8]' in line(bodies[0x3716220],0x371628d))
    check('Local behavior原入口属于同类次基类，直接接到上述顺序',
        any(s['text'].startswith('Local behavior: player') for s in bodies[0x3713520]['rip_strings']) and
        'call 0x3716220' in line(bodies[0x3713520],0x3713a2f))
    check('normal和chant原调用明确以完整对象+20为RCX',
        'add rcx, 0x20' in line(bodies[0x37171c0],0x3717310) and
        'call 0x3716220' in line(bodies[0x37171c0],0x3717314) and
        'add rcx, 0x20' in line(bodies[0x37173a0],0x37174fd) and
        'call 0x3716220' in line(bodies[0x37173a0],0x3717504))
    check('replace及批处理也有相同槽顺序，不据此指定装备/网络事件',
        'call qword ptr [rax + 0x1d0]' in line(bodies[0x3712b60],0x3712cb4) and
        'call qword ptr [rax + 0x1d8]' in line(bodies[0x3712b60],0x3712cc0) and
        'call qword ptr [rax + 0x1d0]' in line(bodies[0x3719900],0x371a123) and
        'call qword ptr [rax + 0x1d8]' in line(bodies[0x3719900],0x371a14d))
    check('队列消费顺序删除、Persist表达式、附加记录', all(
        t in line(bodies[0x1a33e80],a) for a,t in (
        (0x1a33f19,'call 0x2f8dc00'),(0x1a33f8d,'mov r14, qword ptr [rax + 0x28]'),
        (0x1a34030,'call 0x1b1e320'),(0x1a3403e,'call 0x2f8f340'))))
    check('外来9B对账体未经过此队列生产者或Persist执行器',
        'add rdi, 0x9b' in line(bodies[0x2f8d4e0],0x2f8d94f) and
        not any(t in s for s in bodies[0x2f8d4e0]['instructions'] for t in
        ('call 0x1a337b0','call 0x1a33e80','call 0x1b1e320','call 0x1a980e0')))
    helper_refs = [r for r in refs if r['target']=='0x1a980e0' and r['aligned']]
    check('保存代码中四处B0追加helper直接调用均列出，只有一处是目标队列',
        {r['va'] for r in helper_refs} == {'0x1a33ce0','0x2ca6d6f','0x2f8e8b1','0x2f8f446'})
    check('同3378反例使用树结构而非B0待添加vector',
        'call 0x29cdc40' in line(bodies[0x1d3a3a0],0x1d3a481) and
        'mov rdi, qword ptr [rdi + 8]' in line(bodies[0x29cdc40],0x29cdc86) and
        'mov rdi, qword ptr [rdi]' in line(bodies[0x29cdc40],0x29cdc8c) and
        'lea rax, [rbx + 0x24]' in line(bodies[0x29cdc40],0x29cdcac))
    core = (0x1a33540,0x1a337b0,0x1a33e80,0x3716220,0x3713520,0x37171c0,0x37173a0)
    check('已查生产者和直接运行顺序没有accessory getter调用',
        not any('call 0x4814500' in s for va in core for s in bodies[va]['instructions']))
    fragments = [f for b in bodies.values() for f in b['fragments']]
    check('全部原字节逐片回读且SHA相同，完整CHAININFO归属保留', all(
        native.rd(int(f['va'],16), f['bytes']).hex()==f['raw_hex'] and
        source.sha(bytes.fromhex(f['raw_hex']))==f['sha256'] for f in fragments))
    check('每个函数全部片段原UNWIND_INFO均回读且合并到同一root', all(
        len({tuple(e['root']) for e in b['unwind_evidence']})==1 and all(
            source.sha(native.rd(int(e['raw']['va'],16),e['raw']['bytes']))==e['raw']['sha256']
            for e in b['unwind_evidence']) for b in bodies.values()))
    # 实际拒绝错误基址/单片边界，而不是将新的断言数量当作功能恢复。
    a,b = native.owner(0x1a33540)
    first = native.span('错误模型：只使用首pdata片段',a,b)
    rejected = [
        source.reject('错误单片边界遗漏真正生产者调用', lambda: require(
            any('call 0x1a337b0' in s for s in first['instructions']), 'first pdata entry lacks 1A335E4')),
        source.reject('把完整对象+3358当qword队列', lambda: require(
            'qword ptr [rdi + 0x3358]' in line(bodies[0x1a337b0],0x1a338a8), 'actual INC is dword counter')),
        source.reject('同helper意味着同队列', lambda: require(
            '0x3378' in line(bodies[0x2ca6d00],0x2ca6d68), 'actual destination is +C18')),
        source.reject('同偏移3378意味着同vector', lambda: require(
            'call 0x1a980e0' in line(bodies[0x1d3a3a0],0x1d3a481), 'actual helper is tree lookup 29CDC40')),
    ]
    check('修正边界后包含先前遗漏的减20及生产者调用',
        len(bodies[0x1a33540]['fragments'])==5 and
        any('call 0x1a337b0' in s for s in bodies[0x1a33540]['instructions']))
    after = [source.stamp_file(p) for p in watched]
    check('19份旧交付前后SHA不变',before==after)
    report = dict(
        schema='partner-buff-queue-producer-20261126-v1',
        method='REA原字节证据要求；复用修正CHAININFO的只读mmap取证器；无目标运行。',
        native_functions={hex(k):v for k,v in bodies.items()},vtables=vtables,references=refs,
        producer=dict(function='0x1a337b0..0x1a33e7d',
            origin='VT+1D0的1A33540遍历行为+E0..E8，stride18，条目+10指针传R8；this先减20。',
            node_filter='1A33810->4A02890，EDX=2；原聚合节点byte种类筛选。只在该来源链称类型2为Buff节点。',
            buff_id='1A338A1取节点+14；1A338A5写本次记录+0。',
            instance='1A338A8递增完整对象+3358的dword；1A338B4写记录+0C。',
            remove='按现有记录/Buff原行Group等筛选；1A33B8D完整对象+3360，1A33CB6逐C字节追加删除标识。',
            add='1A33CD5完整对象+3378，1A33CE0->1A980E0追加B0字节本次记录。',
            accessory_c50_connected=False, equip_or_unequip_event_proven=False),
        aliases=dict(complete_this='M',secondary_this='S=M+20（RTTI及实际调用减20双证）',
            complete_counter='M+3358，dword',remove_vector='S+3340=M+3360，C字节记录',
            add_vector='S+3358=M+3378，B0字节记录'),
        timing=[dict(entry='ManPuppet/ManPlayer次基类VT+260 ->3713520',
                     nearest='3713A2F->3716220；Local behavior原日志且原vtable带RTTI'),
                dict(entry='37171C0 normal /37173A0 chant预处理',
                     nearest='3717314/3717504，RCX=[预处理对象+8]+20'),
                dict(entry='3716220..37162CB',
                     order='行为+E0条目至少有一个+10非空 ->3715E90 ->VT+1D0@3716281 ->VT+1D8@371628D ->后继行为处理'),
                dict(entry='3712B60..3712DF2',
                     order='rebuild behaviors by replace ->VT+1D0@3712CB4 ->VT+1D8@3712CC0'),
                dict(entry='3719900..371A1E6',
                     order='批次列表先全部VT+1D0@371A123，再全部VT+1D8@371A14D；未证明此入口是收包注册')],
        received_record_distinction=dict(
            source='2F8D4E0..2F8DA08；本次回读并区别于行为生产者',
            incoming='EDX=count，R8=外来9B记录；按BuffID/实例对账后直接2F8DC00/2F8F340',
            not_proven='不能由已收记录倒推原服务端accessory+c50装卸事件；本阶段没有抓包或真实收包观测。',
            local='本次生产者自己从行为节点+14取ID并生成实例号，来源不同于外来记录数组。'),
        negative_cases=[
            'M+3358是dword实例计数器；不能照抄S+3358作为qword队列。',
            '1A980E0是共享vector模板：另三处目标为+C18/+3B8/+3A0，不是M+3378。',
            '1D3A46F虽然也取+3378，1D3A481调用29CDC40按key树节点；不是本Buff vector，未扩张其UI后继。',
            '同槽+1D8不建立类型关系：1BA75C4与2F5DDAD使用各自入参对象的虚表，未拿到Man次基类来源，不纳入已证调用边。',
            '原构造函数中的M+C50是单个byte初始化，不是accessory表行+C50数组。'],
        remaining=[dict(
            missing='装备/关卡原事件到accessory+c50 Buff数组，再到目标及实例装卸的边',
            boundary='本次已到类型明确的本地行为生产者1A337B0，直接输入是行为条目节点，而非accessory行。',
            smallest_evidence='需一条保留的原运行调用：accessory行+c50取BuffID，并传入同目标/实例的AddBuff/RemoveBuff；或同源原服务端装备消费者完整所属函数。',
            next='若另有原服务端/保留调用片段，只定点核其row+c50读取和目标/实例参数。此行为队列边已收敛；不再沿UI、反射注册、同槽无类型调用扩张。',
            byte_gap='本次关键生产者/运行调用体均有完整原字节，缺的是来源关系，不是可指认VA范围的缺失字节。'),
            dict(missing='Buff26623186属性回调注册、原属性写入/撤销与生命周期',
                 boundary='本任务补齐队列的行为来源和提交时点，未改变上阶段ModifyProperty回调映射及属性撤销缺口。')],
        scope=dict(
            reference_scan='仅保存代码E8/E9到五个指定入口；逐命中从pdata片段核指令边界；不宣称覆盖所有间接调用。',
            queue_scan='探索阶段只按3340/3348/3358/3360/3368/3378/3380位移和1D8槽作候选筛选；本交付只保留有来源的直接生产者边及反例，未全仓关键词搜索。',
            excluded='未重查七处4814500；未追UI/同名反射注册、bPlay_type、Singer续段。',
            no_execution='没有启动游戏/客户端/正式服务/GM/Ghidra；不改环境，不操作他人进程或真实存档。',
            writes='仅本前缀.py/.json/.txt/.log；没有写生产/既有测试/共享记录。'),
        source_identity=dict(native_map=source.stamp_file(source.DUMP.with_suffix('.map.json')),
            dump=dict(path=str(source.DUMP),bytes=source.DUMP.stat().st_size),
            pe=dict(path=str(source.EXE),bytes=source.EXE.stat().st_size),
            identity_scope='每个使用片段含原VA、carrier绝对路径、offset、raw及SHA256；未复制或哈希整份dump/PE。'),
        validation=dict(checks=checks,rejected_counterexamples=rejected,
            incorrect_boundary=dict(va=first['va'],end=first['end']),
            corrected_boundary=dict(va=bodies[0x1a33540]['va'],end=bodies[0x1a33540]['end'],
                fragments=len(bodies[0x1a33540]['fragments'])),
            fragments=len(fragments),max_native_read_bytes=native.max_read_bytes,
            memory=source.memory_usage(),production_tests_run=False),
        preserved_deliverables=before,retained_deliverables_unchanged=before==after)
    text_report = render(report)
    STEM.with_suffix('.txt').write_text(text_report,encoding='utf8')
    lines = [
        '伙伴Buff队列生产者原字节取证；本阶段无生产改动。',
        '已证：VT+260 Local behavior ->3716220 ->VT+1D0生成队列 ->VT+1D8执行/提交。',
        '直接生产者1A337B0；删除M+3360，添加M+3378；S=M+20。',
        '没有连接accessory+c50；外来9B记录与本地行为生产者分开记录。',
        f'完整函数{len(bodies)}个，原片段{len(fragments)}个；阳性检查{len(checks)}项。',
        '先失败/反例：'+json.dumps(rejected,ensure_ascii=False),
        '边界修正：'+json.dumps(report['validation']['corrected_boundary']),
        f'旧交付{len(before)}份前后SHA相同。',
        f'最大单次原生读取{native.max_read_bytes}字节；'+json.dumps(report['validation']['memory']),
        '未运行生产测试；主会话285项目录回归不计入本阶段。',
    ]
    STEM.with_suffix('.log').write_text(chr(10).join(lines)+chr(10),encoding='utf8')
    report['artifacts']=[source.stamp_file(p) for p in
        (Path(__file__),STEM.with_suffix('.txt'),STEM.with_suffix('.log'))]
    STEM.with_suffix('.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),encoding='utf8')
    print(*lines,sep=chr(10))
    print('JSON',STEM.with_suffix('.json'))


def render(r):
    v = r['validation']
    return chr(10).join([
        '伙伴Buff待处理队列直接生产者取证（2026-11-26）','',
        '结论：补齐了有ManPuppet/ManPlayer类型来源的行为Buff生产者和实际虚调用时点。',
        '已证VT+260本地行为入口 ->3716220 ->VT+1D0生产 ->VT+1D8执行Persist/提交。',
        '这条来源是行为聚合节点；没有连接accessory+c50。按授权在此收敛，不恢复猜测装备效果。','',
        '一、直接写入者及对象基址',
        'ManPuppet次基类VT54AE7B8、ManPlayer次基类VT54AF540，原RTTI偏移都为20。',
        '两者+1D0=1A33540、+1D8=1A33E80、+260=3713520；Man基类VT54B17F8同三个槽。',
        '完整对象记M，次基类记S=M+20。1A335DA明确lea RCX,[S-20]后1A335E4调用1A337B0。',
        'Man构造1A13410..1A14B5C设置主VT54B1110及M+20的次VT54B17F8，并初始化：',
        'M+3358是dword实例号；M+3360删除vector；M+3378添加vector。',
        '因此S+3340=M+3360（删除），S+3358=M+3378（添加）；不能把M+3358当指针。','',
        '1A33540..1A337B0原日志明确Begin/End preprocess player behavior buff。',
        'RDX指行为对象；从其+E0..E8取stride18条目，条目+10作为R8指针，XMM3为累计时间。',
        '1A337B0..1A33E7D先在1A33810调用4A02890（EDX=2）筛聚合节点。',
        '4A02890..4A02999读聚合对象+20索引、比较索引byte种类、取+8节点指针数组；不是装备表getter。',
        '在这条来源内可证类型2节点用于生成Buff：1A338A1取节点+14为BuffID，写记录+0。',
        '1A338A8递增M+3358，1A338B4写记录+0C实例号；没有拿动作ID或参数相等反推语义。',
        '删除：按既有Buff记录与原行Group/相关字段筛选替换；1A33B8D取M+3360，',
        '1A33CB6逐C字节调用744910追加删除标识，随后1A33CD5取M+3378，',
        '744910..744A46的容量内及扩容分支均复制8+4字节、end加C；其原三片函数已保留。',
        '1A33CDC把本次栈记录传RDX，1A33CE0调用1A980E0追加B0记录。',
        '1A980E0..1A982D5的有容量/扩容分支均复制B0并更新vector.end，不决定触发来源。','',
        '二、有类型来源的虚调用时点',
        '3713520..3713A7B是上述两个次基类VT+260原入口，含Local behavior原日志；',
        '3713A2F直接调用3716220，RCX保持该次基类this、RDX为本次行为。',
        '3716220..37162CB检查行为+E0条目至少有一个+10非空，之后3716273预处理，',
        '3716281 call VT+1D0，然后371628D call VT+1D8，随后进入后继行为处理路径。',
        'normal预处理37171C0..3717398的3717314，chant预处理37173A0..37176EC的3717504，',
        '都以RCX=[预处理对象+8]+20调用同一3716220；原日志分别明确normal/chant。',
        'replace：3712B60..3712DF2有Begin/End rebuild behaviors by replace原日志，',
        '3712CB4先VT+1D0，3712CC0后VT+1D8。',
        '批次：3719900..371A1E6先循环371A123 VT+1D0，再循环371A14D VT+1D8。',
        '本阶段没有核定这个批次入口的网络注册，不把它命名成已收包/装备广播。',
        '1A33E80先1A33F19删除，再1A33F8D读row+28、1A34030执行、1A3403E添加，最后清空两队列。',
        '故已证时点是本地行为预处理/替换中的生成后提交；不是已证的换装或关卡退出时点。','',
        '三、网络已收记录消费与原装卸事件的边界',
        '本次重新回读2F8D4E0..2F8DA08：EDX=count、R8外来9B记录数组，对账后直接删/加当前记录。',
        '该函数没有走本次1A337B0队列生产者，也未调用Persist执行器；它是既有输入记录消费边界。',
        '本地行为链则从节点+14自行构造BuffID/实例记录；两种来源不可互相替代。',
        '静态原字节证明消费逻辑，不证明本轮实际收包；没有启动客户端或抓取真实流量。',
        '仍缺原装备事件 ->accessory行+C50 BuffID ->目标/实例AddBuff或RemoveBuff。','',
        '四、反例与已查范围',
        '1A980E0在保存E8/E9中有四个已核调用：1A33CE0目标M+3378，另三处',
        '2CA6D6F目标输入对象+C18、2F8E8B1组件+3B8、2F8F446组件+3A0，不能并作同队列。',
        '1D3A46F也出现+3378，但1D3A481调用29CDC40，后者有左右子链、key比较、返回节点+24。',
        '这是树容器写入反例，不能按同偏移纳入Buff vector；停止其UI后继。',
        '1BA75C4/2F5DDAD使用各自入参对象的同槽虚调用，未证Man次基类来源，不纳入运行边。',
        '探索读取这两个候选时，线性解码分别在1BA77C5片段及2F5DC60片段中停止；',
        '后者尾部含原switch表；前者未进一步定位解码中止原因，保持未核定。',
        '未将解码失败当缺失运行体，也未从这些候选提取结论。已证链的完整函数均严格完整解码。',
        'Man构造中的+C50是byte初始化，是明确反例，不能当accessory原表+C50数组。',
        '没有重查七处4814500、Buff本体或反射注册；没有追bPlay_type或Singer续段。',
        '本脚本只扫描五个指定函数入口的E8/E9引用，逐命中核指令边界；不声称覆盖所有间接调用。','',
        '五、原字节验证与先失败后通过',
        f'保留{len(r["native_functions"])}个完整所属函数、{v["fragments"]}片原字节；每片有VA、carrier、offset、raw、SHA和反汇编。',
        '逐片保留原UNWIND_INFO字节（含CHAININFO尾）和root链，逐函数核对全部片段同一root。',
        '先按首pdata entry取1A33540时确实缺少1A335E4生产者调用；错误断言被实际拒绝。',
        '复用修正CHAININFO合并五片至1A337B0后，减20与直接生产者调用均验证通过。',
        f'本轮阳性检查{len(v["checks"])}项通过，{len(v["rejected_counterexamples"])}项错误基址/边界/容器假设被实际拒绝。',
        f'旧交付{len(r["preserved_deliverables"])}份前后SHA一致；本阶段只新增本前缀四份文件。',
        f'原生最大单次读取{v["max_native_read_bytes"]}字节，dump/PE只读mmap；未保留整份bytes。',
        '实测内存：'+json.dumps(v['memory']),
        '未运行生产回归；主会话285项通过不计入本阶段。未修改生产、共享或旧测试。','',
        '六、精确剩余及收敛边界',
        '本次关键生产者/虚调用函数原字节完整，缺口是装备事件的来源边，不能虚报固定VA缺段。',
        '最小下一材料：一条同源原运行调用，确实从accessory行+C50取BuffID，带目标及实例',
        '进入AddBuff/RemoveBuff；或原服务端装备装卸消费者完整函数。当前行为生产者不提供此边。',
        '另一个独立旧缺口仍为ModifyProperty的真实注册/回调、属性写入撤销和该Buff生命周期。',
        '到此停止本条生产者边，不沿UI、同名注册或无类型同槽调用重走。','',
        '复跑：E:/Python315/python.exe -B '+str(Path(__file__))+' --build',
        '原字节JSON：'+str(STEM.with_suffix('.json')),''])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--build', action='store_true', required=True)
    parser.parse_args()
    native = prior.Native()
    try:
        build(native)
    finally:
        native.close()

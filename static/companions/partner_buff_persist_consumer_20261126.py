"""原Buff持久回调独立只读取证；所有输出限定本文件前缀。"""
import argparse
import json
from pathlib import Path
import re
import struct
import sys

sys.dont_write_bytecode = True
import partner_effect_source_recovery_20261126 as source

HERE = Path(__file__).resolve().parent
STEM = HERE/'partner_buff_persist_consumer_20261126'
ROOT = source.ROOT
LEAVES = {0x209e8b0: 8, 0x1ab6100: 8}


class Native(source.Native):
    def runtime_entry(self, va):
        carrier, _, at = self.location(self.ib+self.exception_rva, self.exception_bytes)
        lo, hi = 0, self.exception_bytes//12
        while lo < hi:
            mid = (lo+hi)//2
            entry = struct.unpack_from('<III', carrier, at+mid*12)
            if va-self.ib < entry[0]:
                hi = mid
            elif va-self.ib >= entry[1]:
                lo = mid+1
            else:
                return entry
        raise ValueError(f'No unwind entry for {va:#x}')

    def chain_root(self, entry):
        chain = [entry]
        while True:
            unwind = self.rd(self.ib+entry[2], 4)
            if not (unwind[0]>>3) & 4:
                return entry, chain
            off = 4+2*((unwind[2]+1)&~1)
            entry = struct.unpack('<III', self.rd(self.ib+entry[2]+off, 12))
            assert entry not in chain, 'cyclic original unwind chain'
            chain.append(entry)

    def function(self, va):
        if va in LEAVES:
            start, end = va, va+LEAVES[va]
            return self.span('leaf_'+hex(start), start, end)
        else:
            root, _ = self.chain_root(self.runtime_entry(va))
            carrier, _, at = self.location(self.ib+self.exception_rva, self.exception_bytes)
            entries = []
            for i in range(self.exception_bytes//12):
                entry = struct.unpack_from('<III', carrier, at+i*12)
                if self.chain_root(entry)[0] == root:
                    entries.append(entry)
            fragments = [self.span('fragment_'+hex(self.ib+a), self.ib+a, self.ib+b) for a, b, u in entries]
            return dict(va=hex(self.ib+root[0]), end=hex(max(self.ib+e[1] for e in entries)),
                fragments=fragments, bytes=sum(f['bytes'] for f in fragments),
                instructions=[i for f in fragments for i in f['instructions']],
                rip_strings=[s for f in fragments for s in f['rip_strings']],
                unwind_chain_entries=[dict(begin=hex(self.ib+a),end=hex(self.ib+b),unwind=hex(self.ib+u)) for a,b,u in entries])

    def file_va(self, off):
        for rva, size, raw in self.sections:
            if raw <= off < raw+size:
                return self.ib+rva+off-raw
        raise ValueError(f'No PE section at raw offset{off:#x}')


def literals(native, terms):
    result = []
    for term in terms:
        token = term.encode('ascii')+b'\0'
        begin = 0
        while (off := native.pe.find(token, begin)) >= 0:
            begin = off+1
            result.append(dict(term=term, va=hex(native.file_va(off)), path=str(source.EXE),
                               offset=off, raw_hex=token.hex(), sha256=source.sha(token)))
    return result


def references(native, targets, *, calls=True, rip=True):
    result = []
    patterns = []
    if calls:
        patterns.append((re.compile(rb'(?=[\xe8\xe9]....)', re.S), 5))
    if rip:
        patterns.append((re.compile(rb'(?=[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]....)', re.S), 7))
    for region in native.regions:
        start, end = region['off'], region['off']+region['size']
        for pattern, width in patterns:
            for match in pattern.finditer(native.dump, start, end):
                at = match.start()
                va = region['va']+at-start
                target = va+width+struct.unpack_from('<i', native.dump, at+width-4)[0]
                if target not in targets:
                    continue
                try:
                    a, b = native.owner(va)
                    hit = next((i for i in native.md.disasm_lite(native.rd(a, va+width-a), a) if i[0] == va), None)
                except ValueError:
                    result.append(dict(va=hex(va), target=hex(target), labels=targets[target],
                                       aligned=False, boundary='no unwind owner'))
                    continue
                result.append(dict(va=hex(va), target=hex(target), labels=targets[target],
                    aligned=hit is not None and hit[1] == width, owner=[hex(a), hex(b)],
                    instruction=None if hit is None else f'{hit[2]} {hit[3]}'))
    return result


def initial_probe(native):
    rows = literals(native, ['PersistFunc', 'ModifyProperty', 'ModifyStatus', 'BuffInFunc', 'BuffOutFunc'])
    print('LITERALS', json.dumps(rows, ensure_ascii=False))
    targets = {int(v['va'], 16): v['term'] for v in rows}
    refs = references(native, targets, calls=False)
    print('REFERENCES', json.dumps(refs, ensure_ascii=False))
    for va in (0x2f8f340, 0x2f8dc00, 0x1a23f70, 0x1a70790):
        body = native.function(va)
        print('OWNER', body['va'], body['end'])
        print('\n'.join(body['instructions']))


FUNCTIONS = {
    0x48c2c90: 'Buff字段原注册：PersistFunc+28，不能作为运行调用',
    0x48c2c00: '按Buff ID取原表行',
    0x1a33e80: '实际读取PersistFunc并执行，之后附加记录',
    0x1a186a0: '反例：在PersistFunc中查EnableDoubleRide操作',
    0x1a69e80: '反例：在PersistFunc中查YiRong操作',
    0x1b23bf0: '只查操作名并返回cell，未分发执行',
    0x1c91210: '0x1C8上下文分配、构造并写入67EF848',
    0x1b1b7a0: '上下文构造及四类注册',
    0x1b1ce60: '执行器使用的12项操作注册，缺ModifyProperty',
    0x1b1e320: '表达式逐frame条件检查与操作分发',
    0x1b1e530: 'frame条件检查',
    0x1b1e7e0: 'operation token查上下文+150映射，call节点+8',
    0x1b21950: '已注册ModifyStatus回调，向记录追加type1状态项',
    0x19d58f0: '按种类及对象标识取组件',
    0x1ab6100: 'ManPuppet/ManPlayer次基类VT+B0对象标识读取叶函数',
    0x2f8f340: 'Buff附加，含五个chained-unwind片段',
    0x2f8dc00: 'Buff实例匹配删除，操作码1',
    0x2f8d4e0: '批量外来记录9B步长对账并转内部B0记录；非服务端装卸调度',
    0x1a70790: 'ManPlayer Buff操作覆写',
    0x1a23f70: 'ManPuppet操作0附加、1移除分派',
    0x1a241d0: '装卸后的表现层分支，转发操作码；非持久属性算法',
    0x1a0f3c0: 'record附加：type1状态层数应用',
    0x1a10180: 'record移除：type1同值取负撤销',
    0x1a10ce0: '按状态selector维护有符号层数，非伤害属性算法',
    0x1a0f800: '反例：查Group+70处理特殊表现，未读PersistFunc',
    0x1a0fb00: '反例：移除特殊表现，未重调PersistFunc',
    0x2ad6130: '反例：ModifyProperty字符串intern及表达式处理',
    0x2c908c0: '反例：神兵属性筛选及表达式构造',
    0x209e8b0: 'QS表达式VT+0只返回类型描述地址',
}


def data_span(native, label, va, size):
    raw = native.rd(va, size)
    _, path, offset = native.location(va, size)
    return dict(label=label, va=hex(va), end=hex(va+size), path=str(path),
                file_offset=offset, bytes=size, raw_hex=raw.hex(), sha256=source.sha(raw))


def vtable_evidence(native, vt, slots):
    col = struct.unpack('<Q', native.rd(vt-8, 8))[0]
    values = struct.unpack('<6I', native.rd(col, 24))
    assert values[0] == 1 and values[5]+native.ib == col
    td = native.ib+values[3]
    raw_name = native.rd(td+16, 100).split(b'\0', 1)[0]+b'\0'
    return dict(vtable=hex(vt), complete_object_offset=values[1],
                type_name=raw_name[:-1].decode('ascii'),
                source=[data_span(native, 'vtable locator', vt-8, 8),
                        data_span(native, 'RTTI complete object locator', col, 24),
                        data_span(native, 'RTTI type name', td+16, len(raw_name))],
                slots=[dict(offset=hex(s), target=hex(struct.unpack('<Q', native.rd(vt+s, 8))[0]),
                            evidence=data_span(native, 'vtable slot', vt+s, 8)) for s in slots])


def registrations(native, body):
    strings = {int(s['instruction'], 16): s for s in body['rip_strings']}
    result = []
    name = callback = None
    for ins in native.instructions(int(body['va'], 16), int(body['end'], 16)):
        if ins.address in strings:
            name = strings[ins.address]
        if ins.mnemonic == 'lea' and ins.op_str.startswith('rcx, [rip'):
            callback = ins.address+ins.size+ins.operands[1].mem.disp
        if ins.mnemonic == 'mov' and ins.op_str == 'qword ptr [rax + 8], rcx':
            assert name is not None and callback is not None
            result.append(dict(operation=name['text'], callback=hex(callback),
                               callback_store=hex(ins.address), name_evidence=name))
    return result


def validation(native, bodies, regs):
    checks = []
    def check(label, condition):
        assert condition, label
        checks.append(dict(check=label, passed=True))
    def ins_at(body, va):
        return next(s for s in body['instructions'] if int(s.split()[0], 16) == va)
    check('原PersistFunc注册名称与+28位移相连',
          'add rcx, 0x28' in ins_at(bodies[0x48c2c90], 0x48c32d3) and
          next(s for s in bodies[0x48c2c90]['rip_strings'] if s['instruction']=='0x48c32e4')['text']=='PersistFunc')
    for va, raw in ((0x1a33f7f, 'e87cece802'), (0x1a33f8d, '4c8b7028'),
                    (0x1a34030, 'e8eba20e00'), (0x1c9204f, 'e84c97e8ff'),
                    (0x1c92059, '488905e8d7b504'), (0x1a1020e, '41f7d8'),
                    (0x1b1e9de, 'ff5008')):
        check('原关键指令 '+hex(va), native.rd(va,len(bytes.fromhex(raw))).hex()==raw)
    check('上下文初始化确实连接注册与执行所用全局',
          'call 0x1b1ce60' in ins_at(bodies[0x1b1b7a0],0x1b1b932) and
          0x1c92059+7+struct.unpack('<i',native.rd(0x1c92059+3,4))[0]==0x67ef848 and
          0x1a33f50+7+struct.unpack('<i',native.rd(0x1a33f50+3,4))[0]==0x67ef848)
    names = [r['operation'] for r in regs]
    check('12项操作注册且ModifyStatus回调地址来自原表',
          len(regs)==12 and next(r for r in regs if r['operation']=='ModifyStatus')['callback']=='0x1b21950')
    check('该上下文初始化的操作注册未包含ModifyProperty', 'ModifyProperty' not in names)
    check('修改状态写入记录type1而不是伤害属性',
          'mov byte ptr [rdx + rdi + 0x18], 1' in ins_at(bodies[0x1b21950],0x1b21a15) and
          'cmp dword ptr [r10], 2' in ins_at(bodies[0x1b21950],0x1b21987))
    check('两处操作名扫描都未调用表达式执行器', all(
          not any('call 0x1b1e320' in s or 'call 0x1b1e7e0' in s for s in bodies[v]['instructions'])
          for v in (0x1a186a0,0x1a69e80,0x1b23bf0)))
    check('只读状态层数累加器具原始状态日志',
          'Buff: player %llu change status %d layer %d final layers %d' in
          [s['text'] for s in bodies[0x1a10ce0]['rip_strings']])
    check('批量外来记录入口只走记录对账装卸，未调用Persist执行器',
          'call 0x2f8dc00' in ins_at(bodies[0x2f8d4e0],0x2f8d719) and
          'call 0x2f8f340' in ins_at(bodies[0x2f8d4e0],0x2f8d94a) and
          'add rdi, 0x9b' in ins_at(bodies[0x2f8d4e0],0x2f8d94f) and
          not any('call 0x1b1e320' in i for i in bodies[0x2f8d4e0]['instructions']))
    check('全部函数raw字节与SHA、指令覆盖均完整', all(
          source.sha(bytes.fromhex(f['raw_hex']))==f['sha256']
          for b in bodies.values() for f in b.get('fragments',[b])))
    # 错误边界在本取证器中先失败，再用原UNWIND_INFO CHAININFO修正。
    a,b = native.owner(0x2f8f340)
    truncated = native.span('incorrect first pdata entry only',a,b)
    failed = source.reject('首pdata entry误当完整函数，遗漏VT+408调用',lambda: (
        assert_contains(truncated['instructions'],'call qword ptr [r10 + 0x408]')))
    check('五段完整归属恢复被截掉的Buff运行调用',
          len(bodies[0x2f8f340]['fragments'])==5 and
          'call qword ptr [r10 + 0x408]' in ins_at(bodies[0x2f8f340],0x2f8f485))
    negatives = [failed]
    for label, va, wrong, expected in (
        ('不能把row+30当PersistFunc',0x1a33f8d,'4c8b7030','4c8b7028'),
        ('执行器目标偏移1字节拒绝',0x1a34030,'e8eca20e00','e8eba20e00'),
        ('移除丢失负号拒绝',0x1a1020e,'4190d8','41f7d8')):
        def reject_mutation(raw=wrong, expected=expected):
            original=list(native.md.disasm(bytes.fromhex(expected),va))
            changed=list(native.md.disasm(bytes.fromhex(raw),va))
            assert [(i.mnemonic,i.op_str) for i in changed]==[(i.mnemonic,i.op_str) for i in original], \
                '解码语义不匹配：'+hex(va)
        negatives.append(source.reject(label,reject_mutation))
    negatives.append(source.reject('EnableDoubleRide扫描不能冒充执行器',lambda: assert_contains(
        bodies[0x1a186a0]['instructions'],'call 0x1b1e320')))
    negatives.append(source.reject('YiRong扫描不能冒充执行器',lambda: assert_contains(
        bodies[0x1a69e80]['instructions'],'call 0x1b1e320')))
    return dict(checks=checks, rejected_counterexamples=negatives,
                first_failed_boundary=truncated, corrected_boundary=
                dict(va=bodies[0x2f8f340]['va'],end=bodies[0x2f8f340]['end'],fragments=5),
                production_tests_run=False, memory=source.memory_usage())


def assert_contains(instructions, needle):
    assert any(needle in s for s in instructions), '缺少原调用：'+needle


def build(native):
    watched = [p for prefix in ('partner_effect_runtime_20261125','partner_effect_consumer_20261126',
                'partner_effect_source_recovery_20261126')
               for p in sorted(HERE.glob(prefix+'*')) if p.is_file()]
    before = [source.stamp_file(p) for p in watched]
    prior_path = HERE/'partner_effect_source_recovery_20261126.json'
    prior = json.loads(prior_path.read_text(encoding='utf8'))
    row = prior['definitions']['buff']['row']
    assert row['fields']['dwBuffID']==26623186
    callback = row['fields']['PersistFunc']
    assert callback['frames']==[dict(conditions=[],operations=[dict(
        operation_name='ModifyProperty',word8=0,arguments=[dict(flag=1,value='DmgEnhanceLvl'),
        dict(flag=1,value='Add'),dict(flag=0,value='680')])])]
    raw = bytes.fromhex(row['raw_hex'])
    binpath = Path(prior['definitions']['buff']['source']['recovered_artifact'])
    with binpath.open('rb') as stream:
        stream.seek(row['offset']-16)
        assert stream.read(row['length'])==raw
    a,b = row['spans']['PersistFunc']
    callback_raw = raw[a-row['offset']:b-row['offset']]
    definition = dict(source_json=source.stamp_file(prior_path),
        member=prior['definitions']['buff']['source']['member'],row_index=row['row_index'],
        row_span=[row['offset'],row['offset']+row['length']],row_sha256=source.sha(raw),
        callback_span=[a,b],callback_raw_hex=callback_raw.hex(),callback_sha256=source.sha(callback_raw),
        expression=callback,registration=next(v for v in prior['schemas']['buff']['fields']
                                            if v['field']=='PersistFunc'))
    del prior
    bodies = {}
    for va,label in FUNCTIONS.items():
        bodies[va]=native.function(va)
        bodies[va]['purpose']=label
    regs = registrations(native,bodies[0x1b1ce60])
    refs = references(native,{0x48c2c00:'Buff表行getter',0x1b1e320:'表达式执行',
        0x1b1b7a0:'执行上下文构造',0x1b1ce60:'执行操作注册',0x67ef848:'执行上下文全局',
        0x1a33e80:'PersistFunc运行消费者'})
    vtables = [vtable_evidence(native,0x54ae7b8,[0xb0,0x1d8]),
               vtable_evidence(native,0x54af540,[0xb0,0x1d8]),
               vtable_evidence(native,0x54ae0b8,[0x408]),
               vtable_evidence(native,0x54aee18,[0x408])]
    check_data = validation(native,bodies,regs)
    after = [source.stamp_file(p) for p in watched]
    assert before==after, '既有交付在本阶段读取期间变化'
    report = dict(schema='partner-buff-persist-consumer-20261126-v1',
        method='REA证据要求；保存的原生代码/PE与已恢复的原SFC目标行；mmap、小段读取；完整CHAININFO所属函数。',
        definition=definition,native_functions={hex(k):v for k,v in bodies.items()},
        vtables=vtables,operation_registration=regs,references=refs,
        runtime_consumer=dict(function='0x1a33e80..0x1a3411e',
            row_source='[0x6ee5058]+0x2f0，EDX=[RSI+0] BuffID -> 48c2c00 -> RAX+28',
            row_lookup='0x1a33f7f',persist_read='0x1a33f8d',execute_call='0x1a34030',
            expression_parameter='RDX=经类型描述继承链检查的row+28指针；不是调用VT[0]即执行',
            context_parameter='RCX=[0x67ef848]，1c9204f调用1b1b7a0构造后1c92059存入此全局',
            context_fields={'0x0':2,'0x8':0,'0x10':'RSI记录指针','0x18':'同RSI记录指针',
                '0x20':'同RSI记录指针','0x28':'本次this VT+B0取得的对象标识',
                '0x30':'同一对象标识','0x38':0,'0x3a':0,'0x40':0,
                '0x41':'根据外部开关设置的日志控制字节，非add/remove'},
            pending_add_records='this+3358..3360，stride B0；执行后call2f8f340(RCX=种类1组件,RDX=记录,R8d=0)',
            pending_remove_records='this+3340..3348，stride C；call2f8dc00，未重读PersistFunc',
            operation_code_distinction='context[0]=2是回调上下文分支；Buff装卸操作是actor VT+408参数R8d：0附加，1移除。',
            target_boundary='VT所属次基类RTTI偏移0x20，原getter1ab6100读[this+4e8]。没有把同一标识擅称caster/target。',
            reached_accessory_c50=False),
        proven_reversal=dict(operation='ModifyStatus',registration_callback='0x1b21950',
            write='检查context[0]==2、arg0.flag1/arg1.flag0；context+20为记录，+17为count，+18为1A字节数组。',
            selector='上下文+1a0状态token表得到selector（写1字节）',
            amount='原导入数值转换结果AX写u16，记录type=1；不据此解释DmgEnhanceLvl',
            apply='1a0f3c0:1a0f456取u16，1a0f460 call1a10ce0',
            remove='1a10180:1a1020a取同u16，1a1020e neg R8d，1a10217 call1a10ce0',
            accumulator='1a10ce0:1a10da1按selector累加有符号层数；原日志明确status/layer',
            property_680_reversal_proven=False),
        received_record_and_presentation_consumer=dict(
            batch_boundary='2f8d4e0..2f8da08：EDX=count、R8=外来9B字节记录数组；无本轮网络运行观测。',
            reconcile='2f8d5d0/5d5按BuffID和+0c实例号比对内部B0记录；缺项2f8d719删除，输入记录2f8d94a附加。',
            persist_distinction='该批量入口未调用Persist表达式执行器，查询原行在2f8d856读取+B1等表现标记；不能当服务端属性调度。',
            route='2f8f340/2f8dc00 -> actor VT+408 ->1a23f70；随后1a241d0以同操作码更新表现层。',
            presentation='1a241d0..1a242c2：操作0到19fecf0，操作1到19ff3b0，另有提示调用。',
            server_equip_schedule_proven=False, live_packet_receipt_observed=False),
        counterexamples=[
            dict(function='0x1a186a0..0x1a19339',reason='查EnableDoubleRide token；1a18a7a调用1b23bf0只找cell。'),
            dict(function='0x1a69e80..0x1a6a047',reason='查YiRong token；1a69f85调用1b23bf0只找cell。'),
            dict(function='0x48c2c90..0x48c4ce4',reason='PersistFunc字段反射注册，不是实际效果执行。'),
            dict(function='0x2ad6130..0x2ad64da;0x2c908c0..0x2c914d0',reason='ModifyProperty名字intern/表达式处理或神兵构造，不连接本持久Buff上下文执行表。'),
            dict(function='0x1a0f800..0x1a0faf7;0x1a0fb00..0x1a1017d',reason='查Buff原行只消费Group等特殊表现；不能称Persist属性添加/撤销。')],
        remaining=[
            dict(missing='ModifyProperty原执行回调/注册，以及可见上下文+150操作表的后续扩充是否发生。',
                 nearest='1a34030 -> 1b1e320 -> 1b1e7e0:1b1e9de(call[节点+8])；初始12项没有ModifyProperty。',
                 next='取与原持久属性处理上下文同源的ModifyProperty token->callback注册及完整回调，明确DmgEnhanceLvl解析、目标、写入与反向操作；不能用字符串出现或本状态回调代替。',
                 not_a_missing_code_slice='上述客户端完整调用/注册/分发字节均已保存；当前缺口是属性处理映射来源，不能虚报某固定VA段缺失。'),
            dict(missing='1a33e80的外部调用时点及本次装备/关卡来源。',
                 nearest='ManPuppet次基类VT54ae7b8+1d8、ManPlayer次基类VT54af540+1d8均指1a33e80。',
                 next='沿已知该次基类VT+1d8的间接调用，找this+3358待附加/3340待删除队列生产者；需原装备+c50到队列/AddBuff的边。',
                 coverage='保存dump定点E8/E9未发现到1a33e80直接调用；这不排除虚调用或未保存服务端。'),
            dict(missing='Buff26623186持久属性撤销、生存期、叠加/换装/退场规则。',
                 nearest='原表达式只有ModifyProperty(Add,680)，没有已证的remove操作参数；当前可逆闭环只属于ModifyStatus type1。',
                 next='需要该Buff实例的原属性效果载荷/撤销记录，或原持久属性移除消费者及完整所属函数；不按原文案/表达式推生命周期。')],
        validation=check_data,preserved_deliverables=before,retained_deliverables_unchanged=True,
        source_identity=dict(native_map=source.stamp_file(source.DUMP.with_suffix('.map.json')),
            dump_path=str(source.DUMP),dump_bytes=source.DUMP.stat().st_size,
            pe_path=str(source.EXE),pe_bytes=source.EXE.stat().st_size,
            scope='各原代码/数据片段独立SHA；保存dump不等于本次运行样本，未启动目标进程。',
            reference_scope='仅已保存dump E8/E9及常见48/4C RIP MOV/LEA编码；逐命中核指令边界；重叠扫描不丢起点。'),
        max_native_read_bytes=native.max_read_bytes)
    report['validation']['memory']=source.memory_usage()
    text_report = render(report)
    STEM.with_suffix('.txt').write_text(text_report,encoding='utf8')
    lines = ['原生PersistFunc只读取证：实际运行记录',
        f'已保留完整所属函数 {len(bodies)} 个；含2f8f340五个UNWIND片段。',
        f'原注册操作 {len(regs)} 项：'+', '.join(r['operation'] for r in regs),
        f'阳性检查 {len(check_data["checks"])} 项通过。',
        f'反例 {len(check_data["rejected_counterexamples"])} 项实际拒绝。',
        '先失败：'+json.dumps(check_data['rejected_counterexamples'][0],ensure_ascii=False),
        '修正后：'+json.dumps(check_data['corrected_boundary'],ensure_ascii=False),
        f'既有交付 {len(watched)} 份前后SHA一致。',
        f'最大原生读取 {native.max_read_bytes} 字节。',
        '本进程内存：'+json.dumps(report['validation']['memory']),
        '生产测试未运行；没有启动客户端/游戏/正式服务/GM/Ghidra。']
    STEM.with_suffix('.log').write_text('\n'.join(lines)+'\n',encoding='utf8')
    report['artifacts']=[source.stamp_file(p) for p in (Path(__file__),STEM.with_suffix('.txt'),STEM.with_suffix('.log'))]
    STEM.with_suffix('.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(*lines,sep='\n')
    print('JSON',STEM.with_suffix('.json'))


def render(r):
    return '\n'.join([
        '伙伴Buff持久回调运行消费者取证（2026-11-26）', '',
        '结论：已证一个原运行消费者1A33E80..1A3411E，实际取Buff行+28并调用表达式执行器。',
        '已连通ModifyStatus写记录、附加应用及移除取负的完整闭环；尚未证明ModifyProperty破伤680的执行/撤销。',
        '本阶段没有生产补丁；只新增本前缀脚本、JSON、报告、日志。', '',
        '一、真正的PersistFunc运行调用',
        '原Buff表getter48C2C00，调用1A33F7F：RCX=[6EE5058]+2F0，EDX=[RSI]为BuffID。',
        '1A33F8D读取RAX+28；字段原注册48C32D3..48C334A和PersistFunc原名相连。',
        '1A34030 call1B1E320，RDX是通过原类型描述链检查的PersistFunc表达式。',
        'RCX=[67EF848]：1C92032分配1C8，1C9204F call1B1B7A0，1C92059写该全局。',
        '上下文[0]=2；+10/+18/+20都写本次B0字节Buff记录指针；+28/+30写同一对象标识。',
        '该标识由this VT+B0取得；原叶函数1AB6100读[this+4E8]。未擅命名为caster或target。',
        '1A33E80的this所属次基类原RTTI offset20：ManPuppet VT54AE7B8+1D8和',
        'ManPlayer VT54AF540+1D8均指向该函数；没有在保存E8/E9中找到它的直接调用者。',
        '先处理this+3340..3348的C字节删除队列，再处理+3358..3360的B0字节添加队列。',
        '添加队列：先PersistFunc执行，后1A3403E call2F8F340；删除队列不重调PersistFunc。',
        'context[0]=2不是add/remove参数；外部actor VT+408的R8d才是0附加/1移除。', '',
        '二、实际callback分发与不能跨越的属性边界',
        '1B1E320逐frame：1B1E418条件检查，成功后1B1E427执行该frame操作。',
        '1B1E7E0按操作cell[0] token查context+150映射，1B1E9DE call[节点+8]。',
        '1B1B7A0调用1B1CE60构建这个映射，12个原注册名字/回调均在JSON。',
        'ModifyStatus->1B21950；该初始化表没有ModifyProperty，未见属性处理回调注册。',
        '未将此有限注册范围扩张为全客户端/服务端不存在；后续动态扩充仍待证。',
        '原已恢复Buff26623186行299及PersistFunc原175字节本次重新核对；表达式仍为',
        'ModifyProperty(DmgEnhanceLvl,Add,680)。本调用边不能补出该操作的属性算法或生命周期。', '',
        '三、收包后记录/展示consumer的已证边界',
        '最后一项检查完整核对2F8D4E0..2F8DA08：EDX=count，R8指外来9B字节记录数组。',
        '2F8D5D0/5D5按BuffID及+0C实例号与内部B0字节记录对账，缺项2F8D719删除；',
        '2F8D94A附加输入记录，2F8D94F按9B步长推进；此入口未调Persist表达式执行器。',
        '它在2F8D856查原Buff行，但后续读取+B1等标记；不是row+28属性效果调度。',
        '记录装卸经actor VT+408到1A23F70，后续1A241D0..1A242C2转表现层：',
        'op0到19FECF0，op1到19FF3B0，另有提示调用；不把这些当持久属性写入。',
        '这里证明输入记录消费体，未启动网络收包、未证明某次真实收包事件，未补出上游原服务端。', '',
        '四、确实存在的撤销闭环（只属于ModifyStatus）',
        '1B21950核context[0]==2、参数flag1/flag0；context+20取得记录；',
        '按count=record+17、stride1A向record+18追加type1、状态selector字节和u16层数。',
        '2F8F485 actor VT+408传R8d=0 ->1A23F70 ->1A0F3C0；',
        '1A0F456读记录u16，1A0F460 call1A10CE0按状态selector累加。',
        '2F8DD64 actor VT+408传R8d=1 ->1A23F70 ->1A10180；',
        '1A1020A读同u16，1A1020E neg R8d，1A10217 call同1A10CE0。',
        '1A10DA1累加有符号层数，原日志明确change status/layer/final layers。',
        '这个状态层数的逆操作不等于DmgEnhanceLvl的撤销；未从680推导减680。', '',
        '五、反例与覆盖边界',
        '1A186A0..1A19339只查EnableDoubleRide；1A69E80..1A6A047只查YiRong。',
        '它们调用1B23BF0遍历frame/cell并返回匹配项，不执行操作回调。',
        'QS VT[0]的原叶函数209E8B0只是返回类型描述常量68AEE80，不能当执行。',
        '48C2C90字段反射、2AD6130/2C908C0字符串intern/表达式构造均不是属性运行证据。',
        '1A0F800/1A0FB00查行但读取Group+70处理特殊表现，非Persist属性消费者。',
        '57处已保存Buff getter E8/E9命中仅用于有来源定点筛选；三处明确row+28分别如上。',
        '不是所有“+28”文本都是row+28：例如栈参数rsp+28、SkillOutFunc行+30均排除。',
        '没有重新查询七处4814500 accessory消费者，没有追bPlay_type/Singer自动续段。', '',
        '六、实际验证及先失败后通过',
        f'保留{len(r["native_functions"])}个完整函数；每段carrier/offset/VA/raw/SHA/反汇编在JSON。',
        '原首pdata entry把2F8F340截为2F8F367，验证确实失败：遗漏2F8F485的VT+408调用。',
        '按原UNWIND_INFO CHAININFO合并五段后范围2F8F340..2F8F4E3，验证通过。',
        '这是本取证器边界验证的先失败后修正，不宣称生产缺陷。',
        f'阳性检查{len(r["validation"]["checks"])}项通过；{len(r["validation"]["rejected_counterexamples"])}项反例实际拒绝。',
        f'旧交付{len(r["preserved_deliverables"])}份前后SHA一致；生产/既有测试/共享文件未写。',
        f'最大原生单次读取{r["max_native_read_bytes"]}字节；dump/PE用只读mmap，没有整份bytes副本。',
        '本进程内存实测：'+json.dumps(r['validation']['memory']),
        '未运行生产回归，未启动游戏/客户端/正式服务/GM/Ghidra，未改环境或操作他人进程。', '',
        '七、原服务端装卸缺边及精确剩余',
        '1. 最近运行边界已缩到1B1E7E0的1B1E9DE：需要ModifyProperty token->callback',
        '   注册和完整回调（或原服务端同源消费者），再证明属性写入目标及持久属性逆操作。',
        '   本客户端调用/初始化/12项注册/分发函数体已完整保存，不能把语义缺口虚报为某固定VA缺字节。',
        '2. 原当前全局67EF848的数据页未在保存dump/PE原始节中，不能读出当时运行映射内容。',
        '   可达原入口是构造1C9204F及分发1B1E9DE；如果另有保留数据快照，应定点核对context+150。',
        '3. 仍缺VT54AE7B8+1D8/54AF540+1D8的外部时点及队列生产者到accessory+c50的边。',
        '   该虚调用槽和+3358/+3340队列是下一有来源入口，不再沿已排除UI链查询。',
        '4. 该Buff属性生命周期、换装/退出撤销未证实；保留未知，不接入生产猜算法。', '',
        '原服务端需要补的最小边：accessory+c50 BuffID -> 原目标及实例AddBuff/RemoveBuff，',
        '再到原ModifyProperty处理/撤销；现有客户端接收记录和表现消费不能替代这条边。',
        '主会话34文件285unique测试的结果不计入本阶段取证验证；本阶段未修改生产效果。', '',
        '复跑：E:/Python315/python.exe -B '+str(Path(__file__))+' --build',
        '完整证据：'+str(STEM.with_suffix('.json')), '' ])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--probe', action='store_true')
    parser.add_argument('--build', action='store_true')
    parser.add_argument('--function', type=lambda value: int(value, 0), nargs='*')
    args = parser.parse_args()
    native = Native()
    try:
        if args.build:
            build(native)
        elif args.probe:
            initial_probe(native)
        elif args.function:
            for va in args.function:
                body = native.function(va)
                print('OWNER', body['va'], body['end'])
                print('\n'.join(body['instructions']))
        else:
            parser.error('select --build, --probe or --function')
    finally:
        native.close()

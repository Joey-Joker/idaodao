"""1753 回调证据离线定点复核；仅写同名 JSON，不执行游戏或 Lua。"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import unittest
import xml.etree.ElementTree as ET
import zlib
from Crypto.Cipher import AES
import pefile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cloud_mechanism1753_resource_resolution as resource

OUT = HERE / 'cloud_mechanism1753_callback_resolution.json'
BLUEPRINT_DIR = 'Data/BluePrint/BluePrintLua/'
ENUM_START, ENUM_END = 0x48b6e30, 0x48b7054
WAKE_SHA = '7d6e5afb27fc09ba9c1e3ab981ec9ff38b15badb01d3e15fe97693957aa046f0'
SNAPSHOT_SHA = 'bb6dde512a4259365a5adffb14a316927b85fcbf596226abbda814a25dce9926'
BOOT_FILES = {
    'Data/Script/Preload.lua': (69267437, 'f7b8576bec492a2a6eafeb574639fcdaf1312c3843f3a13dc87575cb495ff5a6'),
    'Data/Script/Loader.lua': (68124671, '50dce425de9dbd278591641b1906a63eea4a412def1abb7ddb84dfbc5d9ac4e1'),
    'Data/Script/LoadConfig.lua': (156478473, '6fca54f46cee6577e081671531954c256fd3e7a7ff8056d008552449af59c187'),
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def disk_range(pe, source, name, start, end, code=True):
    raw = pe.get_data(start - pe.OPTIONAL_HEADER.ImageBase, end - start)
    if len(raw) != end - start:
        raise ValueError('磁盘PE范围不完整：' + name)
    instructions = list(resource.proof.native.MD.disasm(raw, start)) if code else []
    if code and sum(i.size for i in instructions) != len(raw):
        raise ValueError('磁盘PE指令未完整消费：' + name)
    return dict(id=name, source=source, va=hex(start), size=len(raw), bytes=raw.hex(),
                sha256=digest(raw), provenance='当前磁盘PE；未加载或执行',
                instructions=[dict(va=hex(i.address), bytes=i.bytes.hex(),
                                   instruction=i.mnemonic + (' ' + i.op_str if i.op_str else ''))
                              for i in instructions])


def item_types(raw):
    # 两组真实注册须一致；字符串来自磁盘PE，指令来自历史text。
    instructions = list(resource.proof.native.MD.disasm(raw, ENUM_START))
    if sum(i.size for i in instructions) != len(raw) or not instructions or instructions[-1].mnemonic != 'ret':
        raise ValueError('枚举注册指令不完整')
    first, second = [], []
    label = value = None
    label_va = value_va = None
    for ins in instructions:
        if ins.mnemonic == 'lea' and ins.op_str.startswith(('r8, [rip', 'rdx, [rip')):
            address = ins.address + ins.size + ins.operands[1].mem.disp
            name = resource.proof.native.string(address)
            if name and name.startswith('QSRuntimeBPItemType_'):
                label, label_va = name, address
        if ins.mnemonic == 'xor' and ins.op_str in ('edx, edx', 'ecx, ecx'):
            value, value_va = 0, ins.address
        if ins.mnemonic == 'mov' and ins.op_str.startswith(('edx, ', 'ecx, ')) and ins.operands[1].type == 2:
            value, value_va = ins.operands[1].imm, ins.address
        if ins.mnemonic == 'call' and ins.operands[0].imm in (0x70f390, 0x89e080):
            if label is None or value is None:
                raise ValueError('枚举注册参数缺失')
            row = dict(value=value, name=label, literal_va=hex(label_va),
                       value_instruction_va=hex(value_va), call_va=hex(ins.address))
            (first if ins.operands[0].imm == 0x70f390 else second).append(row)
            label = value = None
    if (len(first) != 11 or [(r['value'], r['name']) for r in first] !=
            [(r['value'], r['name']) for r in second] or len({r['value'] for r in first}) != 11):
        raise ValueError('枚举双注册不一致')
    return dict(items=first, second_registration=second)


def xml_references(raw, child_ids):
    # 原配置含非XML导出标记，沿用既有源码证据测试的两项精确替换。
    markers = (b' [XlsProp]="0"', b' [XlsProp]="1"')
    normalized = raw.replace(markers[0], b'').replace(markers[1], b'')
    tree = ET.fromstring(normalized)
    parents = {child: parent for parent in tree.iter() for child in parent}
    exact, shared_types = [], []
    for element in tree.iter():
        values = set(element.attrib.values())
        matched = values & {str(n) for n in [1753, *child_ids]}
        same_type = values & {'10140002', '10150016'}
        if not matched and not same_type:
            continue
        parent = parents.get(element)
        row = dict(tag=element.tag, attributes=element.attrib, matched_values=sorted(matched or same_type),
                   parent_attributes=parent.attrib if parent is not None else None)
        (exact if matched else shared_types).append(row)
    return dict(root=tree.tag, export_marker_counts=[raw.count(marker) for marker in markers],
                exact_instance_value_matches=exact, same_actor_type_only=shared_types,
                target_binding_established=False,
                interpretation='NPC类型同号记录未匹配1753子实例；不构成动态对象或成功回调绑定。')


def decode_package_directory(observed, key):
    cipher=AES.new(key.ljust(32,b'\0'),AES.MODE_ECB)
    tables={}
    entries={}
    with Path(observed['observed_path']).open('rb') as stream:
        for label,framing in [('names',2),('fdt',6)]:
            table=observed['tables'][label]
            stream.seek(table['offset'])
            raw=stream.read(table['size'])
            if len(raw)!=table['size']:
                raise ValueError('VFS目录表读取不完整：'+label)
            position=0
            records=[]
            plain_digest=hashlib.sha256()
            lengths=set()
            paddings=set()
            while position<len(raw):
                if position+framing>len(raw):
                    raise ValueError('VFS目录表行头越界：'+label)
                size=struct.unpack_from('<H',raw,position)[0]
                end=position+framing+size
                if size<=1 or size%16!=1 or end>len(raw) or raw[end-1]>=16:
                    raise ValueError('VFS AES载荷边界不符：'+label)
                padding=raw[end-1]
                decoded=cipher.decrypt(raw[position+framing:end-1])
                plain=decoded[:len(decoded)-padding]
                if label=='names' and (size>=0x200 or len(plain)>=0x200 or b'\0' in plain):
                    raise ValueError('VFS原名字长度或NUL契约不符')
                if label=='fdt':
                    if zlib.crc32(plain)!=struct.unpack_from('<I',raw,position+2)[0]:
                        raise ValueError('VFS FDT原行CRC不符：'+str(position))
                    if len(plain)!=45 or plain[29:]!=bytes(16):
                        raise ValueError('当前原包FDT行布局变化')
                records.append((position,size,plain))
                plain_digest.update(struct.pack('<I',len(plain)))
                plain_digest.update(plain)
                lengths.add(len(plain))
                paddings.add(padding)
                position=end
            tables[label]=dict(file_offset=table['offset'],size=len(raw),sha256=digest(raw),
                records=len(records),consumed=position,plain_length_range=[min(lengths),max(lengths)],
                padding_values=sorted(paddings),
                framed_plain_sha256=plain_digest.hexdigest(),
                crc_verified_rows=len(records) if label=='fdt' else 0)
            entries[label]=(raw,records)
    names_raw,names=entries['names']
    fdt_raw,fdt=entries['fdt']
    indexed={}
    for position,size,plain in fdt:
        index=struct.unpack_from('<I',plain)[0]
        if index>=len(names) or index in indexed:
            raise ValueError('VFS FDT名字索引越界或重复')
        indexed[index]=(position,size,plain)
    directory=('\\'+BLUEPRINT_DIR.rstrip('/').replace('/','\\')).upper().encode('ascii')
    candidate=directory+b'\\'+(resource.STEM+'.lua').upper().encode('ascii')
    queries=[('blueprint_directory',lambda name:name==directory),
             ('conditional_lua_path',lambda name:name==candidate),
             ('numeric_1753_in_name',lambda name:b'1753' in name),
             ('wuzhongguiying_in_blueprint_directory',
              lambda name:name.startswith(directory+b'\\') and b'WUZHONGGUIYING' in name)]
    hits={}
    for label,matches in queries:
        hits[label]=[]
        for index,(position,size,plain) in enumerate(names):
            if not matches(plain.upper()):
                continue
            frame=names_raw[position:position+2+size]
            row=dict(name_index=index,path=plain.decode('ascii'),
                name_frame=dict(file_offset=tables['names']['file_offset']+position,
                    size=len(frame),bytes=frame.hex(),sha256=digest(frame)),
                fdt=None)
            if index in indexed:
                offset,length,value=indexed[index]
                frame=fdt_raw[offset:offset+6+length]
                fields=struct.unpack_from('<4IQBI',value)
                row['fdt']=dict(file_offset=tables['fdt']['file_offset']+offset,
                    table_relative_offset=offset,size=len(frame),bytes=frame.hex(),sha256=digest(frame),
                    plaintext_hex=value.hex(),name_index=fields[0],
                    plain_fields=dict(at_0x04=fields[1],at_0x08=fields[2],at_0x0c=fields[3],
                                      at_0x10=fields[4],at_0x18=fields[5],at_0x19=fields[6]))
            hits[label].append(row)
    return dict(package_path=observed['observed_path'],tables=tables,
        names_without_fdt=len(names)-len(indexed),duplicate_fdt_name_indices=0,
        blueprint_directory_children=sum(value.startswith(directory+b'\\') and
            value.count(b'\\')==directory.count(b'\\')+1 for _,_,value in names),
        targeted_queries=hits)


def decode_original_lua_payload(directory, observed):
    candidate=directory['decoded']['targeted_queries']['conditional_lua_path'][0]
    fdt=candidate['fdt']
    fields=struct.unpack_from('<4IQBI',bytes.fromhex(fdt['plaintext_hex']))
    if fields[0]!=393 or not fields[3]&0x800 or fields[5]!=1 or fields[6]!=0:
        raise ValueError('索引393不再符合已证过滤器1、非分块压缩读取分支')
    sector_size=struct.unpack_from('<I',bytes.fromhex(observed['header']['bytes']),8)[0]
    block_offset=fields[4]
    plain_size,stored_size=fields[1:3]
    with Path(observed['observed_path']).open('rb') as stream:
        stream.seek(fdt['file_offset'])
        if stream.read(fdt['size'])!=bytes.fromhex(fdt['bytes']):
            raise ValueError('载荷读取前原FDT帧已变化')
        if block_offset+16>observed['file_size']:
            raise ValueError('索引393块头越界')
        stream.seek(block_offset)
        block=stream.read(16)
        magic,sectors,next_block=struct.unpack('<4sIQ',block)
        capacity=sectors*sector_size-16
        if (magic!=b'data' or capacity<stored_size or next_block!=0 or
                block_offset+sectors*sector_size>observed['file_size']):
            raise ValueError('索引393超出已证本包单data块范围；不追未证外部分片')
        payload=stream.read(stored_size)
    if len(payload)!=stored_size:
        raise ValueError('索引393原载荷读取不完整')
    inflater=zlib.decompressobj(15)
    body=inflater.decompress(payload,plain_size+1)
    if (not inflater.eof or inflater.unused_data or inflater.unconsumed_tail or
            len(body)!=plain_size or zlib.adler32(body)!=int.from_bytes(payload[-4:],'big')):
        raise ValueError('原过滤器1对应的zlib完整流、Adler或原明文长度不符')
    text=body.decode('utf-8')
    lines=text.splitlines()
    starts=[(i,re.fullmatch(r'function (\w+)\(\)',line).group(1))
        for i,line in enumerate(lines) if re.fullmatch(r'function (\w+)\(\)',line)]
    functions={}
    for number,(start,name) in enumerate(starts):
        end=starts[number+1][0] if number+1<len(starts) else len(lines)
        while not lines[end-1].strip():
            end-=1
        source='\n'.join(lines[start:end])
        functions[name]=dict(line_start=start+1,line_end=end,text=source,
            sha256=digest(source.encode('utf-8')),
            empty=not any(line.strip() for line in lines[start+1:end-1]))
    module=re.search(r'^module\("([^"\n]+)", package\.seeall\)\r?$',text,re.M).group(1)
    root=int(re.search(r'^local the_root = (\d+)\r?$',text,re.M).group(1))
    registrations=[]
    pattern=(r'^\s*qs\.(RegisterBPTriggerAreaLeave|RegisterBPTriggerAreaEnter|RegisterBPTimeTickEnd)'
             r'\((\d+)\s*,\s*"([^"\n]+)",\s*"([^"\n]+)",\s*(\d+)\)$')
    for line_number,line in enumerate(lines,1):
        match=re.fullmatch(pattern,line)
        if match:
            event,owner,stem,callback,event_id=match.groups()
            if (int(owner)!=root or stem!=resource.STEM or
                    callback!=module+'.'+callback.rsplit('.',1)[-1] or
                    callback.rsplit('.',1)[-1] not in functions):
                raise ValueError('原1753注册行与模块或函数正文不符')
            registrations.append(dict(line=line_number,event=event,root=int(owner),
                stem=stem,callback=callback,event_id=int(event_id)))
    explicit_loads=[dict(loader=m.group(1),literal=m.group(3)) for m in re.finditer(
        r'\b(require|dofile|loadfile|Loader\.DoFile)\s*\(\s*([\x27"])(.*?)\2',text)]
    dll_path=resource.proof.native.ROOT/'DLL_X64/vfs_x64.dll'
    dll=dll_path.read_bytes()
    if digest(dll)!='a2557232311bd7be0e3e16bd23e2bf6551ae8eccb4fabf6536bb3f3de9fcfb52':
        raise ValueError('原载荷读取实现PE身份变化')
    pe=pefile.PE(data=dll)
    native=[]
    for name,start,end,code in [
        ('lua_open_by_name',0x18000dd90,0x18000ded4,True),
        ('lua_read_by_handle',0x18000dfd0,0x18000e257,True),
        ('lua_read_cache',0x180001560,0x180001879,True),
        ('lua_cache_callback_vtable',0x1800665b0,0x1800665c0,False),
        ('lua_cache_callback',0x18000bea0,0x18000becb,True),
        ('lua_fdt_decode_branch',0x18000c910,0x18000cb28,True),
        ('lua_package_block_read',0x180011830,0x180011b60,True),
        ('lua_filter1_vtable',0x1800687e0,0x1800687f8,False),
        ('lua_filter1_decode',0x18002ba60,0x18002bc71,True),
        ('lua_zlib_header',0x1800392fe,0x180039472,True),
        ('lua_disk_vtable',0x1800661d8,0x180066208,False),
        ('lua_disk_open',0x1800045a0,0x180004676,True),
        ('lua_disk_read',0x180004680,0x1800046d4,True),
        ('lua_disk_seek',0x180004740,0x1800047c9,True),
        ('lua_block_magic',0x180066800,0x180066804,False),
        ('lua_zlib_header_check_literal',0x180068850,0x180068867,False)]:
        row=disk_range(pe,'DLL_X64/vfs_x64.dll',name,start,end,code)
        row['file_offset']=pe.get_offset_from_rva(start-pe.OPTIONAL_HEADER.ImageBase)
        native.append(row)
    imports=[]
    for descriptor in pe.DIRECTORY_ENTRY_IMPORT:
        for entry in descriptor.imports:
            if entry.address in (0x18005d020,0x18005d028,0x18005d048):
                imports.append(dict(iat_va=hex(entry.address),name=entry.name.decode('ascii')))
    finish=functions['OnBPTriggerAreaEnter_1826']
    return dict(source='仅索引393原FDT所指data_bas_0.vfs载荷；静态PE路径与Python内存解压，未执行Lua或目标。',
        directory_entry=dict(path=candidate['path'],name_index=fields[0],
            name_frame_offset=candidate['name_frame']['file_offset'],fdt_frame=fdt),
        native_evidence=native,imports=imports,
        native_chain=['VFileSys+0x20 -> 0x18000dd90：按原路径查FDT并打开名字索引句柄。',
            'VFileSys+0x30 -> 0x18000dfd0 -> 0x180001560；缓存缺页经0x18000bea0调用VFileSys+0x98。',
            '0x18000c910：flags&0x800选择过滤器；+0x18为过滤器ID，+0x1c为0走完整压缩流分支。',
            '0x18000ca85 -> 0x180011830：同一base+0x120包句柄，FDT+0x10定位data块；16字节头后读取FDT+8字节。',
            '0x18000cab1 -> 过滤器1 vtable+0x10即0x18002ba60 -> 0x180039250；输出上限取FDT+4。'],
        field_meanings=dict(at_0x04='未压缩字节数',at_0x08='存储压缩流字节数',
            at_0x0c='属性，0x800启用过滤器分支',at_0x10='本包首data块绝对偏移',
            at_0x18='过滤器ID，本条目为1',at_0x19='解压分块大小，本条目为0'),
        block=dict(file_offset=block_offset,size=16,bytes=block.hex(),sha256=digest(block),
            magic=magic.decode('ascii'),sector_size=sector_size,sectors=sectors,
            next_block_offset=next_block,payload_capacity=capacity,external_fragment_required=False),
        payload=dict(package_path=observed['observed_path'],file_offset=block_offset+16,
            size=len(payload),sha256=digest(payload),encoding='zlib-wrapped DEFLATE',
            header_hex=payload[:2].hex(),adler32=hex(zlib.adler32(body)),
            stream_eof=inflater.eof,trailing_bytes=len(inflater.unused_data),
            body_archive=dict(codec='zlib+base64',data=base64.b64encode(payload).decode('ascii'))),
        decoded_body=dict(size=len(body),sha256=digest(body),format='UTF-8 Lua source',
            lua_executed=False,module=module,root=root,line_count=len(lines),
            excerpt_line_endings='仅展示片段按LF连接；body_archive保留原正文换行字节。',
            lf=body.count(b'\n'),crlf=body.count(b'\r\n'),functions=functions,registrations=registrations),
        initialization=dict(script_load='OnGScriptLoad: A = 0; B = 0',
            init_callback_empty=functions['OnGBPInit_1753']['empty'],
            prepared_actor_ids=[int(value) for value in re.findall(r'qs\.PrepareActor\((\d+)\)',text)]),
        phase_evidence=[dict(function=name,
            a_equality_guards=[int(value) for value in re.findall(r'\bA == (\d+)',row['text'])],
            quest_checks=[list(map(int,values)) for values in re.findall(
                r'qs\.BPCheckQuestStatus\((\d+),\s*(\d+)\)',row['text'])],
            time_tick_arguments=[list(map(int,values)) for values in re.findall(
                r'qs\.BeginTimeTick\(the_root,\s*(\d+),\s*(\d+)\)',row['text'])])
            for name,row in functions.items() if name.startswith(('OnBPTrigger','OnGBPTimeTick'))],
        client_finish=dict(function='OnBPTriggerAreaEnter_1826',line_start=finish['line_start'],
            line_end=finish['line_end'],predicate='qs.BPCheckQuestStatus(16502, 1)',
            explicit_a_guard=False,actions=['qs.DestroyDynamicActor(1759)',
                'AddSelfTalkTime(原对白,3,3,voice_WJyc_b_LYYW_05)','qs.SetFinish(the_root)'],
            finish_root=root,finish_callback='OnGBPFinish_1753',
            finish_callback_empty=functions['OnGBPFinish_1753']['empty'],
            interpretation='原客户端事件定义已找到；A链控制追逐演出，1826完成分支自身不检查A；未执行或观测SetFinish的运行结果。'),
        dependencies=dict(max_allowed_depth=1,explicit_script_load_calls=explicit_loads,
            same_package_dependency_entries_read=[],unresolved_global_helper_calls=['AddSelfTalkTime'],
            interpretation='正文没有require/dofile/loadfile/Loader.DoFile脚本加载调用；module是本模块声明。全局辅助函数未给出脚本路径，不据其名字猜依赖。'),
        observation_scope=dict(file_payload_entries_read=[393],other_packages_read=False,
            process_access=False,lua_executed=False,target_executed=False),
        actual_server_success_request=None,actual_server_success_response=None,
        actual_quest16502_settlement=None,completion_lock_preserved=True,
        remaining_gap='已取得1753原客户端Lua注册、初始化与SetFinish调用条件；SetFinish原生到服务端确认/任务结算的契约及真实成功响应尚未取证，不能据客户端请求解除完成锁。',
        historical_fields_preserved='旧135条native_evidence、11方法及此前未知字段均保留；本节补充正文证据，不回写历史null或生产。')


def resolve_native_finish_contract(lua_payload):
    prior_path=HERE/'cloud_mechanism_protocol_evidence.json'
    prior_raw=prior_path.read_bytes()
    if digest(prior_raw)!='0b8d6d88b161aaca59fc91803801e708e4bc277d33582dbc810c9292705b8892':
        raise ValueError('既有通用蓝图保存协议证据身份变化')
    prior=json.loads(prior_raw)
    native=[]
    for name,start,end,code in [
        ('finish_qs_name',0x55a85a8,0x55a85ab,False),
        ('finish_qs_namespace',0x2109830,0x2109abf,True),
        ('finish_qs_registration_loop',0x22465c2,0x22466d8,True),
        ('finish_qs_first_entry',0x53268d0,0x53268e0,False),
        ('finish_qs_table_end',0x5330700,0x5330710,False),
        ('finish_api_name',0x5599960,0x559996a,False),
        ('finish_api_registry',0x532edc0,0x532edd0,False),
        ('finish_lua_wrapper',0x222a0a0,0x222a137,True),
        ('finish_manager',0x2743570,0x2743810,True),
        ('finish_state_save_helper',0x2743dc0,0x274404c,True),
        ('finish_local_event_name',0x55d51f8,0x55d5202,False),
        ('finish_local_event_dispatch',0x1b2d150,0x1b2d2e1,True)]:
        row=resource.proof.evidence_range(name,start,end-start,name,code)
        if code and sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions'])!=row['size']:
            raise ValueError('SetFinish原生证据未完整解码：'+name)
        native.append(row)
    reused_ids=['name_0x345a','name_0x345b','blueprint_save_sender',
        'blueprint_save_response_registration','blueprint_save_response_handler']
    for name in reused_ids:
        row=next(row for row in prior['evidence'] if row['id']==name)
        raw=resource.proof.native.rd(int(row['va'],16),row['size'])
        if raw!=bytes.fromhex(row['bytes']):
            raise ValueError('既有通用保存证据不再符合原件：'+name)
        native.append(dict(row,sha256=digest(raw),reused_from=prior_path.name))
    return dict(
        source_scope='当前PE只读数据与已有历史text离线反汇编；不声称历史代码等于当前运行代码，未执行Lua或目标。',
        native_evidence=native,
        original_lua_callsite=dict(module=lua_payload['decoded_body']['module'],
            body_sha256=lua_payload['decoded_body']['sha256'],
            function='OnBPTriggerAreaEnter_1826',lines=[59,66],
            expression='qs.SetFinish(the_root)',argument_source='原正文local the_root = 1753',
            root=lua_payload['decoded_body']['root']),
        binding=dict(namespace='qs',namespace_setup_va='0x2109830',
            registration_loop_va='0x22465c2',table_base_va='0x53268d0',
            entry_stride=16,entry_ordinal=(0x532edc0-0x53268d0)//16,
            registry_va='0x532edc0',name_va='0x5599960',function_va='0x222a0a0',
            explanation='0x22465c5先构造qs表；循环按16字节读取名字/函数对并写入该表，不是仅凭同名字符串绑定。',
            argument_contract='恰好一个参数；接受数值tag3或可转数值的字符串tag4，转double后cvttsd2si为int32。',
            lua_return_values=0,
            return_interpretation='包装器返回0个Lua值；不是布尔成功值或服务端完成确认。'),
        direct_call_scope=dict(root_function='0x222a0a0',maximum_new_semantic_depth=2,
            first_layer=['0x2743570'],second_layer=['0x2743dc0','0x1b2d150'],
            argument_conversion_and_manager_accessor_not_recursed=True,
            stopped_edges=['0x2743fbd/0x2744000 -> 0x2696f90',
                '0x1b2d278 -> 0x71c990','0x27437e0 -> runtime listener vtable+8'],
            deeper_protocol_bytes='仅复用并复核此前已归档的发送/响应小区间；未新追发送器、编码器或服务端。'),
        local_effects=dict(manager_function='0x2743570',
            lookup='遍历管理器+0x18..+0x20的指针数组，以对象int32+0x20匹配Lua参数；无命中直接返回。',
            matched_write=dict(instruction_va='0x27435d3',object_offset='0x38',value=1,size=1),
            save_arguments=dict(call_va='0x27435e7',rcx='管理器指针',
                edx='管理器int32+0x164；业务字段名与运行值未恢复',r8d='原Lua参数int32，本正文为1753'),
            ordering='先写本地完成字节，再调用状态保存辅助函数；本地BP_FINISH不等待本段服务端响应。',
            event=dict(name='BP_FINISH',name_va='0x55d51f8',call_va='0x27436c2',
                dispatcher_va='0x1b2d150',argument_sources=['管理器int32+0x164','Lua参数int32'],
                argument_copy_sites=['0x1b2d1db..0x1b2d1dd','0x1b2d226..0x1b2d229'],
                downstream_dispatch_va='0x71c990',downstream_not_recursed=True),
            listeners=dict(type_key=19,type_key_hex='0x13',virtual_call_va='0x27437e0',
                virtual_slot=8,argument_dl=1,concrete_runtime_targets=None,
                interpretation='类型19集合中的非空对象被虚调用vtable+8；未恢复具体对象或将其等同OnGBPFinish_1753。')),
        save_request=dict(message_id=0x345a,message_id_hex='0x345a',
            name='CS_MSGID_YC_ENTITY_DATA_SAVE_REQ',sender_va='0x2696f90',
            confirmed_send_site='0x2697317',send_entry_va='0x2696c90',
            message_id_source='0x2697312 mov ecx,0x345a',
            body_source='0x269730d lea rdx,[rsp+0x40]，为保存发送器栈内本机结构',
            native_size=0x4c18,native_size_source='0x2697307 mov r8d,0x4c18',
            state_container_source='0x2743dc0由管理器+0x108查找/构造状态；命中容器经0x2743fbd传递，否则0x2744000传空容器；两支均到同一保存器。',
            wire_size=None,wire_field_layout=None,actual_request_bytes=None,
            limitation='只复用原发送区间；未新追容器序列化，不能把1753当成某个已确认线上字段或把0x4c18当包长。'),
        save_response=dict(message_id=0x345b,message_id_hex='0x345b',
            name='CS_MSGID_YC_ENTITY_DATA_SAVE_RSP',registration_va='0x1d5df1b',
            handler_va='0x2697380',return_value_source='已解码对象int32+4，0x26973b6读取',
            zero_path='0x26973bb跳0x26973c7并返回',
            nonzero_path='0x26973c2跳0x2660440',
            observed_response=None,quest16502_completion_proved=False,
            interpretation='通用蓝图数据保存的客户端响应消费者；返回0不等于16502任务结算成功。'),
        reused_protocol_evidence=dict(path=prior_path.as_posix(),sha256=digest(prior_raw),
            evidence_ids=reused_ids,all_reused_ranges_match_original_bytes=True,
            message_name_mappings=[row for row in prior['message_name_mappings']
                if row['message_id_hex'] in ('0x345a','0x345b')]),
        existing_server_handler_lookup=dict(scope='仅当前工作目录顶层*.py；未扫描快照、子目录或全盘。',
            command="rg -n --max-depth 1 -g '*.py' '0x345[aAbB]|1340[23]|entity_data_save|EntityDataSave' .",
            exit_code=1,matches=[],matched_handler=None,
            interpretation='此有限范围未命中可查处理器；不据此声称整个仓库不存在实现。'),
        conclusion='1753原正文确实调用qs.SetFinish(1753)：先本地标记/状态保存，再发本地BP_FINISH及监听器虚调用；复用证据确认保存发送0x345a并消费0x345b，不是独立任务成功回包。',
        remaining_gap='具体运行态监听器vtable+8目标、管理器+0x164运行值及保存结构线上字段未恢复；未观察真实请求/响应，未取得服务端1753/16502完成与结算契约。',
        can_complete_16502=False,completion_lock_preserved=True,
        target_executed=False,lua_executed=False,production_modified=False)


def resolve_save_request_argument_bridge():
    wire_path=HERE/'cloud_mechanism1753_client_evidence.json'
    wire_raw=wire_path.read_bytes()
    wire_sha='16c59f02ad585e6afeff9c495c619f2b6097f55a48861839f63502830179766d'
    if digest(wire_raw)!=wire_sha:
        raise ValueError('已核实保存wire字段证据身份变化')
    wire=json.loads(wire_raw)['blueprint_save_wire_contract']
    native=[]
    for name,start,end in [
        ('bridge_forward_rdx',0x7a05a0,0x7a05b0),
        ('bridge_identity_rcx',0x77e990,0x77e99b),
        ('bridge_compare_wrapper',0x7eab40,0x7eab6c),
        ('bridge_int32_less',0x7f5260,0x7f529c),
        ('bridge_outer_map_emplace',0x27808c0,0x2780a7e),
        ('bridge_outer_node_construct',0x278e9a0,0x278ea89),
        ('bridge_inner_set_insert',0x162e060,0x162e15e),
        ('bridge_inner_set_find',0x809100,0x809229),
        ('bridge_inner_set_attach',0x83bd20,0x83bdd5),
        ('bridge_known_loader',0x27425f0,0x274274d),
        ('bridge_sender_arguments',0x2696fba,0x2696fc0),
        ('bridge_sender_instance_flag',0x2697051,0x269705d),
        ('bridge_sender_plane',0x2697181,0x2697189),
        ('bridge_sender_rid',0x2697250,0x269725f)]:
        row=resource.proof.evidence_range(name,start,end-start,name,True)
        if sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions'])!=row['size']:
            raise ValueError('保存实参桥接证据未完整解码：'+name)
        native.append(row)
    loader=list(resource.proof.native.MD.disasm(resource.proof.native.rd(0x27425f0,349),0x27425f0))
    return dict(
        authority='历史text的两个有界业务函数及小STL助手；发送器只补主控已定位的四处字段/入口片段，未执行目标。',
        native_evidence=native,
        reused_evidence=dict(section='native_finish_contract.native_evidence',
            ids=['finish_manager','finish_state_save_helper'],
            helper_range=['0x2743dc0','0x274404c'],helper_size=652),
        wire_schema_reference=dict(path=wire_path.as_posix(),sha256=wire_sha,
            previous_schema_archive_sha256='cce0659a312139b0934ad3fb0a12ce1bf1ade8199f5bf10b6b5fd965561b32a0',
            section='blueprint_save_wire_contract',message_id=wire['request']['message_id'],
            schema_only_no_runtime_capture=True,
            reconciliation='主控仅补正上游runtime来源SHA并保留旧值；codec字段/32区间未改变。'),
        upstream_extract_reference=dict(path=(HERE/'cloud_mechanism1753_extract.py').as_posix(),
            previous_sha256='77fd47bf309a53fe22d417199a727e1f44228c3b185b21d316b537a043109a2e',
            sha256=digest((HERE/'cloud_mechanism1753_extract.py').read_bytes()),
            reason='上游已追加wire与来源补正；同步顶层sources该叶值，原证明正文保持。'),
        symbolic_arguments=dict(
            P=dict(expression='int32(manager+0x164)',read_va='0x27435e1',helper_register='edx',
                helper_entry_save_va='0x2743dc5',helper_stack='[rbp+0x6f]',actual_value=None),
            K=dict(expression='int32(Lua SetFinish argument)',lua_literal=1753,
                lua_source='native_finish_contract.original_lua_callsite',helper_register='r8d',
                helper_entry_save_va='0x2743dc0',helper_stack='[rbp+0x77]'),
            precondition='原0x2743570先找到+0x20等于K的对象才调用helper；本节不绕过该条件。'),
        outer_map=dict(manager_offset='0x108',key='P',node_key_offset='0x20',
            comparator='0x7eab40 -> 0x7f5260；比较两个int32有符号小于',
            existing_key_path='0x2743e00..0x2743e54双向比较找到等键节点。',
            missing_key_path=['0x2743e76..0x2743e89：P经identity取值到[rbp-0x61]',
                '0x2743ecc..0x2743ecf：复制P到pair起点[rbp-0x31]',
                '0x2743f14..0x2743f27：pair交0x27808c0并取返回节点',
                '0x27808ec..0x27808ef：复制pair的int32键',
                '0x278096a或0x27809bf调用0x278e9a0；0x278e9cb..0x278e9da将键写新节点+0x20'],
            node_value_set_offset='0x28',deduced_operation='outer_map[P]'),
        inner_set=dict(call_va='0x2743f54',helper_va='0x162e060',complete_helper_size=254,
            input='rcx=outer_node+0x28；r8=&K；rdx=insert result',
            key_copy='0x162e076..0x162e091保留K指针；0x162e0b9..0x162e0bb复制int32到新节点+0x20。',
            insert_path='0x162e0d8查等键；允许插入时0x162e102调用0x83bd20链接并增加集合计数，返回insert result。',
            duplicate_path='0x162e120..0x162e145释放未使用的新节点并返回原等键节点/false；不增添第二个K。',
            deduced_operation='outer_map[P].insert(K)',lua1753_is_inner_set_key=True),
        sender_field_mapping=dict(
            first_argument='rcx=manager+0x108；发送器0x2696fbd保存为r13',
            iPlane_id=dict(symbol='P',source='外map节点int32+0x20',copy_sites=['0x2697181','0x2697184']),
            iInst_id=dict(symbol='K',lua_literal=1753,source='内set节点int32+0x20',copy_sites=['0x2697051','0x2697054']),
            bFlag=dict(client_construction_constant=1,write_va='0x2697058',server_acceptance_proved=False),
            scope='这是所插入条目被发送器遍历/按容量生成时的符号字段映射；外map可含其他条目，未观察实际容器、容量分支或报文。'),
        rid_selection=dict(manager_offset='0x130',lookup_key='K',lookup_sites=['0x2743f70','0x2743f9a'],
            found='0x2743fb6将命中节点+0x28容器作为rdx传0x2696f90。',
            absent='0x2743fd2..0x2744000构造空容器作为rdx；不构造虚假RID。',
            sender_register='r12',bType_source='RID容器节点byte+0x28，0x2697250..0x2697254',
            ullRid_source='RID容器节点uint64+0x20，0x2697258..0x269725c',
            actual_entries=None),
        plane_source_boundary=dict(loader_va='0x27425f0',complete_loader_size=349,
            direct_memory_displacement_164_sites=[hex(i.address) for i in loader
                if any(o.type==3 and o.mem.disp==0x164 for o in i.operands)],
            observed_loader_flow='入口edx经ebx交0x256e2c0；返回对象+0x18/+0x28供0x2742667格式化路径，数据复制到入口rcx+0x30容器。',
            initializer_of_manager_164=None,equals_map10046_proved=False,
            stopped_edge='loader本体未直接读写+0x164；未扩查配置选择器、业务调用者或初始化器，因此P来源/运行值仍缺。'),
        scope=dict(business_functions=['0x2743dc0','0x27425f0'],
            sender_new_reads='只读主控已定位四处小片段，不重追完整发送器或codec。',
            allocator_and_tree_rotation_not_recursed=True,full_text_xref=False,package_scanning=False),
        actual_runtime=dict(iPlane_id=None,iInst_id=None,bFlag=None,rid_entries=None,request_bytes=None,response=None),
        historical_relation='本节仅补足native_finish_contract.save_request中原wire_field_layout/1753字段未知的符号映射；旧节原样保留，不补填其历史null。',
        remaining_gap='P的赋值来源及运行值、实际1753请求/响应、具体监听器和服务端16502结算仍未取证；bFlag=1只是客户端构造。',
        can_complete_16502=False,completion_lock_preserved=True,
        target_executed=False,lua_executed=False,production_modified=False)


def resolve_manager_initialization_boundary():
    native=[]
    for name,start,end,code in [
        ('manager_singleton_accessor',0x19e9ca0,0x19e9cff,True),
        ('manager_original_constructor',0x273eb40,0x273f79d,True),
        ('manager_direct_initialization',0x27404f0,0x274056e,True),
        ('manager_accessor_pdata',0x8a47918,0x8a47924,False),
        ('manager_constructor_pdata',0x8ab5130,0x8ab513c,False),
        ('manager_initialization_pdata',0x8ab5160,0x8ab5184,False),
        ('manager_initialization_entry_unwind',0x5c417e4,0x5c417ec,False),
        ('manager_initialization_body_unwind',0x5fac338,0x5fac350,False),
        ('manager_initialization_exit_unwind',0x5fac350,0x5fac360,False),
        ('manager_loading_map_event',0x54a4138,0x54a4138+len(b'EVENT_LOADING_MAP\0'),False),
        ('manager_loading_map_finish_event',0x54a2a60,0x54a2a60+len(b'EVENT_LOADING_MAP_FINISH\0'),False)]:
        row=resource.proof.evidence_range(name,start,end-start,name,code)
        if code and sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions'])!=row['size']:
            raise ValueError('管理器构造证据未完整解码：'+name)
        native.append(row)
    accesses=[]
    for row in native[:3]:
        for i in resource.proof.native.MD.disasm(bytes.fromhex(row['bytes']),int(row['va'],16)):
            for operand in i.operands:
                if operand.type==3 and operand.mem.disp==0x164:
                    accesses.append(dict(function=row['va'],va=hex(i.address),
                        instruction=i.mnemonic+' '+i.op_str,width=operand.size,access=operand.access))
    return dict(
        authority='实际SetFinish包装器访问器到原构造/直接初始化的两层静态代码；函数边界另以当前PE的pdata/CHAININFO核实，未执行目标。',
        native_evidence=native,
        reused_callsite=dict(section='native_finish_contract.native_evidence',id='finish_lua_wrapper',
            call_va='0x222a101',accessor_va='0x19e9ca0',manager_result_use_va='0x222a106'),
        accessor=dict(va='0x19e9ca0',complete_size=95,singleton_pointer_va='0x67f0780',
            existing_path='0x19e9cad读取全局非空指针后直接返回，不从当前地图或Lua参数计算P。',
            allocation=dict(call_va='0x19e9cce',allocator_global_va='0x67ed1b0',
                virtual_slot=8,requested_size=0x1c0,r8d=4),
            constructor=dict(call_va='0x19e9cde',target_va='0x273eb40'),
            publish_va='0x19e9ce4',
            direct_initialization=dict(call_va='0x19e9cee',target_va='0x27404f0'),
            interpretation='原分配非空路径构造对象、发布全局指针后初始化；静态全局地址不是所观察到的运行对象或P值。'),
        constructor=dict(va='0x273eb40',complete_size=3165,
            object_alias='0x273eb6c: rdi=rcx',zero_source='0x273eb84: xor r12d,r12d',
            field_164_write=dict(va='0x273ecf3',width=8,source='r12',construction_value=0,
                coverage='同时清零+0x164..+0x16b；SetFinish只读取起始int32。'),
            direct_field_164_accesses=accesses,
            interpretation='构造本体唯一直接+0x164访问为清零；不等于SetFinish时P=0，也不证明后续赋值来源或P=10046。'),
        direct_initialization=dict(va='0x27404f0',complete_size=126,
            pdata_fragments=[['0x27404f0','0x27404ff'],['0x27404ff','0x2740568'],['0x2740568','0x274056e']],
            chained_to_entry=True,direct_field_164_accesses=[],
            observed='以+0x10字节防重复初始化；0x274050d调用0x2740570，再清空+0x108和+0x130两容器。',
            internal_callee_not_read='0x2740570'),
        direct_candidates_not_inspected=[
            dict(kind='直接初始化的内部调用',source_va='0x274050d',target_va='0x2740570'),
            dict(kind='构造注册的地图加载回调',event='EVENT_LOADING_MAP',event_literal_va='0x54a4138',
                callback_pointer_va='0x273f07d',target_va='0x2741d20',register_va='0x273f18b'),
            dict(kind='构造注册的地图加载后回调',event='EVENT_LOADING_MAP_FINISH',event_literal_va='0x54a2a60',
                callback_pointer_va='0x273eee5',target_va='0x2741cf0',register_va='0x273eff7')],
        meaning_boundary=dict(confirmed_use='既有save_request_argument_bridge已证其起始int32作为保存外map键并写iPlane_id。',
            field_business_name=None,post_construction_assignment_source=None,actual_runtime_P=None,
            equals_map10046_proved=False,
            reason='本轮只确认构造清零，未读取候选函数；候选的注册名不证明其写此字段，也未排除内部调用的间接赋值。'),
        scope=dict(maximum_layers=2,accessor_layer=['0x19e9ca0'],
            construction_initialization_layer=['0x273eb40','0x27404f0'],
            candidate_bodies_read=[],loader_27425f0_reread=False,full_text_xref=False,package_scanning=False),
        can_complete_16502=False,completion_lock_preserved=True,
        target_executed=False,lua_executed=False,production_modified=False)


def resolve_manager_initialization_followup():
    entity=b'Data.BluePrint.BluePrintRuntimeTable.BluePrintEntity.BluePrintEntityTable\0'
    vine=b'Data.BluePrint.BluePrintRuntimeTable.BluePrintEntity.BluePrintVineTable\0'
    native=[]
    for name,start,end,code in [
        ('followup_config_initialization',0x2740570,0x2740773,True),
        ('followup_loading_map_finish',0x2741cf0,0x2741d18,True),
        ('followup_loading_map',0x2741d20,0x2741d48,True),
        ('followup_config_pdata',0x8ab5184,0x8ab5190,False),
        ('followup_loading_map_finish_pdata',0x8ab522c,0x8ab5238,False),
        ('followup_loading_map_pdata',0x8ab5238,0x8ab5244,False),
        ('followup_entity_table_literal',0x56120c0,0x56120c0+len(entity),False),
        ('followup_vine_table_literal',0x5612070,0x5612070+len(vine),False)]:
        row=resource.proof.evidence_range(name,start,end-start,name,code)
        if code and sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions'])!=row['size']:
            raise ValueError('初始化后继证据未完整解码：'+name)
        native.append(row)
    bodies=[]
    for row in native[:3]:
        start=int(row['va'],16);end=start+row['size']
        ins=list(resource.proof.native.MD.disasm(bytes.fromhex(row['bytes']),start))
        bodies.append(dict(va=row['va'],size=row['size'],last_instruction_va=hex(ins[-1].address),
            last_instruction=ins[-1].mnemonic,
            direct_field_164_accesses=[hex(i.address) for i in ins
                if any(o.type==3 and o.mem.disp==0x164 for o in i.operands)],
            external_direct_branches=[dict(va=hex(i.address),target=hex(i.operands[0].imm)) for i in ins
                if i.mnemonic.startswith('j') and i.operands[0].type==2 and not start<=i.operands[0].imm<end]))
    return dict(
        authority='只读已授权初始化入口和两处已注册地图回调的完整历史代码；以当前PE的三个pdata记录核对范围。',
        native_evidence=native,complete_bodies=bodies,
        prior_stage_relation='补充manager_initialization_boundary.direct_candidates_not_inspected：三个候选本体本轮已读；旧阶段字段与证据原样保留。',
        initialization=dict(va='0x2740570',caller_va='0x274050d',complete_size=515,
            manager_alias='0x2740590: r15=rcx',
            config_tables=[dict(literal_va='0x56120c0',literal=entity[:-1].decode('ascii'),
                    literal_reference_va='0x274059b',manager_vector_offset='0x48'),
                dict(literal_va='0x5612070',literal=vine[:-1].decode('ascii'),
                    literal_reference_va='0x2740686',manager_vector_offset='0x60')],
            data_flow='0x714ca0按原字符串查找，0x6fe7a0取数据；循环以40字节步长复制至两组向量。未将表名、计数或元素解释为P。',
            direct_field_164_accesses=[],additional_callee_bodies_read=[]),
        map_callbacks=dict(
            loading=dict(event='EVENT_LOADING_MAP',va='0x2741d20',complete_size=40,
                predicate_call_va='0x2741d30',write_va='0x2741d39',manager_offset='0x160',width=1,value=1),
            finished=dict(event='EVENT_LOADING_MAP_FINISH',va='0x2741cf0',complete_size=40,
                predicate_call_va='0x2741d00',write_va='0x2741d09',manager_offset='0x160',width=1,value=0),
            write_condition='两者仅在0x1cf9ee0返回al非零时写+0x160，并均返回eax=0。',
            predicate=dict(va='0x1cf9ee0',rcx_source='全局0x6ee5058所存指针',body_inspected=False),
            direct_field_164_accesses=[],
            interpretation='只证实相邻+0x160字节的条件切换；不能将其当作+0x164的地图/plane赋值。'),
        meaning_boundary=dict(post_construction_assignment_source=None,field_business_name=None,
            actual_runtime_P=None,equals_map10046_proved=False,
            conclusion='三个完整本体均无直接+0x164访问；尚未找到真实赋值指令或参数来源。',
            limitation='未追内部调用，不能把本体的直接访问排除扩大为所有间接副作用排除；不猜另一路写入者。'),
        scope=dict(initialization_body_read='0x2740570',fallback_callback_bodies_read=['0x2741d20','0x2741cf0'],
            additional_callee_bodies_read=[],maximum_extra_callee_layer=1,
            loader_27425f0_reread=False,full_text_xref=False,package_scanning=False,resource_payloads_read=False),
        can_complete_16502=False,completion_lock_preserved=True,
        target_executed=False,lua_executed=False,production_modified=False)


def resolve_manager_plane_assignment():
    native=[]
    for name,start,end,code in [
        ('plane_setter_complete_body',0x2741b50,0x2741ce9,True),
        ('plane_setter_actual_caller',0x1d10404,0x1d10415,True),
        ('plane_setter_pdata',0x8ab5220,0x8ab522c,False),
        ('plane_setter_unwind',0x5fac6b8,0x5fac6d0,False),
        ('scene_3fd_handler_complete_body',0x1d0f1b0,0x1d1131f,True),
        ('scene_3fd_handler_pdata',0x8a613a0,0x8a613ac,False),
        ('scene_3fd_registration',0x1d5333b,0x1d5334f,True),
        ('scene_3fd_registration_wrapper',0x1d507e0,0x1d50820,True),
        ('scene_imap_decoder',0x3933335,0x39333a1,True),
        ('scene_imap_debug',0x3933c25,0x3933c4b,True),
        ('scene_imap_literal',0x57b5944,0x57b594b,False)]:
        row=resource.proof.evidence_range(name,start,end-start,name,code)
        if code and sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions'])!=row['size']:
            raise ValueError('场景iMap条件赋值证据未完整解码：'+name)
        native.append(row)
    complete=[];register_writes=[]
    families={r:{r,r+'d',r+'w',r+'b'} for r in ('r13','r14','r15')}
    for row in (native[0],native[4]):
        start=int(row['va'],16);end=start+row['size']
        instructions=list(resource.proof.native.MD.disasm(bytes.fromhex(row['bytes']),start))
        complete.append(dict(va=row['va'],end=hex(end),size=row['size'],
            last_instruction_va=hex(instructions[-1].address),
            last_instruction=instructions[-1].mnemonic,
            external_direct_branches=[dict(va=hex(i.address),target=hex(i.operands[0].imm))
                for i in instructions if i.mnemonic.startswith('j') and i.operands[0].type==2
                and not start<=i.operands[0].imm<end]))
        if row['id']=='scene_3fd_handler_complete_body':
            for i in instructions:
                if i.address>0x1d10410:
                    break
                written={i.reg_name(r) for r in i.regs_access()[1]}
                for family,aliases in families.items():
                    if written & aliases:
                        register_writes.append(dict(va=hex(i.address),register_family=family,
                            instruction=i.mnemonic+' '+i.op_str))
    manifest_path=HERE.parent/'scene_candidate.manifest.json'
    manifest_raw=manifest_path.read_bytes()
    manifest_sha='10199c2658f47a7f616f39636c246a529c85850c5f59bb25cb61e181323a727c'
    if digest(manifest_raw)!=manifest_sha:
        raise ValueError('已核实场景解码schema来源身份变化')
    offsets=json.loads(manifest_raw)['decoded_memory_offsets']
    builder_path=HERE.parent/'build_scene_probe.py'
    builder_raw=builder_path.read_bytes()
    builder_schema=next(line.strip() for line in builder_raw.decode('utf-8').splitlines()
                        if 'decoded_memory_offsets=' in line)
    codec_path=HERE/'protocol'/'scene_base_codec.txt'
    supersedes=[]
    for section in ('manager_initialization_boundary','manager_initialization_followup'):
        for field,conclusion in [
            ('post_construction_assignment_source','0x3fd注册入口的原iMap经EDX交0x2741b50条件写入manager+0x164。'),
            ('field_business_name','manager+0x164承接原场景base.iMap；后续作为保存外map的P键。')]:
            supersedes.append(dict(path=section+'.meaning_boundary.'+field,
                historical_value=None,current_conclusion=conclusion))
    supersedes.append(dict(path='save_request_argument_bridge.plane_source_boundary.initializer_of_manager_164',
        historical_value=None,current_conclusion='0x2741bae条件写入；其值来自handler入口+0x654的原iMap。'))
    return dict(
        authority='历史text的完整条件写入者、完整3fd入口及精确codec/注册窗口；当前PE的pdata和原[iMap]字面量。只做静态取证。',
        native_evidence=native,complete_bodies=complete,
        supersedes=supersedes,
        historical_relation='所列旧null及旧阶段尚未找到赋值来源的说明保留为历史，不再代表当前静态来源结论；只补来源和业务字段链，不补运行值。',
        scene_schema_reference=dict(
            manifest=dict(path=manifest_path.as_posix(),sha256=manifest_sha),
            builder=dict(path=builder_path.as_posix(),sha256=digest(builder_raw),schema_line=builder_schema),
            codec_listing=dict(path=codec_path.as_posix(),sha256=digest(codec_path.read_bytes())),
            decoded_memory_offsets=dict(stInfo=offsets['stInfo'],map_id=offsets['map_id']),
            schema_only_no_observed_scene=True,builder_main_executed=False),
        selector_registration=dict(selector=0x3fd,handler='0x1d0f1b0',
            window=['0x1d5333b','0x1d5334f'],handler_lea_va='0x1d5333b',
            selector_va='0x1d53342',call_va='0x1d5334a',wrapper='0x1d507e0',
            wrapper_size=64,wrapper_preserved_arguments=dict(selector='edx -> esi',handler='r8 -> rdi'),
            wrapper_destinations=[dict(this_offset='0x50',call_va='0x1d507fb',target='0x38e4140'),
                dict(this_offset='0x168',tailjmp_va='0x1d5081b',target='0x38e4140')],
            scope='原静态注册绑定；未追内部树插入，也未观察实际分发。'),
        original_imap=dict(name='iMap',debug_literal='[iMap]',literal_va='0x57b5944',
            debug_read_va='0x3933c25',debug_literal_reference_va='0x3933c2b',
            base_offset='0x648',width=4,description='32位；本链从内存按int32读取。',
            decoder_window=['0x3933335','0x39333a1'],remaining_check_va='0x3933340',
            insufficient_branch=dict(va='0x3933344',target='0x39338ce',target_body_read=False),
            byte_copy=[dict(input_byte=3,base_offset='0x648',write_va='0x3933355'),
                dict(input_byte=2,base_offset='0x649',write_va='0x3933367'),
                dict(input_byte=1,base_offset='0x64a',write_va='0x3933379'),
                dict(input_byte=0,base_offset='0x64b',write_va='0x393338a')],
            wire_byte_order='big-endian',cursor_advance=4,cursor_advance_va='0x3933397',
            next_field_call='0x393339c -> 0x3932190；仅保留该调用指令，未展开'),
        entry_alias_chain=dict(entry='0x1d0f1b0',entry_rcx='解码后3fd结构指针',
            aliases=[dict(va='0x1d0f1ea',assignment='r15=entry_rcx'),
                dict(va='0x1d0f379',assignment='r14=entry_rcx+0xc；stInfo/base起点'),
                dict(va='0x1d0f48a',assignment='r13=r14+0x648=entry_rcx+0x654'),
                dict(va='0x1d1040c',assignment='edx=int32([r13])')],
            register_writes_before_setter=register_writes,
            stability='完整8559字节入口中检查R13/R14及D/W/B子寄存器的显式写入；两别名形成后至setter调用无再写。调用遵守Windows x64非易失寄存器契约。',
            r15_reused=True,r15_reuse_sites=['0x1d0f57a','0x1d0fbd0','0x1d0fc8f','0x1d0fd62'],
            r15_at_setter_is_not_entry_pointer=True,
            manager_accessor_call='0x1d10404 -> 0x19e9ca0',
            manager_result_use='0x1d10409: rcx=rax',setter_call='0x1d10410 -> 0x2741b50'),
        conditional_writer=dict(va='0x2741b50',end='0x2741ce9',size=409,
            input_aliases=dict(manager='rcx -> rdi',imap='edx -> esi'),
            predicate=dict(call_va='0x2741b7a',target='0x1cf9ee0',rcx_source='全局0x6ee5058所存指针',
                required='al!=0',body_read=False),
            different_value_guard=dict(compare_va='0x2741b87',required='int32(manager+0x164)!=esi'),
            unchanged_exit='谓词零或输入等于现值时跳0x2741ca1收尾；该路径不写字段、不调用loader或345c发送。',
            write=dict(va='0x2741bae',offset='0x164',width=4,source='esi；原handler.iMap'),
            loader=dict(field_read_va='0x2741be1',call_va='0x2741bea',target='0x27425f0',body_reread=False),
            request_345c=dict(condition='manager+0x30处begin != manager+0x38处end',
                selector=0x345c,send_va='0x2741c95',target='0x2696c90',body_size=4,local_body_int32=0,
                server_acceptance_proved=False),
            retained_tail=dict(first_ret='0x2741cb5',start='0x2741cb6',size=51,
                reachable_from='0x2741c43',call='0x2741cdf -> 0x2744850',rejoin='0x2741ce4 -> 0x2741c58'),
            unwind=dict(flags=2,chained=False)),
        save_outer_key_bridge=dict(
            reused_sections=['native_finish_contract','save_request_argument_bridge'],
            field_read_va='0x27435e1',helper='0x2743dc0',outer_map='manager+0x108',
            symbol='P',native_field='iPlane_id',sender_copy_sites=['0x2697181','0x2697184'],
            conclusion='handler 0x3fd的原iMap经entry+0x654 -> EDX -> 条件写入manager+0x164；此字段随后作为SetFinish保存外键P。',
            preservation='保留原SetFinish对象查找前置；已证Lua1753映射内set键K，bFlag=1仅客户端构造。'),
        actual_runtime=dict(handler_called=None,manager_object=None,iMap=None,iPlane_id=None,
            instance1753_request=None,response=None,quest16502_settlement=None),
        remaining_gap='已关闭原iMap字段名和条件赋值来源缺口；实际1753线上P值/报文、谓词运行结果、服务器接受及16502结算仍未观察。',
        scope=dict(full_business_bodies=['0x2741b50','0x1d0f1b0'],
            exact_registration_window=True,registration_wrapper_only=True,
            accessor_xref_rescan=False,full_text_xref=False,package_scanning=False,
            loader_27425f0_reread=False,predicate_body_read=False),
        equals_map10046_proved=False,can_complete_16502=False,completion_lock_preserved=True,
        target_executed=False,lua_executed=False,production_modified=False)


def build_evidence():
    snapshot_raw = resource.OUT.read_bytes()
    if digest(snapshot_raw) != SNAPSHOT_SHA:
        raise ValueError('历史1753资源快照身份变化')
    snapshot = json.loads(snapshot_raw)
    runtime_path = HERE / 'cloud_mechanism_runtime_evidence.json'
    runtime = json.loads(runtime_path.read_text('utf-8'))
    binding = runtime['map10046_cached_binary_evidence']['binding']
    if not binding['map10046_direct_binding_verified']:
        raise ValueError('缺已核实的10046直接绑定')
    sources = {}
    for name, path in [('current_disk_client', resource.proof.native.EXE_PATH),
                       ('historical_client_text', resource.proof.native.DUMP_PATH),
                       ('historical_client_map', resource.proof.native.MAP_PATH)]:
        with path.open('rb') as stream:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        if actual != snapshot['sources'][name]['sha256']:
            raise ValueError('原生证据原件身份变化：' + name)
        sources[name] = dict(path=path.as_posix(), size=path.stat().st_size, sha256=actual)
    for path in [Path(__file__), resource.OUT, runtime_path, HERE / 'story_xueyi_1753_audit.json',
                 HERE / 'cloud_mechanism1753_resource_resolution.py',
                 HERE / 'cloud_mechanism1753_extract.py', HERE / 'current_listen_static.py']:
        sources[path.name] = dict(path=path.as_posix(), sha256=digest(path.read_bytes()))
    wake = HERE.parent / 'story_cloud_wake.py'
    if digest(wake.read_bytes()) != WAKE_SHA:
        raise ValueError('story_cloud_wake.py偏离已知基线；需单独核对并行修改')
    indexes, archives = {}, {}
    for archive in ['SFC/Common.sfc', 'Cache/otherbin.sfc', 'SFC/TableBin.sfc']:
        indexes[archive], archives[archive] = resource.read_index(archive)
    native = []
    for name, start, end in [('startup_script_root', 0x1ce8d00, 0x1ce8f6e),
                             ('script_system_init', 0x2247cb0, 0x2247e82),
                             ('root_and_preload', 0x22491e0, 0x2249c73),
                             ('native_loadfile_registration', 0x2246c05, 0x2246f0a),
                             ('native_loadfile', 0x22468c0, 0x2246be7),
                             ('point_type_enum', ENUM_START, ENUM_END),
                             ('lua_qsdir', 0x2180db0, 0x2180ec2),
                             ('lua_qsfileexist', 0x2188400, 0x21884d1),
                             ('qsdir_vector_prefix', 0x20f0f50, 0x20f10f1),
                             ('directory_cursor_create', 0x6f67b0, 0x6f6873),
                             ('directory_cursor_next_backend', 0x734fc0, 0x735128),
                             ('directory_backend_selector', 0x72a820, 0x72a869),
                             ('gfs_iterator_constructor', 0x737670, 0x7378e1),
                             ('qsvfs_iterator_constructor_prefix', 0x736620, 0x73665d),
                             ('qswin_iterator_constructor_prefix', 0x735380, 0x7353bd),
                             ('gfs_iterator_entry_name', 0x7379e0, 0x737aba)]:
        row = resource.proof.evidence_range(name, start, end - start, name)
        if sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions']) != row['size']:
            raise ValueError('原生指令未完整消费：' + name)
        native.append(row)
    for name,start,end in [('gfs_directory_request',0x37d1af0,0x37d1d06),
                           ('gfs_process_bootstrap',0x72cd38,0x72cdd4),
                           ('gfs_shared_context',0x37d0c00,0x37d0e1a)]:
        row=resource.proof.evidence_range(name,start,end-start,name)
        if sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions'])!=row['size']:
            raise ValueError('GFS原生指令未完整消费：'+name)
        native.append(row)
    filesystem_types=[]
    mount_types=[]
    mount_imports=[]
    mount_call_imports=[]
    for relative,expected,ranges,types in [
        ('GameFileSystem_x64.exe','13a6a294930f1075a0f6d3ab8f718ba169b8edd689e0f6250cad7055c56caebd',
         [('gfs_worker_dispatch',0x140005c10,0x140005cc5,True),
          ('gfs_worker_jump_table',0x140006c78,0x140006cd8,False),
          ('gfs_directory_case10',0x14000628f,0x14000639d,True),
          ('gfs_directory_name_batch',0x140002510,0x140002620,True),
          ('gfs_vfs_library_load',0x14001b92e,0x14001b960,True),
          ('gfs_vfs_make_iterator',0x14001be90,0x14001bfd0,True),
           ('gfs_vfs_iterator_begin',0x14001c630,0x14001c682,True),
           ('gfs_mount_constructor',0x14001b8f0,0x14001bacc,True),
           ('gfs_mount_initialization_gate',0x140001614,0x14000167a,True),
           ('gfs_mount_base_enumeration',0x14001b560,0x14001b8e3,True)],
         [(0x140092210,'VFSFileSystem'),(0x140092270,'VFSFileIterator')]),
        ('DLL_X64/vfs_x64.dll','a2557232311bd7be0e3e16bd23e2bf6551ae8eccb4fabf6536bb3f3de9fcfb52',
         [('vfs_create_export',0x180024800,0x180024833,True),
          ('vfs_helper_constructor',0x18001ba20,0x18001ba61,True),
           ('vfs_helper_directory_first',0x180020a40,0x180020f16,True),
           ('mount_source_construct',0x18001cd18,0x18001cdda,True),
           ('mount_source_payload',0x18001ce4d,0x18001ce75,True),
           ('mount_source_insert',0x18001cfac,0x18001cfe4,True),
           ('mount_pair_copy',0x180027d30,0x180027d5b,True),
           ('mount_node_payload',0x180029080,0x1800290d8,True),
           ('mount_source_copy',0x180029580,0x180029604,True),
           ('mount_vfs_constructor_prefix',0x18000c000,0x18000c04a,True),
           ('mount_win_constructor',0x180029980,0x180029a16,True),
           ('mount_vfs_kind',0x180001880,0x180001886,True),
           ('mount_win_kind',0x18002a6c0,0x18002a6c3,True),
           ('mount_vfs_first_thunk',0x18000dd70,0x18000dd79,True),
           ('mount_vfs_first',0x1800153c0,0x180015603,True),
           ('mount_vfs_load',0x18000c320,0x18000c48b,True),
           ('mount_base_load',0x180012040,0x180012586,True),
           ('mount_base_header',0x1800106f0,0x1800107d6,True),
           ('mount_base_read_table',0x180012b60,0x180012c2c,True),
           ('mount_base_parse_names',0x1800111d0,0x180011830,True),
           ('mount_base_parse_fdt',0x1800107e0,0x1800111ce,True),
           ('mount_win_first',0x18002a570,0x18002a674,True),
           ('mount_win_find_first',0x1800296a0,0x180029860,True),
           ('mount_win_find_next',0x180029860,0x180029919,True),
           ('mount_win_root',0x18002a6d0,0x18002a78c,True),
           ('mount_vfs_magic',0x1800665d8,0x1800665dc,False),
           ('mount_win_glob',0x1800684d8,0x1800684dc,False),
            ('mount_call_helper_arguments',0x18001c7a0,0x18001c937,True),
            ('package_filter_registry',0x1800094d0,0x18000971a,True),
            ('package_aes_vtable',0x180062420,0x180062438,False),
            ('package_default_aes_key',0x1800662d0,0x1800662e6,False),
            ('package_aes_key_setup',0x1800010e0,0x1800011a9,True),
            ('package_key_copy',0x18003e7f0,0x18003e877,True),
            ('package_aes_decode',0x1800012d0,0x1800013b5,True),
            ('package_aes_tables',0x180033ac0,0x180033dbe,True),
            ('package_aes256_key_schedule',0x180033dc0,0x180034219,True),
            ('package_aes_decrypt_block',0x180035210,0x180036202,True),
            ('package_crc32',0x180001470,0x18000155a,True),
            ('package_crc32_table',0x180065c60,0x180066060,False)],
          [(0x1800683c8,'VFSHelper'),(0x180066508,'VFileSys'),
           (0x180068538,'WinFileSys')])]:
        path=resource.proof.native.ROOT/relative
        raw=path.read_bytes()
        if digest(raw)!=expected:
            raise ValueError('原文件系统PE身份变化：'+relative)
        sources[relative]=dict(path=path.as_posix(),size=len(raw),sha256=expected)
        pe=pefile.PE(data=raw,fast_load=True)
        for name,start,end,code in ranges:
            row=disk_range(pe,relative,name,start,end,code)
            if name.startswith(('mount_','gfs_mount_','package_')):
                row['file_offset']=pe.get_offset_from_rva(start-pe.OPTIONAL_HEADER.ImageBase)
            native.append(row)
        image_base=pe.OPTIONAL_HEADER.ImageBase
        for table,expected_type in types:
            locator=struct.unpack('<Q',pe.get_data(table-image_base-8,8))[0]
            signature,offset,cd,type_rva,hierarchy,self_rva=struct.unpack('<6I',pe.get_data(locator-image_base,24))
            type_address=image_base+type_rva
            name=pe.get_data(type_rva+16,100).split(bytes([0]))[0].decode('ascii')
            if signature!=1 or image_base+self_rva!=locator or name!='.?AV'+expected_type+'@@':
                raise ValueError('文件系统RTTI不符：'+expected_type)
            prefix='filesystem_'+expected_type
            mount_type=expected_type in ('VFileSys','WinFileSys')
            table_size=0x98 if mount_type else (0xb0 if expected_type=='VFSHelper' else 0x50)
            for suffix,start,end in [('vtable',table-8,table+table_size),
                                     ('locator',locator,locator+24),
                                     ('type',type_address,type_address+len(name)+17)]:
                native.append(disk_range(pe,relative,prefix+'_'+suffix,start,end,False))
            (mount_types if mount_type else filesystem_types).append(dict(
                source=relative,type_name=name,vtable_va=hex(table),
                locator_va=hex(locator),type_va=hex(type_address)))
        if relative=='GameFileSystem_x64.exe':
            for name,address in [('base_sentinel',0x140092158),('expansion',0x140092178),
                ('base_glob',0x140092148),('base_prefix',0x140092130),('extension',0x14009213c),
                ('empty_prefix',0x14009121d),('library',0x140092168),('create_name',0x1400920e8)]:
                literal=pe.get_data(address-image_base,32).split(bytes([0]))[0]
                row=disk_range(pe,relative,'gfs_mount_literal_'+name,address,address+len(literal)+1,False)
                row['file_offset']=pe.get_offset_from_rva(address-image_base)
                native.append(row)
            pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT']])
            for descriptor in pe.DIRECTORY_ENTRY_IMPORT:
                for item in descriptor.imports:
                    if item.address not in (0x1400890a0,0x1400890a8,0x140089118,0x140089120,
                                            0x140089128,0x140089478,0x140089648,0x140089650):
                        continue
                    name=item.name.decode('ascii')
                    row=disk_range(pe,relative,'gfs_mount_import_'+name,
                        image_base+item.hint_name_table_rva,
                        image_base+item.hint_name_table_rva+len(item.name)+3,False)
                    row['file_offset']=pe.get_offset_from_rva(item.hint_name_table_rva)
                    native.append(row)
                    mount_call_imports.append(dict(iat_va=hex(item.address),dll=descriptor.dll.decode('ascii'),
                        name=name,evidence_id=row['id']))
        if relative=='DLL_X64/vfs_x64.dll':
            pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_IMPORT']])
            for descriptor in pe.DIRECTORY_ENTRY_IMPORT:
                for item in descriptor.imports:
                    if item.address not in (0x18005d0d0,0x18005d0e0):
                        continue
                    name=item.name.decode('ascii')
                    row=disk_range(pe,relative,'mount_import_'+name,
                        image_base+item.hint_name_table_rva,
                        image_base+item.hint_name_table_rva+len(item.name)+3,False)
                    row['file_offset']=pe.get_offset_from_rva(item.hint_name_table_rva)
                    native.append(row)
                    mount_imports.append(dict(iat_va=hex(item.address),dll=descriptor.dll.decode('ascii'),
                        name=name,evidence_id=row['id']))
            for name,address in [('fdt',0x1800665e0),('names',0x180066720)]:
                literal=pe.get_data(address-image_base,128).split(bytes([0]))[0]
                native.append(disk_range(pe,relative,'mount_parse_'+name+'_literal',
                    address,address+len(literal)+1,False))
            pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY['IMAGE_DIRECTORY_ENTRY_EXPORT']])
            export=next(item for item in pe.DIRECTORY_ENTRY_EXPORT.symbols if item.name==b'CreateVFS')
            for name,offset,size in [('function_rva',export.address_offset,4),
                ('ordinal_index',export.ordinal_offset,2),('name',export.name_offset,len(export.name)+1)]:
                address=image_base+pe.get_rva_from_offset(offset)
                row=disk_range(pe,relative,'mount_call_export_'+name,address,address+size,False)
                row['file_offset']=offset
                native.append(row)
            mount_call_export=dict(name=export.name.decode('ascii'),ordinal=export.ordinal,
                function_va=hex(image_base+export.address),forwarder=export.forwarder,
                evidence_ids=['mount_call_export_'+name for name in ('function_rva','ordinal_index','name')])
    mount_call_paths=[]
    for relative in ['data_bas_0.vfs','data_exp.vfs']:
        path=resource.proof.native.ROOT/relative
        observed=dict(relative_path=relative,observed_path=path.as_posix(),exists=path.exists())
        if observed['exists']:
            with path.open('rb') as stream:
                header=stream.read(0x9c)
            if len(header)!=0x9c or header[:4]!=b'vfs ':
                raise ValueError('明确挂载候选的VFS头不符：'+relative)
            observed.update(file_size=path.stat().st_size,
                header=dict(file_offset=0,size=len(header),bytes=header.hex(),sha256=digest(header)),
                tables={name:dict(offset=struct.unpack_from('<Q',header,offset)[0],
                    size=struct.unpack_from('<I',header,offset+8)[0])
                    for name,offset in [('fdt',0x20),('names',0x2c)]},
                names_encryption_flag=header[0x5a])
            for table in observed['tables'].values():
                if table['offset']+table['size']>observed['file_size']:
                    raise ValueError('明确挂载候选的目录表越界：'+relative)
        mount_call_paths.append(observed)
    mount_callsite_resolution=dict(
        source='当前磁盘GameFileSystem_x64.exe和vfs_x64.dll；仅反向两层及直接路径枚举helper。',
        helper_mount=dict(vtable_va='0x1800683c8',slot=0x50,function_va='0x18001c7a0'),
        export=mount_call_export,
        direct_call_layers=[dict(layer=1,function_va='0x14001b8f0',
            mount_calls=['0x14001b9f1','0x14001ba77'],
            create_calls=['0x14001b95b','0x14001b982'],adapter_helper_offsets=[0x10,0x18],
            mounted_helper_offset=0x10),
            dict(layer=2,function_va='0x140001530',evidence_range='gfs_mount_initialization_gate',
                constructor_call_va='0x14000163f',sentinel='data_bas_0.vfs',
                sentinel_check_va='0x14000161d',condition='相对路径_access(path,0) != -1时才构建VFSFileSystem。')],
        path_sources=[dict(mount_call_va='0x14001b9f1',path='data_exp.vfs',
            path_source='PE字面量0x140092178，经0x14001b9c4的_access(path,0)检查。'),
            dict(mount_call_va='0x14001ba77',path=None,glob='data_bas_*.vfs',
                path_source='0x14001ba0b调用0x14001b560；FindFirstFileA/FindNextFileA返回的cFileName复制入字符串vector后逐项传入。',
                name_filter='排除目录；前9字符data_bas_及后缀.vfs不分大小写，中间部分必须为数字。')],
        mount_call_arguments=dict(rcx='VFSFileSystem+0x10保存的CreateVFS返回对象',
            rdx='上述相对包文件名的NUL结尾字符串指针',r8='0x14009121d指向空字符串',
            r9=0,stack_arg5_at_call_rsp_0x20=0,stack_arg6_at_call_rsp_0x28=1,
            helper_capture='0x18001c7d6/0x18001c7d9/0x18001c7dc分别保存r9/r8/rdx；两个字符串传0x18001d1b0规范化。',
            interpretation='空挂载前缀与相对包名均有静态实参；不是从本段配置或共享内存取得的绝对目录根。'),
        imports=mount_call_imports,
        exact_disk_path_observations=mount_call_paths,
        observation_scope=dict(root=resource.proof.native.ROOT.as_posix(),
            root_is_verified_target_working_directory=False,target_working_directory=None,
            directory_glob_executed=False,vfs_table_payloads_read=False,config_files_opened=[],
            statement='仅核对PE明确给出的两条相对路径在安装根下的存在性；存在文件只读156字节头。'),
        evidence_ids=[row['id'] for row in native if row['id'].startswith(('mount_call_','gfs_mount_'))],
        actual_mount_result=None,actual_1753_directory_entry=None,
        remaining_gap='安装根存在data_bas_0.vfs且头部给出NameTable/FDT偏移，但目标进程CWD及实际挂载成功未由两层静态调用证明；未枚举glob、读取目录表或关联1753。')
    default_key=bytes.fromhex(next(row['bytes'] for row in native
        if row['id']=='package_default_aes_key')).rstrip(b'\0')
    package_directory_decode=dict(
        source='当前磁盘vfs_x64.dll及安装根data_bas_0.vfs的两张已定位目录表；不执行目标。',
        key_source=dict(load_va='0x18000c320',default_branch_va='0x18000c36c',
            literal_va='0x1800662d0',literal=default_key.decode('ascii'),length=len(default_key),
            condition='R8为空或R9长度为0；已证GFS挂载实参R9=0。',
            registry_init_va='0x1800094d0',registry_key=3,
            registry_insert_va='0x1800096d9',key_setup_call_va='0x1800096e6',
            filter_vtable_va='0x180062420',decode_slot=0x10,decode_va='0x1800012d0',
            external_key_required_for_this_static_decode=False),
        algorithm=dict(key_setup_va='0x1800010e0',key_schedule_va='0x180033dc0',
            decrypt_block_va='0x180035210',name='AES-256-ECB',block_size=16,key_size=32,
            key_derivation='默认21字节原样复制到清零的32字节栈缓冲；无散列派生。',
            padding='载荷长度模16为1；末字节是0至15的裁剪量，前面逐16字节独立解密；不是PKCS#7。',
            iv=None,crc='标准CRC32：初值0xffffffff、反射表0xedb88320、结束取反；校验完整解密FDT行。'),
        fdt_layout=dict(framing='uint16载荷长度 + uint32明文CRC32 + AES载荷',
            copied_plain_format='<4IQBI',copied_plain_size=29,memory_entry_size=0x38,
            fields=[dict(plain_offset=p,memory_offset=m,format=f) for p,m,f in
                [(0,0,'<I'),(4,4,'<I'),(8,8,'<I'),(12,12,'<I'),(16,16,'<Q'),
                 (24,24,'<B'),(25,28,'<I')]],
            name_index_field=0,observed_plain_size=45,
            observed_uncopied_tail='本包每行+29至+44均为零；原解析器只复制前29字节，CRC仍覆盖45字节。',
            unnamed_field_semantics='除首字段名字索引外，本轮只记录原字段位置与值，不猜文件读取或解压语义。'),
        decoded=decode_package_directory(mount_call_paths[0],default_key),
        observation_scope=dict(explicit_package_only=True,table_payloads_read=True,
            file_content_payloads_read=False,other_packages_read=False,
            target_executed=False,lua_executed=False,actual_runtime_mount_proven=False),
        evidence_ids=[row['id'] for row in native if row['id'].startswith('package_')]+
            ['mount_vfs_load','mount_base_load','mount_base_parse_names','mount_base_parse_fdt',
             'gfs_mount_constructor'],
        actual_1753_runtime_registration=None,actual_success_body=None,
        remaining_gap='条件Lua路径在data_bas_0.vfs原目录中确实存在；本轮未读内容载荷，未证明该正文绑定1753或包含原服务端成功图，运行CWD/实际挂载与成功确认仍未取证。',
        historical_fields_preserved='既有mount来源/callsite、actual_target_file及完成证据字段保留原值；本节追加本轮目录表事实，不把候选路径或同号名字当成功证据。')
    package_lua_payload=decode_original_lua_payload(package_directory_decode,mount_call_paths[0])
    mount_source_resolution=dict(
        source='当前磁盘vfs_x64.dll的RTTI、vtable、指令及导入表；未加载或执行。',
        object_types=mount_types,
        branches=[dict(helper_call_va='0x180020cf3',kind=1,type_name='.?AVVFileSys@@',
            constructor_va='0x18000c000',kind_function_va='0x180001880',
            directory_slot_va='0x18000dd70',this_adjust=0x28,directory_function_va='0x1800153c0'),
            dict(helper_call_va='0x180020df3',kind=0,type_name='.?AVWinFileSys@@',
            constructor_va='0x180029980',kind_function_va='0x18002a6c0',
            directory_slot_va='0x18002a570',this_adjust=0,directory_function_va='0x18002a570')],
        mount_pointer_chain=[
            '0x18001cd64/0x18001cd9e构造两来源；0x18001cdcd经vtable+8加载，成功才进入0x18001ce4d。',
            '0x18001ce71把来源写payload+0x58；0x180027d30/0x180029580复制至pair+8。',
            '0x180029080把pair放node+0x18，payload位于node+0x20，来源因此位于node+0x78；0x18001cfdf插入挂载树。',
            '0x180020cb0/0x180020db0读取node+0x78；vtable+0x90的1/0决定两个+0x60调用分支。'],
        package_directory_index=dict(
            load_chain=['VFileSys vtable+8 -> 0x18000c320',
                '0x18000c3e7 -> 0x180012040，this=VFileSys+0x28',
                '0x1800122fd -> 0x1800106f0，读入base+0x30的头'],
            header_size=0x9c,header_magic_hex='76667320',header_magic_evidence_id='mount_vfs_magic',
            names=dict(header_offset_field=0x2c,offset_format='<Q',header_size_field=0x34,size_format='<I',
                header_encryption_flag=0x5a,read_call_va='0x180012372',parser_va='0x1800111d0',
                parse_call_va='0x18001239e',destination_base_offset=0xf0,
                framing='uint16长度＋载荷；flag=0直接拷贝，flag=1调用过滤器vtable+0x10；记录消费长度+2。',
                memory_entry_size=16),
            fdt=dict(header_offset_field=0x20,offset_format='<Q',header_size_field=0x28,size_format='<I',
                read_call_va='0x1800123d4',parser_va='0x1800107e0',parse_call_va='0x1800123ff',
                destination_base_offset=0xd0,
                framing='uint16长度＋uint32校验值＋过滤器载荷；过滤器返回后校验，记录消费长度+6。'),
            enumeration='0x180015401查base+0xd8目录树；0x1800154e0/0x1800154e6按子项首uint32索引base+0xf0的16字节名字记录。',
            known_archive_header_comparison=[dict(archive=name,
                source_pointer='/archives/'+name+'/header_hex',
                magic_hex=meta['header_hex'][:8],matches_vfs_magic=meta['header_hex'][:8]=='76667320')
                for name,meta in archives.items()],
            actual_mounted_archive_path=None,actual_1753_directory_entry=None,
            limitation='已知三份SFC均为SFC\\x1a头，不能直接作为本vfs头/FDT解析器输入；本分支传入的实际挂载文件及其原始头/表尚未定位。'),
        loose_directory_index=dict(root_base_offset=0x38,root_join_va='0x18002a6d0',
            first_va='0x1800296a0',next_va='0x180029860',glob='*.*',imports=mount_imports,
            limitation='仅证明WinFileSys按根路径和请求目录调用Windows枚举；未证明1753松散目录或文件存在。'),
        target_backend_selected=None,
        remaining_gap='需由真实挂载调用确定包载体或磁盘根路径，取得该源的目录项后才能关联1753；通用枚举不构成成功图证据。')
    backends=[]
    for constructor,vtable,expected in [(0x737670,0x5362500,'GFSFileIterator'),
                                        (0x736620,0x5362548,'QSVfsFileIterator'),
                                        (0x735380,0x5362590,'QSWinFileIterator')]:
        locator=struct.unpack('<Q',resource.proof.native.rd(vtable-8,8))[0]
        raw=resource.proof.native.rd(locator,24)
        signature,offset,cd,type_rva,hierarchy,self_rva=struct.unpack('<6I',raw)
        type_address=resource.proof.native.IB+type_rva
        name=resource.proof.native.string(type_address+16)
        if signature!=1 or resource.proof.native.IB+self_rva!=locator or name!='.?AV'+expected+'@@':
            raise ValueError('目录后端RTTI不符：'+expected)
        prefix='directory_backend_'+expected
        for suffix,address,size in [('vtable',vtable-8,72),('locator',locator,24),
                                    ('type',type_address,len(name)+17)]:
            native.append(resource.proof.evidence_range(prefix+'_'+suffix,address,size,prefix,False))
        backends.append(dict(constructor_va=hex(constructor),vtable_va=hex(vtable),
            locator_va=hex(locator),type_va=hex(type_address),type_name=name,
            evidence_ids=[prefix+'_'+suffix for suffix in ('vtable','locator','type')]))
    enums = item_types(bytes.fromhex(next(r['bytes'] for r in native if r['id']=='point_type_enum')))
    literals = {0x5507a48, 0x55a8218, 0x55a8258, 0x55a8078, 0x5611cf0, 0x558eb88, 0x558edc8}
    literals.update(int(row['literal_va'], 0) for row in enums['items'])
    for address in sorted(literals):
        text = resource.proof.native.string(address)
        native.append(resource.proof.evidence_range('literal_' + hex(address), address, len(text) + 1, text, False))
    for name,address,literal,function in [('qsdir_registration',0x5327800,0x558eb88,0x2180db0),
                                          ('qsfileexist_registration',0x5327dd0,0x558edc8,0x2188400)]:
        row=resource.proof.evidence_range(name,address,16,name,False)
        if struct.unpack('<QQ',bytes.fromhex(row['bytes']))!=(literal,function):
            raise ValueError('Lua目录入口注册身份不符：'+name)
        native.append(row)
    boot, lookups = {}, []
    for name, (frame, expected_sha) in BOOT_FILES.items():
        item, raw = resource.resource('SFC/Common.sfc', indexes['SFC/Common.sfc'], name)
        local = HERE / 'dungeons/event_chain/common_logic' / ('Common_' + str(frame) + '.lua')
        if raw is None or item['frame_offset'] != frame or digest(raw) != expected_sha or raw != local.read_bytes():
            raise ValueError('原包启动脚本正向校验失败：' + name)
        lookups.append(item)
        boot[name] = dict(resource=item, local_source=local.as_posix(),
            lines=[dict(line=n, text=line) for n, line in enumerate(raw.decode('utf-8-sig').splitlines(), 1)
                   if any(term in line for term in ['__ROOT_DIR__', 'loadRecursively', 'QSDir',
                         'LoadConfig', '__loadfile', 'function DoFile', 'Loader.DoFile',
                         'item_path', 'item.name', 'filePath', 'module(', '.lua'])])
    for archive in ['SFC/Common.sfc', 'Cache/otherbin.sfc']:
        for path in [BLUEPRINT_DIR + 'LoadConfig.lua', BLUEPRINT_DIR + resource.STEM + '.lua']:
            item, raw = resource.resource(archive, indexes[archive], path)
            item['role'] = 'proven_directory_config' if path.endswith('/LoadConfig.lua') else 'conditional_basename_only'
            if raw is not None:
                raise ValueError('发现新候选载体，需核对正文而不能沿用缺失结论：' + path)
            lookups.append(item)
    table, encoded = resource.resource('SFC/TableBin.sfc', indexes['SFC/TableBin.sfc'],
        resource.resolve(resource.LOGICAL, True))
    plain, envelope = resource.unwrap(encoded, 'BluePrintRuntimeTable')
    rows, parsed = resource.parse_blueprint(plain)
    target, = [row for row in rows if row['iCenterInstId'] == 1753]
    start, size = target['plain_offset'], target['plain_size']
    target.update(raw_hex=plain[start:start + size].hex(), sha256=digest(plain[start:start + size]))
    if target != snapshot['recovered_blueprint']['mechanism_1753'] or target['sha256'] != binding['object_sha256']:
        raise ValueError('原包1753对象与已核实地图绑定不一致')
    child_ids = [p['iInstId'] for p in target['points']]
    names = {row['value']: row['name'] for row in enums['items']}
    points = [dict(**p, native_type_name=names[p['eQSRuntimeBPItemType']]) for p in target['points']]
    config, encoded = resource.resource('SFC/TableBin.sfc', indexes['SFC/TableBin.sfc'],
        'Cache/Data/BluePrint/BluePrintRuntimeTable/BluePrintConfig/BluePrintRuntimeConfig.bin')
    config_plain, config_envelope = resource.unwrap(encoded, 'BluePrintRuntimeConfig')
    config_parsed = resource.parse_config(config_plain)
    if config_envelope['plain_sha256'] != snapshot['global_config']['envelope']['plain_sha256']:
        raise ValueError('全局RuntimeConfig身份变化')
    xml = []
    for known in runtime['original_configuration'][:4]:
        item, raw = resource.resource('Cache/otherbin.sfc', indexes['Cache/otherbin.sfc'], known['path'])
        if raw is None or digest(raw) != known['sha256'] or item['frame_offset'] != known['frame']:
            raise ValueError('原包场景配置身份变化：' + known['path'])
        checked = xml_references(raw, child_ids)
        if checked['exact_instance_value_matches']:
            raise ValueError('出现新子实例关联，需先分析而不能沿用排除结论')
        xml.append(dict(resource=item, decoded_sha256=digest(raw), **checked))
    trace = runtime['existing_material_reference_trace']
    if trace['exact_symbol_and_path_hits'] or trace['child_ids'] != child_ids:
        raise ValueError('既有Lua追踪结果与当前目标不一致')
    trace_reuse = dict(source=sources[runtime_path.name], pointer='/existing_material_reference_trace',
        trace_sha256=digest(json.dumps(trace, ensure_ascii=False, sort_keys=True).encode('utf-8')),
        files_checked_previously=trace['files_checked'], files_rescanned_this_pass=0,
        child_numeric_occurrences=trace['child_numeric_occurrences'], exact_symbol_and_path_hits=trace['exact_symbol_and_path_hits'],
        interpretation=trace['interpretation'])
    native=[row for row in native if not row['id'].startswith('package_')]+[
        row for row in native if row['id'].startswith('package_')]
    return dict(schema_version=1, subject='map10046 / blueprint1753 / quest16502 原始回调和结算证据',
        status='blocked_missing_1753_success_callback_and_settlement',
        written_files=[Path(__file__).as_posix(), OUT.as_posix()], sources=sources, archives=archives,
        scope=dict(offline_only=True, process_access=False, game_start=False, save_access=False,
            production_changed=False, shared_progress_changed=False, archive_indexes_read=3,
            eight_archive_search_repeated=False, graph_path_guesses=0, lua_executed=False),
        confirmed_binding=dict(prior_source=sources[runtime_path.name], prior_pointer='/map10046_cached_binary_evidence/binding',
            map10046_direct_binding_verified=True, binding=binding, resource=table, envelope=envelope,
            parsed=parsed, mechanism_1753=target, points_with_native_types=points),
        native_evidence=native, point_type_registration=enums, boot_sources=boot, exact_path_lookups=lookups,
        script_resolution=dict(startup_root='Data/Script/', blueprint_directory=BLUEPRINT_DIR,
            native_chain=['0x1ce8d70: Data/Script/', '0x1ce8e45 -> 0x2247cb0',
                '0x2247cf1 -> 0x22491e0', '0x2249479: __ROOT_DIR__ assignment',
                '0x22498ed / 0x22499d9: append Preload.lua'],
            original_preload='Data/Script/Preload.lua',
            loader_argument='原包Preload经目录枚举或LoadConfig形成路径；Loader.DoFile把filename原样传给原生loadfile。',
            native_loadfile='0x2246ea2/0x2246eaf注册loadfile -> 0x22468c0；该函数向0x6f4ed0传入路径并消费文件接口。',
            actual_target_file=None, conditional_basename=resource.STEM + '.lua',
            directory_enumeration=dict(
                source='当前PE注册指针与历史text反汇编；未执行客户端，不代表当前运行内存。',
                registrations=[dict(name='QSDir',table_va='0x5327800',function_va='0x2180db0'),
                               dict(name='QSFileExist',table_va='0x5327dd0',function_va='0x2188400')],
                chain=['0x2180e8c -> 0x20f0f50','0x20f0f8d -> 0x6f67b0，edx=4',
                       '0x6f6832 -> 0x734fc0',
                       '0x734fc0按0x72a820返回值与全局0x67ed204选择0x737670/0x736620/0x735380构造器'],
                file_exists_call='0x218848d -> 0x6f6e80，edx=0',
                evidence_ids=['qsdir_registration','qsfileexist_registration','lua_qsdir',
                              'lua_qsfileexist','qsdir_vector_prefix','directory_cursor_create',
                              'directory_cursor_next_backend'],
                backends=backends,
                gfs_entry_source=dict(request_call='0x737873 -> 0x37d1af0',
                    entry_name_getter='0x7379e0',
                    observed_layout='entry=(cursor+0x50整数-cursor+0x54整数)*0x209+cursor+0x5d；按NUL取名称。',
                    request_opcode=10, worker_source='GameFileSystem_x64.exe',
                    worker_dispatch='0x140005cb9的跳转表0x140006c78[10] -> 0x14000628f',
                    iterator_create='0x140006319调用文件系统vtable+0x30；VFSFileSystem实现0x14001be90创建VFSFileIterator。',
                    name_producer='0x140006382 -> 0x140002510；每条0x209字节，+0为目录标志，+1名称，+0x105第二字符串；最多0x55f条。',
                    vfs_provider='VFSFileIterator初始化0x14001c67c调用vfs_x64.dll提供者vtable+0xa8；VFSHelper实现0x180020a40再按挂载来源vtable+0x60枚举。',
                    filesystem_types=filesystem_types,
                    mount_source_resolution=mount_source_resolution,
                    mount_callsite_resolution=mount_callsite_resolution,
                    package_directory_decode=package_directory_decode,
                    package_lua_payload=package_lua_payload,
                    target_1753_entry=None,
                    evidence_ids=['gfs_iterator_constructor','gfs_iterator_entry_name',
                        'gfs_directory_request','gfs_process_bootstrap','gfs_shared_context',
                        'gfs_worker_dispatch','gfs_worker_jump_table','gfs_directory_case10',
                        'gfs_directory_name_batch','gfs_vfs_make_iterator','gfs_vfs_iterator_begin',
                        'vfs_create_export','vfs_helper_constructor','vfs_helper_directory_first']),
                coverage='三后端类型由当前PE的x64 RTTI核实；目标环境所选后端及实际1753目录项未知。',
                next_target='追真实挂载调用传入的VFS载体路径/磁盘根路径；包分支需原vfs头、NameTable和FDT。已有SFC哈希索引不等同于该目录表，1753实际目录项仍未知。'),
            limitation='模块名与文件名未证明一一对应；两包精确键未命中不排除其他VFS或归档。'),
        global_runtime_config=dict(resource=config, envelope=config_envelope, parsed=config_parsed,
            scope='完整消费的7字段全局配置仅含距离、特效、调试；无1753、脚本文件或graph边。'),
        original_map_child_crosscheck=xml, existing_lua_trace_reused=trace_reuse,
        native_finish_contract=resolve_native_finish_contract(package_lua_payload),
        save_request_argument_bridge=resolve_save_request_argument_bridge(),
        manager_initialization_boundary=resolve_manager_initialization_boundary(),
        manager_initialization_followup=resolve_manager_initialization_followup(),
        manager_plane_assignment=resolve_manager_plane_assignment(),
        graph_resolution=dict(actual_graph_entry=None, graph_to_1753_binding=None,
            inspected_blueprint_fields=['szName', 'iCenterInstId', 'bMapBluePrint', 'stLocation', 'm_vBluePrintPoint'],
            inspected_point_fields=['iInstId', 'eQSRuntimeBPItemType', 'bServerCfg', 'stLocation',
                'stRotation', 'iEntityId', 'iRadius', 'iAreaTolerateHeight'],
            gap='已解析蓝图5字段、子点8字段和全局RuntimeConfig7字段未给出graph路径或函数正文；未猜扩展名。'),
        completion_evidence=dict(generic_name_template='GamePlay.BluePrint.%s.OnGBPFinish_%d',
            actual_1753_registration=None, actual_1753_function_body=None, actual_success_callback=None,
            success_request=None, success_response=None, quest16502_settlement=None, runtime_entity_rid=None,
            can_complete_16502=False, completion_lock_preserved=True,
            excluded_as_success=['TriggerArea进入或到达', '倒计时', '通用OnGBPFinish命名',
                '通用创建或激活成功', 'DynamicActor名称或类型', '其他命名空间同号Lua/NPC记录']),
        exact_remaining_gaps=[
            '缺Data/BluePrint/BluePrintLua目录实际条目到1753模块正文的关联；条件文件名在Common/otherbin均未命中。',
            '缺绑定1753及14子点的原始Lua/graph注册和实际成功函数正文；既有92处同号Lua引用属于其他命名空间。',
            '缺实际成功条件到服务端确认及quest16502结算的证据；静态地图和资源身份不填补该缺口。'],
        unchanged_production=dict(path=wake.as_posix(), sha256=WAKE_SHA,
            parallel_parent_change='父级story_opening.py dream/master事务改动不归入本任务，不覆盖。'))


class CallbackResolutionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = build_evidence()

    def test_original_boot_entries_and_loader_chain(self):
        boot = self.evidence['boot_sources']
        self.assertEqual(len(boot), 3)
        self.assertEqual(boot['Data/Script/Preload.lua']['resource']['path_key'], '0x6da2b9b608a90509')
        self.assertIn('    loadRecursively(__ROOT_DIR__ .. "../BluePrint/BluePrintLua/")',
                      [r['text'] for r in boot['Data/Script/Preload.lua']['lines']])
        native = {r['id']: r for r in self.evidence['native_evidence']}
        self.assertEqual(bytes.fromhex(native['literal_0x5507a48']['bytes']), b'Data/Script/\0')
        calls = {i['va']: i['instruction'] for i in native['startup_script_root']['instructions']}
        self.assertEqual(calls['0x1ce8e45'], 'call 0x2247cb0')

    def test_actual_14_children_native_type_registration(self):
        points = self.evidence['confirmed_binding']['points_with_native_types']
        self.assertEqual(len(points), 14)
        self.assertEqual([p['iInstId'] for p in points if p['native_type_name'].endswith('_TriggerArea')],
                         [1755, 1757, 1763, 1765, 1803, 1826])
        self.assertEqual([p['iInstId'] for p in points if p['native_type_name'].endswith('_DynamicActor')],
                         [1759, 1761, 1767, 1769, 10400034, 10400035, 10400036, 10400037])
        self.assertTrue(all(not p['bServerCfg'] for p in points))

    def test_directory_enumeration_registration_and_observed_calls(self):
        native={row['id']:row for row in self.evidence['native_evidence']}
        for name,literal,function in [('qsdir_registration',0x558eb88,0x2180db0),
                                       ('qsfileexist_registration',0x558edc8,0x2188400)]:
            self.assertEqual(struct.unpack('<QQ',bytes.fromhex(native[name]['bytes'])),(literal,function))
        for name,address,instruction in [('lua_qsdir','0x2180e8c','call 0x20f0f50'),
                                         ('lua_qsfileexist','0x218848d','call 0x6f6e80'),
                                         ('qsdir_vector_prefix','0x20f0f8d','call 0x6f67b0'),
                                         ('directory_cursor_create','0x6f6832','call 0x734fc0')]:
            decoded={row['va']:row['instruction'] for row in native[name]['instructions']}
            self.assertEqual(decoded[address],instruction)
        observed={row['instruction'] for row in native['directory_cursor_next_backend']['instructions']}
        self.assertTrue({'call 0x737670','call 0x736620','call 0x735380'}<=observed)
        self.assertIsNone(self.evidence['script_resolution']['actual_target_file'])
        self.assertFalse(self.evidence['completion_evidence']['can_complete_16502'])
        directory=self.evidence['script_resolution']['directory_enumeration']
        self.assertEqual([row['type_name'] for row in directory['backends']],
                         ['.?AVGFSFileIterator@@','.?AVQSVfsFileIterator@@','.?AVQSWinFileIterator@@'])
        for row in directory['backends']:
            prefix='directory_backend_'+row['type_name'][4:-2]
            vtable=bytes.fromhex(native[prefix+'_vtable']['bytes'])
            self.assertEqual(struct.unpack_from('<Q',vtable)[0],int(row['locator_va'],0))
            locator=bytes.fromhex(native[prefix+'_locator']['bytes'])
            self.assertEqual(resource.proof.native.IB+struct.unpack_from('<I',locator,12)[0],
                             int(row['type_va'],0))
            self.assertEqual(bytes.fromhex(native[prefix+'_type']['bytes'])[16:-1].decode(),row['type_name'])
        self.assertIsNone(directory['gfs_entry_source']['target_1753_entry'])

    def test_gfs_directory_request_and_disk_producer_chain(self):
        native={row['id']:row for row in self.evidence['native_evidence']}
        instructions=lambda name:{i['va']:i['instruction'] for i in native[name]['instructions']}
        request=instructions('gfs_directory_request')
        self.assertEqual(request['0x37d1b64'],'mov dword ptr [rsi], 0xa')
        self.assertEqual(request['0x37d1b4f'],'imul rsi, r13, 0xaf130')
        table=bytes.fromhex(native['gfs_worker_jump_table']['bytes'])
        self.assertEqual(0x140000000+struct.unpack_from('<I',table,10*4)[0],0x14000628f)
        worker=instructions('gfs_directory_case10')
        self.assertEqual(worker['0x140006319'],'call qword ptr [rax + 0x30]')
        self.assertEqual(worker['0x140006382'],'call 0x140002510')
        self.assertEqual(worker['0x140006387'],'mov dword ptr [rdi + 0x130], eax')
        batch=instructions('gfs_directory_name_batch')
        self.assertEqual(batch['0x140002555'],'imul rsi, rax, 0x209')
        self.assertEqual(batch['0x14000257d'],'lea rcx, [rbp + 1]')
        self.assertEqual(batch['0x1400025b4'],'lea rcx, [rbp + 0x105]')
        self.assertEqual(batch['0x1400025d8'],'cmp edi, 0x55f')
        vtable=bytes.fromhex(native['filesystem_VFSFileSystem_vtable']['bytes'])
        self.assertEqual(struct.unpack_from('<Q',vtable,8+0x30)[0],0x14001be90)
        self.assertEqual(instructions('gfs_vfs_make_iterator')['0x14001bf7f'],'call 0x14001c630')
        self.assertEqual(instructions('gfs_vfs_iterator_begin')['0x14001c67c'],
                         'call qword ptr [rax + 0xa8]')
        helper=bytes.fromhex(native['filesystem_VFSHelper_vtable']['bytes'])
        self.assertEqual(struct.unpack_from('<Q',helper,8+0xa8)[0],0x180020a40)
        provider=instructions('vfs_helper_directory_first')
        self.assertEqual(provider['0x180020cf3'],'call qword ptr [rax + 0x60]')
        self.assertEqual(provider['0x180020df3'],'call qword ptr [r9 + 0x60]')
        producer=self.evidence['script_resolution']['directory_enumeration']['gfs_entry_source']
        self.assertEqual([r['type_name'] for r in producer['filesystem_types']],
                         ['.?AVVFSFileSystem@@','.?AVVFSFileIterator@@','.?AVVFSHelper@@'])
        self.assertIsNone(producer['target_1753_entry'])
        self.assertFalse(self.evidence['completion_evidence']['can_complete_16502'])

    def test_enum_rejects_truncation_and_disagreeing_value(self):
        native = next(r for r in self.evidence['native_evidence'] if r['id'] == 'point_type_enum')
        raw = bytearray.fromhex(native['bytes'])
        with self.assertRaisesRegex(ValueError, '不完整'):
            item_types(raw[:-1])
        struct.pack_into('<I', raw, 0x48b6f93 - ENUM_START + 1, 7)
        with self.assertRaisesRegex(ValueError, '双注册不一致'):
            item_types(raw)

    def test_bounded_missing_paths_and_runtime_config_scope(self):
        missing = [r for r in self.evidence['exact_path_lookups'] if 'role' in r]
        self.assertEqual(len(missing), 4)
        self.assertTrue(all(r['archive_offset'] is None for r in missing))
        self.assertEqual({r['path_key'] for r in missing}, {'0xdb587c2dd11edd45', '0x8b350887c68fba11'})
        config = self.evidence['global_runtime_config']
        self.assertEqual(config['envelope']['plain_sha256'], '9847bfac4ea23e8163c3b6e4a59e824cb36a743adf505bea955472e96fe23bf5')
        self.assertEqual(len(config['parsed']['fields']), 7)
        self.assertTrue(config['parsed']['fully_consumed'])
        self.assertIsNone(self.evidence['graph_resolution']['actual_graph_entry'])

    def test_same_actor_types_and_names_do_not_unlock_completion(self):
        maps = self.evidence['original_map_child_crosscheck']
        self.assertTrue(all(not row['exact_instance_value_matches'] for row in maps))
        self.assertEqual([len(row['same_actor_type_only']) for row in maps], [3, 0, 3, 0])
        completion = self.evidence['completion_evidence']
        for field in ['actual_1753_registration', 'actual_1753_function_body', 'actual_success_callback',
                      'success_request', 'success_response', 'quest16502_settlement']:
            self.assertIsNone(completion[field])
        self.assertFalse(completion['can_complete_16502'])
        self.assertTrue(completion['completion_lock_preserved'])

    def test_mount_sources_and_directory_index_contract(self):
        native={row['id']:row for row in self.evidence['native_evidence']}
        producer=self.evidence['script_resolution']['directory_enumeration']['gfs_entry_source']
        mounts=producer['mount_source_resolution']
        for row,branch in zip(mounts['object_types'],mounts['branches'],strict=True):
            self.assertEqual(row['type_name'],branch['type_name'])
            prefix='filesystem_'+row['type_name'][4:-2]
            table=bytes.fromhex(native[prefix+'_vtable']['bytes'])
            self.assertEqual(struct.unpack_from('<Q',table)[0],int(row['locator_va'],0))
            self.assertEqual(struct.unpack_from('<Q',table,8+0x60)[0],int(branch['directory_slot_va'],0))
            self.assertEqual(struct.unpack_from('<Q',table,8+0x90)[0],int(branch['kind_function_va'],0))
            locator=bytes.fromhex(native[prefix+'_locator']['bytes'])
            self.assertEqual(struct.unpack_from('<II',locator),(1,0))
            self.assertEqual(0x180000000+struct.unpack_from('<I',locator,12)[0],int(row['type_va'],0))
            self.assertEqual(bytes.fromhex(native[prefix+'_type']['bytes'])[16:-1].decode(),row['type_name'])
        for name,address,instruction in [
            ('vfs_helper_directory_first','0x180020cbd','cmp eax, 1'),
            ('vfs_helper_directory_first','0x180020dbd','test eax, eax'),
            ('mount_vfs_kind','0x180001880','mov eax, 1'),
            ('mount_win_kind','0x18002a6c0','xor eax, eax'),
            ('mount_source_construct','0x18001cd64','call 0x18000c000'),
            ('mount_source_construct','0x18001cd9e','call 0x180029980'),
            ('mount_source_construct','0x18001cdcd','call qword ptr [rax + 8]'),
            ('mount_source_payload','0x18001ce71','mov qword ptr [rbp - 0x48], rdi'),
            ('mount_node_payload','0x1800290a4','lea r8, [rax + 0x18]'),
            ('mount_source_copy','0x1800295f2','mov qword ptr [rdi + 0x58], rax'),
            ('mount_vfs_first_thunk','0x18000dd70','add rcx, 0x28'),
            ('mount_vfs_first_thunk','0x18000dd74','jmp 0x1800153c0'),
            ('mount_vfs_load','0x18000c3e7','call 0x180012040'),
            ('mount_base_header','0x18001073a','mov r9d, 0x9c'),
            ('mount_base_load','0x180012364','mov r8, qword ptr [rsi + 0x5c]'),
            ('mount_base_load','0x18001239e','call 0x1800111d0'),
            ('mount_base_load','0x1800123c6','mov r8, qword ptr [rsi + 0x50]'),
            ('mount_base_load','0x1800123ff','call 0x1800107e0'),
            ('mount_base_parse_names','0x1800115ef','add qword ptr [rbx + 8], 0x10'),
            ('mount_base_parse_fdt','0x180010b0c','lea rsi, [rsi + rax + 6]'),
            ('mount_vfs_first','0x180015401','mov r10, qword ptr [rcx + 0xd8]'),
            ('mount_vfs_first','0x1800154e2','shl rax, 4'),
            ('mount_vfs_first','0x1800154e6','add rax, qword ptr [rbp + 0xf0]'),
            ('mount_win_first','0x18002a5b7','call 0x1800296a0'),
            ('mount_win_find_first','0x1800297c2','call qword ptr [rip + 0x33908]'),
            ('mount_win_find_next','0x1800298a7','call qword ptr [rip + 0x33833]')]:
            instructions={row['va']:row['instruction'] for row in native[name]['instructions']}
            self.assertEqual(instructions[address],instruction)
        index=mounts['package_directory_index']
        self.assertEqual(bytes.fromhex(native['mount_vfs_magic']['bytes']),b'vfs ')
        self.assertEqual((index['names']['header_offset_field'],index['names']['header_size_field']),(0x2c,0x34))
        self.assertEqual((index['fdt']['header_offset_field'],index['fdt']['header_size_field']),(0x20,0x28))
        self.assertEqual(index['names']['header_encryption_flag'],0x5a)
        self.assertEqual(len(index['known_archive_header_comparison']),3)
        self.assertTrue(all(r['magic_hex']=='5346431a' and not r['matches_vfs_magic']
                            for r in index['known_archive_header_comparison']))
        self.assertIn(b'VFileSysBase::ParseFDT()',bytes.fromhex(native['mount_parse_fdt_literal']['bytes']))
        self.assertIn(b'VFileSysBase::ParseNameTable()',bytes.fromhex(native['mount_parse_names_literal']['bytes']))
        self.assertEqual(bytes.fromhex(native['mount_win_glob']['bytes']),b'*.*\0')
        self.assertEqual({r['iat_va']:r['name'] for r in mounts['loose_directory_index']['imports']},
                         {'0x18005d0d0':'FindFirstFileA','0x18005d0e0':'FindNextFileA'})
        for row in mounts['loose_directory_index']['imports']:
            self.assertEqual(bytes.fromhex(native[row['evidence_id']]['bytes'])[2:-1].decode(),row['name'])
        disk=(resource.proof.native.ROOT/'DLL_X64/vfs_x64.dll').read_bytes()
        for row in native.values():
            if row['id'].startswith('mount_') and 'file_offset' in row:
                start=row['file_offset']
                self.assertEqual(disk[start:start+row['size']],bytes.fromhex(row['bytes']))
        self.assertIsNone(index['actual_mounted_archive_path'])
        self.assertIsNone(index['actual_1753_directory_entry'])
        self.assertIsNone(mounts['target_backend_selected'])
        self.assertIsNone(producer['target_1753_entry'])
        self.assertIsNone(self.evidence['script_resolution']['actual_target_file'])
        self.assertFalse(self.evidence['completion_evidence']['can_complete_16502'])
        self.assertTrue(self.evidence['completion_evidence']['completion_lock_preserved'])

    def test_gfs_mount_calls_and_explicit_package_header(self):
        native={row['id']:row for row in self.evidence['native_evidence']}
        producer=self.evidence['script_resolution']['directory_enumeration']['gfs_entry_source']
        calls=producer['mount_callsite_resolution']
        table=bytes.fromhex(native['filesystem_VFSHelper_vtable']['bytes'])
        self.assertEqual(struct.unpack_from('<Q',table,8+0x50)[0],0x18001c7a0)
        self.assertEqual(calls['helper_mount']['slot'],0x50)
        self.assertEqual(struct.unpack('<I',bytes.fromhex(native['mount_call_export_function_rva']['bytes']))[0],0x24800)
        self.assertEqual(bytes.fromhex(native['mount_call_export_name']['bytes']),b'CreateVFS\0')
        self.assertEqual(calls['export']['function_va'],'0x180024800')
        self.assertIsNone(calls['export']['forwarder'])
        for name,address,instruction in [
            ('gfs_mount_initialization_gate','0x14000161d','call qword ptr [rip + 0x87e55]'),
            ('gfs_mount_initialization_gate','0x14000163f','call 0x14001b8f0'),
            ('gfs_mount_constructor','0x14001b95b','call rax'),
            ('gfs_mount_constructor','0x14001b960','mov qword ptr [rsi + 0x10], rbx'),
            ('gfs_mount_constructor','0x14001b982','call rax'),
            ('gfs_mount_constructor','0x14001b9d6','mov byte ptr [rsp + 0x28], 1'),
            ('gfs_mount_constructor','0x14001b9db','mov qword ptr [rsp + 0x20], rbp'),
            ('gfs_mount_constructor','0x14001b9e0','xor r9d, r9d'),
            ('gfs_mount_constructor','0x14001b9f1','call qword ptr [rax + 0x50]'),
            ('gfs_mount_constructor','0x14001ba0b','call 0x14001b560'),
            ('gfs_mount_constructor','0x14001ba77','call qword ptr [rax + 0x50]'),
            ('gfs_mount_base_enumeration','0x14001b5c4','call qword ptr [rip + 0x6db4e]'),
            ('gfs_mount_base_enumeration','0x14001b724','call qword ptr [rip + 0x6d9f6]'),
            ('mount_call_helper_arguments','0x18001c7d6','mov r15, r9'),
            ('mount_call_helper_arguments','0x18001c7d9','mov rsi, r8'),
            ('mount_call_helper_arguments','0x18001c7dc','mov r12, rdx')]:
            instructions={row['va']:row['instruction'] for row in native[name]['instructions']}
            self.assertEqual(instructions[address],instruction)
        for name,text in [('base_sentinel',b'data_bas_0.vfs'),('expansion',b'data_exp.vfs'),
            ('base_glob',b'data_bas_*.vfs'),('base_prefix',b'data_bas_'),('extension',b'.vfs'),
            ('empty_prefix',b''),('library',b'vfs_x64.dll'),('create_name',b'CreateVFS')]:
            self.assertEqual(bytes.fromhex(native['gfs_mount_literal_'+name]['bytes']),text+b'\0')
        imports={row['iat_va']:row['name'] for row in calls['imports']}
        self.assertEqual(imports['0x1400890a0'],'LoadLibraryA')
        self.assertEqual(imports['0x1400890a8'],'GetProcAddress')
        self.assertEqual(imports['0x140089118'],'FindFirstFileA')
        self.assertEqual(imports['0x140089120'],'FindNextFileA')
        self.assertEqual(imports['0x140089478'],'_access')
        self.assertEqual([row['layer'] for row in calls['direct_call_layers']],[1,2])
        self.assertEqual(calls['mount_call_arguments']['r9'],0)
        self.assertEqual(calls['mount_call_arguments']['stack_arg5_at_call_rsp_0x20'],0)
        self.assertEqual(calls['mount_call_arguments']['stack_arg6_at_call_rsp_0x28'],1)
        base,expansion=calls['exact_disk_path_observations']
        self.assertTrue(base['exists'])
        self.assertFalse(expansion['exists'])
        raw=bytes.fromhex(base['header']['bytes'])
        self.assertEqual((len(raw),raw[:4]),(0x9c,b'vfs '))
        self.assertEqual(digest(raw),base['header']['sha256'])
        self.assertEqual(base['header']['sha256'],'453ccd3bd4e039e82cb7b6fc19b5921a17229c0948a00900ed4b351e870dc5de')
        self.assertEqual(base['tables']['fdt'],dict(offset=335150080,size=7185805))
        self.assertEqual(base['tables']['names'],dict(offset=342335885,size=10791280))
        self.assertEqual(base['names_encryption_flag'],1)
        for row in calls['imports']:
            self.assertEqual(bytes.fromhex(native[row['evidence_id']]['bytes'])[2:-1].decode(),row['name'])
        for source in ['GameFileSystem_x64.exe','DLL_X64/vfs_x64.dll']:
            disk=(resource.proof.native.ROOT/source).read_bytes()
            for name in calls['evidence_ids']:
                row=native[name]
                if row['source']==source:
                    start=row['file_offset']
                    self.assertEqual(disk[start:start+row['size']],bytes.fromhex(row['bytes']))
        self.assertFalse(calls['observation_scope']['root_is_verified_target_working_directory'])
        self.assertFalse(calls['observation_scope']['directory_glob_executed'])
        self.assertFalse(calls['observation_scope']['vfs_table_payloads_read'])
        self.assertIsNone(calls['actual_mount_result'])
        self.assertIsNone(calls['actual_1753_directory_entry'])
        self.assertIsNone(producer['target_1753_entry'])
        self.assertFalse(self.evidence['completion_evidence']['can_complete_16502'])
        self.assertTrue(self.evidence['completion_evidence']['completion_lock_preserved'])

    def test_explicit_package_aes_names_fdt_and_targeted_paths(self):
        producer=self.evidence['script_resolution']['directory_enumeration']['gfs_entry_source']
        result=producer['package_directory_decode']
        native={row['id']:row for row in self.evidence['native_evidence']}
        self.assertEqual(len(native),135)
        self.assertEqual([row['id'] for row in self.evidence['native_evidence'][124:]],
                         result['evidence_ids'][:11])
        self.assertEqual(struct.unpack('<3Q',bytes.fromhex(native['package_aes_vtable']['bytes'])),
                         (0x180001060,0x1800011b0,0x1800012d0))
        self.assertEqual(bytes.fromhex(native['package_default_aes_key']['bytes']),
                         b'(VFS_DEFAULT_AES_KEY)\0')
        self.assertEqual(result['key_source']['length'],21)
        self.assertEqual(result['key_source']['registry_key'],3)
        self.assertFalse(result['key_source']['external_key_required_for_this_static_decode'])
        for name,address,instruction in [
            ('mount_vfs_load','0x18000c36c','lea rsi, [rip + 0x59f5d]'),
            ('mount_vfs_load','0x18000c373','mov edi, 0x15'),
            ('package_filter_registry','0x1800096d9','mov qword ptr [rbx + 0x20], rbp'),
            ('package_filter_registry','0x1800096e6','call 0x1800010e0'),
            ('package_aes_key_setup','0x180001110','xor eax, eax'),
            ('package_aes_key_setup','0x18000111d','lea edx, [rax + 0x20]'),
            ('package_aes_key_setup','0x180001141','call 0x18003e7f0'),
            ('package_aes_key_setup','0x180001160','call 0x180033dc0'),
            ('package_aes256_key_schedule','0x180033df6','mov dword ptr [rdi + 0x200], 0xe'),
            ('package_aes_tables','0x180033b2e','and cl, 0x1b'),
            ('package_aes_tables','0x180033bcd','xor cl, 0x63'),
            ('package_aes_decode','0x18000131d','cmp byte ptr [rax + rbx - 1], 0x10'),
            ('package_aes_decode','0x180001373','call 0x180035210'),
            ('package_aes_decode','0x180001378','add rsi, 0x10'),
            ('package_aes_decode','0x18000138a','sub rbx, rcx'),
            ('mount_base_parse_fdt','0x180010a21','call 0x180001470'),
            ('mount_base_parse_fdt','0x180010a2a','not edx'),
            ('mount_base_parse_fdt','0x180010a9d','mov ecx, dword ptr [rdi + 0x19]')]:
            instructions={row['va']:row['instruction'] for row in native[name]['instructions']}
            self.assertEqual(instructions[address],instruction)
        crc_table=[]
        for value in range(256):
            for _ in range(8):
                value=(value>>1)^(0xedb88320 if value&1 else 0)
            crc_table.append(value)
        self.assertEqual(struct.unpack('<256I',bytes.fromhex(native['package_crc32_table']['bytes'])),
                         tuple(crc_table))
        decoded=result['decoded']
        self.assertEqual(decoded['tables']['names'],dict(file_offset=342335885,size=10791280,
            sha256='6ee204f4f947917abaff55874d7c89f390ee7c6b07f0f0f3aa5dcbe6a084df75',
            records=130704,consumed=10791280,plain_length_range=[1,111],
            padding_values=list(range(16)),
            framed_plain_sha256='17109938d058d9739bbbeb94643d1b5891307d88100a6116b6f8a909f345f5db',
            crc_verified_rows=0))
        self.assertEqual(decoded['tables']['fdt'],dict(file_offset=335150080,size=7185805,
            sha256='cff2a6565c19f6af924050fba8445a00c8a3c4b3bd57f28a9aa7bdfce93d285c',
            records=130651,consumed=7185805,plain_length_range=[45,45],padding_values=[3],
            framed_plain_sha256='71f8a99cf4b310fba44f4e11f89f9cef2f2f8916297dc8eb8fb265d4d6e3a855',
            crc_verified_rows=130651))
        self.assertEqual((decoded['names_without_fdt'],decoded['duplicate_fdt_name_indices']),(53,0))
        hits=decoded['targeted_queries']
        self.assertEqual([row['name_index'] for row in hits['blueprint_directory']],[46])
        self.assertEqual([row['name_index'] for row in hits['conditional_lua_path']],[393])
        self.assertEqual([row['name_index'] for row in hits['numeric_1753_in_name']],[121991,122652])
        self.assertEqual([row['name_index'] for row in hits['wuzhongguiying_in_blueprint_directory']],
                         [393,394])
        self.assertEqual(decoded['blueprint_directory_children'],436)
        candidate=hits['conditional_lua_path'][0]
        self.assertEqual(candidate['path'],
            '\\DATA\\BLUEPRINT\\BLUEPRINTLUA\\LEVEL_51DXY_PLANES_521520_QUEST_WUZHONGGUIYING_1.LUA')
        self.assertEqual(candidate['fdt']['table_relative_offset'],21615)
        self.assertEqual(candidate['fdt']['plain_fields'],dict(
            at_0x04=4207,at_0x08=928,at_0x0c=2048,at_0x10=93118976,at_0x18=1,at_0x19=0))
        with Path(decoded['package_path']).open('rb') as stream:
            for rows in hits.values():
                for row in rows:
                    for frame in [row['name_frame'],row['fdt']]:
                        stream.seek(frame['file_offset'])
                        raw=stream.read(frame['size'])
                        self.assertEqual(raw,bytes.fromhex(frame['bytes']))
                        self.assertEqual(digest(raw),frame['sha256'])
        self.assertFalse(result['observation_scope']['file_content_payloads_read'])
        self.assertFalse(result['observation_scope']['actual_runtime_mount_proven'])
        self.assertIsNone(result['actual_1753_runtime_registration'])
        self.assertIsNone(result['actual_success_body'])
        self.assertIsNone(self.evidence['script_resolution']['actual_target_file'])
        self.assertFalse(self.evidence['completion_evidence']['can_complete_16502'])
        self.assertTrue(self.evidence['completion_evidence']['completion_lock_preserved'])

    def test_original_lua393_payload_registration_and_client_finish_boundary(self):
        producer=self.evidence['script_resolution']['directory_enumeration']['gfs_entry_source']
        result=producer['package_lua_payload']
        native={row['id']:row for row in result['native_evidence']}
        self.assertEqual(len(self.evidence['native_evidence']),135)
        self.assertEqual(len(native),16)
        self.assertEqual(struct.unpack('<2Q',bytes.fromhex(native['lua_cache_callback_vtable']['bytes'])),
                         (0x18000bfc0,0x18000bea0))
        self.assertEqual(struct.unpack('<3Q',bytes.fromhex(native['lua_filter1_vtable']['bytes'])),
                         (0x180019ee0,0x18002b910,0x18002ba60))
        self.assertEqual(bytes.fromhex(native['lua_block_magic']['bytes']),b'data')
        self.assertEqual(bytes.fromhex(native['lua_zlib_header_check_literal']['bytes']),
                         b'incorrect header check\0')
        self.assertEqual({row['iat_va']:row['name'] for row in result['imports']},
            {'0x18005d020':'CreateFileA','0x18005d028':'SetFilePointer','0x18005d048':'ReadFile'})
        for name,address,instruction in [
            ('lua_open_by_name','0x18000ddca','call 0x180015260'),
            ('lua_read_by_handle','0x18000e142','call 0x180001560'),
            ('lua_read_cache','0x180001760','call qword ptr [rax + 8]'),
            ('lua_cache_callback','0x18000bebf','call qword ptr [r10 + 0x98]'),
            ('lua_fdt_decode_branch','0x18000c997','mov r9d, dword ptr [r14 + 8]'),
            ('lua_fdt_decode_branch','0x18000c9b6','test dword ptr [r14 + 0xc], 0x800'),
            ('lua_fdt_decode_branch','0x18000c9c4','movzx edx, byte ptr [r14 + 0x18]'),
            ('lua_fdt_decode_branch','0x18000c9e5','cmp dword ptr [r14 + 0x1c], r10d'),
            ('lua_fdt_decode_branch','0x18000ca77','mov r8, qword ptr [r8 + 0x10]'),
            ('lua_fdt_decode_branch','0x18000ca85','call 0x180011830'),
            ('lua_fdt_decode_branch','0x18000caa2','mov r9d, dword ptr [r14 + 4]'),
            ('lua_fdt_decode_branch','0x18000cab1','call qword ptr [rax + 0x10]'),
            ('lua_package_block_read','0x1800118db','mov r9d, 0x10'),
            ('lua_package_block_read','0x180011913','imul eax, dword ptr [rbp - 0x1c]'),
            ('lua_package_block_read','0x180011973','lea r8, [rax + rbx + 0x10]'),
            ('lua_filter1_decode','0x18002bb77','mov dword ptr [rdi + 0x28], 0xf'),
            ('lua_filter1_decode','0x18002bba3','call 0x180039250'),
            ('lua_filter1_decode','0x18002bbaa','cmp eax, 1'),
            ('lua_zlib_header','0x1800393be','imul eax, eax, 0x1f'),
            ('lua_zlib_header','0x1800393ce','cmp al, 8'),
            ('lua_disk_read','0x1800046a6','call qword ptr [rip + 0x5899c]'),
            ('lua_disk_seek','0x180004778','call qword ptr [rip + 0x588aa]')]:
            instructions={row['va']:row['instruction'] for row in native[name]['instructions']}
            self.assertEqual(instructions[address],instruction)
        dll=(resource.proof.native.ROOT/'DLL_X64/vfs_x64.dll').read_bytes()
        for row in native.values():
            raw=dll[row['file_offset']:row['file_offset']+row['size']]
            self.assertEqual(raw,bytes.fromhex(row['bytes']))
            self.assertEqual(digest(raw),row['sha256'])
        self.assertEqual(result['directory_entry']['name_index'],393)
        self.assertEqual(result['block']['file_offset'],93118976)
        self.assertEqual((result['block']['sector_size'],result['block']['sectors'],
                          result['block']['next_block_offset'],result['block']['payload_capacity']),
                         (512,2,0,1008))
        self.assertFalse(result['block']['external_fragment_required'])
        payload=result['payload']
        packed=base64.b64decode(payload['body_archive']['data'],validate=True)
        self.assertEqual((payload['file_offset'],len(packed)),(93118992,928))
        self.assertEqual(digest(packed),'709996331e649824b5ff4e034b4f54fc5850fe282720490f7017c4d7a8e1bf40')
        self.assertEqual(digest(packed),payload['sha256'])
        with Path(payload['package_path']).open('rb') as stream:
            stream.seek(result['block']['file_offset'])
            self.assertEqual(stream.read(16),bytes.fromhex(result['block']['bytes']))
            self.assertEqual(stream.read(928),packed)
        body=zlib.decompress(packed)
        self.assertEqual(len(body),4207)
        self.assertEqual(digest(body),'1b62e75f976489290a85e8aec6f927f95d625d839a8ea5a7924ddb0f62730478')
        self.assertEqual(hex(zlib.adler32(body)),payload['adler32'])
        self.assertEqual(payload['adler32'],'0x97a2723e')
        self.assertTrue(payload['stream_eof'])
        self.assertEqual(payload['trailing_bytes'],0)
        decoded=result['decoded_body']
        self.assertEqual(decoded['sha256'],digest(body))
        self.assertEqual((decoded['root'],decoded['module']),
                         (1753,'GamePlay.BluePrint.'+resource.STEM))
        self.assertEqual((decoded['line_count'],decoded['lf'],decoded['crlf']),(111,111,111))
        functions=decoded['functions']
        self.assertEqual(len(functions),15)
        lines=body.decode('utf-8').splitlines()
        for row in functions.values():
            self.assertEqual(row['text'],'\n'.join(lines[row['line_start']-1:row['line_end']]))
            self.assertEqual(row['sha256'],digest(row['text'].encode('utf-8')))
        self.assertEqual([(row['event'],row['event_id']) for row in decoded['registrations']],
            [('RegisterBPTriggerAreaLeave',1803),('RegisterBPTriggerAreaLeave',1755),
             ('RegisterBPTriggerAreaEnter',1757),('RegisterBPTriggerAreaEnter',1763),
             ('RegisterBPTriggerAreaEnter',1765),('RegisterBPTriggerAreaEnter',1826),
             ('RegisterBPTimeTickEnd',6),('RegisterBPTimeTickEnd',10),
             ('RegisterBPTimeTickEnd',11),('RegisterBPTimeTickEnd',12)])
        self.assertTrue(all(row['root']==1753 and row['callback'].startswith(decoded['module']+'.')
                            for row in decoded['registrations']))
        self.assertIn('A = 0',functions['OnGScriptLoad']['text'])
        self.assertIn('B = 0',functions['OnGScriptLoad']['text'])
        self.assertTrue(functions['OnGBPInit_1753']['empty'])
        self.assertTrue(functions['OnGBPFinish_1753']['empty'])
        self.assertEqual(result['initialization']['prepared_actor_ids'],
                         [1761,1767,1769,1759,10400034,10400035,10400036,10400037])
        phases={row['function']:row for row in result['phase_evidence']}
        self.assertEqual([phases[name]['a_equality_guards'] for name in
            ['OnBPTriggerAreaLeave_1803','OnBPTriggerAreaLeave_1755','OnBPTriggerAreaEnter_1757',
             'OnBPTriggerAreaEnter_1763','OnBPTriggerAreaEnter_1765']],[[0],[1],[2],[3],[4]])
        self.assertEqual([row['time_tick_arguments'] for row in phases.values()
                          if row['time_tick_arguments']],[[[6,8]],[[10,3]],[[11,2]],[[12,1]]])
        for tick,actor in [(6,10400034),(10,10400035),(11,10400036),(12,10400037)]:
            source=functions['OnGBPTimeTickEnd_'+str(tick)]['text']
            self.assertIn('qs.ManPlayerCastSkill('+str(actor)+',202100048)',source)
            self.assertIn('A = (A + 1)',source)
        for name,target in [('OnBPTriggerAreaEnter_1757',1761),
                            ('OnBPTriggerAreaEnter_1763',1767),('OnBPTriggerAreaEnter_1765',1769)]:
            self.assertIn('qs.ReqNpcMoveToPos(1759,'+str(target)+')',functions[name]['text'])
        finish=functions['OnBPTriggerAreaEnter_1826']
        self.assertEqual((finish['line_start'],finish['line_end']),(59,66))
        self.assertEqual(phases['OnBPTriggerAreaEnter_1826']['quest_checks'],[[16502,1]])
        self.assertEqual(phases['OnBPTriggerAreaEnter_1826']['a_equality_guards'],[])
        self.assertIn('qs.DestroyDynamicActor(1759)',finish['text'])
        self.assertIn('qs.SetFinish(the_root)',finish['text'])
        self.assertEqual(body.count(b'qs.SetFinish('),1)
        self.assertEqual(result['dependencies']['explicit_script_load_calls'],[])
        self.assertEqual(result['dependencies']['same_package_dependency_entries_read'],[])
        self.assertEqual(result['observation_scope']['file_payload_entries_read'],[393])
        self.assertFalse(result['observation_scope']['other_packages_read'])
        self.assertFalse(result['observation_scope']['lua_executed'])
        self.assertFalse(result['observation_scope']['target_executed'])
        self.assertIsNone(result['actual_server_success_request'])
        self.assertIsNone(result['actual_server_success_response'])
        self.assertIsNone(result['actual_quest16502_settlement'])
        self.assertFalse(self.evidence['completion_evidence']['can_complete_16502'])
        self.assertTrue(self.evidence['completion_evidence']['completion_lock_preserved'])

    def test_native_setfinish_binding_local_save_request_and_response_boundary(self):
        result=self.evidence['native_finish_contract']
        native={row['id']:row for row in result['native_evidence']}
        self.assertEqual(len(native),17)
        self.assertEqual(len(self.evidence['native_evidence']),135)
        payload=self.evidence['script_resolution']['directory_enumeration']['gfs_entry_source']['package_lua_payload']
        self.assertEqual(len(payload['native_evidence']),16)
        self.assertEqual(result['original_lua_callsite']['body_sha256'],
                         '1b62e75f976489290a85e8aec6f927f95d625d839a8ea5a7924ddb0f62730478')
        self.assertEqual(result['original_lua_callsite']['root'],1753)
        for row in native.values():
            raw=resource.proof.native.rd(int(row['va'],16),row['size'])
            self.assertEqual(raw,bytes.fromhex(row['bytes']))
            self.assertEqual(digest(raw),row['sha256'])
            if 'instructions' in row:
                self.assertEqual(sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions']),len(raw))
        self.assertEqual(bytes.fromhex(native['finish_qs_name']['bytes']),b'qs\0')
        self.assertEqual(bytes.fromhex(native['finish_api_name']['bytes']),b'SetFinish\0')
        self.assertEqual(struct.unpack('<QQ',bytes.fromhex(native['finish_api_registry']['bytes'])),
                         (0x5599960,0x222a0a0))
        self.assertEqual(bytes.fromhex(native['finish_qs_table_end']['bytes']),bytes(16))
        for name,address,instruction in [
            ('finish_qs_namespace','0x2109840','lea rdx, [rip + 0x349ed61]'),
            ('finish_qs_namespace','0x2109a85','lea rdx, [rip + 0x349eb1c]'),
            ('finish_qs_registration_loop','0x22465c5','call 0x2109830'),
            ('finish_qs_registration_loop','0x22465ca','mov rsi, qword ptr [rip + 0x30e02ff]'),
            ('finish_qs_registration_loop','0x22465f0','mov r14, qword ptr [rax + r14 + 0x4f268d8]'),
            ('finish_qs_registration_loop','0x2246697','mov qword ptr [rax + 0x20], r14'),
            ('finish_qs_registration_loop','0x22466c3','shl rax, 4'),
            ('finish_lua_wrapper','0x222a0bb','cmp eax, 1'),
            ('finish_lua_wrapper','0x222a0d1','cmp eax, 3'),
            ('finish_lua_wrapper','0x222a0d6','cmp eax, 4'),
            ('finish_lua_wrapper','0x222a0fd','cvttsd2si ebx, xmm0'),
            ('finish_lua_wrapper','0x222a10b','call 0x2743570'),
            ('finish_lua_wrapper','0x222a110','xor eax, eax'),
            ('finish_manager','0x27435c0','cmp dword ptr [rcx + 0x20], edx'),
            ('finish_manager','0x27435d3','mov byte ptr [rcx + 0x38], 1'),
            ('finish_manager','0x27435e1','mov edx, dword ptr [r14]'),
            ('finish_manager','0x27435e7','call 0x2743dc0'),
            ('finish_manager','0x27436c2','call 0x1b2d150'),
            ('finish_manager','0x2743715','cmp dword ptr [rbx], 0x13'),
            ('finish_manager','0x27437de','mov dl, 1'),
            ('finish_manager','0x27437e0','call qword ptr [rax + 8]'),
            ('finish_state_save_helper','0x2743de8','lea rsi, [rcx + 0x108]'),
            ('finish_state_save_helper','0x2743fbd','call 0x2696f90'),
            ('finish_state_save_helper','0x2744000','call 0x2696f90'),
            ('finish_local_event_dispatch','0x1b2d1db','mov ecx, dword ptr [rbx]'),
            ('finish_local_event_dispatch','0x1b2d226','mov ecx, dword ptr [r14]'),
            ('finish_local_event_dispatch','0x1b2d278','call 0x71c990'),
            ('blueprint_save_sender','0x2697307','mov r8d, 0x4c18'),
            ('blueprint_save_sender','0x269730d','lea rdx, [rsp + 0x40]'),
            ('blueprint_save_sender','0x2697312','mov ecx, 0x345a'),
            ('blueprint_save_sender','0x2697317','call 0x2696c90'),
            ('blueprint_save_response_registration','0x1d5df22','mov edx, 0x345b'),
            ('blueprint_save_response_handler','0x26973b6','mov ecx, dword ptr [rbx + 4]'),
            ('blueprint_save_response_handler','0x26973bb','je 0x26973c7'),
            ('blueprint_save_response_handler','0x26973c2','jmp 0x2660440')]:
            instructions={row['va']:row['instruction'].strip() for row in native[name]['instructions']}
            self.assertEqual(instructions[address],instruction)
        self.assertEqual(bytes.fromhex(native['finish_local_event_name']['bytes']),b'BP_FINISH\0')
        self.assertEqual(result['binding']['entry_ordinal'],2127)
        self.assertEqual(result['binding']['lua_return_values'],0)
        self.assertEqual(result['direct_call_scope']['maximum_new_semantic_depth'],2)
        request=result['save_request']; response=result['save_response']
        self.assertEqual((request['message_id'],request['native_size'],response['message_id']),
                         (0x345a,0x4c18,0x345b))
        self.assertTrue(bytes.fromhex(native['name_0x345a']['bytes']).startswith(request['name'].encode()+b'\0'))
        self.assertTrue(bytes.fromhex(native['name_0x345b']['bytes']).startswith(response['name'].encode()+b'\0'))
        self.assertIsNone(request['wire_size'])
        self.assertIsNone(request['wire_field_layout'])
        self.assertIsNone(request['actual_request_bytes'])
        self.assertIsNone(response['observed_response'])
        self.assertIsNone(result['local_effects']['listeners']['concrete_runtime_targets'])
        self.assertFalse(response['quest16502_completion_proved'])
        self.assertFalse(result['can_complete_16502'])
        self.assertTrue(result['completion_lock_preserved'])
        self.assertFalse(result['target_executed'])
        self.assertFalse(result['lua_executed'])
        self.assertFalse(result['production_modified'])

    def test_written_evidence_matches_original_bytes(self):
        saved = json.loads(OUT.read_text('utf-8'))
        saved.pop('executed_validation', None)
        self.assertEqual(saved, self.evidence)
        for row in self.evidence['native_evidence']:
            self.assertEqual(digest(bytes.fromhex(row['bytes'])), row['sha256'])
        self.assertEqual(digest((HERE.parent / 'story_cloud_wake.py').read_bytes()), WAKE_SHA)


class SaveRequestArgumentBridgeTests(unittest.TestCase):
    def test_setfinish_symbolic_arguments_reach_save_fields_without_runtime_claim(self):
        result=resolve_save_request_argument_bridge()
        saved=json.loads(OUT.read_text('utf-8'))
        self.assertEqual(saved['save_request_argument_bridge'],result)
        native={r['id']:r for r in result['native_evidence']}
        for row in native.values():
            raw=resource.proof.native.rd(int(row['va'],16),row['size'])
            self.assertEqual(bytes.fromhex(row['bytes']),raw)
            self.assertEqual(row['sha256'],digest(raw))
            self.assertEqual(sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions']),len(raw))
        old={r['id']:r for r in saved['native_finish_contract']['native_evidence']}
        for name,address,instruction in [
            ('finish_manager','0x27435d7','lea r14, [r11 + 0x164]'),
            ('finish_manager','0x27435de','mov r8d, edx'),
            ('finish_manager','0x27435e1','mov edx, dword ptr [r14]'),
            ('finish_state_save_helper','0x2743dc5','mov dword ptr [rsp + 0x10], edx'),
            ('finish_state_save_helper','0x2743dc0','mov dword ptr [rsp + 0x18], r8d'),
            ('finish_state_save_helper','0x2743f4c','lea r8, [rbp + 0x77]'),
            ('finish_state_save_helper','0x2743f54','call 0x162e060'),
            ('bridge_forward_rdx','0x7a05aa','mov rax, qword ptr [rsp + 0x10]'),
            ('bridge_identity_rcx','0x77e995','mov rax, qword ptr [rsp + 8]'),
            ('bridge_int32_less','0x7f5281','jge 0x7f528c'),
            ('bridge_outer_map_emplace','0x27808ec','mov eax, dword ptr [r9]'),
            ('bridge_outer_node_construct','0x278e9da','mov dword ptr [rax], ecx'),
            ('bridge_inner_set_insert','0x162e0b9','mov ecx, dword ptr [rax]'),
            ('bridge_inner_set_insert','0x162e0bb','mov dword ptr [rbx], ecx'),
            ('bridge_inner_set_insert','0x162e102','call 0x83bd20'),
            ('bridge_inner_set_insert','0x162e15d','ret'),
            ('bridge_sender_plane','0x2697181','mov eax, dword ptr [rbx + 0x20]'),
            ('bridge_sender_instance_flag','0x2697051','mov eax, dword ptr [rdx + 0x20]'),
            ('bridge_sender_instance_flag','0x2697058','mov byte ptr [rsp + rcx + 0x50], 1')]:
            row=(old if name in old else native)[name]
            self.assertEqual({i['va']:i['instruction'].strip() for i in row['instructions']}[address],instruction)
        self.assertEqual(result['outer_map']['key'],'P')
        self.assertEqual(result['inner_set']['deduced_operation'],'outer_map[P].insert(K)')
        self.assertEqual(result['symbolic_arguments']['K']['lua_literal'],
                         saved['native_finish_contract']['original_lua_callsite']['root'])
        self.assertEqual(result['sender_field_mapping']['iInst_id']['lua_literal'],1753)
        self.assertEqual(result['sender_field_mapping']['bFlag']['client_construction_constant'],1)
        self.assertFalse(result['sender_field_mapping']['bFlag']['server_acceptance_proved'])
        self.assertEqual(result['plane_source_boundary']['direct_memory_displacement_164_sites'],[])
        self.assertFalse(result['plane_source_boundary']['equals_map10046_proved'])
        self.assertTrue(result['wire_schema_reference']['schema_only_no_runtime_capture'])
        self.assertTrue(all(v is None for v in result['actual_runtime'].values()))
        self.assertIsNone(result['symbolic_arguments']['P']['actual_value'])
        self.assertIsNone(result['rid_selection']['actual_entries'])
        self.assertFalse(result['can_complete_16502'])
        self.assertTrue(result['completion_lock_preserved'])
        self.assertFalse(result['target_executed'] or result['lua_executed'] or result['production_modified'])


class ManagerInitializationBoundaryTests(unittest.TestCase):
    def test_setfinish_accessor_constructor_zero_is_not_runtime_plane(self):
        result=resolve_manager_initialization_boundary()
        saved=json.loads(OUT.read_text('utf-8'))
        self.assertEqual(saved['manager_initialization_boundary'],result)
        native={r['id']:r for r in result['native_evidence']}
        for row in native.values():
            raw=resource.proof.native.rd(int(row['va'],16),row['size'])
            self.assertEqual(raw,bytes.fromhex(row['bytes']))
            self.assertEqual(row['sha256'],digest(raw))
            if 'instructions' in row:
                self.assertEqual(sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions']),len(raw))
        wrapper=next(r for r in saved['native_finish_contract']['native_evidence'] if r['id']=='finish_lua_wrapper')
        rows={'finish_lua_wrapper':wrapper,**native}
        for name,address,instruction in [
            ('finish_lua_wrapper','0x222a101','call 0x19e9ca0'),
            ('manager_singleton_accessor','0x19e9cc3','mov edx, 0x1c0'),
            ('manager_singleton_accessor','0x19e9cde','call 0x273eb40'),
            ('manager_singleton_accessor','0x19e9cee','call 0x27404f0'),
            ('manager_original_constructor','0x273eb84','xor r12d, r12d'),
            ('manager_original_constructor','0x273ecf3','mov qword ptr [rdi + 0x164], r12'),
            ('manager_original_constructor','0x273f79c','ret'),
            ('manager_direct_initialization','0x274050d','call 0x2740570'),
            ('manager_direct_initialization','0x274056d','ret')]:
            self.assertEqual({i['va']:i['instruction'].strip() for i in rows[name]['instructions']}[address],instruction)
        for name in ('manager_initialization_body_unwind','manager_initialization_exit_unwind'):
            raw=bytes.fromhex(native[name]['bytes'])
            self.assertEqual(raw[0]>>3,4)
            self.assertEqual(struct.unpack('<III',raw[-12:]),(0x23404f0,0x23404ff,0x58417e4))
        self.assertEqual(bytes.fromhex(native['manager_loading_map_event']['bytes']),b'EVENT_LOADING_MAP\0')
        self.assertEqual(bytes.fromhex(native['manager_loading_map_finish_event']['bytes']),b'EVENT_LOADING_MAP_FINISH\0')
        self.assertEqual([(r['va'],r['width']) for r in result['constructor']['direct_field_164_accesses']],
                         [('0x273ecf3',8)])
        self.assertEqual(result['constructor']['field_164_write']['construction_value'],0)
        self.assertEqual(result['direct_initialization']['direct_field_164_accesses'],[])
        self.assertEqual(result['scope']['candidate_bodies_read'],[])
        self.assertEqual(result['scope']['maximum_layers'],2)
        self.assertIsNone(result['meaning_boundary']['post_construction_assignment_source'])
        self.assertIsNone(result['meaning_boundary']['actual_runtime_P'])
        self.assertFalse(result['meaning_boundary']['equals_map10046_proved'])
        self.assertFalse(result['can_complete_16502'])
        self.assertTrue(result['completion_lock_preserved'])
        self.assertFalse(result['target_executed'] or result['lua_executed'] or result['production_modified'])


class ManagerInitializationFollowupTests(unittest.TestCase):
    def test_config_initialization_and_map_callbacks_do_not_directly_write_plane(self):
        result=resolve_manager_initialization_followup()
        saved=json.loads(OUT.read_text('utf-8'))
        self.assertEqual(saved['manager_initialization_followup'],result)
        native={r['id']:r for r in result['native_evidence']}
        for row in native.values():
            raw=resource.proof.native.rd(int(row['va'],16),row['size'])
            self.assertEqual(raw,bytes.fromhex(row['bytes']))
            self.assertEqual(row['sha256'],digest(raw))
            if 'instructions' in row:
                self.assertEqual(sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions']),len(raw))
        for name,begin,end,unwind in [
            ('followup_config_pdata',0x2740570,0x2740773,0x5fac360),
            ('followup_loading_map_finish_pdata',0x2741cf0,0x2741d18,0x5c3f9b0),
            ('followup_loading_map_pdata',0x2741d20,0x2741d48,0x5c3f9b0)]:
            self.assertEqual(struct.unpack('<III',bytes.fromhex(native[name]['bytes'])),
                             (begin-0x400000,end-0x400000,unwind-0x400000))
        for name,address,instruction in [
            ('followup_config_initialization','0x2740590','mov r15, rcx'),
            ('followup_config_initialization','0x27405e5','lea rcx, [r15 + 0x48]'),
            ('followup_config_initialization','0x27406c4','lea rcx, [r15 + 0x60]'),
            ('followup_loading_map','0x2741d30','call 0x1cf9ee0'),
            ('followup_loading_map','0x2741d39','mov byte ptr [rbx + 0x160], 1'),
            ('followup_loading_map_finish','0x2741d00','call 0x1cf9ee0'),
            ('followup_loading_map_finish','0x2741d09','mov byte ptr [rbx + 0x160], 0')]:
            self.assertEqual({i['va']:i['instruction'].strip() for i in native[name]['instructions']}[address],instruction)
        self.assertEqual([(b['size'],b['last_instruction']) for b in result['complete_bodies']],
                         [(515,'ret'),(40,'ret'),(40,'ret')])
        for body in result['complete_bodies']:
            self.assertEqual(body['direct_field_164_accesses'],[])
            self.assertEqual(body['external_direct_branches'],[])
        for table,name in zip(result['initialization']['config_tables'],
                              ('followup_entity_table_literal','followup_vine_table_literal')):
            self.assertEqual(bytes.fromhex(native[name]['bytes']),table['literal'].encode('ascii')+b'\0')
        self.assertEqual(result['scope']['additional_callee_bodies_read'],[])
        self.assertFalse(result['scope']['resource_payloads_read'])
        self.assertIsNone(result['meaning_boundary']['post_construction_assignment_source'])
        self.assertIsNone(result['meaning_boundary']['actual_runtime_P'])
        self.assertFalse(result['meaning_boundary']['equals_map10046_proved'])
        self.assertFalse(result['can_complete_16502'])
        self.assertTrue(result['completion_lock_preserved'])
        self.assertFalse(result['target_executed'] or result['lua_executed'] or result['production_modified'])


class ManagerPlaneAssignmentTests(unittest.TestCase):
    def test_original_scene_imap_conditionally_becomes_save_outer_key_without_runtime_claim(self):
        result=resolve_manager_plane_assignment()
        saved=json.loads(OUT.read_text('utf-8'))
        self.assertEqual(saved['manager_plane_assignment'],result)
        native={r['id']:r for r in result['native_evidence']}
        self.assertEqual(len(native),11)
        for row in native.values():
            raw=resource.proof.native.rd(int(row['va'],16),row['size'])
            self.assertEqual(raw,bytes.fromhex(row['bytes']))
            self.assertEqual(row['sha256'],digest(raw))
            if 'instructions' in row:
                self.assertEqual(sum(len(bytes.fromhex(i['bytes'])) for i in row['instructions']),len(raw))
        for name,sha in [
            ('plane_setter_complete_body','63e1b3c53f9d9c6f20cf2ab6261a5f9d0e86b68a3f2e55f5fcae2337ef46f98b'),
            ('scene_3fd_handler_complete_body','f3ac2851d9fa878d0b9f741d3cb067e6b21c14d261a37d0a74068427decb269d'),
            ('scene_3fd_registration_wrapper','8ded33a57750abc2f4a12042c9ca45ed55486d0d45cd408f2f4552610a184439'),
            ('scene_imap_decoder','0592f8b31311d4c0610c2d30068be359a5da7bd96c4865c3eee3a9f5e380a4a0'),
            ('scene_imap_debug','4762e8428292c9a538b3bdc35c15c63c85aa2d9d7265cbe214705c23a31e909b')]:
            self.assertEqual(native[name]['sha256'],sha)
        for name,address,instruction in [
            ('scene_3fd_registration','0x1d53342','mov edx, 0x3fd'),
            ('scene_3fd_registration','0x1d5334a','call 0x1d507e0'),
            ('scene_3fd_registration_wrapper','0x1d507f2','mov rdi, r8'),
            ('scene_3fd_registration_wrapper','0x1d507f5','add rcx, 0x50'),
            ('scene_3fd_registration_wrapper','0x1d507f9','mov esi, edx'),
            ('scene_3fd_registration_wrapper','0x1d507fb','call 0x38e4140'),
            ('scene_3fd_registration_wrapper','0x1d50800','lea rcx, [rbx + 0x168]'),
            ('scene_3fd_registration_wrapper','0x1d50807','mov r8, rdi'),
            ('scene_3fd_registration_wrapper','0x1d5080a','mov edx, esi'),
            ('scene_3fd_registration_wrapper','0x1d5081b','jmp 0x38e4140'),
            ('scene_imap_debug','0x3933c25','mov eax, dword ptr [rsi + 0x648]'),
            ('scene_imap_decoder','0x3933340','cmp rax, 4'),
            ('scene_imap_decoder','0x3933344','jb 0x39338ce'),
            ('scene_imap_decoder','0x3933350','movzx ecx, byte ptr [rcx + rax + 3]'),
            ('scene_imap_decoder','0x3933355','mov byte ptr [rdi + 0x648], cl'),
            ('scene_imap_decoder','0x3933362','movzx ecx, byte ptr [rcx + rax + 2]'),
            ('scene_imap_decoder','0x3933367','mov byte ptr [rdi + 0x649], cl'),
            ('scene_imap_decoder','0x3933374','movzx ecx, byte ptr [rcx + rax + 1]'),
            ('scene_imap_decoder','0x3933379','mov byte ptr [rdi + 0x64a], cl'),
            ('scene_imap_decoder','0x3933386','movzx ecx, byte ptr [rcx + rax]'),
            ('scene_imap_decoder','0x393338a','mov byte ptr [rdi + 0x64b], cl'),
            ('scene_imap_decoder','0x3933397','add qword ptr [rbx + 8], 4'),
            ('scene_3fd_handler_complete_body','0x1d0f1ea','mov r15, rcx'),
            ('scene_3fd_handler_complete_body','0x1d0f379','lea r14, [r15 + 0xc]'),
            ('scene_3fd_handler_complete_body','0x1d0f48a','lea r13, [r14 + 0x648]'),
            ('plane_setter_actual_caller','0x1d10404','call 0x19e9ca0'),
            ('plane_setter_actual_caller','0x1d10409','mov rcx, rax'),
            ('plane_setter_actual_caller','0x1d1040c','mov edx, dword ptr [r13]'),
            ('plane_setter_actual_caller','0x1d10410','call 0x2741b50'),
            ('plane_setter_complete_body','0x2741b6e','mov esi, edx'),
            ('plane_setter_complete_body','0x2741b70','mov rdi, rcx'),
            ('plane_setter_complete_body','0x2741b7a','call 0x1cf9ee0'),
            ('plane_setter_complete_body','0x2741b81','je 0x2741ca1'),
            ('plane_setter_complete_body','0x2741b87','cmp dword ptr [rdi + 0x164], esi'),
            ('plane_setter_complete_body','0x2741b8d','je 0x2741ca1'),
            ('plane_setter_complete_body','0x2741bae','mov dword ptr [rdi + 0x164], esi'),
            ('plane_setter_complete_body','0x2741be1','mov edx, dword ptr [rdi + 0x164]'),
            ('plane_setter_complete_body','0x2741bea','call 0x27425f0'),
            ('plane_setter_complete_body','0x2741c75','mov dword ptr [rsp + 0x60], ebp'),
            ('plane_setter_complete_body','0x2741c85','mov r8d, 4'),
            ('plane_setter_complete_body','0x2741c90','mov ecx, 0x345c'),
            ('plane_setter_complete_body','0x2741c95','call 0x2696c90'),
            ('plane_setter_complete_body','0x2741c43','je 0x2741cb6'),
            ('plane_setter_complete_body','0x2741cb5','ret'),
            ('plane_setter_complete_body','0x2741cdf','call 0x2744850'),
            ('plane_setter_complete_body','0x2741ce4','jmp 0x2741c58')]:
            self.assertEqual({i['va']:i['instruction'].strip() for i in native[name]['instructions']}[address],instruction)
        for name,address,target in [('scene_3fd_registration',0x1d5333b,0x1d0f1b0),
                                    ('scene_imap_debug',0x3933c2b,0x57b5944)]:
            row=next(i for i in native[name]['instructions'] if int(i['va'],16)==address)
            i=next(resource.proof.native.MD.disasm(bytes.fromhex(row['bytes']),address))
            self.assertEqual(i.address+i.size+i.operands[1].mem.disp,target)
        self.assertEqual(bytes.fromhex(native['scene_imap_literal']['bytes']),b'[iMap]\0')
        self.assertEqual(bytes.fromhex(native['scene_3fd_registration']['bytes']),
                         bytes.fromhex('4c8d056ebefbffbafd030000488bcee891d4ffff'))
        for name,begin,end,unwind in [('plane_setter_pdata',0x2741b50,0x2741ce9,0x5fac6b8),
                                    ('scene_3fd_handler_pdata',0x1d0f1b0,0x1d1131f,0x5e5f194)]:
            self.assertEqual(struct.unpack('<III',bytes.fromhex(native[name]['bytes'])),
                             (begin-0x400000,end-0x400000,unwind-0x400000))
        self.assertEqual(bytes.fromhex(native['plane_setter_unwind']['bytes'])[0]>>3,2)
        for body in result['complete_bodies']:
            self.assertEqual(body['external_direct_branches'],[])
        writes=result['entry_alias_chain']['register_writes_before_setter']
        for family,start in [('r14',0x1d0f379),('r13',0x1d0f48a)]:
            self.assertEqual([w for w in writes if w['register_family']==family and int(w['va'],16)>start],[])
        self.assertEqual([w['va'] for w in writes if w['register_family']=='r15'],
                         ['0x1d0f1ea','0x1d0f57a','0x1d0fbd0','0x1d0fc8f','0x1d0fd62'])
        self.assertEqual(result['scene_schema_reference']['decoded_memory_offsets'],dict(stInfo=12,map_id=0x654))
        self.assertEqual(12+0x648,0x654)
        self.assertTrue(result['scene_schema_reference']['schema_only_no_observed_scene'])
        self.assertFalse(result['scene_schema_reference']['builder_main_executed'])
        self.assertEqual(result['original_imap']['wire_byte_order'],'big-endian')
        self.assertEqual(result['original_imap']['cursor_advance'],4)
        self.assertEqual(result['conditional_writer']['retained_tail']['size'],51)
        old={r['id']:r for r in saved['native_finish_contract']['native_evidence']}
        self.assertEqual({i['va']:i['instruction'].strip() for i in old['finish_manager']['instructions']}['0x27435e1'],
                         'mov edx, dword ptr [r14]')
        self.assertEqual(saved['save_request_argument_bridge']['sender_field_mapping']['iPlane_id']['symbol'],'P')
        for replacement in result['supersedes']:
            value=saved
            for part in replacement['path'].split('.'):
                value=value[part]
            self.assertIsNone(value)
            self.assertIsNone(replacement['historical_value'])
        self.assertTrue(all(v is None for v in result['actual_runtime'].values()))
        self.assertFalse(result['equals_map10046_proved'] or result['can_complete_16502'])
        self.assertTrue(result['completion_lock_preserved'])
        self.assertFalse(result['target_executed'] or result['lua_executed'] or result['production_modified'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['write', 'verify'])
    args = parser.parse_args()
    actual = build_evidence()
    if args.mode == 'write':
        OUT.write_text(json.dumps(actual, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print('已写入', OUT.as_posix())
    else:
        saved = json.loads(OUT.read_text('utf-8'))
        saved.pop('executed_validation', None)
        if saved != actual:
            raise SystemExit('回调审计与原件复核不一致')
        print('原件与回调审计一致；1753完成锁保留')

"""只读复核伙伴效果证据；仅写本文件同名前缀的JSON和说明。"""
from pathlib import Path
import ast
import hashlib
import json
import mmap
import struct
import sys

HERE = Path(__file__).resolve().parent
CORE = HERE.parents[1]
sys.path[:0] = [str(CORE), str(CORE / 'static'), str(CORE / 'static/shenbing')]
from parse_deco_binary_headers import Reader
import current_listen_static as native

BUFF = 26623186
DECO = 11300013
STEM = Path(__file__).with_suffix('')
IDENTITIES = {}


def identity(path):
    path = Path(path).resolve()
    key = str(path)
    if key not in IDENTITIES:
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        IDENTITIES[key] = dict(path=key, bytes=path.stat().st_size, sha256=digest)
    return IDENTITIES[key]


def load(relative):
    path = CORE / relative
    identity(path)
    return json.loads(path.read_text(encoding='utf-8-sig'))


def prefix(raw, start):
    if start < 2 or raw[start - 2:start] != b'\x1f\0':
        raise ValueError('original SkillDeco row tag')
    reader = Reader(raw, start)
    row = dict(id=reader.number(), group_id=reader.number(),
               categories=reader.integers(), priority=reader.number(),
               fields=reader.integers(), type=reader.number(), scope=reader.number(),
               level_group_ids=reader.strings(), level_group_tip_ids=reader.strings(),
               skill_categories=reader.integers())
    row['numeric_prefix'] = list(struct.unpack_from('<fffffif', raw, reader.offset))
    data = raw[start:reader.offset + 28]
    return row, dict(row_prefix_bytes=len(data), tag_bytes=2,
                     raw_with_tag_hex=raw[start - 2:reader.offset + 28].hex(),
                     row_prefix_sha256=hashlib.sha256(data).hexdigest())


def native_location(va, size):
    for region in native.MAP['regions']:
        offset = va - region['va']
        if 0 <= offset and offset + size <= region['size']:
            return dict(path=str(native.DUMP_PATH), offset=region['off'] + offset,
                        provenance='historical saved memory region')
    return dict(path=str(native.EXE_PATH), offset=native.PE.get_offset_from_rva(va - native.IB),
                provenance='current disk PE; not live memory')


def code_span(va, length):
    raw = native.rd(va, length)
    if len(raw) != length:
        raise ValueError('unavailable saved code range ' + hex(va))
    instructions = []
    for ins in native.MD.disasm(raw, va):
        item = dict(va=hex(ins.address), raw_hex=ins.bytes.hex(),
                    mnemonic=ins.mnemonic, operands=ins.op_str)
        strings = []
        for operand in ins.operands:
            if operand.type == native.X86_OP_MEM and operand.mem.base == native.X86_REG_RIP:
                target = ins.address + ins.size + operand.mem.disp
                text = native.string(target)
                if text:
                    strings.append(dict(va=hex(target), text=text,
                                        **native_location(target, len(text) + 1)))
        if strings:
            item['rip_strings'] = strings
        instructions.append(item)
    return dict(va=hex(va), length=length, **native_location(va, length),
                sha256=hashlib.sha256(raw).hexdigest(), raw_hex=raw.hex(),
                instructions=instructions)


API_NAMES = {
    'native_buff_protocol.py': ['build_buff_add', 'build_buff_remove', 'build_buff_update'],
    'native_shared_buff_resources.py': ['definition', 'material'],
    'deco_protocol.py': ['merge_deco_ids', 'build_deco_sync', 'decode_deco_sync'],
    'native_entry_skills.py': ['EntrySkills.fresh_state', 'EntrySkills.add_buff',
                               'EntrySkills.operations', 'EntrySkills.clear', 'EntrySkills.reset'],
    'native_equipment_effects.py': ['project', 'row_overlay'],
    'native_shenbing_advanced.py': ['matches', 'capability_report'],
    'native_combat_effect_pipeline.py': ['quote', 'validate', 'committed'],
}


def interface_sources():
    result = []
    for name, wanted in API_NAMES.items():
        path = CORE / name
        source = path.read_text(encoding='utf-8-sig')
        lines = source.splitlines()
        tree = ast.parse(source)
        nodes = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
        for cls in tree.body:
            if isinstance(cls, ast.ClassDef):
                nodes.update({cls.name + '.' + node.name: node for node in cls.body
                              if isinstance(node, ast.FunctionDef)})
        for qualified in wanted:
            node = nodes[qualified]
            text = '\n'.join(lines[node.lineno - 1:node.end_lineno])
            result.append(dict(path=str(path), name=qualified, line=node.lineno,
                               end_line=node.end_lineno, signature=ast.unparse(node.args),
                               body_sha256=hashlib.sha256(text.encode('utf-8')).hexdigest()))
        identity(path)
    return result


def codec_probes():
    from native_buff_protocol import build_buff_add, build_buff_remove, build_buff_update
    from static.protocol.buff_codec_oracle import decode_remove
    from static.mall.emulate_empty_actor import CPU, OUTPUT
    from deco_protocol import build_deco_sync, build_deco_native_image, merge_deco_ids
    actor, instance = 0x1000000001234, 0x45530002
    packet = build_buff_remove(actor, BUFF, instance)
    removed = decode_remove(packet)
    assert removed == dict(target=actor, count=1, records=[dict(instance=instance, buff_id=BUFF)])
    update = build_buff_update(actor, BUFF, instance, 1234, layers=2)
    cpu = CPU(update[12:])
    assert cpu.run(0x3BF0DA0) == (0, len(update) - 12)
    update_fields = [cpu.read(OUTPUT + offset, size) for offset, size in
                     ((0, 8), (8, 4), (12, 4), (16, 4), (20, 4), (24, 2))]
    assert update_fields == [actor, 1, instance, BUFF, 1234, 2]
    unions = []
    for ids in (merge_deco_ids((251021110,), (DECO,)), merge_deco_ids((251021110,), ())):
        wire = build_deco_sync(actor, ids)
        cpu = CPU(wire[12:])
        assert cpu.run(0x3BF11C0) == (0, len(wire) - 12)
        expected = build_deco_native_image(actor, ids)
        assert cpu.bytes(OUTPUT, len(expected)) == expected
        unions.append(list(ids))
    assert merge_deco_ids((DECO, 251021110), ()) == (DECO, 251021110)
    add = build_buff_add(actor, BUFF, actor, instance, 1234)
    assert struct.unpack_from('>IQIBIHB', add, 24) == (BUFF, actor, instance, 0, 1234, 1, 0)
    return dict(mode='saved client CPU interpretation, no process/socket',
                remove=dict(decoder='0x3bf0940', decoded=removed, wire_hex=packet.hex()),
                update=dict(decoder='0x3bf0da0', decoded=update_fields, wire_hex=update.hex()),
                decorator=dict(decoder='0x3bf11c0', snapshots=unions, native_image_exact=True,
                               shared_source_id_retained=True),
                add=dict(check='wire layout only; ADD decoder not run', wire_hex=add.hex()),
                limit='Synthetic actor/instance/duration prove codec contracts only, not target ownership, duration or effect.')


def build():
    watched = [CORE / name for name in API_NAMES] + [
        CORE / 'native_partner_growth.py', CORE / 'partner_equipment_effects.py',
        HERE / 'test_partner_accessories.py', HERE / 'test_partner_protocol.py',
        HERE / 'test_partner_equipment_effects_20261125.py',
        CORE / 'static/test_native_buff_protocol.py', CORE / 'static/test_deco_protocol.py',
        CORE / 'SISTER_PARTNER_OFFLINE_RULES.txt', CORE / 'SISTER_PARTNER_REPAIR_CURRENT.txt']
    before = {str(path): dict(identity(path)) for path in watched}
    accessory = load('static/companions/accessory_resources.json')
    inventory = load('static/shenbing/deco_binary_inventory.json')
    enums = load('static/shenbing/deco_enums.json')
    assert (enums['DF_PENETRATION'], enums['DT_APPEND'], enums['DST_SKILL_CATEGORY']) == (72, 3, 1)
    table = Path(inventory['source'])
    identity(table)
    copies = []
    matches = {}
    with table.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as original:
        span = original[accessory['offset']:accessory['offset'] + accessory['length']]
        assert hashlib.sha256(span).hexdigest() == accessory['sha256']
        for entry in inventory['binary_records']:
            if entry['split_resource_name'] not in (
                'Data.Table.SkillLogical.SkillDecorator.SkillDecoTable_Retail',
                'Data.Table.SkillLogical.SkillDecorator.SkillDecoTablePartnerEquip'):
                continue
            path = CORE / 'static/shenbing' / entry['slice_file']
            stamp = identity(path)
            assert stamp['sha256'] == entry['sha256'] and stamp['bytes'] == entry['length']
            raw = path.read_bytes()
            assert raw == original[entry['offset']:entry['offset'] + entry['length']]
            start = 0
            while (start := raw.find(struct.pack('<I', DECO), start)) >= 0:
                at = start
                start += 4
                if raw[at - 2:at] != b'\x1f\0':
                    continue
                row, proof = prefix(raw, at)
                copies.append(dict(source_resource=entry['split_resource_name'], path=str(path),
                                   slice_row_offset=at, source_row_offset=entry['offset'] + at,
                                   row=row, **proof))
        for name, needle in (('buff_ascii', str(BUFF).encode()), ('deco_ascii', str(DECO).encode()),
                             ('buff_le32_raw_candidates', struct.pack('<I', BUFF))):
            hits = []
            start = 0
            while (at := original.find(needle, start)) >= 0:
                start = at + len(needle)
                begin, end = max(0, at - 96), min(len(original), at + len(needle) + 96)
                context = original[begin:end]
                hits.append(dict(offset=at, context_offset=begin, context_hex=context.hex(),
                                 context_sha256=hashlib.sha256(context).hexdigest(),
                                 context_utf8=context.decode('utf-8', errors='replace')))
            matches[name] = hits
    assert len(copies) == 2 and copies[0]['row'] == copies[1]['row']
    assert copies[0]['row_prefix_sha256'] == copies[1]['row_prefix_sha256']
    assert copies[0]['row']['fields'] == [72]
    assert copies[0]['row']['skill_categories'] == [318, 322, 316, 320]
    assert copies[0]['row_prefix_bytes'] == 88
    negative = []
    for kind in ('bad_tag', 'invalid_vector_count'):
        raw = bytearray.fromhex(copies[0]['raw_with_tag_hex'])
        if kind == 'bad_tag':
            raw[0] = 0
        else:
            struct.pack_into('<i', raw, 10, 257)
        try:
            prefix(raw, 2)
        except ValueError as error:
            negative.append(dict(case=kind, rejected=str(error)))
        else:
            raise AssertionError('invalid original prefix accepted ' + kind)
    advanced = load('static/shenbing/advanced_effect_catalog.json')
    capture = Path(advanced['source']['path'])
    assert identity(capture)['sha256'] == advanced['source']['sha256']
    captured = json.loads(capture.read_text(encoding='utf-8'))
    dispatch = captured['advanced']['field_dispatch']
    assert captured['advanced']['field_dispatch_error'] is None
    assert dispatch == advanced['field_dispatch'] and '72' not in dispatch
    shared = load('static/combat/shared_buff_resources.json')
    for relative, expected in shared['sources'].items():
        actual = identity(CORE / relative)
        assert (actual['sha256'], actual['bytes']) == (expected['sha256'], expected['bytes'])
    original_buff_capture = load('static/combat/5aa04bf06ca9409c98864b9e1849ac20_entry_buff_conditions.json')
    membership = [row for row in original_buff_capture['conditions']['membership_index'] if row['id'] == BUFF]
    assert membership == [dict(id=BUFF, group=BUFF)]
    from native_shared_buff_resources import material
    from native_shenbing_advanced import capability_report
    buff_material = material(BUFF)
    assert buff_material['definition'] is None and buff_material['native_id_present'] is True
    capability = capability_report([DECO])
    assert capability[DECO]['kind'] == 'unknown' and capability[DECO]['supported'] is False
    code = {}
    for name, va, length in (
        ('accessory_buff_vector_registration', 0x4820F37, 0x13E),
        ('accessory_deco_vector_registration', 0x4821CE1, 0x13E),
        ('deco_sync_receiver', 0x1D13C70, 0x145),
        ('deco_rebuild_and_scope', 0x370AF70, 0x2A0),
        ('deco_field_dispatch', 0x370BC52, 0xC8),
        ('buff_add_remove_registration', 0x1D53CC3, 0x2B),
        ('buff_add_receiver', 0x1D1B680, 0x240),
        ('buff_add_application', 0x2F8F340, 0x160),
        ('buff_remove_receiver_pair', 0x1D1B950, 0x58),
        ('buff_remove_instance_consumer', 0x2F8DC00, 0x140)):
        code[name] = code_span(va, length)
    assert native.rd(0x370BCFF, 3).hex() == '41ffd0'
    for va, encoded in ((0x370BC93, '747c'), (0x370BC99, '7c76'), (0x370BCF7, '7418')):
        assert native.rd(va, 2).hex() == encoded
    getter_sites = [0x333825D, 0x33475CF, 0x334CB3C, 0x334F182, 0x334F33C, 0x358E9B0, 0x358EB4F]
    getter = []
    for va in getter_sites:
        raw = native.rd(va, 5)
        assert raw[0] == 0xE8 and va + 5 + struct.unpack_from('<i', raw, 1)[0] == 0x4814500
        getter.append(code_span(va, 5))
    for path in (native.DUMP_PATH, native.MAP_PATH, native.EXE_PATH,
                 CORE / 'static/current_listen_static.py',
                 CORE / 'static/shenbing/parse_deco_binary_headers.py',
                 CORE / 'static/shenbing/advanced_effect_reader.py',
                 CORE / 'static/combat/entry_buff_condition_reader.py',
                 CORE / 'static/protocol/buff_codec_oracle.py',
                 CORE / 'static/mall/emulate_empty_actor.py',
                 CORE / 'static/companions/native_call_xrefs.py', Path(__file__)):
        identity(path)
    interfaces = interface_sources()
    probes = codec_probes()
    unchanged = {}
    for name, stamp in before.items():
        with Path(name).open('rb') as stream:
            after = hashlib.file_digest(stream, 'sha256').hexdigest()
        unchanged[name] = after == stamp['sha256']
    assert all(unchanged.values()), 'watched snapshot changed during independent analysis'
    result = dict(schema='partner-effect-runtime-evidence-20261125-v1',
                  method='REA evidence discipline applied to retained artifacts; Capstone and saved CPU only',
                  limits=['No current target was executed, attached, or observed.',
                          'Historical dump, historical resource capture and current disk PE are separate identities.',
                          'No production source, existing test, shared rules, save or service is modified.',
                          'Raw LE32 hits are candidates, not decoded Buff definitions.',
                          'No direct/indirect consumer completeness claim; seven getter call sites are bounded evidence.'],
                  accessory_rows=[r for r in accessory['rows'] if r.get('iID') in ('348', '486')],
                  accessory_xml_range={k:accessory[k] for k in ('offset', 'length', 'sha256')},
                  table_search=matches, decorator_prefixes=copies, negative_prefix_checks=negative,
                  field_dispatch=dict(capture=str(capture), captured_client_exe_sha256=captured['exe_sha256'],
                                      entries=dispatch, error=None, missing_field=72,
                                      conclusion='field72 has no handler in this retained client map; server behavior remains unknown'),
                  buff=dict(membership=membership, material=buff_material,
                            original_callback_offsets=original_buff_capture['conditions']['function_offsets']),
                  source_interfaces=interfaces, existing_decorator_capability=capability,
                  code_spans=code, accessory_getter_direct_sites=getter, codec_probes=probes,
                  parser_validation_history=[
                      dict(result='failed', cause='split-name suffix selection omitted SkillDecoTablePartnerEquip',
                           location='assert len(copies) == 2'),
                      dict(result='passed', correction='exact original Retail and PartnerEquip resource names',
                           scope='independent parser only; no production behavior failure claimed')],
                  watched_snapshot=dict(scope='from this parser invocation start to finish', unchanged=unchanged),
                  first_party_gaps=[
                      dict(id='buff_definition', target=BUFF,
                           required='Original Buff C0 prefix, nine QS callbacks 28..68, behavior dependencies and lifetime producer; membership is insufficient.'),
                      dict(id='scene_owner', targets=['accessory+0xC50', 'accessory+0xD58'],
                           required='Original consumer from scene admission/equip change/exit to add/remove, with actor/source, instance identity, lifetime and all-source ownership rules.'),
                      dict(id='decorator_event_consumer', target=DECO, field=72, categories=[318,322,316,320],
                           required='Original authoritative field72 event consumer or bytecode, including trigger/RNG/CD/target/child-skill and removal. The retained client map lacks field72; prose does not supply execution.')],
                  sources=list(IDENTITIES.values()))
    return result


def report(result):
    return f'''伙伴装备效果运行链独立证据（20261125命名，按实际文件身份复核）

结论：已定位可复用的协议与状态机制，尚无足够一手证据把26623186或11300013接入原战斗效果。
本工具只读保留资源/代码，写本文件同名JSON和本说明；不启动游戏/服务/GM/Ghidra。
生产源码、既有测试及共享规则的{len(result['watched_snapshot']['unchanged'])}个关注文件，在本工具运行前后SHA256一致。

1. 原资源及消费链
- accessory_resources原XML片段offset1321592920、length187895，SHA256已重新核验。
  486破伤引用Buff26623186；348飓龙引用Decorator11300013。描述未被转换为算法。
- 11300013在Retail和PartnerEquip原二进制切片各一份，已逐字节与总表核对；
  行ID绝对offset397568377、1072272136。固定头60字节+数值28字节=88字节，另有2字节1f00标签。
  两份完全一致：group11300013、field72=DF_PENETRATION、type3=DT_APPEND、scope1=DST_SKILL_CATEGORY；
  技能类别[318,322,316,320]，7个数值前缀全0。尾部表达式/回调未解码，不能把它判作空函数。
- 原客户端1D13C70接收全量Decorator集合；1D13D9D复制ID向量后1D13DA6调用370AF70重建。
  370AF98先清旧派生；370B029按ID查原行；scope1读取row+78技能类别向量。
  370BC52读取691CF50派发表；节点key+20、callback+28；370BC93/99在无key时跳过，
  370BCF7空callback跳过，370BCFF才间接调用。保留完整派发表19键无72、error为null；
  只说明该客户端捕获缺field72处理器，不说明服务端无效果、效果为0或可以套神兵本地穿透规则。
- 26623186在原Buff管理器成员索引23697行中存在，group同ID；canonical材料definition=None。
  None表示未捕获，未证实原nullptr。没有原AddBuff调用、时长单位或九回调本体。
- 1D53CC3注册0x161→1D1B680，随后0x162→1D1B8C0。161普通actor路径至2F8F340；
  2F8F446记实例后2F8F485调actor虚表+408。162按instance/BuffID二元组删除。
  这些是消息接收消费链，不证明关卡何时、向谁发送。
- accessory数组+c50(nBuffIdAddArray)、+d58(nSkillDecoIdAddArray)只证实反射注册。
  4814500原行查询的7个已核直接调用地址在JSON；尚未形成关卡准入/装备变更/退出到增删的原链。

2. 可复用接口及接入条件（JSON含绝对路径、签名、行号和源码SHA）
- native_buff_protocol.py：build_buff_add(target,buff,source,instance,lifetime_ms,...)、
  build_buff_remove(target,buff,instance)、build_buff_update(...,layers=...)。
  可编码0x161/162/168；调用方必须先取得原归属、生存期与实例身份，不执行属性或QS回调。
- deco_protocol.py：merge_deco_ids(base_ids,*sources)再build_deco_sync(actor,ids)，0x1b8绝对集合替换。
  增删伙伴来源时必须重算所有来源并集；其他来源仍持有同一ID时不能删掉它。最多256项。
  它同步客户端ID集合，不执行缺失field72的服务器效果。
- native_entry_skills.py：EntrySkills.fresh_state/add_buff/operations/clear/reset。
  有场景状态、实例记账及已捕获原操作适配；clear删除native记录后reset。
  add_buff对缺失定义的目标记native=False，不发原0x161；非正时长默认5000ms、scene策略有86400000ms。
  这些是既有离线策略，未证实适用于26623186，故本阶段未调用该入口添加目标Buff。
- native_shared_buff_resources.material/definition：可复用材料查询，不能把成员索引当成效果定义。
- native_equipment_effects.project/row_overlay：已有实穿装备来源投影及[4,5,6]伤害标量/PreCast适配。
  不覆盖目标field72；native_shenbing_advanced.capability_report([11300013])实际返回unknown/unsupported。
- native_combat_effect_pipeline.quote/validate/committed：可复用先报价、持久提交后生效的事务模式，
  当前服务于incoming防御效果，不是伙伴原事件调度器。

3. 本次实际验证
- 解析工具首次自检因资源名后缀筛选漏读PartnerEquip而失败；改用完整原资源名后通过。
  这是本工具的筛选修正，不是生产效果的失败/修复证据。
- 两份原切片SHA、总表相应字节、原XML范围及5份Buff源SHA全部复核。
- 两份目标前缀一致；破坏tag和vector count的两份内存输入均被解析器拒绝。
- 使用保存代码的CPU解释器，0x162原3BF0940还原目标Buff/独立实例；
  0x168原3BF0DA0还原更新时长/层数；0x1b8原3BF11C0在附加/移除两种全量集合下与native image逐字节一致。
  共享来源仍持有目标ID时并集保留。0x161仅核对线格式，未运行其原CPU解码器。
  测试actor/instance/1234ms均为合成输入，只验证协议，不是恢复目标生命周期的证据。
- 原派发分支字节和7处查询call目标复核。没有改动或重跑既有完整目录回归。

4. 最小缺失一手证据和可执行取证点
- Buff26623186：需要原BuffDef C0字节，QS指针+28/+30/+38/+40/+48/+50/+58/+60/+68
  及其非空表达式/Behavior依赖，还需实际AddBuff时长产生者。已有只读布局可对保留内存页解析：
  地址偏移均为十六进制：world指针在module_base+0x6AE5058
  （该捕获module_base=0x400000，对应VA0x6EE5058）→world+0x2F0管理器；
  manager+0x98为buckets、+0xA0为count；node长24字节、+0x08为definition、+0x10为next；
  definition首ID必须26623186、group+0x70必须同源核验。
  当前5份保存捕获只有成员，未保留这条本体；本阶段不启动客户端去补采。
- 关卡归属：需要读取+c50/+d58的真正运行消费者，而非4820F37/4821CE1注册函数。
  最小记录须覆盖一次进入、一次装备变更和一次退出的source/target/instance/时长及移除判据；
  没有这些不能选择主人或伙伴、不能决定卸装/退场是删实例还是重算并集。
- Decorator11300013：需要field72权威消费者/原脚本，能把类别318/322/316/320连到
  原事件、概率、冷却、目标、子技能和系数。客户端保留派发表无72，更多封包验证不能补上服务器执行链。
  文案的10%、162%、10秒仅是资源文本，未作为伤害或触发实现依据。

复跑：E:/Python315/python.exe -B {Path(__file__)}
独立证据：{STEM.with_suffix('.json')}
'''


if __name__ == '__main__':
    result = build()
    STEM.with_suffix('.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    STEM.with_suffix('.txt').write_text(report(result), encoding='utf-8')
    print(json.dumps(dict(evidence=str(STEM.with_suffix('.json')), report=str(STEM.with_suffix('.txt')),
                          decorator_copies=len(result['decorator_prefixes']),
                          dispatch_keys=len(result['field_dispatch']['entries']),
                          watched_unchanged=all(result['watched_snapshot']['unchanged'].values()),
                          codec_checks='DEL/UPDATE/DECO original CPU passed; ADD wire only'), ensure_ascii=False))

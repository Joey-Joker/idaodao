"""离线复现指定合击动作；只写同目录的独立证据 JSON。"""
import hashlib
import json
import pathlib
import re
import struct
import sys

sys.dont_write_bytecode = True
from compression import zstd
from Crypto.Cipher import AES

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'static/mall/fashion_resources'))
sys.path.insert(0, str(ROOT / 'static/skill_semantics'))
from audit_zhenwu_shouzhong_sword_source import ActionReader, base, REFLECTION, native_schema
import extract_cylinder_binary_schemas as reflection

ARCHIVE = ROOT.parents[1] / 'SFC/TableBin.sfc'
LOOKUP = HERE / 'companion_skill_lookup_20261123.json'
OUTPUT = HERE / 'child_combined_behavior_20261123.json'
INDEX_SHA = '73ca232accb38b7e6e9f6315e62572e3480043d60d13cbb48a3ac40c1b646c21'
LOOKUP_SHA = 'f3f11d32dcf8203330e0a2a2e0065cb01e81c1590ab75aa1d1f6335381abb02b'
KEY = struct.pack('<4I', 0xf12512ff, 0x3692f177, 0x72af66f2, 0xbf55f3ab)
ROLES = ('mAttackerInfos', 'mDefenderInfos', 'mPuppetInfos', 'mAffectedInfos')
STRUCTS = ('skill', 'element', 'strike', 'case', 'atom')
RANGES = (
    *REFLECTION,
    ('m_vecHitUpBehaviorSet', 'hitup', 0x4a39c50, 0x4a3a5fa),
    ('m_kImpulseBeheaviorSet', 'impulse', 0x4a53530, 0x4a53bca),
    ('m_kMotionBlurEffectBehaviorSet', 'motion_blur', 0x4a4f780, 0x4a50042),
    (None, 'motion_config', 0x4a508a0, 0x4a50b5b),
    ('m_kResidueEffectBehaviorSet', 'residue', 0x4a50b70, 0x4a51bf3),
    (None, 'residue_config', 0x4a51c00, 0x4a529bf),
    ('m_vecCameraSet', 'camera', 0x4a47b60, 0x4a4aebc),
    (None, 'camera_shock', 0x4a4aed0, 0x4a4b1e2),
    ('m_vecCurveBeheaviorSet', 'curve', 0x4a52ba0, 0x4a53528),
    ('m_vecFadeInEffectBehaviorSet', 'fade_in', 0x4a3d590, 0x4a3eaca),
)
TABLES = (
    dict(name='Data.Table.SkillBehavior.MenPai.SkillBehaviorHS', offset=251662115,
         sha256='4dd29b4678ccdbc643da29b36e19a842cfa5ec88bcfc22f34d321a5f332db1b2',
         rows=104, targets={161211: 418254, 161212: 427326, 161213: 432247,
                           161214: 439930, 161215: 443025, 161216: 450549}),
    dict(name='Data.Table.SkillBehavior.SkillBehavior_gjhb', offset=176203918,
         sha256='f613b492a460cd0f3200a1c3dc6997821a94ae0250578291f94a7366d524048d',
         rows=153, targets={20211302: 142721}),
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def path_hash(path):
    value = 0x1712e27f4d2960db
    for byte in path.replace('/', '\\').upper().encode('ascii'):
        value = (value * 67 + byte) & 0xffffffffffffffff
    return value


def stamp(raw, start, end):
    return dict(_serialized_offset=start, _serialized_bytes=end-start,
                _serialized_sha256=sha(raw[start:end]))


def hierarchy(vtable):
    native = reflection.s
    locator, = struct.unpack('<Q', native.rd(vtable-8, 8))
    col = struct.unpack('<6I', native.rd(locator, 24))
    ch = struct.unpack('<4I', native.rd(native.IB+col[4], 16))
    names = []
    for offset in struct.unpack('<'+'I'*ch[2], native.rd(native.IB+ch[3], ch[2]*4)):
        descriptor = struct.unpack('<7I', native.rd(native.IB+offset, 28))
        names.append(native.rd(native.IB+descriptor[0]+16, 140).split(b'\0')[0].decode('ascii'))
    return dict(vtable=hex(vtable), locator=hex(locator), base_classes=names)


def configure():
    evidence = {}
    for member, kind, start, end in RANGES:
        fields = native_schema(start, end)
        evidence[kind] = dict(start_va=hex(start), end_va=hex(end),
                              sha256=sha(reflection.s.rd(start, end-start)), raw_fields=fields)
        base.SCHEMAS[kind] = base.normalize(kind, fields)
        if member:
            base.ATOM_TYPES[member] = kind
    nested = {'s_cbt_mtad': 3, 's_cbt_mtrd': 4, 's_cbt_shock': 3,
              's_cbt_wave': 2, 's_cbt_stop': 1, 's_cbt_follow_cannonball': 5}
    camera = base.SCHEMAS['camera']
    fields = []
    index = 0
    while index < len(camera):
        field = camera[index]
        fields.append(field)
        index += 1
        if field['field'] in nested:
            count = nested[field['field']]
            base.SCHEMAS[field['field']] = camera[index:index+count]
            index += count
    base.SCHEMAS['camera'] = fields
    adjust = hierarchy(0x537f708)
    fall = hierarchy(0x537f720)
    assert adjust['base_classes'][:2] == ['.?AUstAdjustMoveBehavior@@', '.?AUstMoveBehavior@@']
    assert fall['base_classes'][:2] == ['.?AUstFallDownBehavior@@', '.?AUstDurationBehavior@@']
    base.SCHEMAS['adjust_move'] = base.SCHEMAS['move']
    base.SCHEMAS['fall_down'] = base.SCHEMAS['move'][:4]
    base.ATOM_TYPES.update(m_kAdjustMoveBehaviorSet='adjust_move', m_kFallDownBehaviorSet='fall_down')
    evidence['inherited_layouts'] = dict(adjust_move=adjust, fall_down=fall,
        validation='原 RTTI 继承关系、每条字段计数及完整父记录边界一致；继承字段名称沿用 Move/Duration。')
    evidence['nested_layout_notes'] = dict(camera=nested,
        residue_color='Vector4Template：四个 float', fade_in_color='四个 byte',
        motion_config='独立二字段嵌套记录', damage='颜色为四 byte；比例不解释为服务器伤害公式')
    return evidence, nested


class EvidenceReader(ActionReader):
    def __init__(self, raw, offset, camera_nested):
        super().__init__(raw, offset)
        self.root = {}
        self.camera_nested = camera_nested

    def vector_into(self, out, name, kind):
        count = self.scalar('I')
        if not 0 <= count <= 4096:
            raise ValueError(f'Vector bounds {kind}:{count} at{self.offset-4}')
        out.setdefault('_declared_counts', {})[name] = count
        out[name] = []
        if count and kind not in base.SCHEMAS:
            raise ValueError(f'NEED_SCHEMA {kind} count{count} at{self.offset}')
        for _ in range(count):
            if kind in STRUCTS:
                child = {}
                out[name].append(child)
                self.struct_into(kind, child)
            else:
                out[name].append(self.record(kind))

    def struct_into(self, kind, out):
        start = self.offset
        fields = base.SCHEMAS[kind]
        count = self.scalar('H')
        assert count == len(fields), (kind, start, count, len(fields))
        out['_serialized_offset'] = start
        for field in fields:
            key, ctor = field['field'], field['constructor']
            if kind == 'skill' and key == 'mBehaviorElements':
                self.vector_into(out, key, 'element')
            elif kind == 'element' and key in ROLES:
                self.vector_into(out, key, 'strike')
            elif kind == 'strike' and key == 'mBehaviorCases':
                self.vector_into(out, key, 'case')
            elif kind == 'case' and key == 'mBehaviorAtom':
                out[key] = {}
                self.struct_into('atom', out[key])
            elif kind == 'atom':
                self.vector_into(out, key, base.ATOM_TYPES.get(key, key))
            else:
                out[key] = self.scalar(base.SCALARS[ctor])
        out.update(stamp(self.raw, start, self.offset))

    def record(self, kind):
        start = self.offset
        if kind in STRUCTS:
            out = self.root if kind == 'skill' else {}
            self.struct_into(kind, out)
            return out
        if kind not in ('motion_blur', 'residue', 'residue_config', 'camera', 'fade_in'):
            out = super().record(kind)
            out.update(stamp(self.raw, start, self.offset))
            return out
        fields = base.SCHEMAS[kind]
        assert self.scalar('H') == len(fields), (kind, start)
        out = {}
        for field in fields:
            key, ctor = field['field'], field['constructor']
            if kind == 'camera' and key in self.camera_nested:
                value = self.record(key)
            elif kind == 'camera' and key in ('s_cbt_shock_vertical', 's_cbt_shock_horizontal'):
                value = self.record('camera_shock')
            elif kind == 'motion_blur' and key == 'mConfig':
                value = self.record('motion_config')
            elif key == 'mResidueConfig':
                value = self.record('residue_config')
            elif key == 'mColor':
                assert self.scalar('H') == 4
                value = [self.scalar('B' if kind == 'fade_in' else 'f') for _ in range(4)]
            elif key == 'mAttachedAvatars':
                count = self.scalar('I')
                assert 0 <= count <= 4096
                value = [self.scalar('i') for _ in range(count)]
            elif ctor in ('0x70c4e0', '0x70c440'):
                value = self.string(key)
            else:
                value = self.scalar(base.SCALARS[ctor])
            out[key] = value
        out.update(stamp(self.raw, start, self.offset))
        return out


def compact_fields(row, omitted=()):
    return {key: value for key, value in row.items() if key not in omitted}


def branches(row):
    result = []
    for ei, element in enumerate(row['mBehaviorElements']):
        for role in ROLES:
            for si, strike in enumerate(element.get(role, [])):
                for ci, case in enumerate(strike['mBehaviorCases']):
                    atom = case['mBehaviorAtom']
                    events = {k: v for k, v in atom.items() if not k.startswith('_') and v}
                    result.append(dict(element_index=ei, element_usage=element['mElementUsage'],
                        element_signature=element['mSignature'], role=role, strike_index=si, case_index=ci,
                        strike=compact_fields(strike, ('mBehaviorCases', '_declared_counts')),
                        case=compact_fields(case, ('mBehaviorAtom', '_declared_counts')),
                        atom_complete='_serialized_sha256' in atom,
                        declared_event_counts=atom['_declared_counts'], events=events,
                        damage_nodes=(len(events.get('m_kDamageBehaviorSet', []))
                            if 'm_kDamageBehaviorSet' in atom['_declared_counts'] else None),
                        key_event_nodes=(len(events.get('m_kKeyEventBehaviorSet', []))
                            if 'm_kKeyEventBehaviorSet' in atom['_declared_counts'] else None)))
    return result


def fetch(stream, index, member):
    offset = index[path_hash(member)]
    stream.seek(offset)
    size, = struct.unpack('<I', stream.read(4))
    frame = stream.read(size)
    return zstd.decompress(frame), dict(member=member, length_offset=offset,
        compressed_size=size, frame_sha256=sha(frame))


def main():
    schema_evidence, nested = configure()
    lookup_bytes = LOOKUP.read_bytes()
    assert sha(lookup_bytes) == LOOKUP_SHA
    lookup = json.loads(lookup_bytes)
    skills = {}
    for sid in (16121001, *range(16121101, 16121701, 100), 22211302):
        source = lookup['skills'][str(sid)]
        fields = source['fields']
        selected = {k: v for k, v in fields.items() if k == 'm_kTipsFunction' or k.endswith('Func') or any(t in k for t in
            ('SkillID', 'SkillName', 'Behavior', 'Cast', 'SubSkill', 'Cooper', 'Sister', 'GCD', 'CDLength'))}
        skills[str(sid)] = dict(source=compact_fields(source, ('fields', 'field_byte_spans', 'runtime_cross_checks')),
            fields=selected, field_byte_spans={k: span for k, span in source['field_byte_spans'].items() if k in selected})
    evidence = dict(schema='bounded-child-combined-original-behavior-v1', evidence_label_date='2026-11-23',
        scope='只读原包的两张已定位 SkillBehavior 表，复用已恢复 SkillLogical；无运行时启动或修改。',
        logical_source=dict(path=str(LOOKUP), sha256=LOOKUP_SHA), logical_skills=skills,
        reflection=schema_evidence,
        reflection_source=dict(saved_native_text=str(ROOT.parent / 'protect/out/client_text_nr2.bin'),
            saved_native_map=str(ROOT.parent / 'protect/out/client_text_nr2.map.json'),
            pe_for_rtti=str(ROOT.parents[1] / 'XVersion/WuXia_Client_dx12.exe'),
            note='仅读取已有文件；各新增反射范围附 VA 与字节 SHA256。'),
        behavior_sources=[], behaviors={},
        interpretation={
            'time': '保留原始 float m_fTime/m_fLeftTime；尚未核实消费方的时间单位、起点、缩放或阶段累计规则。',
            'damage': 'DamageBehavior 含颜色/字号/合并展示字段。记录节点及比例供表现调度核对，不等同服务器独立扣血次数或 SkillLogical 原伤害系数。',
            'branches': '保留 element/role/strike/sex/size 条件。不同 case、strike 或角色的节点不得直接求和当成重复命中。',
            'key_event': 'KeyEvent 与 DamageBehavior 分别记录；未建立一一对应关系，不把 KeyEvent 数量用作扣血次数。',
            'roles': 'Attacker/Defender/Puppet 为原字段名；角色向玩家/师妹实体的绑定尚无消费方证据。',
            'callbacks': '这里只能确认已恢复 SkillLogical 的 PreCast 等字段；该结构没有 AfterCastFunc，不能推断其他原表或执行器无 AfterCast/Puppet 操作。',
        },
        findings=[
            '16121001 的 BehaviorID=0；原文提示“连续施放可以和师妹一起打出连招”，子技能按 SN1..6 指向161211..161216。',
            '前三段 Defender 各一个 DamageBehavior；第四段只有 Attacker 分支且无 DamageBehavior；第五段三个 DamageBehavior、六个 KeyEvent，时点不一致。',
            '第六段 element usage2 是0.55的 Attacker 动作；usage1 下两个 Defender strike type0/6 各有一个 LeftTime=0、ratio=1 DamageBehavior，并完整保留 HitUp、KeyEvent、Puppet 与 Affected 向量。分支选择语义未解，不将两个 strike 相加为两次命中。',
            '六段的三个 LocalPuppetConfigID 均为0，六段 Puppet/Affected 向量均为空。',
            '根与六段 PreCastFunc 均为 null；未恢复玩家/师妹实体绑定、Puppet操作或AfterCast生命周期。',
            '离玉堂22211302映射20211302，完整行仅一条Defender DamageBehavior，LeftTime约0.60303、ratio=1；其PreCast为给EventSource添加buff1002、参数700。',
        ],
        unresolved=[
            dict(field='m_eStrikeType / mElementUsage / enSex', detail='保留原枚举值；消费方选择条件未核实。'),
            dict(field='m_fLeftTime / m_fTime', detail='未核实单位、阶段起点、cast/channel映射及时间缩放；不输出猜测的累计毫秒计划。'),
            dict(field='DamageBehavior / KeyEvent', detail='展示节点数与服务器扣血次数的关系未核实，特别是第四段零展示节点不能据此否定逻辑伤害。'),
            dict(field='AfterCast / Puppet / player-child binding', detail='现有两张行为表及已恢复逻辑字段不能确定玩家与师妹的施法/受击归属。'),
        ],
        next_steps=[
            '先沿已恢复 SkillLogical 的 CastGroupSN 及主线请求/同步契约选择实际阶段；不要把六段自动展开为一次全链扣血。',
            '用本文件的分支、原始时间和动画/移动事件核对表现调度；保留 DamageBehavior 与 KeyEvent 两条轨道。',
            '末段 HitUp 及其后续行为向量已由原反射结构完整解码；阶段消费与实体绑定仍待核对。',
            '如需实现伤害，先核对原 Skill 事件执行器中阶段派发、AfterCast/Puppet 的实体绑定及真正扣血触发点；本证据不提供猜测公式。',
        ])
    with ARCHIVE.open('rb') as stream:
        assert struct.unpack('<III', stream.read(12)) == (0x1a434653, 4, 11011)
        raw_index = stream.read(11011*12)
        assert sha(raw_index) == INDEX_SHA
        index = dict(struct.iter_unpack('<QI', raw_index))
        root, root_source = fetch(stream, index, 'Data\\Table\\SkillBehavior.xml')
        names = [v.decode() for v in re.findall(rb'RefObj="([^"]+)"', root)]
        evidence['archive'] = dict(path=str(ARCHIVE), index_sha256=INDEX_SHA, behavior_root=root_source)
        for spec in TABLES:
            assert spec['name'] in names
            encoded, source = fetch(stream, index, 'Cache\\'+spec['name'].replace('.', '\\')+'.bin')
            assert source['length_offset'] == spec['offset']
            prefix = encoded[:encoded[0]+1]
            plain = AES.new(KEY, AES.MODE_CBC, iv=(b'0'+prefix[1:]).ljust(16,b'\0')[:16]).decrypt(encoded[len(prefix)+384:])
            padding = plain[-1]
            assert 1 <= padding <= 16 and plain[-padding:] == bytes([padding])*padding
            raw = plain[:-padding]
            assert sha(raw) == spec['sha256'] and raw.startswith(prefix+prefix)
            assert struct.unpack_from('<HII', raw, len(prefix)*2) == (2, 45, spec['rows'])
            source.update(decrypted_sha256=sha(raw), decrypted_bytes=len(raw), table=spec['name'], version=45, rows=spec['rows'])
            evidence['behavior_sources'].append(source)
            for bid, start in spec['targets'].items():
                marker = struct.pack('<Hi', len(base.SCHEMAS['skill']), bid)
                assert raw.count(marker) == 1 and raw[start:start+6] == marker
                reader = EvidenceReader(raw, start, nested)
                row = reader.record('skill')
                assert row['mID'] == bid
                assert raw[reader.offset:reader.offset+2] == marker[:2]
                if bid in range(161211, 161216):
                    assert reader.offset == spec['targets'][bid+1]
                if bid == 161216:
                    element = row['mBehaviorElements'][1]
                    assert len(element['mDefenderInfos']) == 2
                    assert (element['_declared_counts']['mPuppetInfos'],
                            element['_declared_counts']['mAffectedInfos']) == (0, 0)
                    ordinary, decorated = element['mDefenderInfos']
                    assert [ordinary['m_eStrikeType'], decorated['m_eStrikeType']] == [0, 6]
                    ordinary_atom = ordinary['mBehaviorCases'][0]['mBehaviorAtom']
                    decorated_atom = decorated['mBehaviorCases'][0]['mBehaviorAtom']
                    assert ordinary_atom['_declared_counts']['m_vecHitUpBehaviorSet'] == 0
                    assert ordinary_atom['_declared_counts']['m_kDamageBehaviorSet'] == 1
                    assert ordinary_atom['_declared_counts']['m_kKeyEventBehaviorSet'] == 1
                    assert decorated_atom['_declared_counts']['m_vecHitUpBehaviorSet'] == 1
                    assert decorated_atom['_declared_counts']['m_kDamageBehaviorSet'] == 1
                    assert decorated_atom['_declared_counts']['m_kKeyEventBehaviorSet'] == 1
                    hit_up, = decorated_atom['m_vecHitUpBehaviorSet']
                    assert (hit_up['m_nDecoratorID'], hit_up['m_fLeftTime'], hit_up['m_fTime'],
                            hit_up['m_fDistance'], hit_up['m_fHeight'], hit_up['m_fFloatingTime'],
                            hit_up['m_fFallingTime'], hit_up['_serialized_bytes'],
                            hit_up['_serialized_sha256']) == (
                                1, 0.0, 1.0333000421524048, -500.0, 100.0, 0.5,
                                0.53329998254776, 41,
                                '3762cb947ac33582a1c2fd7a7b1dddbf578bd2fb73895fd7439d6b5281650e80')
                    assert reader.offset == 456362
                    assert raw[reader.offset:reader.offset+6] == struct.pack(
                        '<Hi', len(base.SCHEMAS['skill']), 161221)
                evidence['behaviors'][str(bid)] = dict(table=spec['name'], complete=True,
                    consumed=stamp(raw, start, reader.offset), next_bytes_hex=raw[reader.offset:reader.offset+8].hex(),
                    stop=None, metadata=compact_fields(row, ('mBehaviorElements',)),
                    elements=[compact_fields(e, ROLES) for e in row['mBehaviorElements']], branches=branches(row))
    evidence['summary'] = []
    for bid, row in evidence['behaviors'].items():
        plans = []
        for branch in row['branches']:
            events = branch['events']
            damage = events.get('m_kDamageBehaviorSet', [])
            keys = events.get('m_kKeyEventBehaviorSet', [])
            plans.append(dict(element=branch['element_index'], element_usage=branch['element_usage'],
                role=branch['role'], strike=branch['strike_index'], case=branch['case_index'],
                sex=branch['case']['enSex'], strike_type=branch['strike']['m_eStrikeType'],
                size_flags={k: branch['case'][k] for k in ('bSizeSmall', 'bSizeMedian', 'bSizeLarge')},
                strike_time=branch['strike']['m_fTime'], branch_complete=branch['atom_complete'],
                damage=[dict(signature=n['m_nSignature'], enabled=n['mEnable'], left_time=n['m_fLeftTime'], ratio=n['m_fDamageRatio']) for n in damage],
                key_events=([dict(signature=n['m_nSignature'], enabled=n['mEnable'], left_time=n['m_fLeftTime']) for n in keys]
                    if 'm_kKeyEventBehaviorSet' in branch['declared_event_counts'] else None)))
        evidence['summary'].append(dict(behavior=int(bid), complete=row['complete'], plans=plans))
    text = json.dumps(evidence, ensure_ascii=False, indent=2)+'\n'
    OUTPUT.write_text(text, encoding='utf8')
    print(json.dumps(dict(path=str(OUTPUT), bytes=OUTPUT.stat().st_size, sha256=sha(OUTPUT.read_bytes()),
        summary=evidence['summary']), ensure_ascii=False))


if __name__ == '__main__':
    main()

"""微明普通/冲盈五式及无迹：安装包完整行为行与历史本体移动分组。"""
import hashlib
import json
from pathlib import Path
import struct

from static.skill_semantics import audit_school_single_motion_source as setup

ROOT = Path(__file__).resolve().parents[2]
source = setup.source
base = source.source.base
EXTRA = (
    ('m_kImpulseBeheaviorSet', 'impulse', 0x4a53530, 0x4a53bca),
    ('m_vecCurveBeheaviorSet', 'curve', 0x4a52ba0, 0x4a53528),
    ('m_kFlowingColorBehaviorSet', 'flowing_color', 0x4a28a70, 0x4a296b8),
    (None, 'flowing_config', 0x4a296c0, 0x4a2af3e),
)
ROWS = ((181031,62872,4669,14), (181032,67541,5965,20),
        (181033,73506,7733,25), (181034,81239,11535,29),
        (181035,92774,9853,27), (181041,102627,6507,12),
        (181042,109134,5242,15), (181043,114376,3168,7),
        (181044,117544,10756,24), (181045,128300,4678,9),
        (181259,197415,3316,13), (181059,192400,5015,0))


class Reader(source.Reader):
    def record(self, kind):
        if kind not in ('flowing_color', 'flowing_config'):
            return super().record(kind)
        start = self.offset
        fields = base.SCHEMAS[kind]
        assert self.scalar('H') == len(fields)
        row = {}
        for field in fields:
            name, ctor = field['field'], field['constructor']
            if name == 'mConfig':
                row[name] = self.record('flowing_config')
            elif name == 'mColor':
                # 0x4a29db9注册成员大小4；0x5231f20类型名为QSColorbTemplate。
                assert self.scalar('H') == 4
                row[name] = [self.scalar('B') for _ in range(4)]
            elif name in ('mBaseScale','mBaseSpeed','mMaskScale','mMaskSpeed','mUVMapScale','mUVMapSpeed'):
                assert self.scalar('H') == 2
                row[name] = [self.scalar('f') for _ in range(2)]
            elif name == 'mAttachedAvatars':
                count = self.scalar('I')
                assert count <= 4096
                row[name] = [self.scalar('i') for _ in range(count)]
            elif ctor == '0x70c4e0':
                row[name] = self.string(name)
            else:
                row[name] = self.scalar(base.SCALARS[ctor])
        row.update(_serialized_offset=start, _serialized_bytes=self.offset-start,
                   _serialized_sha256=hashlib.sha256(self.raw[start:self.offset]).hexdigest())
        self.trace.append((kind,start,self.offset,row))
        return row


def audit():
    previous = setup.audit()
    schemas = previous['schemas']
    capture = source.source.captured
    for member, kind, start, end in EXTRA:
        fields = base.normalize(kind, source.source.native_schema(start,end))
        if kind == 'flowing_config':
            fields = [f for f in fields if f['field'] not in ('x','y')]
        base.SCHEMAS[kind] = fields
        if member:
            base.ATOM_TYPES[member] = kind
        schemas[kind] = dict(start=hex(start),end=hex(end),fields=fields,
                            sha256=hashlib.sha256(capture.rd(start,end-start)).hexdigest())
    assert capture.rd(0x4a29db9,5).hex() == 'b804000000'
    with source.source.ARCHIVE.open('rb') as stream:
        entries,index = source.source.archive_index(stream)
        raw,origin = source.source.member(stream,entries,'Data.Table.SkillBehavior.MenPai.SkillBehaviorZW',True)
    assert origin['plaintext_sha256'] == 'bb8c0661a065a1e90fc489b4218a2808e354e30e4e0ed8f26f6c64675cbaa0b4'
    rows = []
    for behavior,offset,length,count in ROWS:
        marker = struct.pack('<Hi',len(base.SCHEMAS['skill']),behavior)
        assert raw.count(marker) == 1 and raw.index(marker) == offset
        reader = Reader(raw,offset)
        row = reader.record('skill')
        assert reader.offset == offset+length and raw[reader.offset:reader.offset+2] == marker[:2]
        element, = [el for el in row['mBehaviorElements'] if el['mElementUsage'] == 1]
        attacker, = [s for s in element['mAttackerInfos'] if s['m_eStrikeType'] == 0]
        case, = attacker['mBehaviorCases']
        atom = case['mBehaviorAtom']
        moves = atom['m_vecMoveBehaviorSet']
        assert len(moves) == count and all(m['mEnable'] == 1 for m in moves)
        dash = atom['m_vecDashBehaviorSet']
        if behavior == 181059:
            item, = dash
            assert (item['mEnable'],item['m_eType'],item['m_eTarget'],item['m_fDis']) == (1,0,1,0.)
            # Dash type0 -> group2，不受Move/Curve零长度过滤。
            assert struct.unpack('<I',capture.rd(0x4a0365c,4))[0]+capture.IB == 0x4a0360c
            assert capture.rd(0x4a0360c,5).hex() == 'b802000000'
        else:
            assert not dash
        for key in ('m_vecCurveBeheaviorSet','m_vecMove3DBehaviorSet',
                    'm_kAdjustMoveBehaviorSet','m_vecAirDashBehaviorSet','m_vecJumpBehaviorSet',
                    'm_vecDJMoveBehaviorSet','m_vecSlideBehaviorSet','m_vecSmashBehaviorSet'):
            assert not atom[key], (behavior,key)
        effective = [m for m in moves if abs(m['m_fDis']) >= .001]
        assert effective or dash
        rows.append(dict(row=row,next_id=struct.unpack_from('<i',raw,reader.offset+2)[0],
                         selected_usage=1,selected_strike_type=0,selected_role='mAttackerInfos',
                         move_count=count,effective_move_count=len(effective),movement_groups=1))
    code = []
    for start,end in ((0x49e4c40,0x49e5154),(0x3714f70,0x3714fbe),(0x3715546,0x371557f),
                      (0x4a29d81,0x4a29df1),(0x4a035e0,0x4a03684)):
        data = capture.rd(start,end-start)
        code.append(dict(start=hex(start),end=hex(end),bytes=data.hex(),
                         sha256=hashlib.sha256(data).hexdigest(),
                         disassembly=[f'{i.address:x} {i.bytes.hex()} {i.mnemonic} {i.op_str}'
                                      for i in capture.MD.disasm(data,start)]))
    assert capture.rd(0x49e5070,7).hex() == '837c243001754a'
    return dict(schema='zhenwu-combo-single-motion-v1',date='2026-12-05',source=origin,
                archive_index_sha256=index,schemas=schemas,rows=rows,native_code=code,
                historical_capture=previous['historical_capture'],capture_sha256=previous['capture_sha256'],
                source_sha256={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in
                    ('static/skill_semantics/audit_zhenwu_combo_motion_source.py',
                     'static/skill_semantics/audit_school_single_motion_source.py',
                     'static/skill_semantics/audit_taibai_fenglei_behavior_source.py')},
                conclusion='原分组收集Move/Curve/Dash；非零Move映射type0，相邻同类型且不是Curve时合并。微明十式和181259本体只有Move；无迹前导181059只有一个type0 Dash，映射group2且不被零长度过滤。各为一个组，消费者读取path[index+ordinal+1]。',
                boundaries=['不以傀儡移动替代本体；不将strike1归入默认strike0。',
                            '只证明组数，不将Move长度求和当作已恢复的微明绕身几何或无迹追击距离。',
                            '安装包离线解析和历史采集，不是当前客户端运行观察或REA Evidence。'],
                runtime_observed=False,client_started=False,real_character_modified=False)


if __name__ == '__main__':
    print(json.dumps(audit(),ensure_ascii=False,indent=2))

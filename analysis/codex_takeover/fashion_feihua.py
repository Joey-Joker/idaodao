"""飞花的原起跳、角色模型飞行轨迹及分段滑落。"""
import copy
import hashlib
import json
import struct
from functools import lru_cache

ROOT = 1109950
PATH_STAGES = frozenset((1109931, 1109941))
SLIDE_STAGES = frozenset((1109932, 1109942))
JUMP_SECONDS = .01
SOURCE_DIGESTS = {
    ROOT: '1cd00c030f859ecfe07f642f16d59ad9e5a6da7ca37aba5bd919281875e8f517',
    1109930: '294541e216746193400554aad04eba7dbbdc9dac1ec016221bff53cb5bd35b92',
    1109931: '70e917efba15d7bd5e14f392a9f3687f1561f009e8ba4d3aff20f9ed23fea643',
    1109932: '04bb28e7205efcf54519346d70b1f31f61ad6433fc10b7deea191fa0e0e39a95',
    1109940: 'cd190871c8933d24d81d962e73abf5c9872408e8709fc94eacfd8640949a11b1',
    1109941: '7301418d2697d91e3e3c705411c6a52e7337ad2ac900d0773196ce917d55a650',
    1109942: '3de2193dd113870710147d55cb1023b5691b7a08a2545ad17c6d1090ed10ff9a',
}


@lru_cache(maxsize=1)
def sources():
    from literal_skill_books import buff_material, material

    rows = material()['rows']
    for skill, digest in SOURCE_DIGESTS.items():
        raw = json.dumps(rows[skill], sort_keys=True, separators=(',', ':')).encode()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Original Feihua callback changed')
    buff = buff_material()[19098]
    if (buff['raw_sha256'] != '5adb0aa1d746cf8e27bd0f45402a1c2f1265527fcfe773d6d420182ce016a493'
        or hashlib.sha256(bytes.fromhex(buff['raw_hex'])).hexdigest() != buff['raw_sha256']):
        raise ValueError('Original Feihua Buff changed')
    return {skill: rows[skill] for skill in SOURCE_DIGESTS}


def entry_rows():
    rows = sources()
    return {skill: dict(copy.deepcopy(rows[skill]), literal_book_source=True)
            for skill in PATH_STAGES | SLIDE_STAGES | {ROOT}}


def hold(skill):
    if skill == ROOT:
        return JUMP_SECONDS
    # 同已接通的原特殊引导，CastGroupParam以毫秒调度。
    return struct.unpack_from('<f', bytes.fromhex(sources()[skill]['raw_hex']), 0xa0)[0] / 1000


def prepare(entry, plan, state, context):
    from native_entry_skills import args

    root = entry.row(ROOT)
    group, = (int(args(op)[2])
              for frame in root['functions']['PreCastFunc']['frames']
              if entry.condition(frame['conditions'], state, context)
              for op in frame['operations'])
    group_row = sources()[group]
    entry.check(group_row, state, context)
    for skill in group_row['subSkills']['values']:
        row = entry.stage_row(ROOT, skill)
        plan['stages'].append(dict(skill=skill, row=row, behavior=row['behaviorID'],
            hold=hold(skill), delay=0, override=None, open_routine=0x101, default_routine=0x101, strike_type=0))
    # 13299的JumpBehavior时长字段为0.01秒。本地先发短跳，再接导出轨迹。
    plan['stages'][0]['hold'] = hold(ROOT)


def native_events(entry, phase):
    from common_motion_protocol import build_ascend_event, build_descend_event, build_export_path_event
    from native_entry_skills import args

    skill = phase['skill']
    operations = (op for frame in entry.row(skill)['functions']['LogicFunc']['frames']
                  for op in frame['operations'])
    if skill in PATH_STAGES:
        export, = (args(op) for op in operations if op['operation_name'] == 'ExportPath')
        return [build_export_path_event(*map(int, export))]
    slide, = (args(op) for op in operations if op['operation_name'] == 'Slide')
    velocity, gravity, factor, limit, _, _ = slide
    # 原滑落接收器在当前阶段切换动作，将内部起始时间清零。
    descend = build_descend_event(gravity=int(gravity), speed_factor=float(factor),
        velocity=int(velocity), velocity_max=int(limit), start_time=0)
    return [build_ascend_event(), descend] if skill == ROOT else [descend]

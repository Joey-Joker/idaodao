"""「灵憩·十年明月」的原签到条件与同次施放的月相生命周期。"""
import hashlib
import json

from native_buff_protocol import build_buff_remove

ROOT = 20201786
POSE = '402189'
PHASES = tuple(str(bid) for bid in range(402224, 402234))
ROOT_SHA256 = '5722e34b1b57fb96eb50cb5d0a3dcb0bcaa7f1b2e0a46be9a3fd0e42205fa718'


def verify(row):
    raw = json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != ROOT_SHA256:
        raise ValueError('Original moon rest skill changed')


def bind(controller, state, prior):
    active = state['buffs'].get(str(controller.actor), {})
    previous = prior['buffs'].get(str(controller.actor), {})
    for phase in PHASES:
        if phase in active and active[phase] != previous.get(phase):
            active[phase]['moon_rest_pose_serial'] = active[POSE]['serial']


def reconcile(controller, state, packets):
    # 原月相只有持续特效。本地仅随同次施放的暂离实例撤销该月相。
    active = state['buffs'].get(str(controller.actor), {})
    pose = active.get(POSE)
    for phase in PHASES:
        row = active.get(phase)
        if row is None or 'moon_rest_pose_serial' not in row:
            continue
        if pose is not None and pose['serial'] == row['moon_rest_pose_serial']:
            continue
        del active[phase]
        packets.append(build_buff_remove(controller.actor, row['id'], row['serial']))

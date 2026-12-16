"""边边坐的原起身请求和本次坐姿的绑定状态。"""
from functools import cache
import json
from pathlib import Path

from native_buff_protocol import build_buff_remove

SIT = 20182848
PASSIVE = 20182849
STAND = 20182850
POSE = 1601
BIND = 1002
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/fashion_cliff_sit_stand_original.json'


@cache
def original():
    return json.loads(SOURCE.read_bytes())


def reconcile(controller, active, packets):
    # 1601还可由原SkillOut移除，随姿态清掉这次坐下施加的1002。
    bind = active.get(str(BIND))
    if bind is None or bind.get('literal_book_source') != SIT:
        return
    pose = active.get(str(POSE))
    if pose is not None and pose.get('literal_book_source') == SIT:
        return
    del active[str(BIND)]
    packets.append(build_buff_remove(controller.actor, BIND, bind['serial']))

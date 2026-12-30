"""胡旋时装书的单人开舞和舞毕。"""
from functools import lru_cache
from pathlib import Path
import hashlib
import json

ROOT = 20201316
FINISH = 20201314
POSE = 401440
OUTRO = 401477
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/huxuan_original_actions.json'
SOURCE_SHA = '15f5345ce575c4d7c058e175860f14e5856c1f6ff6e2d4503020f6933a8f8568'


@lru_cache(maxsize=1)
def material():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('Original solo Huxuan source changed')
    return json.loads(raw)


def digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def verify_buff(row):
    fixed = {key: row[key] for key in ('id', 'behavior', 'group', 'param', 'functions')}
    if digest(fixed) != material()['buff_sha256'][str(row['id'])]:
        raise ValueError('Original solo Huxuan Buff changed')


def owns_pose(controller, row):
    return (row['id'] == POSE and row['source'] == controller.actor
            and row['literal_book_source'] == ROOT and row.get('literal_book_anchor') == ROOT)


def settle(controller, spell, state):
    rows = state['buffs'][str(controller.actor)]
    pose = rows[str(POSE)]
    if not owns_pose(controller, pose):
        raise ValueError('Solo Huxuan must own its active dance')
    # 原姿态包保留原值0。本地按原开舞动画结束或舞毕状态结束撤销本次姿态。
    if spell == ROOT:
        pose['until'] = controller.clock() + material()['pose_animation_ms'] / 1000
        pose['lifetime_policy'] = 'offline-huxuan-animation-or-outro-end'
    else:
        pose['until'] = rows[str(OUTRO)]['until']

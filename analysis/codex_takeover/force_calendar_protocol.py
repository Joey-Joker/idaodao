"""势力任务分配189C；原decoder3ab5310及consumer合同见static/calendar。"""
import struct
from native_items import response

TASK_NOTIFY = 0x189c
INFO_NOTIFY, INFO_UPDATE = 0x189d, 0x189e


def build_tasks(end_time, rows, *, relation_time=0, alliance_relation=bytes(4)):
    if len(rows) > 40 or len(alliance_relation) != 4:
        raise ValueError('势力任务列表或盟会关系超过原生范围')
    # 两个连续数组：全部ID之后才是全部逐项过期时间，不能交错。
    body = (struct.pack('>ii', end_time, len(rows))
            + b''.join(struct.pack('>i', task) for task, _ in rows)
            + b''.join(struct.pack('>i', expires) for _, expires in rows)
            + struct.pack('>i', relation_time) + bytes(alliance_relation))
    return response(TASK_NOTIFY, body)


def build_info(forces, end_time, *, updated=False, completed_events=(), initialized=1,
               refreshed_at=0, tasks=(), alliance_daily=(0, 0, 0), force_daily=(0, 0, 0),
               commerce_task=(0, 0, 0), offline_reward_index=0):
    if len(forces) > 6 or len(completed_events) > 30 or len(tasks) > 40:
        raise ValueError('势力信息数组超过原生范围')
    body = (struct.pack('>B', len(forces))
            + b''.join(struct.pack('>iBi', *row) for row in forces)
            + struct.pack('>iB', end_time, len(completed_events))
            + b''.join(struct.pack('>i', event) for event in completed_events)
            + struct.pack('>BiB', initialized, refreshed_at, len(tasks))
            + b''.join(struct.pack('>iBi', *row) for row in tasks)
            + b''.join(struct.pack('>iBB', *row) for row in (alliance_daily, force_daily, commerce_task))
            + struct.pack('>i', offline_reward_index))
    return response(INFO_UPDATE if updated else INFO_NOTIFY, body)

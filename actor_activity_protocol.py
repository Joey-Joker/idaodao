"""原0F3D角色活跃；独立于2019每周目标经验。"""
import struct
from native_items import response

SYNC = 0xf3d


def build_sync(active, daily, updated_at, *, give=0, weekly_last=0, weekly_next=0,
               reward_status=0, history=(), future_date=0, merge_stage=0,
               merge_accum=0, merge_updated=0, liveness_updated=0):
    if len(history) > 16:
        raise ValueError('角色活跃历史超过原生16条上限')
    body = (struct.pack('>5iIBi', active, daily, give, weekly_last, weekly_next,
                        updated_at, reward_status, len(history))
            + b''.join(struct.pack('>ii', *row) for row in history)
            + struct.pack('>iBiii', future_date, merge_stage, merge_accum, merge_updated, liveness_updated))
    return response(SYNC, body)

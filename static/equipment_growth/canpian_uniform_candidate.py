"""保留原独立审查入口；已获确认的同一规则由生产模块维护。"""
import native_canpian
from canpian_random_policy import Draw,POLICY,metadata


def quote(role,progress,command,wall_now,*,server_seed):
    draw=Draw(server_seed);plan=native_canpian.quote(role,progress,command,wall_now,draw=draw)
    plan['source'].update(metadata(draw))
    return plan

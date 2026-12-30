"""周目标原统计同步；原生读取链及 codec 见 protocol_achievement_statistic.txt。"""
import struct

from native_items import response

ACHIEVEMENT_VALUE_CHANGE = 0x1d6c
# 原表与 1f0bd50 分支已证明直接读取同 ID 哈希；事件统计由各真实事务提交。
# 新增7088/7094/7105的证据见 protocol_statistic_extended_getters.txt。
# 安全镖4276的实际分派见 resources_escort_statistic_actual_dispatch.txt。
# 海政4158/4180与碎银收入4294原同ID getter见protocol_force_weekly/get_money_contract。
# 默认押镖4177与旧4276各自计SAFE；GROUP4176/TEAM4178尚无完成来源，仍同步保存值/零值清旧缓存。
FAMILY_WINE_COUNTERS = (4147, 4163, 4285, 7604)
WEEKLY_COUNTER_IDS = (4158, 4176, 4177, 4178, 4180, 4276, 4278, 4281, 4282, 4290, 4294, 7088, 7093, 7094, 7105, 7500) + FAMILY_WINE_COUNTERS


def build_statistic_counter(statistic_id, value):
    if (type(statistic_id) is not int or not 0 < statistic_id <= 0xffffffff
            or type(value) is not int or not 0 <= value <= 0xffffffff):
        raise ValueError('原统计 ID 或计数超出 uint32 边界')
    # dwAchv_req_id, iValue_type=0, stValue.dwReq_value；覆盖绝对值，不是增量。
    return response(ACHIEVEMENT_VALUE_CHANGE, struct.pack('>IiI', statistic_id, 0, value))


def weekly_statistic_packets(statistics):
    # 每次同步包含零值，保证切周后清除客户端上一周的已接入计数。
    return tuple(build_statistic_counter(stat, statistics.get(str(stat), 0))
                 for stat in WEEKLY_COUNTER_IDS)

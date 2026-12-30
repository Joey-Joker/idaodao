"""商城购买条件白名单；只解码已核对结构，不执行 Lua。

evaluate_condition(condition, *, level=None, context=None) 返回 None 或拒绝理由。
context 为服务端状态，支持以下键，不能从购买请求直接构造：
  native_vip_0: bool，原 qs.CheckActorVip(0) 的结果，不是本地点券消费会员。
  seal_after_10_30: bool，原 SealIsNowAfterDay(10,30) 的已核实结果。
  last_alliance_rank: int，原 LuaSlgGetLastAllianceRank() 的结果。
  last_merit: int，原 LuaSlgGetLastMerit() 的结果。
未接通状态源时不要填写对应键。None 也视为缺状态。

证据：static/companions/common_scripts/Common_164135335.lua
  358: CheckActorMinLevel 使用 qs.GetMainplayerLevel() >= level。
  1137: LuaCheckActorVip(type) 原样调用 qs.CheckActorVip(type)。
  549: SealIsNowAfterDay 是恒真桩，不能证明真实封印参数语义。
等级、四盟比较及封印分支结构来自 static/mall/catalog.json 与
condition_inventory.json；这里没有实现原 VIP flags 或封印日历状态源。

原 VIP 的进一步静态证据（并非当前会话运行观测）：
  XVersion/WuXia_Client_dx12.exe 的注册项 VA 0x53270d0：
    CheckActorVip 字符串 0x558e1c8 -> 包装函数 0x2171ff0。
  analysis/protect/out/client_text_nr2.bin 历史解密代码：
    0x2172095 调用 0x20cb230，参数 type 原样传入。
    0x20cb270 精确比较记录类型；0 无恒真特判。
    0x20cb288..0x20cb2ba 要求 start < 校准时钟 < start+charged。
    0x3a5a050/0x3a59d60/0x3a59b00 字段名可交叉核对为
      stVip_info.stMonthly_card.astCards[]，每条 14 字节，含
      nActive(+0), iCard_type(+2), dwStart_time(+6), dwCharged_time(+10)。
    上述资格谓词未读取 nActive；这里只接受原谓词结果，未另写月卡算法。
    0x1d178fd 复制同步数据后发送 ON_SYNC_ACTOR_VIP_INFO。
  精确源字节摘要由专用验证脚本核对；月卡同步、校准时钟与本地状态
  的桥接尚未接通，不能用本地会员等级、默认时间或 Common 恒真桩填充。
"""

import re


_LEVEL_RETURN = re.compile(r'return CheckActorMinLevel\(\s*([0-9]+)\s*\)\s*;?', re.ASCII)
_LEVEL_IF = re.compile(
    r'if CheckActorMinLevel\(([1-9][0-9]*)\) then return true else '
    r'LuaSendNotice\("\1级以上才能购买"\) end'
)
_VIP_LEVEL = re.compile(r'return LuaCheckActorVip\(0\) ?and CheckActorMinLevel\(41\)')
_SEAL = (
    'if (SealIsNowAfterDay(10,30)==false) then LuaSetErrorCode(-112007) '
    'LuaSendNotice("等级直升未达到封印条件") return false else '
    'if (CheckActorMinLevel(105)) then '
    'LuaSendNotice("玩家等级已达到105级，无法购买该商品。") '
    'return false else return true end end'
)
_ALLIANCE_PREFIX = 'if CheckActorMinLevel(146) then '
_ALLIANCE_MERIT = (
    'if LuaSlgGetLastMerit() >= 120000 then return true else '
    'LuaSendNotice("四盟旧弈上赛季军功不足") return false end'
)
_ALLIANCE_RANK_FAILURE = (
    ' else LuaSendNotice("四盟旧弈上赛季结算条件不符") return false end'
)
_ALLIANCE_LEVEL_FAILURE = ' else LuaSendNotice("146级以上才能购买") end'
_ALLIANCE = {}
for _upper, _lower in ((6, 3), (3, None), (7, None)):
    _body = _ALLIANCE_MERIT
    if _lower is not None:
        _body = (f'if LuaSlgGetLastAllianceRank() > {_lower} then '
                 + _body + _ALLIANCE_RANK_FAILURE)
    _script = (_ALLIANCE_PREFIX
               + f'if LuaSlgGetLastAllianceRank() <= {_upper} then '
               + _body + _ALLIANCE_RANK_FAILURE + _ALLIANCE_LEVEL_FAILURE)
    _ALLIANCE[_script] = (_upper, _lower)


def decode_condition(condition):
    """返回白名单规则 dict 或 None；整段匹配，尾随脚本不会被忽略。"""
    if not isinstance(condition, str):
        return None
    text = re.sub(r'\s+', ' ', condition, flags=re.ASCII).strip(' ')
    if not text:
        return {'kind': 'empty'}
    match = _LEVEL_RETURN.fullmatch(text) or _LEVEL_IF.fullmatch(text)
    if match:
        return {'kind': 'minimum_level', 'minimum_level': int(match[1])}
    if _VIP_LEVEL.fullmatch(text):
        return {'kind': 'native_vip_and_level', 'vip_type': 0, 'minimum_level': 41}
    if text == _SEAL:
        return {'kind': 'seal_and_maximum_level', 'seal_args': (10, 30),
                'maximum_level_exclusive': 105}
    bounds = _ALLIANCE.get(text)
    if bounds is not None:
        upper, lower = bounds
        return {'kind': 'last_alliance_rank_and_merit', 'minimum_level': 146,
                'maximum_rank': upper, 'minimum_rank_exclusive': lower,
                'minimum_merit': 120000}
    return None


def classify_condition(condition):
    """返回已解码 kind 或 None；可解码不表示状态源已接通。"""
    rule = decode_condition(condition)
    return rule['kind'] if rule is not None else None


def evaluate_condition(condition, *, level=None, context=None):
    rule = decode_condition(condition)
    if rule is None:
        return 'scripted_or_unknown_condition'
    kind = rule['kind']
    if kind == 'empty':
        return None
    state = {} if context is None else context
    if kind == 'native_vip_and_level':
        # Lua 的 and 短路：先检查原 VIP(0)，不能借等级或本地会员推定。
        vip = state.get('native_vip_0')
        if vip is None:
            return 'native_vip_0_required'
        if type(vip) is not bool:
            return 'native_vip_0_invalid'
        if not vip:
            return 'native_vip_0_not_active'
    elif kind == 'seal_and_maximum_level':
        seal = state.get('seal_after_10_30')
        if seal is None:
            return 'seal_after_10_30_required'
        if type(seal) is not bool:
            return 'seal_after_10_30_invalid'
        if not seal:
            return 'seal_condition_not_met'
    if level is None:
        return 'actor_level_required'
    if type(level) is not int:
        return 'actor_level_invalid'
    if kind == 'seal_and_maximum_level':
        return 'actor_level_too_high' if level >= rule['maximum_level_exclusive'] else None
    if level < rule['minimum_level']:
        return 'actor_level_too_low'
    if kind == 'last_alliance_rank_and_merit':
        rank = state.get('last_alliance_rank')
        if rank is None:
            return 'last_alliance_rank_required'
        if type(rank) is not int:
            return 'last_alliance_rank_invalid'
        lower = rule['minimum_rank_exclusive']
        if rank > rule['maximum_rank'] or (lower is not None and rank <= lower):
            return 'last_alliance_rank_mismatch'
        merit = state.get('last_merit')
        if merit is None:
            return 'last_merit_required'
        if type(merit) is not int:
            return 'last_merit_invalid'
        if merit < rule['minimum_merit']:
            return 'last_merit_too_low'
    return None

"""额外排行的本地已保存积分投影。

80–83 及 88 分别沿用本地既有四线和总 dwAchvPoint 投影，
尚未证实为原服对应榜型的计分。
"""
from achievement_catalog import catalog as achievement_catalog
from achievement_progress import completed as completed_achievements
from achievement_progress import totals as achievement_totals


ACHIEVEMENT_BOARDS = {80: 0, 81: 1, 82: 2, 83: 3}
UNAVAILABLE = {
    35: 'contest rank has no saved grade in role state',
    108: '累计名望来源未证实；dwFame_cur_value 未证明等于 FAME_TOTAL',
    109: '累计名望来源未证实；dwFame_cur_value 未证明等于 FAME_TOTAL',
    110: 'weekly fame has no saved period anchor or rollover',
    111: 'weekly fame has no saved period anchor or rollover',
    116: 'union experience is a guild score, not a role score',
    117: 'union experience is a guild score, not a role score',
    149: 'battlefield rank has no saved grade in role state',
    151: 'saved Yulingong progress has no completion duration',
    200: 'Sumeru reward tables define Xinli grants, but role state has no Xinli balance',
    201: 'saved Yulingong cleared nodes do not encode the Shenyuan ranking score',
}


def score(board, _role, state, _now):
    if board == 88:
        return achievement_totals(state)[0]
    if board in ACHIEVEMENT_BOARDS:
        line = ACHIEVEMENT_BOARDS[board]
        definitions = achievement_catalog()['definitions']
        return sum(definitions[str(aid)]['dwAchvPoint']
                   for aid in completed_achievements(state)
                   if definitions[str(aid)]['eAchvLineType'] == line)
    return None

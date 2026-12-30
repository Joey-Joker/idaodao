"""原资源约束下的离线领养初始化。费用和成长约定见离线规则说明。"""
from functools import cache
import json

from native_child_catalog import RESOURCE_DIR, common, index
from native_purchase_store import PurchaseError

NPC_TEMPLATE = 20300025
ADOPT_MENU = 2030002500


@cache
def default_model():
    return json.loads((RESOURCE_DIR / 'offline_child_model.json').read_text(encoding='utf-8'))['model']


def next_slot(state, level):
    cfg = common()
    occupied = {row['index'] for row in state['children']}
    if len(occupied) >= min(state['unlocked'], int(cfg['iChildNumMax'])):
        raise PurchaseError('最多可领养三位师妹。')
    slot = next(i for i in range(1, state['unlocked'] + 1) if i not in occupied)
    required = int(cfg[('iFirstAdoptLevel', 'iSecondAdoptLevel', 'iThirdAdoptLevel')[slot - 1]])
    if level < required:
        raise PurchaseError(f'领养第{slot}位师妹需要达到{required}级。')
    return slot


def new_child(command, *, slot, rid, now, career):
    if command['trend'] not in index('trends') or command['powers'][0] not in (6, 7) or command['powers'][1] not in (8, 9):
        raise PurchaseError('请选择有效的师妹属性倾向和性格。')
    if not command['nickname'].strip():
        raise PurchaseError('师妹称呼不可为空。')
    cfg = common()
    powers = [[int(row['iInitValue']), int(row['iUpperBound'])] for _, row in sorted(index('powers').items())]
    for chosen in command['powers']:
        powers[chosen - 1][0] += int(cfg[{6: 'iAdoptIncHaoShuang', 7: 'iAdoptIncXiZhi',
                                        8: 'iAdoptIncJinQu', 9: 'iAdoptIncYinyi'}[chosen]])
    attrs = index('attributes')[career]
    return dict(rid=rid, index=slot, created=now, name=command['name'], nickname=command['nickname'],
                trend=command['trend'], trend_changed=now, powers=powers,
                prime=[int(attrs['i' + name + 'Init']) for name in ('Lidao', 'Gengu', 'Yuanqi', 'Shenfa', 'Dongcha')] + [0]*3,
                fashion=dict(changed=0, selected=0, sets=[[0]*35 for _ in range(30)]),
                model=default_model(), growth=[1, 0, 1, 1],
                lesson=dict(start=0, cy=[], wy=[], cy_master=0, wy_master=0),
                tour=[int(cfg['iDailyTourCount']), 0], combine_slots=[0, 0], passive_slots=[0]*5,
                limits=[], level=1, exp=0, flavor=[0]*4,
                quest=dict(updated=now, entries=[], exclusive_count=0))

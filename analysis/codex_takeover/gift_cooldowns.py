"""礼盒原冷却：运行时单调时钟，保存为墙钟截止秒，重登不中断。"""
from functools import lru_cache
from pathlib import Path
import json,math

SOURCE=Path(__file__).resolve().parent/'static/gifts/item_gift_rows.json'
VICTORY_BOX = 2002060
VICTORY_GROUP = 1982
# 共用调息比宝箱自身调息长。高位区分组键和原物品编号，沿用同一份截止时间存档。
VICTORY_GROUP_KEY = (1 << 32) | VICTORY_GROUP
VICTORY_GROUP_SECONDS = 180

# 原七日返利及周周生财共享组；沿用成员物品冷却键原子保存截止时间。
SHARED_SOURCES={tid:group for group in ((3000336,3000337,3000338,3000339,3000340,3000341,3000342),
    (3000345,3000346,3000347,3000348),
    (3000349,3000350,3000351,3000352)) for tid in group}

@lru_cache(maxsize=1)
def limits():
    rows=json.loads(SOURCE.read_bytes())['items']
    from cultivation_item_use_rules import item_rules
    from gift_social_skill_rules import resources as social_skills
    return ({int(k):round(row['cooldown'])/1000 for k,row in rows.items()if round(row['cooldown'])>0}|
            {int(k):round(row['cooldown'])/1000 for k,row in social_skills()['sources'].items()if round(row['cooldown'])>0}|
            {int(k):row['cooldown_ms']/1000 for k,row in item_rules().items()if row['cooldown_ms']>0}|
            {VICTORY_GROUP_KEY:VICTORY_GROUP_SECONDS})


def victory_packets(ready,now):
    from cooldown_protocol import CooldownRow,build_cooldown_instance
    rows = []
    for key,kind,ident in ((VICTORY_BOX,2,VICTORY_BOX),(VICTORY_GROUP_KEY,0,VICTORY_GROUP)):
        remaining = ready.get(key,0)-now
        if remaining>0:
            total = round(limits()[key]*1000)
            rows.append(CooldownRow(kind,ident,min(total,max(1,round(remaining*1000))),total))
    return [build_cooldown_instance(rows)] if rows else []

def validate(ready,mono):
    original=limits()
    if type(ready)is not dict or len(ready)>len(original):raise ValueError('Invalid gift cooldown map')
    for tid,deadline in ready.items():
        if type(tid)is not int or tid not in original:raise ValueError('Unknown original gift cooldown')
        if type(deadline)not in(int,float)or not math.isfinite(deadline)or deadline<0:raise ValueError('Invalid gift cooldown deadline')
        if max(0,deadline-mono)>original[tid]+.001:raise ValueError('Gift cooldown exceeds original duration')

def encode(ready,wall,mono):
    validate(ready,mono)
    return {str(tid):wall+deadline-mono for tid,deadline in sorted(ready.items())if deadline>mono}

def decode(saved,saved_at,wall,mono):
    if type(saved)is not dict or len(saved)>len(limits()):raise ValueError('Invalid saved gift cooldowns')
    result={}
    for key,deadline in saved.items():
        if type(key)is not str or not key.isascii()or not key.isdecimal()or str(int(key))!=key:raise ValueError('Invalid gift cooldown template key')
        tid=int(key)
        if tid not in limits():raise ValueError('Unknown original gift cooldown')
        if type(deadline)not in(int,float)or not math.isfinite(deadline):raise ValueError('Invalid saved gift cooldown deadline')
        if deadline<saved_at or deadline-saved_at>limits()[tid]+.001:raise ValueError('Saved gift cooldown exceeds original duration')
        # 原配置以毫秒计时；墙钟浮点减法不能额外延长一个200ms冷却。
        remaining=max(0,round((deadline-max(wall,saved_at))*1000))/1000
        if remaining:result[tid]=mono+remaining
    return result

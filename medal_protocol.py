"""原赛季战令查询/领奖/同步协议；未连接运行时解锁或发奖。"""
import struct
from native_items import response

REWARD_REQ,REWARD_RSP=0x7ef7,0x7ef8
QUERY_REQ,QUERY_RSP=0x7ef9,0x7efa
EXP_SYNC,SEASON_CHANGE=0x7efb,0x7efc

def decode_request(mid,inner,actor):
    if len(inner)<28 or int.from_bytes(inner[:4],'big')!=len(inner)or int.from_bytes(inner[4:8],'big')!=mid or int.from_bytes(inner[24:28],'big')!=mid:
        raise ValueError('战令请求长度或消息号不符')
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('战令请求角色不符')
    body=inner[28:]
    if mid==QUERY_REQ:
        if len(body)!=8:raise ValueError('战令查询字段长度不符')
        season,medal=struct.unpack('>ii',body)
        return dict(action='medal_query',season_id=season,medal_id=medal)
    if mid!=REWARD_REQ or len(body)!=15:raise ValueError('战令领奖字段长度或消息号不符')
    season,medal,level,free,paid,elite=struct.unpack('>iiiBBB',body)
    if any(flag not in(0,1)for flag in(free,paid,elite)):raise ValueError('战令领奖档位标记不符')
    return dict(action='medal_reward',season_id=season,medal_id=medal,level=level,free=free,paid=paid,elite=elite)

def info(season_id,medal_id,*,experience,paid,pay_locked,rewards,elite):
    # 原stMedal_info上限200条，每条I32等级和3个领取标记。
    if len(rewards)>200:raise ValueError('战令领取记录超过原上限')
    flags=(paid,pay_locked,elite,*[flag for _,free,pay,top in rewards for flag in(free,pay,top)])
    if any(type(flag)is not int or flag not in(0,1)for flag in flags):raise ValueError('战令状态标记不符')
    body=struct.pack('>iiiBBi',season_id,medal_id,experience,paid,pay_locked,len(rewards))
    return body+b''.join(struct.pack('>iBBB',*row)for row in rewards)+struct.pack('>B',elite)

def build_query(season_id,medal_id,*,experience,paid,pay_locked,rewards,elite,error=0):
    return response(QUERY_RSP,struct.pack('>iii',season_id,medal_id,error)+info(season_id,medal_id,
        experience=experience,paid=paid,pay_locked=pay_locked,rewards=rewards,elite=elite))

def build_reward(season_id,medal_id,level,*,free,paid,elite,error=0):
    if any(type(flag)is not int or flag not in(0,1)for flag in(free,paid,elite)):raise ValueError('战令领奖状态标记不符')
    return response(REWARD_RSP,struct.pack('>iiiiBBB',season_id,medal_id,error,level,free,paid,elite))

def build_experience(season_id,medal_id,experience):
    return response(EXP_SYNC,struct.pack('>iii',season_id,medal_id,experience))

def build_season_change(season_id,medal_id,clear_statistics):
    if type(clear_statistics)is not int or clear_statistics not in(0,1):raise ValueError('战令赛季清理标记不符')
    return response(SEASON_CHANGE,struct.pack('>iiB',season_id,medal_id,clear_statistics))

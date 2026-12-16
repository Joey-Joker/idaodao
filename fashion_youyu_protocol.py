"""原双人邀请和FollowLink固定wire；首Q保持不解释，不提供角色/关系授权。"""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import hashlib,math,struct
from native_items import response
from fashion_holding_hands import ROOT as HOLD, RELEASE as RELEASE_HAND
from fashion_carry import ROOT as CARRY, RELEASE as RELEASE_CARRY
from fashion_shuangfei import ROOT as SHUANGFEI
from fashion_clock_flower import ROOT as CLOCK_FLOWER
from fashion_fish_duet import ROOT as FISH_DUET, BRANCHES as FISH_DUET_BRANCHES
from fashion_shangwan import TRAIN_JOIN, TRAIN_LEAVE
from fashion_follow_variants import BY_JOIN, BY_LEAVE
from fashion_target_transforms import TRANSFORMS
from fashion_xiangsi import TRANSFER as XIANGSI_TRANSFER
from fashion_knights import FLOWERS

INVITE=0x64ca
INVITED=0x64cb
ANSWER=0x64cc
RESULT=0x64cd
SPECIAL_INVITE=0x64ce
SPECIAL_RESULT=0x64cf
FOLLOW_ALL=0xd41
FOLLOW_MODIFY=0xd42
ADD=2
REMOVE=1
REQUESTS=frozenset((INVITE,ANSWER,SPECIAL_INVITE))
SONG=20201218
FARSHORE=20200903
YAOYAN=20182873
QIANYUAN=20182836
SNOW=331021
HUANJIAN=331018
YONGHUAI=331120
DUET_ROOT_BEHAVIOR_OVERRIDES=frozenset((HUANJIAN,YONGHUAI))
XINYI=20162751
ZHUOXIN=20162756
XINTIAN=20200881
WANGFANHUA=20201677
FENGXIE=20201746
YESHANGHAI=20201748
JIAOYOU=20201803
JIAOYOU_SUMMON=20201831
WANYUE=20201816
LONGQI=20201863
KOUSHU=20201934
CHAOYI=20201985
LINGZE=20202031
KUIJU=20202069
DELAYED_DUETS=frozenset((FENGXIE,YESHANGHAI,JIAOYOU,WANYUE,LONGQI,KOUSHU,CHAOYI,LINGZE,KUIJU))
DUET_CHILDREN={
    FISH_DUET:FISH_DUET_BRANCHES,
    HUANJIAN:frozenset((331019,331020,331185,331186)),
    YONGHUAI:frozenset((331121,331122,331123)),
    SONG:frozenset((20201219,20201220)),
    FARSHORE:frozenset((20200905,20200906,20200907)),
    XINYI:frozenset((20162752,20162753)),
    ZHUOXIN:frozenset(range(20162757,20162766)),
    XINTIAN:frozenset((20200882,20200883,20200884,20200885,20200888,20200889)),
    WANGFANHUA:frozenset(range(20201678,20201687)),
    FENGXIE:frozenset(range(20201737,20201746)),
    YESHANGHAI:frozenset(range(20201749,20201758)),
    JIAOYOU:frozenset(range(20201804,20201813)),
    WANYUE:frozenset(range(20201817,20201826)),
    LONGQI:frozenset(range(20201864,20201873)),
    KOUSHU:frozenset(range(20201935,20201944)),
    CHAOYI:frozenset(range(20201986,20201995)),
    LINGZE:frozenset(range(20202032,20202041)),
    KUIJU:frozenset(range(20202070,20202079)),
}
CHILD_SKILLS=frozenset((JIAOYOU_SUMMON,)).union(*DUET_CHILDREN.values())
SOURCES={'youyu_duet_request_native_20261112_v2.json':'e470964487f0cacb2472b1a553c5eb0e3ad0fc9c03b3efb392d9d5eeb9362574',
    'youyu_follow_wire_static_20261112.json':'7702db28dbe0a92e15e3edc03ea47a79ff839f97cdd3cab3db6272d6b9c90ca3',
    'youyu_15f_participant_facts_20261112.json':'cf8c45a381c4e0bf01ae4529b4f9c368154ba8a0ded9082e5791975b4415b476'}


@lru_cache(maxsize=1)
def sources():
    folder=Path(__file__).resolve().parent/'static/mall/fashion_resources'
    for name,expected in SOURCES.items():
        if hashlib.sha256((folder/name).read_bytes()).hexdigest()!=expected:raise ValueError('Original duet codec source changed: '+name)
    return True


def integer(value,low,high):
    if type(value)is not int or not low<=value<=high:raise ValueError('Original duet integer range')
    return value


def player(actor):
    integer(actor,1,2**64-1)
    if(actor>>48)&15!=1:raise ValueError('Original ordinary duet requires a real player RID')
    return actor


def payload(mid,opaque,peer,skill,result=None,*,extra_opaque=None):
    sources();integer(opaque,0,2**64-1);player(peer);integer(skill,1,2**32-1)
    if mid in(INVITE,INVITED,SPECIAL_INVITE)and result is None and extra_opaque is None:
        return struct.pack('>QQI',opaque,peer,skill)
    if mid in(ANSWER,RESULT)and extra_opaque is None:
        integer(result,-2**31,2**31-1);return struct.pack('>QQIi',opaque,peer,skill,result)
    if mid==SPECIAL_RESULT:
        integer(result,-2**31,2**31-1);integer(extra_opaque,0,2**64-1)
        return struct.pack('>QQIQi',opaque,extra_opaque,skill,peer,result)
    raise ValueError('Original duet opcode/payload variant mismatch')


def notification(mid,opaque,peer,skill,result=None,*,extra_opaque=None):
    if mid not in(INVITED,RESULT,SPECIAL_RESULT):raise ValueError('Original duet server notification opcode')
    return response(mid,payload(mid,opaque,peer,skill,result,extra_opaque=extra_opaque))


def decode_request(mid,packet,actor):
    sources();player(actor)
    if mid not in REQUESTS:raise ValueError('Unsupported original duet request')
    size=24 if mid==ANSWER else 20
    if(type(packet)is not bytes or len(packet)!=28+size
       or struct.unpack_from('>II',packet)!=(len(packet),mid)
       or int.from_bytes(packet[16:24],'big')!=actor or int.from_bytes(packet[24:28],'big')!=mid):
        raise ValueError('Original duet request envelope/owner mismatch')
    values=struct.unpack('>QQIi'if mid==ANSWER else'>QQI',packet[28:])
    opaque,peer,skill=values[:3];player(peer);integer(skill,1,2**32-1)
    return dict(opaque=opaque,peer=peer,skill=skill,**(dict(result=values[3])if mid==ANSWER else{}))


def cast(skill,source,target,flow,*,routine,direction):
    """固定双方15F参与者编码。实际目标写入targetList。

    原199 cooperatorType0不消费第二Q；目标放原targetList。完整首defender
    赋值链/实际AdjustDir仍未实机证明，不把这个序列化器当作动作已完成。
    """
    from skill_protocol import build_cast_visual_probe
    from fashion_splash import ROOT_BY_CHILD
    from fashion_hammer import CHILDREN as HAMMER_ACTIONS
    sources();player(source);integer(flow,0,65535)
    if type(routine)is not int or routine not in(1,0x101):raise ValueError('Original Youyu root START/DEFAULT routine required')
    if type(direction)not in(int,float)or not math.isfinite(direction):raise ValueError('Original finite cast direction')
    if skill in BY_JOIN or skill in(20200711,20182663,YAOYAN,QIANYUAN,HOLD,CLOCK_FLOWER,SNOW,CARRY,SHUANGFEI,TRAIN_JOIN,XIANGSI_TRANSFER,FLOWERS) or skill in DUET_CHILDREN or skill in CHILD_SKILLS or skill in TRANSFORMS or skill in ROOT_BY_CHILD or skill in HAMMER_ACTIONS:
        if skill in DUET_CHILDREN and skill not in DUET_ROOT_BEHAVIOR_OVERRIDES and routine!=1:
            raise ValueError('Original duet root requires a START acknowledgement')
        if skill in CHILD_SKILLS and routine!=0x101:
            raise ValueError('Original duet child requires a DEFAULT presentation')
        player(target)
        if target==source:raise ValueError('Original duet rejects self')
    elif (skill not in BY_LEAVE and skill not in (RELEASE_HAND,RELEASE_CARRY,TRAIN_LEAVE)) or target is not None:raise ValueError('Exact original duet target required')
    return build_cast_visual_probe(skill,source,flow,routine=routine,caster_direction=direction,target=target)


@dataclass(frozen=True)
class FollowUnit:
    actor:int
    x:int
    y:int
    direction:float


def unit(row):
    player(row.actor);integer(row.x,-2**31,2**31-1);integer(row.y,-2**31,2**31-1)
    if type(row.direction)not in(int,float)or not math.isfinite(row.direction):raise ValueError('Original finite follow direction')
    return struct.pack('>Qiif',row.actor,row.x,row.y,row.direction)


def follow_all(units,*,knot_x,knot_y):
    """n0原本无清场语义；此函数只编码，不推断删除整个队列。"""
    sources();units=tuple(units);integer(len(units),0,100)
    integer(knot_x,-2**31,2**31-1);integer(knot_y,-2**31,2**31-1)
    return response(FOLLOW_ALL,struct.pack('>iii',len(units),knot_x,knot_y)+b''.join(unit(row)for row in units))


def follow_modify(leader,target,operation,*,knot_x,knot_y,x,y,direction):
    sources();player(leader);target_pose=unit(FollowUnit(target,x,y,direction))
    if operation not in(ADD,REMOVE):raise ValueError('Original consumed follow operation must be ADD2/REMOVE1')
    integer(knot_x,-2**31,2**31-1);integer(knot_y,-2**31,2**31-1)
    return response(FOLLOW_MODIFY,struct.pack('>Q',leader)+target_pose[:8]
        +struct.pack('>iiB',knot_x,knot_y,operation)+target_pose[8:])

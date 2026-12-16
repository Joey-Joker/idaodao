"""原233B逐成员序列及邀请字段；复用已核验的单成员记录编码。"""
import struct
from static.dungeons import team_protocol as base

MAX_MEMBERS=40 # 原39716A0成员数组解码边界，不是修改旧包的count。
POS_ARRANGE_REQ=0x236b
POS_ARRANGE_RSP=0x236c
POS_ARRANGE_NOTIFY=0x236d
REQUESTS=frozenset((0x23bd,0x23ab,0x235f,0x2329,0x2338,0x232f,0x2332,POS_ARRANGE_REQ))

def _name(name):
    raw=name.encode('utf8')
    if len(raw)>31 or b'\0'in raw:raise ValueError('原队伍名称长度/终止符')
    return struct.pack('>I',len(raw)+1)+raw+b'\0'

def member_record(member,*,entered=0,index=0):
    if type(index)is not int or not 0<=index<MAX_MEMBERS:raise ValueError('原成员索引范围')
    # 原单成员包头29B，末尾副队长数/服务器/世界地址12B。
    # 留存编码器已证明记录中的字符串是长度前缀，不能按固定8F切wire。
    row=bytearray(base.info(1,1,member,entered=entered)[12+29:-12])
    struct.pack_into('>i',row,0x41,index)
    return bytes(row)

def info(team_id,team_type,leader,members,*,entered=None,slots=None):
    if type(team_id)is not int or not 0<team_id<2**64 or team_type not in(1,2):raise ValueError('队伍身份/类型')
    if not isinstance(members,(tuple,list))or not 1<=len(members)<=MAX_MEMBERS:raise ValueError('原队伍成员数量边界')
    actors=[m['actor']for m in members]
    if len(set(actors))!=len(actors)or leader not in actors:raise ValueError('真实队长/唯一成员')
    entered={}if entered is None else entered
    slots={actor:i for i,actor in enumerate(actors)} if slots is None else slots
    rows=[member_record(m,entered=entered.get(m['actor'],0),index=slots[m['actor']])for m in members]
    body=struct.pack('>QiQiBi',team_id,team_type,leader,0,0,len(rows))+b''.join(rows)
    return base.response(0x233b,body+struct.pack('>iii',0,0,0))

def invite_result(error,target_name):return base.response(0x2330,struct.pack('>i',error)+_name(target_name))
def invite_notify(member,team_id,team_type,leader,count):
    body=struct.pack('>Qi',member['actor'],member['career'])+_name(member['name'])
    body+=struct.pack('>iiQiQi',member['level'],count,team_id,team_type,leader,0)
    return base.response(0x2331,body)
def entered(team_id,error=0):return base.response(0x2333,struct.pack('>iQ',error,team_id))
def joined(member,*,entered=0,index=0):return base.response(0x2334,member_record(member,entered=entered,index=index))
def left(actor,team_id):return base.response(0x233a,struct.pack('>QQ',actor,team_id))
def leader_changed(team_id,leader):return base.response(0x232e,struct.pack('>QQ',team_id,leader))
def type_changed(team_type):return base.response(0x2361,struct.pack('>i',team_type))

def arrange_result(error):
    return base.response(POS_ARRANGE_RSP,struct.pack('>i',error))

def positions_arranged(team_id,slots):
    count=len(slots)
    body=struct.pack(f'>Qi{count}Q{count}i',team_id,count,*slots,*slots.values())
    return base.response(POS_ARRANGE_NOTIFY,body)

def decode_request(mid,data,actor):
    if mid==POS_ARRANGE_REQ:
        if type(data)is not bytes or len(data)<32:raise ValueError('原团队换位请求长度')
        length,outer,zero,_,rid,selector,count=struct.unpack_from('>IIIIQIi',data)
        if(length,outer,zero,rid,selector)!=(len(data),mid,0,actor,mid):
            raise ValueError('原团队换位请求身份')
        if not 1<=count<=MAX_MEMBERS or len(data)!=32+12*count:
            raise ValueError('原团队换位请求人数/长度')
        values=struct.unpack_from(f'>{count}Q{count}i',data,32)
        return tuple(zip(values[:count],values[count:]))
    if mid not in(0x232f,0x2332):return base.decode_request(mid,data,actor)
    if type(data)is not bytes or len(data)<28:raise ValueError('原邀请请求长度')
    length,outer,zero,tick,rid,selector=struct.unpack_from('>IIIIQI',data)
    if(length,outer,zero,rid,selector)!=(len(data),mid,0,actor,mid):raise ValueError('原邀请请求身份')
    if mid==0x2332:
        if len(data)!=52:raise ValueError('原邀请应答24B')
        result,inviter,team_id,server=struct.unpack_from('>iQQi',data,28)
        return dict(result=result,inviter=inviter,team_id=team_id,server=server)
    if len(data)<41:raise ValueError('原邀请目标RID/名称')
    target,size=struct.unpack_from('>QI',data,28)
    raw=data[40:]
    if not 1<=size<=32 or len(raw)!=size or raw[-1:]!=b'\0'or b'\0'in raw[:-1]:raise ValueError('原邀请名称序列')
    return dict(target=target,name=raw[:-1].decode('utf8'))

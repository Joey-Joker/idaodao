"""Original single-member team wire layouts, without simulated teammates."""
import struct

def response(mid,body):return struct.pack('>III',12+len(body),mid,mid)+body

def decode_request(mid,data,actor):
    sizes={0x23bd:1,0x23ab:1,0x235f:4,0x2329:8,0x2338:8}
    size=sizes.get(mid)
    if size is None or type(data)is not bytes or len(data)!=28+size:raise ValueError('Original team request shape')
    length,outer,zero,tick,rid,selector=struct.unpack_from('>IIIIQI',data)
    # 原客户端选角前排队的只读查询可能在选角后送达，仍带RID0。
    # 查询只读取当前连接自己的队伍；任何修改动作仍须匹配实际角色。
    expected_rid=0 if mid==0x23ab and rid==0 else actor
    if (length,outer,zero,rid,selector)!=(len(data),mid,0,expected_rid,mid):raise ValueError('Original team request identity')
    if size==1:return data[28] # Query reserve is an observed opaque byte.
    return int.from_bytes(data[28:],'big',signed=size==4)

def create_result(error,flag):return response(0x23be,struct.pack('>iB',error,flag))
def change_result(team_type,error=0):return response(0x2360,struct.pack('>ii',team_type,error))
def dismiss_result(error=0):return response(0x232a,struct.pack('>i',error))
def leave_result(team_id,error=0):return response(0x2339,struct.pack('>iQ',error,team_id))
def dismissed(team_id):return response(0x232b,struct.pack('>Q',team_id))

def info(team_id,team_type,member,*,entered=0):
    """Original233B with one genuine leader/member and no vice leaders.

    Unconfigured loot mode0 uses the original reserved-byte union, not a
    restored server distribution rule. No loot is handled by this module.
    Network world/server addresses remain zero for this local-only team.
    """
    if type(team_id)is not int or not 0<team_id<2**64 or team_type not in (1,2):raise ValueError('Local team identity/type')
    actor=member['actor'];name=member['name'].encode('utf-8')
    if type(actor)is not int or not 0<actor<2**64 or not 1<=len(name)<=31 or b'\0' in name:raise ValueError('Own member identity/name')
    prefix=bytearray(0x5a)
    fields=[(0,'Q',actor),(8,'i',member['map_id']),(12,'Q',member.get('instance',0)),
        (0x14,'i',member['x']),(0x18,'i',member['y']),(0x1c,'B',int(member['hp']>0)),
        (0x1d,'i',member['hp']),(0x21,'i',member['max_hp']),(0x25,'i',member['mp']),(0x29,'i',member['max_mp']),
        (0x2d,'i',member.get('max_dingli',0)),(0x31,'i',member.get('dingli',0)),(0x35,'i',1),
        (0x3d,'I',entered),(0x56,'i',member['career'])]
    for offset,kind,value in fields:
        if type(value)is not int:raise ValueError('Native team integer field')
        struct.pack_into('>'+kind,prefix,offset,value)
    body=struct.pack('>QiQiBi',team_id,team_type,actor,0,0,1)+bytes(prefix)
    body+=struct.pack('>I',len(name)+1)+name+b'\0'
    body+=struct.pack('>iiBiii',member.get('scene_id',0),member['level'],member.get('gender',0),member['gongli'],member['zhanli'],0)
    body+=struct.pack('>iii',0,0,0) # vice count, local unassigned team-server/world-address
    return response(0x233b,body)

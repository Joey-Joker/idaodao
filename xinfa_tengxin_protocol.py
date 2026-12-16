"""Original Tengxin and milestone codecs, including offline ordinary rolls."""
import struct
from skill_protocol import request_body,response
from xinfa_protocol import new_row

def decode_request(inner,actor):
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('Xinfa Tengxin actor mismatch')
    body=request_body(0x456c,inner)
    if len(body)!=10:raise ValueError('Xinfa Tengxin request size')
    pos,item,count=struct.unpack('>Hii',body)
    return dict(mid=0x456c,position=pos,item_id=item,count=count)

def milestone_row(row):
    """原39852C0：承武保底和档位领取次数；后者保留既有nx_pity存档键。"""
    cw=row.get('cw_pity',[]);nx=row.get('nx_pity',[])
    if len(cw)>5 or len(nx)>16:raise ValueError('Xinfa2 milestone pity limits')
    body=struct.pack('>iQQi',row.get('group_id',0),row.get('total_count',0),row.get('claimed',0),len(cw))
    body+=b''.join(struct.pack('>ii',r['efficiency'],r['progress']) for r in cw)
    body+=struct.pack('>i',len(nx))
    body+=b''.join(struct.pack('>iQ',r['id'],r['progress']) for r in nx)
    return body

def tengxin_response(position,item_id,created=(),milestone=None,error=0):
    if len(created)>5:raise ValueError('Xinfa2 creation count')
    body=struct.pack('>iHi',error,position,len(created))
    body+=struct.pack('>'+str(len(created))+'H',*(pos for pos,row in created))
    body+=b''.join(new_row(row) for pos,row in created)
    body+=milestone_row(milestone or {})+struct.pack('>i',item_id)
    return response(0x456d,body)

def info_with_milestones(progress):
    """Use the production full snapshot for both empty and populated milestones."""
    from xinfa_protocol import info
    return info(progress)

def milestone_claim_response(group_id,claimed_count=0,total_claimed=0,milestone=None,error=0):
    """原4579/3985820：本次领取次数、累计领取次数及完整里程碑。"""
    return response(0x4579,struct.pack('>iiQQ',error,group_id,claimed_count,total_claimed)
                    +milestone_row(milestone or {}))


def chengwu_response(position,slot,source_id=0,error=0):
    return response(0x457b,struct.pack('>iHBi',error,position,slot,source_id))


def ningxin_response(position,row=None,error=0):
    return response(0x4577,struct.pack('>ii',error,position)+new_row(row or dict(id=0,source_id=0,source_position=0)))

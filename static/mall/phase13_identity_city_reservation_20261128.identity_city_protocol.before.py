"""Exact original basic ShiJing wire schema; no scene/reward policy.

Family3CDD2B0->3CDB710. Nested original data3B3C0D0/3B3B050/3B38D20.
Unsupported social/AI and event arrays are not populated with invented records.
"""
import struct
from skill_protocol import request_body,response

REQUESTS=frozenset((0x8ad5,0x8ad7,0x8ad9,0x8ae7,0x8af2,0x8af8,0x8b39,0x8b3b,0x8b3d,0x8b3f))
WORK_TAIL=('work_state','work_id','start','end','reward_at','extra_judge','extra_count','energy_cost','skill_point','money','reputation','turmoil','suspicion')
def _i(*values):
    if any(type(v)is not int or not -(2**31)<=v<2**31 for v in values):raise ValueError('city native I32')
    return struct.pack('>'+'i'*len(values),*values)
def _count(rows,maximum):
    if type(rows)not in(list,tuple)or len(rows)>maximum:raise ValueError('city original count bound')
    return _i(len(rows))

def decode_request(mid,inner,actor):
    if mid not in REQUESTS:return None
    body=request_body(mid,inner)
    if int.from_bytes(inner[16:24],'big')!=actor:raise ValueError('city request owner')
    if mid==0x8ad5:
        if len(body)!=1:raise ValueError('city query U8')
        return dict(mid=mid,action='city_query',need_npc=body[0])
    count={0x8ad7:6,0x8ad9:1,0x8ae7:2,0x8af2:3,0x8af8:2,0x8b39:1,0x8b3b:2,0x8b3d:2,0x8b3f:1}[mid]
    if len(body)!=count*4:raise ValueError('city original request size')
    values=struct.unpack('>'+'i'*count,body)
    if mid==0x8ad7:return dict(mid=mid,action='city_attributes',juben_id=values[0],npc_id=values[1],attributes=list(values[2:]))
    keys={0x8ad9:('city_enter',('reserved',)),0x8ae7:('city_reset',('juben_id','npc_id')),
        0x8af2:('city_exit_reset',('flag','juben_id','npc_id')),0x8af8:('city_select',('juben_id','npc_id')),
        0x8b39:('city_work_info',('reserved',)),0x8b3b:('city_work_start',('work_id','work_time')),
        0x8b3d:('city_work_stop',('work_id','manual_check')),0x8b3f:('city_work_reward',('work_id',))}
    action,names=keys[mid];return dict(zip(names,values),mid=mid,action=action)

def result(mid,error=0,*,juben_id=0,npc_id=0,flag=0):
    if mid in(0x8ad8,0x8ada,0x8ae8,0x8af9):body=_i(error,juben_id,npc_id)
    elif mid==0x8af3:body=_i(error,flag,juben_id,npc_id)
    elif mid in(0x8b3c,0x8b3e,0x8b40):body=_i(error)
    else:raise ValueError('city original result opcode')
    return response(mid,body)

def work_data(row):
    skills=row.get('skills',[]);items=row.get('items',[])
    body=_i(row['energy'],row['recovery_at'])+_count(skills,20)
    for s in skills:body+=_i(s['id'],s['level'],s['points'])
    body+=_i(*(row.get(k,0)for k in WORK_TAIL))+_count(items,10)
    for r in items:body+=_i(r['id'],r['count'])
    # cur_question_id_num then cur_question_index/last_time/right_cnt and
    # event_list_num: all zero, not fabricated answered questions or events.
    return body+_i(0,0,0,0,0)

def work_info(juben_id,npc_id,row):return response(0x8b3a,_i(juben_id,npc_id)+work_data(row))

def juben_data(row):
    attrs=row['attributes'];items=row.get('items',[])
    body=_count(attrs,4)+_i(*attrs)+_i(row['juben_id'],row['npc_id'],row.get('reputation',0),row.get('suspicion',0),row.get('turmoil',0))
    body+=_count(items,80)
    for r in items:body+=_i(r['id'],r['count'])
    body+=work_data(row['work'])
    body+=_i(*([0]*8)) # Original prison record, no fabricated detention.
    body+=_i(0,row.get('morality',0),0) # random timestamp, morality, decaytime
    body+=_i(*row.get('position',[0]*5))
    return body+_i(0,0) # No first-plot quest completion or exit-reset flag.

def snapshot(juben_id,npc_id,rows,*,work_skills=()):
    body=_i(juben_id,npc_id)+_count(rows,3)
    body+=b''.join(juben_data(r)for r in rows)
    body+=_i(0) # Achievement count: no invented plot achievements.
    body+=_count(list(work_skills),20)
    for r in work_skills:body+=_i(r['id'],r['level'])
    body+=_i(0) # Original persistent NPC-friendliness count.
    body+=_i(0) # 8AD6 extra NPC state count (bound140), not fake NPC spawns.
    return response(0x8ad6,body)

def failure(command,error):
    if type(error)is not int or error>=0:raise ValueError('city negative error required')
    response_mid={0x8ad7:0x8ad8,0x8ad9:0x8ada,0x8ae7:0x8ae8,0x8af2:0x8af3,0x8af8:0x8af9,
        0x8b3b:0x8b3c,0x8b3d:0x8b3e,0x8b3f:0x8b40}.get(command['mid'])
    if response_mid is None:raise ValueError('city query has no scalar failure ACK')
    return result(response_mid,error,juben_id=command.get('juben_id',0),npc_id=command.get('npc_id',0),flag=command.get('flag',0))

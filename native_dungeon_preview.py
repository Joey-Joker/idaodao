"""Explicit one-use current encounter preview, including unspawned first Boss."""
from pathlib import Path
import copy,json,math,re,time
from native_inventory_store import no_duplicate_keys
from native_dungeon_preview_position import _position_packet

def preview(runtime,command,*,wall_clock=time.time,**timing):
    r=runtime;ctx=r.context
    if (type(command)is not dict or not r.active() or ctx['phase']!='active' or
        not 0<=r.index<len(r.rows) or (r.boss and r.boss['hp'][0]<=0)):
        raise ValueError('当前没有可预览的首领阶段')
    index=r.index;boss=r.boss;row=r.rows[index]
    if (command.get('instance')!=str(ctx['id']) or type(command.get('boss_id'))is not int or
        command['boss_id']!=row['boss_id']):raise ValueError('预览所属话本或阶段已变化')
    if ('actor'in command and command['actor']!=str(r.mall.actor)) or ('scene'in command and command['scene']!=r.scene):
        raise ValueError('预览所属角色或场景已变化')
    if r.intros and r.intros.blocked(row['boss_id']):raise ValueError('请等当前登场镜头结束')
    gid=command.get('grant_id')
    if type(gid)is not str or not re.fullmatch('[0-9a-f]{32}',gid):raise ValueError('需要本次预览授权')
    path=Path(r.store.path).parent/'dungeon_preview_authorizations.json'
    try:
        with path.open('rb') as stream:raw=stream.read(32769)
        if len(raw)>32768:raise ValueError('预览授权过长')
        data=json.loads(raw,object_pairs_hook=no_duplicate_keys)
    except (OSError,ValueError,UnicodeError) as error:raise ValueError('没有有效的本次预览授权') from error
    if (type(data)is not dict or data.get('schema')!='one-use-local-dungeon-preview' or
        type(data.get('grants'))is not list or len(data['grants'])>128 or any(type(g)is not dict for g in data['grants'])):
        raise ValueError('预览授权格式无效')
    grants=[g for g in data['grants'] if g.get('id')==gid]
    if len(grants)!=1:raise ValueError('没有唯一的本次预览授权')
    grant=grants[0];now=wall_clock()
    expected=dict(actor=r.mall.actor,map_id=ctx['map_id'],boss_id=row['boss_id'],instance=ctx['id'])
    if (any(type(grant.get(k))is not int or grant[k]!=v for k,v in expected.items()) or
        grant.get('scene')!=r.scene or type(now)not in(int,float) or not math.isfinite(now) or
        type(grant.get('expires'))not in(int,float) or not math.isfinite(grant['expires']) or
        not now<=grant['expires']<=now+3600):raise ValueError('预览授权已过期或不属于本角色/场景/阶段')
    key='dungeon-preview.'+gid
    if key in r.store.state.gm_history:raise ValueError('本次预览授权已使用')
    if len(r.store.state.gm_history)>=4096:raise ValueError('预览授权记录已满')
    def guard():
        return (r.index==index and r.boss is boss and r.rows[index] is row and
                (boss is None or boss['hp'][0]>0))
    packet,position=_position_packet(r,row,guard,**timing)
    proposed=copy.deepcopy(r.store.state)
    proposed.gm_history[key]=dict(command=dict(action='one-use-local-dungeon-preview',grant_id=gid,**expected),
        result=dict(completed=True,position=list(position),normal_travel_validation=False,timestamp=int(now)))
    r._commit(proposed)
    movement=getattr(r.c,'movement',None)
    if movement is not None:movement.sampled=False
    packets=r._clear_casts()
    r.emit('dungeon_debug_current_preview_requested',**expected,position=list(position),normal_travel_validation=False)
    return [*packets,packet,*r._notice('调试预览：沿原位置靠近'+row['name']+'，最终保留约5米取景距离，请等待登场镜头。')]

"""阿筑 LOCAL 图示与已发布金扇操作；实际控制事务由机制 owner 提交。"""
import copy,hashlib,json,math


def _offerings(m):
    s=m.state;position=s['position'];center=s['ground']['center'];active=m.active()
    result=[]
    for kind,collection in(('pickup','gold'),('throw','tokens')):
        for index,item in enumerate(s[collection],1):
            request=dict(generation=s['generation'],epoch=s['epoch'],object_id=item['id'])
            signature=[kind,s['cycle'],request]
            operation='azhu:'+hashlib.sha256(json.dumps(signature,sort_keys=True,separators=(',',':')).encode()).hexdigest()
            enabled=active and item['cycle']==s['cycle']
            if kind=='pickup':
                enabled=enabled and len(s['tokens'])<4 and position[3]==item['position'][3] and math.dist(position[:3],item['position'][:3])<=180
                label='拾取金扇 '+str(index)+'（1.8米内）'
            else:
                request['target']=m.boss['actor']
                enabled=enabled and position[3]==center[3] and math.dist(position[:3],center[:3])<=4000 and s['elapsed']>=s['use_after']
                label='投掷金扇 '+str(index)+'（朝阿筑）'
            result.append((dict(id=operation,label=label,enabled=enabled),kind,request))
    return result


def public(m):
    if not m.ready:
        m.portal_operations={}
        return dict(title='阿筑 · LOCAL 离线图示',text='正在等待场地高度与角色位置就绪。',
            token=m.query_token,round=-1,operations=[],geometry=None)
    s=m.state;view=m.public();offers=_offerings(m)
    m.portal_operations={op['id']:(kind,copy.deepcopy(request))for op,kind,request in offers}
    geometry=dict(kind='azhu',elapsed=s['elapsed'],closed=s['closed'],paused=s['paused'],reason=s['reason'],
        center=list(s['ground']['center']),player=dict(position=list(s['position']),radius=40),
        boss=dict(position=list(m.boss['physical']),hp=list(m.boss['hp'])),
        lanterns=view['lanterns'],paths=copy.deepcopy(s['ground']['paths']),fans=view['fans'],
        marks=view['marks'],flowers=view['flowers'],gold=view['gold'],tokens=view['tokens'],
        flights=copy.deepcopy(s['flights']),stacks=s['stacks'],stacks_until=s['stacks_until'],
        use_after=s['use_after'],next_dance=view['next_dance'],cue=view['cue'])
    return dict(title='阿筑 · LOCAL 离线图示',
        text='圆形范围按实际场地坐标显示；图上拖动或点击不会移动角色，请在游戏中走位。灯柱可遮挡飞扇。金扇拾取距离1.8米，投掷范围40米，冷却2秒，飞行1秒；离线补充伤害500000。',
        token=s['generation'],round=s['cycle'],operations=[op for op,_,_ in offers],geometry=geometry)


def resolve(m,command):
    """仅在 owner 时间边界就绪后调用；返回值不代表 Store 已提交。"""
    if not m.ready or not m.active():raise ValueError('阿筑场地未就绪或遭遇已暂停/结束')
    s=m.state
    if command['mechanic_token']!=s['generation'] or command['mechanic_round']!=s['cycle']:
        raise ValueError('阿筑金扇操作不属于当前遭遇/轮次')
    published=m.portal_operations.get(command['operation'])
    current=next(((kind,request)for op,kind,request in _offerings(m)
        if op['id']==command['operation'] and op['enabled']),None)
    if published is None or current!=published:raise ValueError('阿筑金扇操作已过期或当前站位/时机不允许')
    kind,request=current
    return kind,dict(request,serial=s['serial'],nonce=command['command_id'])

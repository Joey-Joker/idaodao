"""Project only captured11017's unconditional Persist StatusRide into native161.

Original selector1 is bStatus(u8),wLayer(BEu16). Native ADD increments this
instance's status count; native DEL subtracts the retained parameter. Equipment,
cast completion and publication remain the caller's existing transaction gates.
Evidence: static/movement/mount_status_parameter_original.json.
"""


def source_status_parameters(buff,definition):
    if buff==402045:
        from native_mount_flight import buff_definition
        original=buff_definition(buff)
        # 两次原采集的QS指针不同；比较原操作和值，不能比较堆指针hash。
        frames=definition['functions']['PersistFunc']['frames']
        ops=[(op['operation_name'],[a['value']for a in op['arguments']])for fr in frames for op in fr['operations']]
        if (any(definition[k]!=original[k]for k in('id','group','behavior','param'))
            or len(frames)!=1 or frames[0]['conditions']or ops!=[('ModifyStatus',['StatusAirHorse','1'])]):
            raise ValueError('原飞行坐骑Buff来源不符')
        return((62,1),)
    if buff!=11017:return()
    if not isinstance(definition,dict)or any(definition.get(k)!=v for k,v in
            (('id',11017),('behavior',11028),('group',11017),('param',0))):
        raise ValueError('Missing original mount Buff definition')
    persist=definition.get('functions',{}).get('PersistFunc',{})
    matches=[]
    for frame in persist.get('frames',[]):
        for operation in frame.get('operations',[]):
            if operation.get('operation_name')!='ModifyStatus':continue
            values=[argument.get('value')for argument in operation.get('arguments',[])]
            if frame.get('conditions')or values!=['StatusRide','1']:
                raise ValueError('Original mount StatusRide source not proved')
            matches.append((23,1))
    if matches!=[(23,1)]:raise ValueError('Original mount StatusRide source not proved')
    return tuple(matches)


def speed_source(e,state,scope,now,store):
    """仅当前角色的原骑乘租约和当前衣柜29/30部位提供速度。"""
    buff=state.get('buffs',{}).get(str(e.actor),{}).get('11017')
    if not buff or buff['until']<=now:return None
    if buff.get('native')is not True or buff.get('source')!=e.actor or buff.get('group')!=11017:
        raise ValueError('骑乘速度缺少当前角色原11017状态')
    from role_fashion_projection import project_role_fashion
    from native_mount_speed_resources import resources
    equipment=project_role_fashion(store)['equipment'];rows=resources()['items'];sources=[]
    if not equipment[29]:raise ValueError('骑乘速度缺少当前已穿戴坐骑')
    for position in(29,30):
        tid=equipment[position]
        if not tid:continue
        row=rows[str(tid)]
        if position not in row['positions']or any(any(c)for c in row['conditions']):
            raise ValueError('骑乘速度来源部位或原属性条件未核验')
        if position==30 and not(set(row['categories'])&set(rows[str(equipment[29])]['categories'])-{20000}):
            continue
        sources.append(dict(template=tid,position=position,attributes=row['attributes']))
    return dict(lease='mount_equipment_11017',kind='original_mount_equipment_speed',serial=buff['serial'],
        speed=sum(a['speed']for r in sources for a in r['attributes']),sources=sources,scope=scope)


def stage_speed(e,state,context,packets):
    """共通施法已有原子事务发布速度，读条确认不提前上马。"""
    owner=getattr(e,'_career_cast_owner',None)
    if owner is None:return
    from native_mount_flight import sync_equipment
    sync_equipment(e,state,context,packets)
    from native_career_speed_owner import KEY,stage_pursuit
    if ('11017'not in state.get('buffs',{}).get(str(e.actor),{})
        and state.get('status',{}).get(KEY,{}).get('mount')is None):return
    plan=dict(state=state,packets=packets)
    stage_pursuit(owner,e,plan,context)
    if plan['state']is not state:
        state.clear();state.update(plan['state'])

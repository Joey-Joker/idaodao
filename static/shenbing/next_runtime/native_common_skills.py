"""Source-bound common skills sharing Entry's sole ledger and transaction.

No Store, input, thread, native call or independent resource/Buff authority.
Original compiled callbacks are retained. Scene leases, accumulation selection
and missing-mainquest readiness are explicitly offline rules, not original
server timing. Three camera modes and clientSkill roots stay client-local.
"""
from pathlib import Path
from functools import lru_cache
import copy,hashlib,json,math,struct,time

HERE=Path(__file__).resolve().parent
POLICY='offline-common-shared-entry-v1'
SERVER_ROOTS=frozenset((1101700,1103200,1106001,1107005,1107006,1107007,1107008,
    1108001,1113000,1113100,1114001,1119000,1200000,2101001,2104001,2110001))
INTRINSIC=frozenset((1107002,2102001))
HS_DIRECTIONS={1107001:(11060,1107006),1107002:(11061,1107005),1107003:(11062,1107007),1107004:(11063,1107008)}
NATIVE_ONLY=frozenset((1101000,1105001,2105001,2106001,2107001,2120001))
MOTION=frozenset(('Ascend','Slide','Soar','Smash'))
STRIKE={'ST_DEFAULT':0,**{'ST_TYPE_'+str(i):i for i in range(1,7)}}
DIFFERENCES=(
    '主线缺失补偿仅授予原来源、等级和职业允许的武学，不标记任何主线完成。',
    '原零/负时长姿态Buff采用离线场景租约，直到原取消条件或切图清理；未恢复原服务端默认时长。',
    '大轻功每次授权仅选择一个原蓄力段，重复施放在3秒离线窗口推进一段；不自动循环全部五段。',
    '大轻功11007就绪标记仅对已学根、当前可信地面且无11008时补偿；这不是原任务奖励证据。',
    '打坐只恢复原坐姿，不增加不存在原始字面来源的气血回复。',
    'ResetPowerRestore按原Mana毫秒字面值延后离线自然恢复，不离线累积。',
    'Soar/Slide/Ascend/Smash保留原参数交给运动适配器；未证明的参数不当作距离。',
    '2.5D、3D、FPS和原clientSkill预处理保持原本地分派，不伪造服务端成功回复。')


def args(op):return [a['value']for a in op['arguments']]


@lru_cache(maxsize=1)
def material():
    path=HERE/'static/learning/common_conditions.json';raw=path.read_bytes();d=json.loads(raw)
    if d.get('schema')!='original-common107-conditions-v1'or not d.get('stable')or len(d['rows'])!=107:
        raise ValueError('Complete original Common107 capture required')
    rows={};common_ids=set()
    for row in d['rows']:
        data=bytes.fromhex(row['raw_hex'])
        if len(data)!=0x238 or hashlib.sha256(data).hexdigest()!=row['raw_sha256']or list(struct.unpack_from('<32I',data))!=row['words']or row['words'][0]!=row['id']:
            raise ValueError('Original Common raw definition integrity')
        rows[row['id']]=row
    for index,source in enumerate(d['sources']):
        source_raw=(HERE/source['path']).read_bytes()
        if hashlib.sha256(source_raw).hexdigest()!=source['sha256']:
            raise ValueError('Original Common capture source changed')
        # The second successful capture belongs to the Fusion/career-motion
        # owners. Retain it as evidence but never overwrite their enhanced
        # rows from this Common adapter.
        if index!=1:common_ids.update(r['id']for r in json.loads(source_raw)['conditions']['rows'])
    return dict(rows=rows,common_ids=common_ids,sources=copy.deepcopy(d['sources']),sha256=hashlib.sha256(raw).hexdigest(),
        dependency_closure_complete=False,deferred_outgoing=copy.deepcopy(d['deferred_outgoing']))


def hs_direction_rows(profile,source=None):
    """Original NeedNotLearn aliases,qualified by the existing forward anchor.

    HS1/3/4 are absent from original Newbie lists;they must not become187 or
    pretend Newbie grants. Their full fields and callbacks match the original
    learned General counterparts,while retaining distinct native root IDs.
    """
    if not profile or 1107002 not in profile.get('_offline_learning',{}).get('intrinsic_ids',()):return{}
    rows=(source or material())['rows'];out={}
    def callbacks(row):
        return{k:[([ (o['operation_name'],args(o))for o in f['conditions']],
                    [ (o['operation_name'],args(o))for o in f['operations']])
            for f in v.get('frames',[])]for k,v in row['functions'].items()}
    for sid,(behavior,peer)in HS_DIRECTIONS.items():
        row=rows[sid];raw=bytes.fromhex(row['raw_hex']);selection=row['selection']
        if(len(raw)!=0x238 or hashlib.sha256(raw).hexdigest()!=row['raw_sha256']
            or list(struct.unpack_from('<32I',raw))!=row['words']or row['words'][0]!=sid
            or row['group_at8']!=sid or row['byte_at28']!=1 or row['behaviorID']!=behavior
            or row['words'][15]!=256 or any(row['words'][24:29])
            or selection['identity']!=4 or selection['method']!=2 or selection['range']!=0
            or row['costMP']!=0 or row['cdLength']!=0 or callbacks(row)!=callbacks(rows[peer])):
            raise ValueError('Original HS direction source changed')
        out[sid]=row
    return out


def common_entry_resources(profile):
    meta=profile.get('_offline_learning',{});learned=set(profile.get('skills',()))
    intrinsic=set(meta.get('intrinsic_ids',()));source=material();entries={}
    # A source-qualified intrinsic does not become a learned187 skill. The
    # original native jump producer receives only its exact validated route.
    for sid in sorted((SERVER_ROOTS&learned)| (INTRINSIC&intrinsic)):
        if sid not in source['rows']:raise ValueError('Missing original Common root')
        entries[sid]=dict(career=profile['id'],name=str(sid),mode='variant',xp=False,common=True,
            intrinsic=sid in intrinsic,policy=POLICY,source_sha256=source['sha256'])
    try:directions=hs_direction_rows(profile,source)
    except (ValueError,KeyError,TypeError):directions={}
    for sid in directions.keys()-{1107002}:
        entries[sid]=dict(career=profile['id'],name=str(sid),mode='variant',xp=False,common=True,
            intrinsic=True,policy=POLICY,source_sha256=source['sha256'],
            permission_source='original-NeedNotLearn-direction-family-anchor1107002')
    if 1105001 in intrinsic:
        entries[1105013]=dict(career=profile['id'],name='原本地御风跳跃回复',mode='variant',xp=False,common=True,
            intrinsic=True,native_prediction_ack_only=True,policy=POLICY,source_sha256=source['sha256'])
        from native_jump_cleanup import producer_qualified
        if producer_qualified(profile,source['rows']):
            entries[1105002]=dict(career=profile['id'],name='原御风停止控制',mode='variant',xp=False,common=True,
                intrinsic=True,native_prediction_ack_only=True,policy=POLICY,source_sha256=source['sha256'])
    # Only tokens issued by an allowed root can address these rows. Never add
    # them to profile.skills/script_casts or direct intrinsic permissions.
    rows={sid:dict(copy.deepcopy(row),common_source=True)for sid,row in source['rows'].items()if sid in source['common_ids']}
    # Original mount has a reading phase. Preserve the captured callback,
    # but do not install its toggle at the preliminary root acknowledgement.
    mount=rows[1108001]
    mount['deferred_original_logic']=copy.deepcopy(mount['functions']['LogicFunc'])
    mount['functions']['LogicFunc']=dict(copy.deepcopy(mount['functions']['LogicFunc']),frames=[],deferred_until_owned_default=True)
    from native_first_jump import augment_resources
    from native_special_jump import augment as special_jump_resources
    return special_jump_resources(profile,augment_resources(profile,dict(entries=entries,rows=rows,differences=list(DIFFERENCES),sources=source['sources'])))


def _frames(e,row,name,state,context):
    return [f for f in row['functions'].get(name,{}).get('frames',[])if e.condition(f['conditions'],state,context)]


def _ops(e,row,name,state,context):
    return [op for f in _frames(e,row,name,state,context)for op in f['operations']]


def before_check(e,row,state,context,packets):
    if row['id']==1200000:
        from native_special_jump import learned,verify
        if not learned(e.profile):raise ValueError('Original special-jump selector learning required')
        verify(row)
        return
    if row['id']==1101091:
        from native_first_jump import before_check as check_first_jump
        check_first_jump(e,state,context)
        return
    if row['id']==1105002:
        from native_jump_cleanup import require_cleanup
        require_cleanup(e,state,context)
        return
    if row['id']!=1101700:return
    learned=set(e.profile.get('skills',()));meta=e.profile.get('_offline_learning',{})
    if 1101700 not in learned or 1101700 not in meta.get('mainquest_compensation_ids',()):return
    if context.get('native_grounded')is not True:return
    if e.clock()<state.get('air_until',0)or e.members(state,e.actor,'ID',11008,e.clock()):return
    if not e.members(state,e.actor,'ID',11007,e.clock()):
        e.add_buff(state,e.actor,11007,0,packets,lifetime='scene')
        state['status']['common_readiness_policy']='offline-accumulate-readiness-v1'


def _motion(e,row,name,state,context):
    return [dict(skill_id=row['id'],callback=name,operation=op['operation_name'],arguments=args(op),
        source_raw_sha256=row['raw_sha256'],units_proved=False)
        for op in _ops(e,row,name,state,context)if op['operation_name']in MOTION]


def prepare_plan(e,plan,context):
    root=plan['spell'];row=e.row(root);old=e.fresh_state(context['scope']);state=plan['state'];now=e.clock()
    # Original PreCast predicates must observe the state before root Logic
    # toggles mount/meditation, not the already-proposed post-Logic state.
    pre=_ops(e,row,'PreCastFunc',old,context)
    if any(op['operation_name']=='BlockEvent'for op in pre):raise ValueError('original_PreCastFunc_blocked')
    selected=copy.deepcopy(row);selected['functions']['PreCastFunc']['frames']=[dict(conditions=[],operations=pre)]
    e.operations(selected,'PreCastFunc',state,context,plan['packets'])
    for op in _ops(e,row,'CostExtraFunc',old,context):
        v=args(op)
        if op['operation_name']=='ResetPowerRestore':
            if len(v)!=3 or v[:2]!=['EventSource','Mana']:raise ValueError('Unknown original restore resource')
            ms=float(v[2])
            if not math.isfinite(ms)or not 0<=ms<=60000:raise ValueError('Original Mana restore delay bound')
            state['status']['mana_restore_at']=max(state['status'].get('mana_restore_at',0),now+ms/1000)
    plan['common_cooldown_resets']=[]
    for op in _ops(e,row,'LogicFunc',old,context):
        v=args(op)
        if op['operation_name']=='ModifyCD':
            if root!=1105013 or v!=['EventSource','SkillGroup','13121001','Replace','0']:
                raise ValueError('Unsupported original Common cooldown mutation')
            plan['common_cooldown_resets'].append(dict(skill_group=13121001,operation='Replace',value=0,
                source_skill=root,source_raw_sha256=row['raw_sha256'],policy='original-common-ModifyCD-literal'))
    if root==1101700:
        children=row['subSkills']['values'];cursor=old['combos'].get(str(root),dict(index=0,until=0))
        index=cursor['index']if now<cursor['until']else 0;sid=children[index%len(children)]
        sequence=context.get('source_sequence',0)
        if sequence not in(0,root):
            if sequence not in children:raise ValueError('Original accumulate request stage is not a declared child')
            sid=sequence;index=children.index(sid)
        child=e.stage_row(root,sid);plan['stages']=[dict(skill=sid,row=child,hold=.8,delay=0,behavior=child['behaviorID'],override=None)]
        e.check(child,state,context)
        state['combos'][str(root)]=dict(index=(index+1)%len(children),until=now+3)
        plan['common_accumulate_policy']='offline-one-original-segment-per-entry-v1'
    for stage in plan['stages']:
        sr=stage['row'];w=sr['words'];cast_ms=struct.unpack('<f',struct.pack('<I',w[23]))[0]
        if w[21]==1 and math.isfinite(cast_ms)and 0<cast_ms<=20000:
            stage.update(delay=cast_ms,hold=cast_ms/1000+.8,open_routine=3)
        for op in pre:
            v=args(op)
            if op['operation_name']=='ChangeSkillBehavior'and stage['skill']==root:
                stage.update(override=int(v[0]),strike_type=STRIKE[v[1]])
            if op['operation_name']=='ModifyEventSkill'and v[:2]==['ReadingTime','Replace']:
                stage['delay']=float(v[2]);stage['open_routine']=3 if stage['delay']else 0x101
        stage['common_phase_operations']=[dict(operation=op['operation_name'],arguments=args(op),source_raw_sha256=sr['raw_sha256'])
            for op in _ops(e,sr,'LogicFunc',old,context)]
    plan['common_motion_operations']=_motion(e,row,'PreCastFunc',old,context)+_motion(e,row,'LogicFunc',old,context)
    for stage in plan['stages']:
        if stage['skill']!=root:
            plan['common_motion_operations']+=_motion(e,stage['row'],'PreCastFunc',old,context)+_motion(e,stage['row'],'LogicFunc',old,context)
    from native_wudu_chuanfeng import prepare_fast_roll
    plan['stages']=prepare_fast_roll(e,plan,old)['stages']
    plan['common_policy']=POLICY
    if root==1108001:
        # Validate existing blockers now,without publishing a dismount while
        # the original reading/default transition is still outstanding.
        apply_skill_out(e,row,copy.deepcopy(state),context,[],prior_state=old)
    else:apply_skill_out(e,row,state,context,plan['packets'],prior_state=old)
    if root in(1105013,1105002):
        from native_jump_cleanup import record_producer,prepare_cleanup
        record_producer(e,plan);prepare_cleanup(e,plan)
    if root==1101091:
        # This owned DEFAULT uses original45 alone,not reconstructed31/54.
        plan['common_motion_operations']=[]
        plan['first_jump_policy']='source-qualified-first-jump-native45-height-only-v1'


def apply_transition(e,profile,root,row,state,context,damageplan,packets,changes,*,now):
    if root==1200000 and row['id']==root:
        from native_special_jump import transition as special_jump_transition
        special_jump_transition(e,row,state,context,packets)
    if root==1108001 and row['id']==root:
        previous=copy.deepcopy(state)
        original=copy.deepcopy(row);original['functions']['LogicFunc']=copy.deepcopy(row['deferred_original_logic'])
        _,costs=e.operations(original,'LogicFunc',state,context,packets)
        if costs:raise ValueError('Unexpected original mount resource cost')
        apply_skill_out(e,original,state,context,packets,prior_state=previous)
    # Original self-destruction is applied only when its delayed DEFAULT
    # phase is accepted by the same transaction authority, not on root ACK.
    semantic=copy.deepcopy(row)
    for frame in semantic['functions']['LogicFunc'].get('frames',[]):
        frame['operations']=[op for op in frame['operations']if op['operation_name']in('DoPercentDamage','EnterConcentrate')]
    semantic['functions']['LogicFunc']['frames']=[f for f in semantic['functions']['LogicFunc'].get('frames',[])if f['operations']]
    for op in _ops(e,semantic,'LogicFunc',state,context):
        v=args(op)
        if op['operation_name']=='DoPercentDamage':
            if v!=['EventSource','EventSource','Life','1','0']:raise ValueError('Unsupported original percentage damage')
            current,maximum=changes.get(0,context['powers'][0]);changes[0]=(0,maximum)
            state['status'].update(common_self_dead=True,common_self_dead_at=now)
            from native_dungeon_packets import build_unit_dead
            stamp=int(context.get('server_time',time.time()))
            packets.append(build_unit_dead(e.actor,timestamp=stamp))
        elif op['operation_name']=='EnterConcentrate':
            if not context.get('target_is_player')or context.get('target_is_boss'):raise ValueError('Original concentrate requires player target')
            state['status'].update(concentrate_actor=context['target'],concentrate_until=now+15)
    if root==1105013:state['air_until']=now+.8


def mana_restore_blocked(e,state,context,now=None):
    now=e.clock()if now is None else now
    if now<state.get('status',{}).get('mana_restore_at',0):return True
    from native_shared_buff_resources import definition
    for buff in state.get('buffs',{}).get(str(e.actor),{}).values():
        if buff['until']<=now:continue
        original=definition(buff['id'])
        if not original:continue
        function=original['functions'].get('PersistFunc',{})
        if any(op['operation_name']=='TurnOffMpRestore'for f in function.get('frames',[])
               if e.condition(f['conditions'],state,context)for op in f['operations']):return True
    return False


def proposed_stop(e,scope):
    """Pure explicit offline cancellation of run/charge leases on real stop.

    Caller must compare scope/version and commit through the existing writer.
    Does not mutate Entry or grant, charge or restore any resource.
    """
    state=e.fresh_state(scope);packets=[]
    from native_buff_protocol import build_buff_remove
    for bid in(11028,11053,11007,11008):
        old=state['buffs'].get(str(e.actor),{}).pop(str(bid),None)
        if old and old.get('native'):packets.append(build_buff_remove(e.actor,bid,old['serial']))
    state['combos'].pop('1101700',None)
    return dict(scope=scope,expected_version=state['version'],state=state,packets=packets,
        policy='offline-run-charge-cancel-on-owned-stop-v1')


def _event_predicate(e,cells,event,state,context):
    from native_shenbing_advanced import entry_categories
    cooked=[];categories=entry_categories(event,fixed=True);all_categories=entry_categories(event)
    for cell in cells:
        if cell['operation_name']!='IsEventSkillAttrib':cooked.append(cell);continue
        v=args(cell)
        if v[0]=='Group':value=event['group_at8']==int(v[1])
        elif v[0]=='Category':value=int(v[1])in all_categories
        elif v[0]in('Category1','Category2','Category3','Category4'):value=categories[int(v[0][-1])-1]==int(v[1])
        else:raise ValueError('Unknown original event-skill attribute')
        cooked.append(dict(operation_name='None',arguments=[]))
        if not value:cooked.append(dict(operation_name='Not',arguments=[]))
    return e.condition(cooked,state,context)


def apply_skill_out(e,event,state,context,packets,*,prior_state=None):
    """Original Buff SkillOut condition/action on the caller's cloned state.

    FullSkill categories+2c/+30/+34/+38 are reflected at49E9BAF..49E9E0C.
    Must be called on the proposed clone before accepted entry's cost commit, or inside the
    existing writer's successful ordinary-cast transition, never speculatively
    installed from Skills' preliminary visual response.
    """
    from native_shared_buff_resources import definition
    from native_buff_protocol import build_buff_remove
    original=copy.deepcopy(state if prior_state is None else prior_state)
    for key,buff in list(state.get('buffs',{}).get(str(e.actor),{}).items()):
        if buff['until']<=e.clock():continue
        previous=original.get('buffs',{}).get(str(e.actor),{}).get(key)
        if previous is None or previous['serial']!=buff['serial']:continue
        row=definition(buff['id'])
        if not row:continue
        for frame in row['functions'].get('SkillOutFunc',{}).get('frames',[]):
            # Original unknown side effects aren't silently called complete.
            interesting={op['operation_name']for op in frame['operations']}&{'DestructBuff','BlockEvent'}
            if not interesting:continue
            if not _event_predicate(e,frame['conditions'],event,original,context):continue
            if 'BlockEvent'in interesting:raise ValueError('original_owned_Buff_SkillOut_blocked')
            if 'DestructBuff'in interesting:
                state['buffs'][str(e.actor)].pop(key,None)
                if buff.get('native'):packets.append(build_buff_remove(e.actor,buff['id'],buff['serial']))
    # 3000 has no own original callback. It is a companion offline pose lease
    # and is cleared with the sourced meditation1102, not kept forever.
    active=state.get('buffs',{}).get(str(e.actor),{})
    if not any(b['group']==1102 and b['until']>e.clock()for b in active.values()):
        old=active.pop('3000',None)
        if old and old.get('native'):packets.append(build_buff_remove(e.actor,3000,old['serial']))


def quote_skill_out(e,skill,context):
    row=e.rows.get(skill)or next((r for r in e.profile.get('resources',{}).get('rows',())if r['id']==skill),None)
    if row is None:return None
    scope=context['scope'];state=e.fresh_state(scope);packets=[]
    apply_skill_out(e,row,state,context,packets)
    return dict(scope=scope,expected_version=state['version'],state=state,packets=packets,policy=POLICY)


def equipment_snapshot(state,*,now=None,category_provider=None):
    """Literal original owned-equipment predicates, never an equipment gift.

    Native1B1F850 checks both ordinary position enum and enum+0x37e,
    regardless of the active attribute page. SecretWeapon literal enum is2
    (1B1D1F5);SurfaceMount29 (1B1D5D0) uses original wardrobe component10.
    This preserves the consumer's slot test, not a guess from item names.
    Optional category_provider must supply proved original item categories;
    absent categories are explicitly reported, never treated as all matches.
    """
    from role_fashion_projection import project_role_fashion
    projection=project_role_fashion(state,now=now);kinds=[];categories={};unknown=[];items={}
    equipped=state.get('equipped',[])if type(state)is dict else state.equipped
    for kind,position in(('SecretWeapon',2),('SurfaceMount',29)):
        if position<16:
            candidates=[i.template_id for i in equipped if i.container in(1,8)and i.position==position]
        else:candidates=[projection['equipment'][position]]if projection['equipment'][position]else[]
        if not candidates:continue
        kinds.append(kind);items[kind]=tuple(sorted(set(candidates)))
        if category_provider is None:categories[kind]=();unknown.append(kind)
        else:
            found=set()
            for item in candidates:
                values=category_provider(item)
                if type(values)not in(tuple,list)or any(type(v)is not int or v<0 for v in values):raise ValueError('Original equipment categories required')
                found.update(values)
            categories[kind]=tuple(sorted(found))
    return dict(kinds=tuple(kinds),categories=categories,unknown_categories=tuple(unknown),items=items,
        source=dict(consumer='1B1F850',secret_enum=2,mount_enum=29,page_alias=0x37e),
        policy='original-slot-presence-no-item-name-inference')

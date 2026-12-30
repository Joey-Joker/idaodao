"""真武原始表现回调与 Buff；只读取已留存、校验过的客户端资源。"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,struct
from native_zhenwu_self_request import CHONGYING

CAPTURE='static/careers/b61bac26ba2d4047b600a28239ec392e_cast_effects_155245_resources.jsonl'
SHA256='5b318de9ba3e1b58b90ea97b4c7dd4f424fd4ce09c2a1e22622e47660ccafd82'
CHONGYING_BUFF=181091
CHONGYING_POJUN_BUFF=181538
SHOUZHONG_CHARGE_BUFF=181501
SHOUZHONG_READY_BUFF=181503
SHANGSHAN_TAG_BUFF=180020
SHANGSHAN_REPLACEMENT_BUFF=180021
SHANGSHAN_COUNTER_MARKER=180104
SHANGSHAN_COUNTER_LOCK=1008
SHANGSHAN_COUNTER_ARMOR=1023
SHANGSHAN_COUNTER_ARMOR_MS=2000  # 181103 attacker BuffBehavior
SHANGSHAN_COUNTER_CLEAR_GROUP=141184
SHANGSHAN_BRACE_RELATED=1049
SHANGSHAN_BRACE_GRAPPLE=1006
SHANGSHAN_BRACE_TARGET_BUFFS=((SHANGSHAN_BRACE_RELATED,1500),(SHANGSHAN_BRACE_GRAPPLE,2000))  # 181103 defender BuffBehavior
SHANGSHAN_PURSUIT_BUFF=1005
WEIMING_SHADOW_CONTROL='weiming_shadow_control'
WEIMING_SHADOW_DEFENDER_BUFFS={
    18114301:((1001,2115),(1004,1300)),  # Behavior 181143 and HitUp decorator 1 → 5002.
    18114501:((1051,813),(1005,2500),(1006,1069)),
}
SHANGSHAN_COUNTER_DOWN=1001
SHANGSHAN_COUNTER_TARGET_BUFFS=((SHANGSHAN_PURSUIT_BUFF,650),(SHANGSHAN_COUNTER_DOWN,1500))  # 181105 defender BuffBehavior
# Packed Category array exceptions from the 5684 matching stock dungeon rows.
NPC_DOWN_BROAD_EXCEPTIONS=frozenset((8048,70876,75477,75478,75479,75480,76191,77211,78572,
    242100,288456,298321,298323,299651,1120001,1120002,2287603,2830404))
SHANGSHAN_PURSUIT_CONTROL_MS=1600  # 18110202 defender BuffBehavior
PURSUIT_BIND=1002
SHANGSHAN_COUNTER_BIND_MS=3500  # 181103 attacker BuffBehavior
PURSUIT_ARMOR=1065
PURSUIT_SELF_MS=600  # 18110202 and 181503 attacker BuffBehavior
BUFFS=frozenset((180001,180119,181070,181073,181079,181071,181125,181128,
                SHOUZHONG_CHARGE_BUFF,SHOUZHONG_READY_BUFF,181504,181505))
# Original BuffLogicalZW, TableBin.sfc member 273331533. The field owner
# applies the maintenance callbacks and binds their native Buff instances.
DAQUYING_BUFF_SHA={
    181540:'18919f5033253dd6393862f2b3ee0e234239da393adcf11a081f27cbc2833d7d',
    181544:'42003c8b309a7af5a799fac045d73455bb9fe0f63da321db003fb415e9de905c',
    181541:'263c25cf6147b3512834de35c53f9d30e551590c0a5d5771e1c4619965bf4244',
    181545:'7c8cbb28cbf95949442b479977ada178ca2eee1e01884c0ebc430f806260644e',
}

@lru_cache(maxsize=1)
def resources():
    raw=(Path(__file__).resolve().parent/CAPTURE).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SHA256:raise ValueError('真武原始表现资源校验失败')
    data=next(r for r in map(json.loads,raw.splitlines())if r.get('kind')=='zhenwu_visual_resources')
    if data['errors']or any(data['missing'].values()):raise ValueError('真武原始表现资源不完整')
    return data

def buff_definition(buff):
    if buff in(1001,1002):
        from native_dungeon_heart_sword_control import martial_definition
        return copy.deepcopy(martial_definition(buff))
    from native_zhenwu_shouzhong_swords import BUFF as SWORD_BUFF
    if buff==SWORD_BUFF:
        return dict(id=buff,group=buff,behavior=buff,param=0,categories=[0,0,0,0],all_categories=[],
            max_stack=10,functions={},raw_sha256='fc625649a6819855712dd8986ab0f095656beb46ccaabd8114783cd913faf285')
    from native_player_combat_heguang import FIRST_SLOW_BUFF,FIRST_SLOW_SPEED_WALK,FIRST_SLOW_SPEED_BACK
    if buff==FIRST_SLOW_BUFF:
        # BuffLogicalZW packed row 11202:11588. Native property expressions own player speed.
        operations=[dict(operation_name='ModifyProperty',arguments=[dict(value=v)for v in (prop,'Mul',str(delta))])
            for prop,delta in (('SpeedWalk',FIRST_SLOW_SPEED_WALK),('SpeedBack',FIRST_SLOW_SPEED_BACK))]
        return dict(id=buff,group=buff,behavior=0,param=0,categories=[0,0,0,0],all_categories=[159],
            functions={'BuffExpressionFunc':dict(null=False,frames=[dict(conditions=[],operations=operations)])},
            raw_sha256='7b97def2b9b01cf6d8fb26d9d6576cad12e6978803ed7ddb68f9ea1eedefae27')
    if buff==CHONGYING_POJUN_BUFF:
        # 原 BuffLogicalZW 35917:36040；隐藏剑气破军，表现行为负责和光换招。
        return dict(id=buff,group=buff,behavior=buff,param=0,level=1,max_stack=1,
            categories=[0,0,0,0],all_categories=[],functions={},
            flags=dict(show=0,showSource=0,debuff=0,removable=0,highlight=0),
            raw_sha256='4c8b34b005aabae85ee9b2c37c383688164e55f0407d2986c6ccd9b2391ba07e')
    if buff==CHONGYING_BUFF:
        # BuffLogicalZW row 17602:17998. Daosheng's existing cast owner projects
        # the same five-meter adjustment before charging its actual cast.
        frames=[dict(conditions=[dict(operation_name='IsEventSkillAttrib',
                    arguments=[dict(value=v)for v in ('Group','18105001')])],
                operations=[dict(operation_name='ModifyEventSkill',
                    arguments=[dict(value=v)for v in ('RangeMax','Add','500','None','0')])])]
        return dict(id=buff,group=buff,behavior=180008,param=0,categories=[0,0,0,0],
            functions=dict(SkillOutFunc=dict(null=False,frames=frames)),
            raw_sha256='fa7da20b0ea16589c9a987ba7433063d0150e33a19f61b17bb13ca9b38d36cbc')
    if buff in (SHANGSHAN_COUNTER_MARKER,SHANGSHAN_COUNTER_LOCK):
        # Complete BuffLogicalZW row 8556:8702 and BuffLogicalGEN row 5481:5808.
        stamp=('648b395a497eb9f8b157c5ed8e1f634f87b65c0fc0764927e36934f1c2dc216b'
            if buff==SHANGSHAN_COUNTER_MARKER else '0afd79fe6fa756e83cfccd6688f449710240e0eced002cdd894188d7d34afd70')
        return dict(id=buff,group=buff,behavior=0,param=0,categories=[0,0,0,0],functions={},raw_sha256=stamp)
    if buff==SHANGSHAN_COUNTER_CLEAR_GROUP:
        # Original group membership, packed BuffLogicalTM 16039:16905.
        return dict(id=buff,group=buff,behavior=0,param=0,categories=[0,0,0,0],functions={},
            raw_sha256='9fa8b0e0e335aadfbb38820f40224d52d7022554bacea98dd2dcc2900f74e42b')
    if buff==SHANGSHAN_COUNTER_ARMOR:
        # Complete BuffLogicalGEN row 11841:12865.
        return dict(id=buff,group=buff,behavior=99132,param=0,categories=[0,0,0,0],functions={},
            raw_sha256='be3d391896399ea792bf5718daa0e7463e2af33251c5a8ece6345ef457e3c037')
    if buff==PURSUIT_ARMOR:
        # Complete BuffLogicalGEN row 27683:28707.
        return dict(id=buff,group=buff,behavior=99132,param=0,categories=[0,0,0,0],functions={},
            raw_sha256='01419a89f84d147daae9625ee350224da073d2e1087dde860e284e3a6240c92a')
    if buff==1051:
        # BuffLogicalGEN 23117:23395. Only the original StatusBind applies.
        return dict(id=buff,group=buff,behavior=0,param=0,categories=[0,13,0,0],all_categories=[0,13,35,4],
            functions={},native_status_parameters=((12,1),),
            raw_sha256='3d5212d386badbc13838869ac66fdedc186299005a23491efbfd32acf3a345fd')
    if buff==SHANGSHAN_PURSUIT_BUFF:
        # Complete BuffLogicalGEN row 3621:4416.
        frames=[dict(conditions=[dict(operation_name=name,arguments=[dict(value=v)for v in values])
            for name,values in conditions],operations=[dict(operation_name='BlockEvent',arguments=[dict(value=mode)])])
            for conditions,mode in (([('IsEventSkillAttrib',('Category1','9')),('Not',()),
                ('IsEventSkillAttrib',('Category3','10')),('Not',()),('And',()),
                ('IsEventSkillAttrib',('Category2','15')),('Not',()),('And',())],'All'),
                ([('IsEventSkillAttrib',('Category2','15'))],'OnlyEffect'))]
        return dict(id=buff,group=buff,behavior=0,param=0,categories=[1,13,0,0],all_categories=[1,13,0,0,35],
            extra_categories=[35],extra_categories_captured=True,
            flags=dict(show=1,showSource=0,debuff=1,removable=0,highlight=0),
            functions=dict(SkillOutFunc=dict(null=False,frames=frames),
                PersistFunc=dict(null=False,frames=[dict(conditions=[],operations=[dict(operation_name='ModifyStatus',
                    arguments=[dict(value=v)for v in ('StatusBind','1')])])])),
            native_status_parameters=((12,1),),
            raw_sha256='37a5bb4e71ac4a06befdc856ae8653007036f3c72969fc003d2e3f52cbb7fc93')
    if buff in (SHANGSHAN_BRACE_GRAPPLE,SHANGSHAN_BRACE_RELATED):
        # Complete BuffLogicalGEN rows 4416:5183 and 22708:22992.
        stamp=('9ed3f4a099200b593ece73c0a7096f9eed87536bb276e514523976cb7c8b4eed'
            if buff==SHANGSHAN_BRACE_GRAPPLE else '55ba4e58ec0dd4ee079d4d0904d4c3e43c5fb44a8b3e651b8703109ad5743353')
        return dict(id=buff,group=buff,behavior=0,param=0,categories=[1,13,15,0],functions={},
            native_status_parameters=((12,1),),raw_sha256=stamp)
    if buff==SHANGSHAN_TAG_BUFF:
        return dict(id=buff,group=buff,behavior=0,param=0,functions={},
            raw_sha256='b5610897c6ff994e03337ecc9a6931e5cf13c3f62d8004bb148bd93ba6245406')
    if buff==SHANGSHAN_REPLACEMENT_BUFF:
        return dict(id=buff,group=buff,behavior=180016,param=0,functions={},
            raw_sha256='dd3c028eb5a75768303ea02904c5d396076fbc12d40d9b5dbb2867941891e086')
    if buff in DAQUYING_BUFF_SHA:
        return dict(id=buff,group=buff,behavior=buff,param=0,level=0,maxStack=0,
            categories=[0,0,0,0],extra_categories=[159],all_categories=[0,159],extra_categories_captured=True,
            flags=dict(show=int(buff!=181541),showSource=0,debuff=int(buff==181541),removable=0,highlight=0),
            functions={},raw_sha256=DAQUYING_BUFF_SHA[buff])
    if buff not in BUFFS:return None
    row=copy.deepcopy(next(r for r in resources()['buffs']if r['id']==buff))
    row['param']=struct.unpack_from('<i',bytes.fromhex(row['raw']),0xa8)[0]
    row['sources']=[CAPTURE]
    return row


def pursuit_attacker_actions(motion):
    if motion is None:
        return ()
    from native_zhenwu_fusion import QISHA
    job=motion.proposal.job
    root=job.authority.root
    if (root,job.action.get('feature')) not in ((18110001,'shangshan.pursuit'),(QISHA,'daquying.second')):
        return ()
    return (dict(kind='zhenwu_pursuit_attacker_buffs',source_root=root),
            dict(kind='superarmor_request',source_root=root,seconds=PURSUIT_SELF_MS/1000))


def pursuit_attacker_buff(e,state,buff,scope,now):
    row=(state or {}).get('buffs',{}).get(str(e.actor),{}).get(str(buff))
    if (row and row.get('zhenwu_pursuit_attacker') is True and row['source']==e.actor
        and row['career_effect_scope']==scope and now<row['until']):
        return row
    return None


def counter_attacker_buff(e,state,buff,scope,now):
    row=(state or {}).get('buffs',{}).get(str(e.actor),{}).get(str(buff))
    if (row and row.get('shangshan_counter_event') and row['source']==e.actor
        and row.get('career_effect_source')==18110001 and row['career_effect_scope']==scope
        and now<row['until']):
        return row
    return None


def add_self_bind(e,state,milliseconds,packets,now):
    from native_buff_protocol import build_buff_add
    from literal_skill_books import NATIVE_STATUSES
    e.add_buff(state,e.actor,PURSUIT_BIND,milliseconds,packets,at=now)
    row=state['buffs'][str(e.actor)][str(PURSUIT_BIND)]
    packets[-1]=build_buff_add(e.actor,PURSUIT_BIND,e.actor,row['serial'],milliseconds,
        statuses=((NATIVE_STATUSES['StatusBind'],1),))


def shangshan_generation_matches(e,lease,paid_generation):
    return e.generation==paid_generation or lease.get('roll_entry')==[e.generation,e.interruption_serial]


def active_shangshan_guard(e,state,scope,at):
    own=state.get('career_semantics',{}).get('0',{})
    guard=own.get('statuses',{}).get('shangshan_guard')
    if guard is None or guard['enhanced'] or at>=guard['until'] or tuple(own['scope'])!=scope:
        return None
    _,generation,flow=map(int,guard['cast_key'].split(':'))
    if not shangshan_generation_matches(e,guard,generation):
        return None
    if e.generation==generation and not any(
        row['root']==18110001 and row['flow']==flow and row['valid'] for row in e.issued.values()):
        return None
    return guard


def stage_shangshan_roll(e,plan):
    statuses=plan['state'].get('career_semantics',{}).get('0',{}).get('statuses',{})
    now=e.clock()
    # The roll commits this draft with its new Entry generation. The guard
    # and pursuit keep their original cast identity and deadlines.
    roll_entry=[plan['generation'],e.interruption_serial]
    guard=active_shangshan_guard(e,plan['state'],plan['scope'],now)
    if guard is not None:
        guard['roll_entry']=plan['_shangshan_roll_entry']=roll_entry
    pursuit=statuses.get('shangshan_pursuit')
    if (pursuit and now<pursuit['until']
        and shangshan_generation_matches(e,pursuit,pursuit.get('owner_guard_generation'))):
        pursuit['roll_entry']=plan['_shangshan_roll_entry']=roll_entry


def check_shangshan_guard(e,state,scope,row,flow):
    if active_shangshan_guard(e,state,scope,e.clock()) is None:
        return
    from native_career_daquying_request import outgoing_skill_attributes
    from native_player_combat_skills import GUIXUAN

    group,fixed,categories=outgoing_skill_attributes(e,scope,row,flow)
    # Buff 180005 SkillOutFunc and Guixuan's own NeedsStatusFunc.
    if (row['id']==GUIXUAN or not (group in (18110001,18102001,18110201,18110801)
        or fixed[0]==9 or fixed[3]==11 or 39 in categories)):
        raise ValueError('original_shangshan_guard_SkillOut_blocked')


def check_counter_skill(e,state,scope,spell,flow,*,row=None):
    lock=state['buffs'].get(str(e.actor),{}).get(str(SHANGSHAN_COUNTER_LOCK))
    if (lock and lock.get('career_effect_scope')==scope and lock.get('career_effect_source')==18110001
        and lock['source']==e.actor and e.clock()<lock['until']):
        if row is None:
            from native_career_daquying_request import fixed_categories
            categories=fixed_categories(e,scope,spell,flow)
        else:
            from native_shenbing_advanced import entry_categories
            categories=entry_categories(row,fixed=True)
        if categories[0]==4:
            raise ValueError('original_1008_SkillOut_blocked')


def npc_shangshan_suppression_until(boss):
    own=boss.get(WEIMING_SHADOW_CONTROL,{}).get('1005',0)
    return max(own,boss.get('lixian_suppression_until',0),max(boss.get('shangshan_suppression',{}).values(),default=0))


def npc_shangshan_grapple_until(node):
    return max(node.get('shangshan_brace_until',{}).get(str(SHANGSHAN_BRACE_GRAPPLE),0),
               node.get(WEIMING_SHADOW_CONTROL,{}).get('1006',0))


def npc_shangshan_cast_until(node):
    return max(node.get('shangshan_bound_until',0),npc_shangshan_suppression_until(node),
        npc_shangshan_grapple_until(node))


def npc_shangshan_move_until(node):
    # 受击动作的 1002 只限制移动，不并入禁招时限。
    brace=node.get('shangshan_brace_until',{})
    return max(npc_shangshan_cast_until(node),brace.get(str(SHANGSHAN_BRACE_RELATED),0),brace.get('1002',0),
               brace.get('1011',0),brace.get('1054',0),
               node.get(WEIMING_SHADOW_CONTROL,{}).get('1051',0))


# Matched original rows with broad Category=28 outside the fixed slots.
NPC_GRAPPLE_BROAD_EXCEPTIONS=frozenset((5270,70876,89860,90759))


def monster_bind_cast_until(boss,entry,now):
    until=boss.get('shangshan_brace_until',{}).get('1011',0)
    if now<until and entry is not None:
        exempt=entry.state['buffs'].get(str(boss['actor']),{}).get('2109')
        if exempt and now<exempt['until'] and exempt['layers']>=1:return 0
    return until


def npc_shangshan_skill_out(boss,node,now,*,accepted=False,entry=None):
    own_mode,own_until=None,0
    if node is not None and('heart_sword_armor'in boss or 'heart_sword_skill_lock'in boss):
        from native_dungeon_heart_sword_cangwu import skill_out
        own_mode,own_until=skill_out(boss,node,now,accepted=accepted)
        if own_mode=='All':return own_mode,own_until
    suppressed=npc_shangshan_suppression_until(boss)
    down=boss.get('shangshan_bound_until',0)
    grapple=npc_shangshan_grapple_until(boss)
    monster=monster_bind_cast_until(boss,entry,now)
    if now>=max(suppressed,down,grapple,monster) or node is None or 'fixed_categories' not in node:
        return own_mode,own_until
    categories=node['fixed_categories']
    first,second,third,_=categories
    if now<monster and first!=9 and third!=10:
        own_mode,own_until='All',monster
    if now>=max(suppressed,down,grapple) or own_mode=='All':return own_mode,own_until
    if second==15:
        return 'OnlyEffect',0
    until=0
    if now<suppressed and first!=9 and third!=10:
        until=suppressed
    if now<down and first not in (9,10) and not {27,38}.intersection(categories) and node['id'] not in NPC_DOWN_BROAD_EXCEPTIONS:
        until=max(until,down)
    if now<grapple and first!=9 and 28 not in categories and node['id'] not in NPC_GRAPPLE_BROAD_EXCEPTIONS:
        until=max(until,grapple)
    return ('All',until) if until else (own_mode,own_until)


def clear_counter_target(state,target,packets):
    from native_buff_protocol import build_buff_remove
    rows=state['buffs'].get(str(target),{})
    for key, row in tuple(rows.items()):
        if row['group']==SHANGSHAN_COUNTER_CLEAR_GROUP:
            if row['native']:
                packets.append(build_buff_remove(target,row['id'],row['serial']))
            del rows[key]

def skill_rows():
    result={}
    for original in resources()['skills']:
        if original['id']not in(18106001,18107001):continue
        raw=bytes.fromhex(original['raw']);i=lambda at:struct.unpack_from('<i',raw,at)[0]
        # 两个技能的原始 subSkills 都为空；后续18107001来自 Logic CastSkill。
        if raw[0x80:0x88]!=raw[0x88:0x90]:raise ValueError('真武表现子技能向量已改变')
        result[original['id']]=dict(id=original['id'],words=list(struct.unpack_from('<32I',raw)),
            group_at8=i(8),byte_at28=raw[0x28],raw_hex=original['raw'],subSkills=dict(values=[]),
            behaviorID=original['behavior'],costMP=i(0xf4),
            logicFunction=original['functions']['LogicFunc']['pointer'],
            preCastFunction=original['functions']['PreCastFunc']['pointer'],
            selection=dict(cooperatorType=i(0xb0),refPoint=i(0xb4),method=i(0xb8),connectivity=i(0xbc),
                modelType=i(0xc0),range=struct.unpack_from('<f',raw,0xd0)[0],identity=i(0xec),distanceMin=i(0x108),distanceMax=i(0x10c)),
            cdCheckType=i(0x128),cdLength=struct.unpack_from('<f',raw,0x12c)[0],noCDCount=i(0x130),
            functions=copy.deepcopy(original['functions']),visual_source=CAPTURE)
        for function in result[original['id']]['functions'].values():
            for frame in function['frames']:
                for cell in (*frame['conditions'],*frame['operations']):
                    for argument in cell['arguments']:argument['flag']=int(argument['flag'])
    return result

def attach(e):
    if e.profile['id']!=0:return
    for sid,row in skill_rows().items():
        e.rows[sid]=dict(e.rows.get(sid,row),functions=row['functions'],visual_source=CAPTURE)
    # 原始离渊动作保留，Logic里的护盾技能作为后续阶段执行。
    if 18106001 in e.data['entries']:e.data['entries'][18106001]['retain_root_before_logic_casts']=True

def phase_visual(e,phase,row,builder):
    if e.profile['id']!=0 or phase['root']!=18112101 or row['id']!=18112201:return
    stages=phase['career_sequence'].sequence.plan['stages']
    first=next(i+1 for i,s in enumerate(stages)if s['skill']==18112201)
    if phase['ordinal']!=first:return
    from native_career_description_selection import guixuan_wave_count
    pojun=18112300 in e.profile.get('_knack_deco_groups',())
    builder.actions.append(dict(kind='zhenwu_guixuan_visual',source_root=18112101,
        buff=181128 if pojun else 181125,seconds=guixuan_wave_count(e.profile)-1))

def publish_zhenwu_status(owner,packets):
    """已提交的自身状态随当次回包刷新真人快照。"""
    from native_zhenwu_fusion import ARMOR_BUFF

    actor=owner.entry.actor.to_bytes(8,'big')
    for packet in packets:
        if type(packet)is not bytes or len(packet)<32 or packet[12:20]!=actor:continue
        opcode=int.from_bytes(packet[4:8],'big')
        if opcode not in (0x161,0x162):continue
        at=24 if opcode==0x161 else 28
        if int.from_bytes(packet[at:at+4],'big') in (SHOUZHONG_CHARGE_BUFF,SHOUZHONG_READY_BUFF,
                                                   SHANGSHAN_TAG_BUFF,SHANGSHAN_REPLACEMENT_BUFF,
                                                   SHANGSHAN_COUNTER_MARKER,SHANGSHAN_COUNTER_LOCK,
                                                   SHANGSHAN_COUNTER_ARMOR,*ARMOR_BUFF.values()):
            owner.publish_current()
            return

def materialize(e,action,state,context,packets):
    """原始表现资源接入现有离线时序；不冒充已恢复的原服 Buff 触发脚本。"""
    if e.profile['id']!=0:return False
    kind=action['kind'];feature=action.get('feature');root=action['source_root']
    if kind=='status' and feature in ('chongying.arm','chongying.consume'):
        from native_buff_protocol import build_buff_remove
        from native_player_combat_heguang import pojun_area_enabled
        scope=context['scope']
        rows=state['buffs'].get(str(e.actor),{})
        for buff in (CHONGYING_BUFF,CHONGYING_POJUN_BUFF):
            marker=rows.get(str(buff))
            if action['active']:
                # 2026-12-08 用户确认：仅和光破军诀要随冲盈授予隐藏换招状态。
                if buff==CHONGYING_POJUN_BUFF and not pojun_area_enabled(e.profile):continue
                now=context['now']
                armed=state['career_semantics']['0']['statuses']['chongying_armed']
                e.add_buff(state,e.actor,buff,round((armed['until']-now)*1000),packets,at=now)
                state['buffs'][str(e.actor)][str(buff)].update(
                    career_effect_source=CHONGYING,career_effect_scope=scope)
            elif marker and (marker['source'],marker.get('career_effect_source'),marker.get('career_effect_scope'))==(e.actor,CHONGYING,scope):
                packets.append(build_buff_remove(e.actor,buff,marker['serial']))
                del rows[str(buff)]
        return True
    if kind=='zhenwu_pursuit_attacker_buffs':
        now=context['now']
        add_self_bind(e,state,PURSUIT_SELF_MS,packets,now)
        e.add_buff(state,e.actor,PURSUIT_ARMOR,PURSUIT_SELF_MS,packets,at=now)
        for buff in (PURSUIT_BIND,PURSUIT_ARMOR):
            state['buffs'][str(e.actor)][str(buff)].update(zhenwu_pursuit_attacker=True,
                career_effect_source=root,career_effect_scope=context['scope'])
        return True
    if root==18110001 and kind=='zhenwu_shangshan_pursuit_buffs':
        from native_buff_protocol import build_buff_remove
        event=action['incoming_event'];scope=context['scope'];rows=state['buffs'].get(str(e.actor),{})
        if action['active']:
            pursuit=state['career_semantics']['0']['statuses']['shangshan_pursuit']
            if (pursuit['original_incoming_event']!=event or tuple(pursuit['owner_scope'])!=scope):
                raise ValueError('上善追打状态与来袭来源不符')
            now=context['now'];remaining=round((pursuit['until']-now)*1000)
            grants=[(SHANGSHAN_TAG_BUFF,remaining)]if action['new_window'] else []
            if action['near_counter']:
                marker=rows.get(str(SHANGSHAN_COUNTER_MARKER))
                tag=rows.get(str(SHANGSHAN_TAG_BUFF))
                tag_active=action['new_window'] or (tag and tag['until']>now and tag.get('shangshan_event')==event)
                if tag_active and not (marker and marker['source']==e.actor and marker['until']>now):
                    if not action['counter_is_player']:
                        clear_counter_target(state,action['counter_target'],packets)
                    grants.extend(((SHANGSHAN_COUNTER_MARKER,2000),(SHANGSHAN_REPLACEMENT_BUFF,3500),
                                   (SHANGSHAN_COUNTER_LOCK,1740),
                                   (SHANGSHAN_COUNTER_ARMOR,SHANGSHAN_COUNTER_ARMOR_MS),
                                   (PURSUIT_BIND,SHANGSHAN_COUNTER_BIND_MS)))
            else:
                grants.append((SHANGSHAN_REPLACEMENT_BUFF,remaining))
            for bid,lifetime in grants:
                if bid==PURSUIT_BIND:
                    add_self_bind(e,state,lifetime,packets,now)
                else:
                    e.add_buff(state,e.actor,bid,lifetime,packets,at=now)
                state['buffs'][str(e.actor)][str(bid)].update(shangshan_event=event,
                    career_effect_source=root,career_effect_scope=scope)
                if bid in (SHANGSHAN_COUNTER_MARKER,SHANGSHAN_COUNTER_ARMOR,PURSUIT_BIND):
                    state['buffs'][str(e.actor)][str(bid)]['shangshan_counter_event']=context['event_id']
        else:
            for bid in (SHANGSHAN_TAG_BUFF,SHANGSHAN_REPLACEMENT_BUFF):
                marker=rows.get(str(bid))
                if marker and (marker.get('shangshan_event'),marker.get('career_effect_scope'))==(event,scope):
                    packets.append(build_buff_remove(e.actor,bid,marker['serial']))
                    del rows[str(bid)]
        return True
    if kind=='zhenwu_daquying_second_buff':
        from native_buff_protocol import build_buff_remove
        from native_zhenwu_fusion import SECOND,SECOND_BUFF
        buff=SECOND_BUFF[root]
        rows=state['buffs'].get(str(e.actor),{})
        if action['active']:
            window=state['career_semantics']['0']['statuses'].get(SECOND)
            # A root request can finish an expired field and consume its second in the same proposal.
            if window and window['root']==root and window['cast_key']==action['cast_key']:
                now=context['now']
                e.add_buff(state,e.actor,buff,round((window['until']-now)*1000),packets,at=now)
                state['buffs'][str(e.actor)][str(buff)].update(daquying_cast=action['cast_key'],
                    career_effect_source=root,career_effect_scope=context['scope'])
        else:
            marker=rows.get(str(buff))
            if marker and marker.get('daquying_cast')==action['cast_key']:
                packets.append(build_buff_remove(e.actor,buff,marker['serial']))
                del rows[str(buff)]
        return True
    array=root==18109501 and (kind=='area_marker'and feature=='shouzhong.array'
        or kind=='zhenwu_array_ready' or kind=='remove_area_marker'and feature in('shouzhong.claim','shouzhong_array.expired'))
    sword=root==18112101 and kind=='zhenwu_guixuan_visual'
    if not array and not sword:return False
    actor=context['presentation_puppets'][3 if array else 1]
    if array:
        from native_buff_protocol import build_buff_remove
        personal=state['buffs'].get(str(e.actor),{})
        if kind!='area_marker':
            for bid in (SHOUZHONG_CHARGE_BUFF,SHOUZHONG_READY_BUFF):
                marker=personal.get(str(bid))
                if marker and (marker['source'],marker.get('career_effect_source'),
                    marker.get('career_effect_scope'))==(e.actor,root,context['scope']):
                    packets.append(build_buff_remove(e.actor,bid,marker['serial']))
                    del personal[str(bid)]
        if kind!='remove_area_marker':
            charge=state['career_semantics']['0']['statuses']['shouzhong_array']
            now=context['now']
            bid,deadline=(SHOUZHONG_CHARGE_BUFF,charge['ready_at']) if kind=='area_marker' else (SHOUZHONG_READY_BUFF,charge['until'])
            e.add_buff(state,e.actor,bid,round((deadline-now)*1000),packets,at=now)
            state['buffs'][str(e.actor)][str(bid)].update(shouzhong_cast=charge['cast_key'],
                career_effect_source=root,career_effect_scope=context['scope'])
            if kind=='area_marker':
                from native_zhenwu_shouzhong_swords import grant
                grant(e,state,context,packets)
        rows=state['buffs'].get(str(actor),{})
        for bid in (181504,181505):
            old=rows.pop(str(bid),None)
            if old is not None:packets.append(build_buff_remove(actor,bid,old['serial']))
        if kind=='remove_area_marker':return True
        buff=181504 if kind=='area_marker'else 181505
        seconds=10 if kind=='area_marker'else action['seconds']
    else:buff=action['buff'];seconds=action['seconds']
    e.add_buff(state,actor,buff,round(seconds*1000),packets)
    return True

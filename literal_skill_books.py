"""原始纯 LearnSpell 道具的映射、学习记录与技能投影。"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,re,time
import fashion_fan_skills as fan
import fashion_holding_hands as hands
import fashion_paired_flight as paired_flight
import fashion_duck_dance as duck_dance
import fashion_feihua as feihua
import fashion_huxuan as huxuan
import fashion_carry as carry
import fashion_shuangfei as shuangfei
import fashion_mahjong as mahjong
import fashion_mahjong_draw as mahjong_draw
import fashion_buxiu as buxiu
import fashion_moon_rest as moon_rest
import fashion_elegant_idle as elegant_idle
import fashion_cliff_sit as cliff_sit
import fashion_liuli as liuli

HERE=Path(__file__).resolve().parent
CAPTURE=HERE/'static/mall/fashion_resources/ecf7116d434d4b1eb65593a35afe7236_books_skills.json'
BUFF_CAPTURE=HERE/'static/mall/fashion_resources/ecf7116d434d4b1eb65593a35afe7236_book_buffs.json'
CATEGORY_CAPTURE=HERE/'static/mall/fashion_resources/145d461b070942219250f7b875dde620_book_buff_categories.json'
TEMP_SKILL_CAPTURE=HERE/'static/mall/fashion_resources/236576dce2314172a51f36a00cf33a63_buff_skills.json'
TEMP_BUFF_CAPTURE=HERE/'static/mall/fashion_resources/236576dce2314172a51f36a00cf33a63_temporary_buffs.json'
TEMP_CATEGORY_CAPTURE=HERE/'static/mall/fashion_resources/236576dce2314172a51f36a00cf33a63_temporary_buff_categories.json'
WEAR_CAPTURE=HERE/'static/mall/fashion_resources/2feebc29cb5847528a5bc2a3ed63a315_yishang_wear_resources.json'
WEAR_BUFF_CAPTURE=HERE/'static/mall/fashion_resources/2c13436414c84a9688ae7fa3bd1aa92f_temporary_buffs.json'
WEAR_CATEGORY_CAPTURE=HERE/'static/mall/fashion_resources/2c13436414c84a9688ae7fa3bd1aa92f_temporary_buff_categories.json'
SCRIPT=r'\s*LearnSpell\(\d+\)(?:[\s;]+LearnSpell\(\d+\))*[\s;]*'
# 原StatusTypeTemplate及161/StatusTable消费域；见temporary_leave_native_20261111_v2证据。
NATIVE_STATUSES={'StatusHold':5,'StatusSoar':11,'StatusBind':12,'StatusRestrictTurn':22,'StatusGaze':25,'StatusNoJump':29,'StatusInteraction':54,
    'StatusHoldingHand':hands.STATUS,'StatusTemporaryLeave':59,'StatusRestrictTransport':35}

# LearnSkill in each original pose authorizes only its own self-interrupt exit.
POSE_EXIT_BUFFS = {
    20201602: 401982,
    20201625: 401990,
    20201656: 402043,
    20201662: 402049,
    20201734: 402114,
    20201763: 402154,
    20201880: 402362,
    20201947: 402451,
    20202020: 402606,
}
# 两本成对动作书永久学习同一个退出技能，原Logic清理两种姿态。
LEARNED_POSE_EXITS = frozenset((20201733,20201838,20201915,20201962,20202013,20202049,20202091))
# 原灵浮退出由气球 Buff 的 SkillOutFunc 执行，没有独立表现。
BALLOON_RELEASES = frozenset((20201260,20201368))


@lru_cache(maxsize=1)
def material():
    capture=json.loads(CAPTURE.read_bytes());data=capture['conditions']['skills']
    if not data['capture_complete']or not data['stable']:raise ValueError('Incomplete original skill-book definitions')
    source=HERE/data['request_source']['path'];raw=source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=data['request_source']['sha256']:raise ValueError('Original skill-book item source changed')
    rows={r['id']:r for r in data['rows']};books={}
    for key,row in json.loads(raw)['items'].items():
        if not re.fullmatch(SCRIPT,row['other_effect']):continue
        skills=[int(s)for s in re.findall(r'LearnSpell\((\d+)\)',row['other_effect'])]
        if not set(skills)<=rows.keys():raise ValueError('Missing original literal book skill')
        books[int(key)]=dict(row,learns=skills)
    temporary=json.loads(TEMP_SKILL_CAPTURE.read_bytes());extra=temporary['conditions']['skills']
    if not temporary['capture_complete']or not extra['capture_complete']or not extra['stable']:
        raise ValueError('Incomplete original temporary skill definitions')
    for row in extra['rows']:rows.setdefault(row['id'],row)
    cooldowns={r['id']:r for r in capture['conditions']['cooldowns']['rows']}
    for row in temporary['conditions']['cooldowns']['rows']:cooldowns.setdefault(row['id'],row)
    wear=json.loads(WEAR_CAPTURE.read_bytes());extra=wear['conditions']['skills']
    if not wear['capture_complete']or not extra['capture_complete']or not extra['stable']:
        raise ValueError('Incomplete original worn-fashion skill definitions')
    for row in extra['rows']:rows.setdefault(row['id'],row)
    for row in wear['conditions']['cooldowns']['rows']:cooldowns.setdefault(row['id'],row)
    dance=huxuan.material()
    rows.setdefault(huxuan.FINISH,dance['finish_row'])
    cooldowns.setdefault(huxuan.FINISH,dance['finish_cooldown'])
    from fashion_shangwan import bamboo_material
    for sid, record in bamboo_material()['skills'].items():rows.setdefault(int(sid),record['row'])
    from fashion_held_props import original as held_props
    for sid, row in held_props()['rows'].items(): rows.setdefault(sid, row)
    for sid, binding in held_props()['cooldowns'].items(): cooldowns.setdefault(sid, binding)
    return dict(books=books,rows=rows,cooldowns=cooldowns)


def condition_skills(text):
    """只解释原始已出现的 CanLearnSpell 布尔条件，不执行任意 Lua。"""
    text=text.strip()
    if not text:return []
    if re.fullmatch(r'return\s+CanLearnSpell\(\d+\s*\)',text):
        return [int(re.search(r'\d+',text)[0])]
    if re.fullmatch(r'if CanLearnSpell\(\d+\)(?: or CanLearnSpell\(\d+\))? then return true else return (?:LuaSendNotice\("[^"\n]*"\)|false) end',text):
        return list(map(int,re.findall(r'CanLearnSpell\((\d+)\)',text)))
    if re.fullmatch(r'if CheckSpellHasLearn\(\d+\)==true then LuaSendNotice\("[^"\n]*"\); return false else return true end',text):
        return [int(re.search(r'\d+',text)[0])]
    raise ValueError('Unimplemented original book condition: '+text)


def normalize_self_request(controller,packet):
    """原SM_SELF表情动作的选中对象不是QS EventTarget。"""
    if controller is None or len(packet)<39:return packet
    spell=int.from_bytes(packet[32:36],'big')
    meta=controller.data['entries'].get(spell,{})
    if not meta.get('literal_book')or not controller.handles(spell)or controller.row(spell)['selection']['method']!=5:return packet
    from skill_protocol import decode_cast_request
    import struct
    req=decode_cast_request(packet)
    body=struct.pack('>IIHBffQB',req['sequence_id'],spell,req['request_flow'],3,
        req['caster_direction'],req['caster_level_direction'],0,0)
    return struct.pack('>I',28+len(body))+packet[4:28]+body


def needs_native_battle(row):
    return any(cell['operation_name']=='IsInStatus'
        and [a['value']for a in cell['arguments']]==['EventSource','StatusBattle']
        for frame in row['functions']['NeedsStatusFunc']['frames']for cell in frame['conditions'])


def native_battle(context):
    battle=context.get('native_status',{}).get('battle',{})
    if battle.get('known')is not True:raise ValueError('original_cosmetic_native_battle_unavailable')
    return battle['value']


def context_now(row,context):
    """原自身时装Battle取角色原生事实；选中目标/职业战斗租约不是该事实。"""
    if not needs_native_battle(row):return context
    return dict(context,battle=native_battle(context))


def commit_context(terrain,proposal,context):
    """时装提交使用最新原生事实，不借用战斗批次固定的旧位置/状态。"""
    if 'literal_book_anchor'not in proposal:return context
    if ('moon_rest_sign_in_total'in proposal
        and context['moon_rest_sign_in_total']!=proposal['moon_rest_sign_in_total']):
        raise ValueError('original_moon_rest_sign_in_total_changed_before_commit')
    actor,map_id,scene,_=context['scope'];sample=terrain.player_sample(scene,actor,map_id)
    if sample is None:raise ValueError('fresh_cosmetic_native_position_unavailable_before_commit')
    current=dict(context,position=tuple(sample['physical_position'])+(sample['position'][3],),
        wire_position=tuple(sample['position']),native_status=copy.deepcopy(sample.get('native_status',{})),
        native_position_sequence=sample.get('placement_sequence',0))
    if 'literal_native_battle'in proposal:
        battle=current['native_status'].get('battle',{})
        if battle.get('known')is not True:raise ValueError('original_cosmetic_native_battle_unavailable_before_commit')
        if battle['value']!=proposal['literal_native_battle']:raise ValueError('original_cosmetic_battle_changed_before_commit')
        current['battle']=battle['value']
    return current


def phase_battle_valid(terrain,controller,row,phase,context):
    """本阶段实际行的Battle，在所有草稿完成且尚未Store/瞬时安装时复核。"""
    if not needs_native_battle(row):return True
    try:
        commit_context(terrain,dict(literal_book_anchor=phase['literal_book_anchor'],
            literal_native_battle=context['battle']),context)
    except ValueError as error:
        controller.emit('fashion_phase_battle_rejected',root=phase['root'],skill=row['id'],flow=phase['flow'],reason=str(error))
        controller.cancel('cosmetic_battle_changed_before_phase_commit')
        return False
    return True


@lru_cache(maxsize=1)
def buff_material():
    rows={}
    for source,category_source in((BUFF_CAPTURE,CATEGORY_CAPTURE),(TEMP_BUFF_CAPTURE,TEMP_CATEGORY_CAPTURE),
            (WEAR_BUFF_CAPTURE,WEAR_CATEGORY_CAPTURE)):
        data=json.loads(source.read_bytes());categories=json.loads(category_source.read_bytes())
        if not data['capture_complete']or not categories['capture_complete']:raise ValueError('Incomplete original cosmetic Buff capture')
        extra={r['id']:r for r in categories['conditions']['rows']}
        for part in data['conditions']['parts']:
            for row in part['rows']:
                category=extra[row['id']]
                if row['group']!=category['group']or row['categories']!=category['fixed_categories']:
                    raise ValueError('Cosmetic Buff category source mismatch')
                rows.setdefault(row['id'],dict(row,all_categories=category['all_categories'],
                    extra_categories=category['extra_categories'],extra_categories_captured=True))
    from fashion_hufang import FLOWERS, flowers_definition
    rows.setdefault(FLOWERS,flowers_definition())
    from fashion_mahjong_table import PENALTY, penalty_definition
    rows.setdefault(PENALTY, penalty_definition())
    from fashion_held_props import original as held_props
    for bid, row in held_props()['buffs'].items():
        rows.setdefault(bid, row)
    from fashion_wenxin import definitions as wenxin_definitions
    for bid,row in wenxin_definitions().items():
        rows.setdefault(bid,row)
    from fashion_ruxi import definitions as ruxi_definitions
    for bid,row in ruxi_definitions().items():
        rows.setdefault(bid,row)
    from fashion_sheyue import definitions as sheyue_definitions
    for bid,row in sheyue_definitions().items():
        rows.setdefault(bid,row)
    from fashion_multi_performance import definitions as performance_definitions
    for bid,row in performance_definitions().items():
        rows.setdefault(bid,row)
    from fashion_moonlight import definitions as moonlight_definitions
    for bid,row in moonlight_definitions().items():
        rows.setdefault(bid,row)
    from fashion_truth_feather import definitions as feather_definitions
    for bid,row in feather_definitions().items():
        rows.setdefault(bid,row)
    rows.update(paired_flight.buff_definitions())
    for bid,row in elegant_idle.definitions().items():
        rows.setdefault(bid,row)
    from fashion_xiangsi import original as xiangsi_source
    for bid,row in xiangsi_source()['buffs'].items():
        rows.setdefault(int(bid),row)
    from fashion_shangwan import bamboo_material, lantern_material, snowball_material
    rolling = snowball_material()['buff']['definition']
    rows.setdefault(rolling['id'], rolling)
    for record in snowball_material()['jump_buffs'].values():
        row = record['definition']
        rows.setdefault(row['id'], row)
    for buff in lantern_material()['buffs'].values():
        row=buff['definition']
        rows.setdefault(row['id'],row)
    for buff in bamboo_material()['buffs'].values():
        row=buff['definition']
        rows.setdefault(row['id'],row)
    return rows


def _visual_buff(buff,*,learning=False):
    row=buff_material().get(buff)
    if row is None or row['param']!=0:return False
    if buff in carry.POSES:
        carry.verify_buff(buff)
        return True
    if buff==shuangfei.BUFF:
        shuangfei.verify_buff()
        return True
    if buff==huxuan.POSE:
        # 单人入口只给自身施加姿态，没有可清理的EventInteract对象。
        huxuan.verify_buff(row)
        return True
    for name,fn in row['functions'].items():
        for frame in fn['frames']:
            if name=='PersistFunc':
                if frame['conditions']:return False
                for op in frame['operations']:
                    values=[a['value']for a in op['arguments']]
                    if op['operation_name']=='LearnSkill'and learning and len(values)==1 and values[0].isdigit():continue
                    if (op['operation_name']=='ModifyProperty'and len(values)==3
                        and values[0]in('SpeedWalk','SpeedBack')and values[1]=='Add'
                        and re.fullmatch(r'-?\d+',values[2])and -10000<=int(values[2])<=10000):continue
                    if op['operation_name']!='ModifyStatus'or values not in(['StatusHold','1'],['StatusBind','1'],['StatusInteraction','1'],['StatusTemporaryLeave','1']):return False
                continue
            if name not in('SkillOutFunc','BuffInFunc'):return False
            allowed={'DestructBuff','BlockEvent','CastSkill'}if name=='SkillOutFunc'else{'DestructBuff'}
            if any(o['operation_name']not in allowed for o in frame['operations']):return False
            if any(o['operation_name']=='CastSkill'for o in frame['operations']):
                from fashion_stop_skills import callback_id
                if not learning or callback_id(frame)is None:return False
            event='IsEventSkillAttrib'if name=='SkillOutFunc'else'IsEventBuffAttrib'
            for cell in frame['conditions']:
                if cell['operation_name']in('And','Or','Not','None'):continue
                if cell['operation_name']!=event:return False
                values=[a['value']for a in cell['arguments']]
                kinds=('ID','Group','Category','Category1','Category2','Category3','Category4')if name=='SkillOutFunc'else('ID','Category')
                if len(values)!=2 or values[0]not in kinds or not values[1].isdigit():return False
    return True


def status_parameters(buff,definition):
    """原StatusType逐实例计数，随同一Buff的原162解除。"""
    from fashion_multi_performance import (CANDY_POSES, DRUM_POSE, MOON_BOW_POSE, MOON_PAVILION_SEATS,
                                           MOON_POSE, SWING_DISMOUNT, SWING_POSE)
    from fashion_picnic import TABLE_SEATS
    from fashion_small_ensemble import SEATS as ENSEMBLE_SEATS
    from fashion_multi_duet import COMPETITIVE_COUNTDOWN, WAIT, TEETERBOARD_POSES
    from fashion_shangwan import BAMBOO_AIR, SNOWBALL_ROLL
    from fashion_sheyue import PASSENGER
    from fashion_sheyue_flight import LAUNCH_LOCK
    from fashion_carp import LOCK as CARP_LOCK
    from fashion_star_stack import MEMBER as STAR_MEMBER
    from fashion_truth_feather import POSE as FEATHER_POSE
    from fashion_truth_feather_guest import POSE as FEATHER_GUEST_POSE
    row=buff_material().get(buff)
    if buff in hands.BUFFS:hands.verify_buff(buff)
    elif row is None or not (buff in (1007,SWING_POSE,SWING_DISMOUNT,DRUM_POSE,MOON_POSE,MOON_BOW_POSE,401478,BAMBOO_AIR,SNOWBALL_ROLL,COMPETITIVE_COUNTDOWN,PASSENGER,LAUNCH_LOCK,CARP_LOCK,STAR_MEMBER,FEATHER_POSE,FEATHER_GUEST_POSE,*WAIT.values(),*TEETERBOARD_POSES,*CANDY_POSES,*TABLE_SEATS.values(),*MOON_PAVILION_SEATS.values(),*ENSEMBLE_SEATS.values()) or _visual_buff(buff,learning=True)
                            or buff==fan.LOCK and fan.lock_definition(row)):return()
    def persist(value):
        return [([(o['operation_name'],[a['value']for a in o['arguments']])for o in frame['conditions']],
                 [(o['operation_name'],[a['value']for a in o['arguments']])for o in frame['operations']])
                for frame in value['functions']['PersistFunc']['frames']]
    if (any(definition[k]!=row[k]for k in('id','group','behavior','param'))or persist(definition)!=persist(row)):
        raise ValueError('Original cosmetic status definition mismatch')
    return tuple((NATIVE_STATUSES[op['arguments'][0]['value']],int(op['arguments'][1]['value']))
        for frame in row['functions']['PersistFunc']['frames']for op in frame['operations']
        if op['operation_name']=='ModifyStatus')


def in_status(controller,state,status):
    for buff in state.get('buffs',{}).get(str(controller.actor),{}).values():
        if not buff.get('literal_book_source')or buff['until']<=controller.clock():continue
        if (NATIVE_STATUSES.get(status),1) in buff.get('literal_native_statuses',()):return True
        if any(op['operation_name']=='ModifyStatus'and [a['value']for a in op['arguments']]==[status,'1']
            for frame in buff_material()[buff['id']]['functions']['PersistFunc']['frames']for op in frame['operations']):return True
    return False


def validate(progress):
    if type(progress)is not dict or set(progress)!={'items','receipts'}:raise ValueError('Invalid literal skill-book progress')
    items=progress['items'];receipts=progress['receipts'];books=material()['books']
    if type(items)is not list or len(items)>len(books)or any(type(t)is not int or t not in books for t in items)or items!=sorted(set(items)):
        raise ValueError('Invalid learned literal book items')
    if type(receipts)is not dict or len(receipts)>4096:raise ValueError('Invalid literal book receipts')
    for token,r in receipts.items():
        if type(token)is not str or re.fullmatch('[0-9a-f]{64}',token)is None:raise ValueError('Invalid literal book token')
        if type(r)is not dict or set(r)!={'template_id','guid','bound','callback'}:raise ValueError('Invalid literal book receipt')
        if type(r['template_id'])is not int or r['template_id']not in items:raise ValueError('Unlearned literal book receipt')
        if type(r['guid'])is not int or not 0<r['guid']<2**64:raise ValueError('Invalid literal book GUID')
        if type(r['bound'])is not int or r['bound']not in(0,1):raise ValueError('Invalid literal book binding')
        if type(r['callback'])is not int or not -2**31<=r['callback']<2**31:raise ValueError('Invalid literal book callback')


def unlocked(progress):
    literal=progress.get('literal')
    if literal is None:return []
    validate(literal);books=material()['books']
    skills={s for tid in literal['items']for s in books[tid]['learns']}
    from fashion_fold_cloud_resources import RHINO,PROPS
    if skills.intersection(PROPS):skills.add(RHINO)
    return sorted(skills)


def project(profile,progress,*,state=None,now=None):
    skills=unlocked(progress)
    if not skills:return profile
    from native_skill_entries import entry_from_resource
    out=copy.deepcopy(profile);rows={r['id']:r for r in out['resources']['rows']}
    rows.update({sid:copy.deepcopy(material()['rows'][sid])for sid in skills})
    out['resources']=dict(out['resources'],rows=list(rows.values()))
    entries={r['group_id']:r for r in out['skill_entries']}
    book_entries={}
    for tid in progress['literal']['items']:
        # 原187消费者1D1CA50传入实际skill_id；2CBA631取原组，
        # 2CBA70D..724用后一次LearnSpell替换同组旧记录。
        current={}
        for sid in material()['books'][tid]['learns']:
            e=entry_from_resource(material()['rows'][sid]);current[e.group_id]=e
        for group,e in current.items():
            old=book_entries.get(group)
            if old and old.level==e.level and old.skill_id!=e.skill_id:
                raise ValueError('Ambiguous original learning order across separate books')
            book_entries[group]=e
    from fashion_fold_cloud_resources import RHINO
    if RHINO in skills:
        action=entry_from_resource(material()['rows'][RHINO])
        book_entries[action.group_id]=action
    for group,e in book_entries.items():
        old=entries.get(group)
        if old is None or old['level']<=e.level:entries[group]=dict(group_id=group,level=e.level,skill_id=e.skill_id)
    out['skill_entries']=[entries[g]for g in sorted(entries)];out['skills']=[e['skill_id']for e in out['skill_entries']]
    out['_literal_book_skills']=skills
    if state is not None:
        from fashion_protocol import decode_set_wire
        from fashion_expiry import effective_set_wire
        index=state.fashion_active
        wire=effective_set_wire(bytes.fromhex(state.fashion_sets[index]),state.fashion_owned,time.time()if now is None else now)if index else None
        out['_literal_fashion_equipped']=list(decode_set_wire(wire)['fashion_ids'])if wire else[]
        out['_literal_fashion_set']=(index,wire.hex() if wire else '')
    return out


def entry_resources(profile):
    """无外部对象或未实现回调的原始自身动作，交给现有 Entry 事务执行。"""
    import fashion_juling_rest as juling
    import fashion_spirit_formation as spirit
    import fashion_red_bean_rest as red_bean
    import fashion_held_props as held
    from fashion_wear_skills import YIPO_BAMBOO, YIPO_PANEL, YIPO_ROOT
    learned=profile.get('_literal_book_skills',());data=material()if learned else None
    if juling.ROOT in learned:juling.verify(data['rows'])
    if moon_rest.ROOT in learned:moon_rest.verify(data['rows'][moon_rest.ROOT])
    conditions={'None','And','Or','Not','IsHaveBuff','IsInStatus','IsPlayer','MatchRes',
                'IsGender','IsCareer','IsFashionEquip','IsInMap','IsActorLearnSpell'}
    operations={'BlockEvent','ChangeSkillBehavior','ClearBuff','cost','AddBuff','CastSkill'}
    entries={};rows={}
    def include(sid,closure,bindings,*,child=False,temporary=False,visiting=frozenset()):
        if sid in closure or sid in visiting:return True
        if sid not in data['rows']:return False
        row=data['rows'][sid]
        paired_mode=sid==paired_flight.ENABLE
        if paired_mode:paired_flight.verify_enable(row)
        fan_root=sid==fan.ROOT
        from fashion_peach_skills import supported as random_supported,animal_stop,MENG_ROOTS,MENG_MIDDLES
        random_source=random_supported(row)
        if sid in MENG_ROOTS and not random_source:
            raise ValueError('Original Meng pose selector changed')
        animal_exit=temporary and animal_stop(row,bindings)
        from fashion_prologue_skills import supported as prologue_supported,cast_supported as prologue_cast
        prologue_source=prologue_supported(row)
        from fashion_tea_skills import supported as tea_supported,STOP as tea_stop
        tea_source=tea_supported(row)
        learned_pose_exit=not child and not temporary and sid in LEARNED_POSE_EXITS
        exit_buff = POSE_EXIT_BUFFS.get(sid) or held.original()['releases'].get(sid)
        pose_exit=(learned_pose_exit or temporary and exit_buff is not None and bindings[sid]=={exit_buff})
        if not child and(row['words'][15]>>16)&255:return False
        selector=row['selection']
        # 原49ECB52注册SM_SELF=5；identity是关系过滤位，不能把持物的3误判为外部对象。
        if (selector['identity']!=4 and selector['method']!=5)or row['subSkills']['values'] and not fan_root:return False
        # 原SM_SELF、SMT_NONE、SI_SELF同时成立时，EventTarget也是施放者。
        self_target=(selector['method'],selector['modelType'],selector['identity'])==(5,0,4)
        own_actors={'EventSource','EventTarget'} if self_target else {'EventSource'}
        safe=True
        has_visual=bool(row['behaviorID']) or sid in BALLOON_RELEASES or learned_pose_exit or animal_exit or sid in elegant_idle.POSES
        visiting=visiting|{sid}
        if fan_root:
            has_visual=all(include(stage,closure,bindings,child=True,visiting=visiting) for stage in fan.holds())
        if temporary and not has_visual:
            has_visual=any(
                [(c['operation_name'],[a['value']for a in c['arguments']])for c in frame['conditions']]
                    ==[('IsEventSkillAttrib',['ID',str(sid)])]
                and [o['operation_name']for o in frame['operations']]==['DestructBuff']
                for buff in bindings.get(sid,())for frame in buff_material()[buff]['functions']['SkillOutFunc']['frames'])
        for name,fn in row['functions'].items():
            for frame in fn['frames']:
                from fashion_spatial_skills import supported as spatial_supported
                allowed_conditions=conditions|({'CheckBoundingCylinder'}if spatial_supported(row)else set())
                if random_source:allowed_conditions|={'RandomResultGen','RandomResultInRange'}
                if sid==moon_rest.ROOT and name=='LogicFunc':allowed_conditions.add('CheckSignInDay')
                if any(o['operation_name']not in allowed_conditions for o in frame['conditions']):safe=False
                allowed=operations|({'ErrorMsg'}if name in('NeedsStatusFunc','NeedsCostExtraFunc','PreCastFunc')and any(o['operation_name']=='BlockEvent'for o in frame['operations'])else set())
                if name=='LogicFunc' and (pose_exit or tea_source and sid==tea_stop):allowed|={'InterruptSkill'}
                if random_source and name=='LogicFunc':allowed|={'Noop'}
                if any(o['operation_name']not in allowed for o in frame['operations']):safe=False
                for op in frame['operations']:
                    if op['operation_name']=='CastSkill':
                        values=[a['value']for a in op['arguments']]
                        shared_chant=(len(values)==5 and values[2].isdigit()and row['behaviorID']and int(values[2])in data['rows']
                            and data['rows'][int(values[2])]['behaviorID']==row['behaviorID']
                            and row['words'][21]==0 and data['rows'][int(values[2])]['words'][21]==1 and values[3]=='0')
                        ordinary_cast=(len(values)==5 and values[:2]==['EventSource','EventSource']
                            and values[3]in('0','100')and values[4]=='0')
                        juling_posture=(sid in juling.CHANTS and values==['EventSource','EventSource',str(juling.POSTURE),'0','0'])
                        if held.return_step(sid,name,values):
                            safe &= include(held.CLEAR,closure,bindings,child=True,temporary=True,visiting=visiting)
                        elif ((child and sid not in MENG_MIDDLES and not juling_posture)
                            or row['behaviorID']and not(shared_chant or prologue_source or juling_posture)or name!='LogicFunc'
                            or not(ordinary_cast or prologue_cast(row,name,values))):safe=False
                        elif include(int(values[2]),closure,bindings,child=True,visiting=visiting):has_visual=True
                        else:safe=False
                    if op['operation_name']=='ClearBuff'and temporary:has_visual=True
                    if op['operation_name']!='AddBuff':continue
                    values=[a['value']for a in op['arguments']]
                    buff=int(values[2])
                    fan_lock=sid in fan.STAGES and buff==fan.LOCK and fan.lock_definition(buff_material()[buff])
                    paired_lifetime=paired_mode and buff==paired_flight.MODE and values[3]=='-1'
                    if (not set(values[:2])<=own_actors or float(values[3])<0 and not paired_lifetime
                        or not (fan_lock or _visual_buff(buff,learning=True))):
                        safe=False
                    else:
                        definition=buff_material()[buff]
                        # 琉璃身的施放反馈是原401079状态图标。
                        has_visual|=bool(definition['behavior']) or (
                            sid==liuli.ROOT and buff==liuli.POSE and definition['flags']['show']==1)
                        for frame in definition['functions']['PersistFunc']['frames']:
                            for operation in frame['operations']:
                                if operation['operation_name']!='LearnSkill':continue
                                granted=int(operation['arguments'][0]['value'])
                                if sid==YIPO_ROOT and buff==YIPO_PANEL and granted==YIPO_BAMBOO:
                                    # 选中熊猫后的施放从FashionSummons校验目标和播放双端姿态。
                                    closure[granted]=dict(data['rows'][granted],literal_book_source=True)
                                    bindings.setdefault(granted,set()).add(buff)
                                    continue
                                if sid==mahjong.ROOT and buff==mahjong.POSE:
                                    if granted in mahjong.SPAWN_ACTIONS:continue
                                    if granted in mahjong.ACTIONS:
                                        closure[granted]=dict(data['rows'][granted],literal_book_source=True)
                                bindings.setdefault(granted,set()).add(buff)
                                if not include(granted,closure,bindings,temporary=True,visiting=visiting):safe=False
                        from fashion_stop_skills import callback_id
                        for frame in definition['functions']['SkillOutFunc']['frames']:
                            stopped=callback_id(frame)
                            if stopped is not None and not include(stopped,closure,bindings,child=True,visiting=visiting):safe=False
        if not has_visual or not safe:return False
        closure[sid]=dict(copy.deepcopy(row),literal_book_source=True)
        if random_source:closure[sid]['literal_random_source']=True
        if prologue_source:closure[sid]['literal_prologue_source']=True
        if tea_source:closure[sid]['literal_tea_source']=True
        if pose_exit:closure[sid]['literal_pose_exit']=True
        return True
    for sid in learned:
        if sid in spirit.ROOTS:
            rows.update(spirit.entry_rows(data['rows'],sid))
            entries[sid]=dict(career=profile['id'],name=str(sid),mode='variant',xp=False,literal_book=True)
            continue
        if sid in mahjong_draw.LEAVES:
            rows[sid]=dict(copy.deepcopy(data['rows'][sid]),literal_book_source=True)
            entries[sid]=dict(career=profile['id'],name='摸牌',mode='variant',xp=False,literal_book=True)
            continue
        if sid==feihua.ROOT:
            rows.update(feihua.entry_rows())
            entries[sid]=dict(career=profile['id'],name='飞花',mode='variant',xp=False,literal_book=True)
            continue
        closure={};bindings={}
        if not include(sid,closure,bindings):continue
        if sid in elegant_idle.POSES:
            if not include(elegant_idle.LEAVE,closure,bindings,temporary=True):
                raise ValueError('Original elegant idle exit unavailable')
            bindings.setdefault(elegant_idle.LEAVE,set()).add(elegant_idle.POSES[sid])
        if sid==huxuan.ROOT:
            if huxuan.digest(data['rows'][sid])!=huxuan.material()['learned_root_sha256']:
                raise ValueError('Original solo Huxuan root changed')
            huxuan.verify_buff(buff_material()[huxuan.OUTRO])
            if not include(huxuan.FINISH,closure,bindings,temporary=True):
                raise ValueError('Original solo Huxuan ending unavailable')
            bindings.setdefault(huxuan.FINISH,set()).add(huxuan.POSE)
        if sid==20200841:
            from fashion_wear_skills import MARKERS
            for buff in MARKERS.values():
                if not _visual_buff(buff,learning=True):raise ValueError('Unsupported original worn-fashion marker')
                for frame in buff_material()[buff]['functions']['PersistFunc']['frames']:
                    for op in frame['operations']:
                        if op['operation_name']!='LearnSkill':continue
                        granted=int(op['arguments'][0]['value'])
                        if not include(granted,closure,bindings,temporary=True):
                            raise ValueError('Unsupported original worn-fashion action')
                        bindings.setdefault(granted,set()).add(buff)
        rows.update(closure)
        entries.setdefault(sid,dict(career=profile['id'],name=str(sid),mode='channel' if sid==fan.ROOT else 'variant',xp=False,literal_book=True))
        if closure[sid].get('literal_prologue_source'):
            entries[sid].update(retain_root_before_logic_casts=True,literal_prologue=True)
        for granted,buffs in bindings.items():
            meta=entries.setdefault(granted,dict(career=profile['id'],name=str(granted),mode='variant',xp=False,literal_book=True))
            meta.setdefault('literal_temporary_sources',{})[sid]=sorted(buffs)
    if held.ROOT in entries:
        for sid in held.original()['garments']:
            closure, bindings = {}, {}
            if not include(sid, closure, bindings, temporary=True):
                raise ValueError(f'Original held prop action {sid} cannot be compiled')
            rows.update(closure)
            bindings[sid] = {held.PANEL}
            for action, buffs in bindings.items():
                meta = entries.setdefault(action, dict(career=profile['id'], name=rows[action].get('name') or str(action),
                                                       mode='variant', xp=False, literal_book=True))
                meta.setdefault('literal_temporary_sources', {})[held.ROOT] = sorted(buffs)
    if cliff_sit.SIT in entries and cliff_sit.PASSIVE in learned:
        rows[cliff_sit.STAND]=cliff_sit.original()['row']
        entries[cliff_sit.STAND]=dict(career=profile['id'],name='站起',mode='variant',xp=False,literal_book=True,
            literal_temporary_sources={cliff_sit.SIT:[cliff_sit.POSE]})
    if liuli.ROOT in entries:
        rows[liuli.CANCEL] = liuli.cancel_row()
        entries[liuli.CANCEL] = dict(career=profile['id'], name='取消琉璃身', mode='variant',
            xp=False, literal_book=True, literal_temporary_sources={liuli.ROOT:[liuli.POSE]})
    if red_bean.ROOT in learned:
        leave=red_bean.LEAVE
        rows.setdefault(leave,dict(copy.deepcopy(data['rows'][leave]),literal_book_source=True))
        meta=entries.setdefault(leave,dict(career=profile['id'],name=str(leave),mode='variant',xp=False,literal_book=True))
        meta.setdefault('literal_temporary_sources',{})[red_bean.ROOT]=[red_bean.POSE]
    from fashion_star_stack import JOIN as STAR_JOIN, LEAVE as STAR_LEAVE, MEMBER as STAR_MEMBER, EXIT_ROLL, action_row
    if STAR_JOIN in learned:
        rows[STAR_LEAVE]=action_row(STAR_LEAVE)
        rows.setdefault(EXIT_ROLL,data['rows'][EXIT_ROLL])
        entries[STAR_LEAVE]=dict(career=profile['id'],name='离开叠星星',mode='variant',xp=False,literal_book=True,
            literal_temporary_sources={STAR_JOIN:[STAR_MEMBER]})
    from fashion_hufang import ROOT, SOW, THANKS, sow_row
    rows[SOW]=sow_row()
    entries[SOW]=dict(career=profile['id'],name='唤野',mode='variant',xp=False,literal_book=True,
        literal_temporary_sources={ROOT:[THANKS]})
    rows[hands.RELEASE]=copy.deepcopy(hands.release_row())
    entries[hands.RELEASE]=dict(career=profile['id'],name='松手',mode='variant',xp=False,literal_book=True,
        literal_temporary_sources={hands.ROOT:sorted(hands.BUFFS)})
    rows[carry.RELEASE]=copy.deepcopy(carry.material()['release_row'])
    entries[carry.RELEASE]=dict(career=profile['id'],name='携情',mode='variant',xp=False,literal_book=True,
        literal_temporary_sources={carry.ROOT:sorted(carry.CARRIERS)})
    from fashion_target_transforms import TRANSFORMS
    for root,(buff,exit_spell) in TRANSFORMS.items():
        rows[exit_spell]=dict(copy.deepcopy(material()['rows'][exit_spell]),literal_book_source=True)
        entries[exit_spell]=dict(career=profile['id'],name=str(exit_spell),mode='variant',xp=False,literal_book=True,
            literal_temporary_sources={root:[buff]})
    for action in (buxiu.RELEASE,buxiu.SPREAD):
        rows[action]=dict(copy.deepcopy(material()['rows'][action]),literal_book_source=True)
        entries[action]=dict(career=profile['id'],name=str(action),mode='variant',xp=False,literal_book=True,
            literal_temporary_sources={buxiu.ROOT:sorted(buxiu.FORMS)})
    if paired_flight.ENABLE in entries:
        rows[paired_flight.DISABLE]=paired_flight.disable_row()
        entries[paired_flight.DISABLE]=dict(career=profile['id'],name='携揽星河切换',mode='variant',xp=False,
            literal_book=True,literal_temporary_sources={paired_flight.ENABLE:[paired_flight.MODE]})
    if duck_dance.ROOT in learned:
        action=duck_dance.ACTION
        rows[action]=dict(copy.deepcopy(duck_dance.material(action)['root']),literal_book_source=True)
        entries[action]=dict(career=profile['id'],name=duck_dance.NAME,mode='variant',xp=False,
            literal_book=True,literal_temporary_sources={duck_dance.ROOT:[duck_dance.OWNER_BUFF]})
    from fashion_shangwan import GROUND_RIDES, ROOT as SHANGWAN, SWORD_BOOKS, SWORD_BOOST
    sword_roots=SWORD_BOOKS.intersection(learned)
    if sword_roots:
        rows[SWORD_BOOST]=dict(copy.deepcopy(data['rows'][SWORD_BOOST]),literal_book_source=True)
        entries[SWORD_BOOST]=dict(career=profile['id'],name='御剑加速',mode='variant',xp=False,literal_book=True,
            literal_temporary_sources={root:[401002] for root in sorted(sword_roots)})
    if SHANGWAN in learned:
        for ride in GROUND_RIDES.values():
            for action, _ in ride.speed_actions:
                sources = [
                    buff for buff in ride.riding_buffs
                    if any(op['operation_name'] == 'LearnSkill' and op['arguments'][0]['value'] == str(action)
                           for frame in buff_material()[buff]['functions']['PersistFunc']['frames']
                           for op in frame['operations'])
                ]
                if sources:
                    rows[action] = dict(copy.deepcopy(data['rows'][action]), literal_book_source=True)
                    entries[action] = dict(career=profile['id'], name=str(action), mode='variant', xp=False,
                                           literal_book=True, literal_temporary_sources={SHANGWAN: sources})
    return dict(rows=rows,entries=entries)


def condition(controller,name,values,context):
    room_guest=name in ('IsGender','IsInMap') and context.get('multi_interact_guest') is True
    xiangsi_guest=name=='IsGender' and values[0]=='EventSource' and context.get('xiangsi_lean') is True
    spread_gender=(name=='IsGender' and context['literal_book_root']==buxiu.ROOT
                   and values[0]=='EventTarget' and context.get('owned_duet_target'))
    if not (room_guest or spread_gender or xiangsi_guest) and context['literal_book_root']not in controller.profile.get('_literal_book_skills',()):
        raise ValueError('Literal book root is not learned')
    if name=='CheckBoundingCylinder':
        if 'duet_cylinder_ok' in context:
            from fashion_placement_bridge import TARGET_CYLINDERS
            if tuple(values)!=TARGET_CYLINDERS[context['duet_cylinder_skill']]:
                raise ValueError('Original duet cylinder changed')
            return context['duet_cylinder_ok']
        from fashion_spatial_skills import check
        return check(context['literal_book_root'],values,context)
    if name in('RandomResultGen','RandomResultInRange'):
        from fashion_peach_skills import condition as random_condition
        return random_condition(name,values,context)
    if name=='IsFashionEquip':return int(values[0])in controller.profile['_literal_fashion_equipped']
    if values[0]not in('EventSource','EventTarget'):
        raise ValueError('Original cosmetic target fact unavailable')
    if name=='IsGender':
        gender=(context['owned_duet_target']['gender'] if values[0]=='EventTarget'and context.get('owned_duet_target')
                else controller.profile['_role_gender'])
        return gender=={'Male':0,'Female':1,'Loli':2}[values[1]]
    if name=='IsCareer':
        career=(context['owned_duet_target']['career'] if values[0]=='EventTarget'and context.get('owned_duet_target')
                else controller.profile['id'])
        return career==int(values[1])
    if name=='IsInMap':return context['scope'][1]in [int(v)for v in values[1:]if v!='0']
    if name=='IsActorLearnSpell':return int(values[1])in(set(controller.profile['skills'])|set(controller.profile['_literal_book_skills']))
    raise ValueError('Unknown original literal book condition '+name)


def before_add_buff(controller,state,target,buff,packets):
    """执行原 BuffIn 拦截及同主体实例的清理。"""
    active=state.get('buffs',{}).get(str(target),{})
    previous=[r for r in active.values()if r.get('literal_book_source')]
    if not previous:return
    from native_buff_protocol import build_buff_remove
    from fashion_shangwan import (BAMBOO_POSE, LANTERN_DRIVER, ROOT as SHANGWAN, SNOWBALL_ROLL, SNOWBALL_JUMP_MARKER,
                                  TRAIN_BOARD, TRAIN_POSE, TRAIN_TAIL, TRAIN_JOIN, TRAIN_MOVEMENT, TRAIN_EFFECTS,
                                  clear_bamboo_stages, reconcile_snowball_air)
    from fashion_teeterboard_competitive import BOARD_TILTS
    driver=active.get(str(LANTERN_DRIVER))
    driver_owned=(driver is not None and driver['source']==target
                  and driver.get('literal_book_anchor')==SHANGWAN)
    if driver_owned and buff in (1012,11017):
        return True
    for old in previous:
        if old['id']==fan.LOCK and old['until']<=controller.clock():continue
        # 腾空回调在本次19050实例安装后执行。
        if old['id']==SNOWBALL_ROLL and buff==SNOWBALL_JUMP_MARKER:continue
        for frame in buff_material()[old['id']]['functions']['BuffInFunc']['frames']:
            cooked=[]
            for cell in frame['conditions']:
                if cell['operation_name']!='IsEventBuffAttrib':cooked.append(cell);continue
                kind,value=[a['value']for a in cell['arguments']];value=int(value)
                if kind=='ID':matches=buff==value
                elif kind=='Category' or kind=='Group' and (old['id'] in hands.BUFFS or old['id'] in BOARD_TILTS):
                    definition=buff_material().get(buff)
                    if definition is None:
                        from native_career_enhancements import buff_material as incoming_material
                        definition=incoming_material(buff)['definition']
                    if kind=='Group':
                        matches=definition is not None and value==definition['group']
                    elif definition is not None and value in definition['categories']:
                        matches=True
                    elif definition is not None and definition.get('extra_categories_captured'):
                        matches=value in definition['all_categories']
                    else:
                        raise ValueError('Original incoming cosmetic Buff categories unavailable: '+str(buff))
                else:raise ValueError('Unimplemented cosmetic incoming-Buff attribute')
                cooked.append(dict(operation_name='None',arguments=[]))
                if not matches:cooked.append(dict(operation_name='Not',arguments=[]))
            if controller.condition(cooked,state,dict(target=target))and str(old['id'])in active:
                train = (old['id']==TRAIN_POSE and old['source']==target
                         and old.get('literal_book_source')==TRAIN_BOARD
                         and old.get('literal_book_anchor')==SHANGWAN)
                train_link=(old['id'] in TRAIN_MOVEMENT and old.get('literal_book_anchor')==TRAIN_JOIN)
                if (train or train_link) and any(o['operation_name']=='BlockEvent'for o in frame['operations']):
                    raise ValueError('original_shangwan_train_BuffIn_blocked')
                if old['id'] in carry.POSES and any(o['operation_name']=='BlockEvent'for o in frame['operations']):
                    raise ValueError('original_carry_BuffIn_blocked')
                if old['id'] in hands.BUFFS and any(o['operation_name']=='BlockEvent'for o in frame['operations']):
                    raise ValueError('original_holding_hands_BuffIn_blocked')
                del active[str(old['id'])]
                if old['native']:packets.append(build_buff_remove(target,old['id'],old['serial']))
                if old['id']==BAMBOO_POSE and target==controller.actor and old.get('literal_book_anchor')==SHANGWAN:
                    clear_bamboo_stages(controller,state,packets)
                if driver_owned and old is driver:
                    operations=[o for o in frame['operations']if o['operation_name']=='AddBuff']
                    for operation in operations:
                        values=[a['value']for a in operation['arguments']]
                        controller.add_buff(state,target,int(values[2]),int(values[3]),packets,source=target)
                if train:
                    tail=active.get(str(TRAIN_TAIL))
                    if (tail is not None and tail['source']==target and tail.get('literal_book_source')==TRAIN_BOARD
                        and tail.get('literal_book_anchor')==SHANGWAN and tail['serial']==((old['serial']+1)&0xffffffff)):
                        del active[str(TRAIN_TAIL)]
                        if tail['native']:packets.append(build_buff_remove(target,TRAIN_TAIL,tail['serial']))
                if train_link:
                    for bid,marker in tuple(active.items()):
                        if marker['id'] in TRAIN_EFFECTS and marker.get('literal_book_anchor')==TRAIN_JOIN:
                            del active[bid]
                            if marker['native']:packets.append(build_buff_remove(target,marker['id'],marker['serial']))
                break
    reconcile_snowball_air(controller,state,target,packets)
    if target==controller.actor:
        from fashion_tea_skills import reconcile as reconcile_tea
        reconcile_tea(controller,state,packets)


def outgoing(controller,event,state,context,packets,prior):
    """由原 SkillOut 条件清除旧动作，保留此次施法新建的实例。"""
    from native_common_skills import _event_predicate
    from native_buff_protocol import build_buff_remove
    from fashion_peach_skills import ANIMAL_STOPS
    active=state.get('buffs',{}).get(str(controller.actor),{})
    if event['id'] in ANIMAL_STOPS:
        root,forms=ANIMAL_STOPS[event['id']]
        # 原取消入口列出各自三种形态的条件。本地按当前施放者的原状态实例结算还原。
        owned=[row for row in active.values() if row['id'] in forms and row['source']==controller.actor
               and row.get('literal_book_anchor')==row.get('literal_book_source')==root
               and row['until']>controller.clock()]
        if not owned:raise ValueError('当前变身状态已结束')
        for row in owned:
            del active[str(row['id'])]
            packets.append(build_buff_remove(controller.actor,row['id'],row['serial']))
    for key,old in list(active.items()):
        if not old.get('literal_book_source'):continue
        before=prior.get('buffs',{}).get(str(controller.actor),{}).get(key)
        if before is None or before['serial']!=old['serial']:continue
        for frame in buff_material()[old['id']]['functions']['SkillOutFunc']['frames']:
            if (any(o['operation_name']=='DestructBuff'for o in frame['operations'])
                and _event_predicate(controller,frame['conditions'],event,prior,context)):
                active.pop(key,None)
                if old['native']:packets.append(build_buff_remove(controller.actor,old['id'],old['serial']))
                break
    if event['id'] in (huxuan.ROOT,huxuan.FINISH) and context.get('literal_book_root')==huxuan.ROOT:
        huxuan.settle(controller,event['id'],state)
    from fashion_tea_skills import reconcile as reconcile_tea
    from fashion_shangwan import reconcile_snowball_air
    reconcile_tea(controller,state,packets)
    reconcile_snowball_air(controller,state,controller.actor,packets)
    moon_rest.reconcile(controller,state,packets)
    cliff_sit.reconcile(controller,active,packets)


def before_cast(controller,event,state,context):
    """原姿态 SkillOut 的 BlockEvent 在事务准备时拦截，不清除现有姿态。"""
    from native_common_skills import _event_predicate
    for old in state.get('buffs',{}).get(str(controller.actor),{}).values():
        if not old.get('literal_book_source')or old['until']<=controller.clock():continue
        for frame in buff_material()[old['id']]['functions']['SkillOutFunc']['frames']:
            if (any(o['operation_name']=='BlockEvent'for o in frame['operations'])
                and _event_predicate(controller,frame['conditions'],event,state,context)):
                raise ValueError('original_cosmetic_SkillOutFunc_blocked')

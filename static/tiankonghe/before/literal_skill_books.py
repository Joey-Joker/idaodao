"""原始纯 LearnSpell 道具的映射、学习记录与技能投影。"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,json,re,time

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
NATIVE_STATUSES={'StatusBind':12,'StatusInteraction':54,'StatusTemporaryLeave':59}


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


def context_now(row,context):
    """原自身时装Battle取角色原生事实；选中目标/职业战斗租约不是该事实。"""
    if not needs_native_battle(row):return context
    battle=context.get('native_status',{}).get('battle',{})
    if battle.get('known')is not True:raise ValueError('original_cosmetic_native_battle_unavailable')
    return dict(context,battle=battle['value'])


def commit_context(terrain,proposal,context):
    """时装提交使用最新原生事实，不借用战斗批次固定的旧位置/状态。"""
    if 'literal_book_anchor'not in proposal:return context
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
    return rows


def _visual_buff(buff,*,learning=False):
    row=buff_material().get(buff)
    if row is None or row['param']!=0:return False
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
                    if op['operation_name']!='ModifyStatus'or values not in(['StatusBind','1'],['StatusInteraction','1'],['StatusTemporaryLeave','1']):return False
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
    row=buff_material().get(buff)
    if row is None or not _visual_buff(buff,learning=True):return()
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
    return sorted({s for tid in literal['items']for s in books[tid]['learns']})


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
    return out


def entry_resources(profile):
    """无外部对象或未实现回调的原始自身动作，交给现有 Entry 事务执行。"""
    learned=profile.get('_literal_book_skills',());data=material()if learned else None
    conditions={'None','And','Or','Not','IsHaveBuff','IsInStatus','IsPlayer','MatchRes',
                'IsGender','IsCareer','IsFashionEquip','IsInMap','IsActorLearnSpell'}
    operations={'BlockEvent','ChangeSkillBehavior','ClearBuff','cost','AddBuff','CastSkill'}
    entries={};rows={}
    def include(sid,closure,bindings,*,child=False,temporary=False,visiting=frozenset()):
        if sid in closure or sid in visiting:return True
        if sid not in data['rows']:return False
        row=data['rows'][sid]
        from fashion_peach_skills import supported as peach_supported
        random_source=peach_supported(row)
        from fashion_prologue_skills import supported as prologue_supported,cast_supported as prologue_cast
        prologue_source=prologue_supported(row)
        from fashion_tea_skills import supported as tea_supported,STOP as tea_stop
        tea_source=tea_supported(row)
        if not child and(row['words'][15]>>16)&255:return False
        # 原49ECB52注册SM_SELF=5；identity是关系过滤位，不能把持物的3误判为外部对象。
        if (row['selection']['identity']!=4 and row['selection']['method']!=5)or row['subSkills']['values']:return False
        safe=True
        has_visual=bool(row['behaviorID']);visiting=visiting|{sid}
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
                if any(o['operation_name']not in allowed_conditions for o in frame['conditions']):safe=False
                allowed=operations|({'ErrorMsg'}if name in('NeedsStatusFunc','NeedsCostExtraFunc','PreCastFunc')and any(o['operation_name']=='BlockEvent'for o in frame['operations'])else set())
                if tea_source and sid==tea_stop and name=='LogicFunc':allowed|={'InterruptSkill'}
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
                        if (child or row['behaviorID']and not(shared_chant or prologue_source)or name!='LogicFunc'
                            or not(ordinary_cast or prologue_cast(row,name,values))):safe=False
                        elif include(int(values[2]),closure,bindings,child=True,visiting=visiting):has_visual=True
                        else:safe=False
                    if op['operation_name']=='ClearBuff'and temporary:has_visual=True
                    if op['operation_name']!='AddBuff':continue
                    values=[a['value']for a in op['arguments']]
                    buff=int(values[2])
                    if values[:2]!=['EventSource','EventSource']or float(values[3])<0 or not _visual_buff(buff,learning=True):
                        safe=False
                    else:
                        has_visual|=bool(buff_material()[buff]['behavior'])
                        for frame in buff_material()[buff]['functions']['PersistFunc']['frames']:
                            for operation in frame['operations']:
                                if operation['operation_name']!='LearnSkill':continue
                                granted=int(operation['arguments'][0]['value'])
                                bindings.setdefault(granted,set()).add(buff)
                                if not include(granted,closure,bindings,temporary=True,visiting=visiting):safe=False
                        from fashion_stop_skills import callback_id
                        for frame in buff_material()[buff]['functions']['SkillOutFunc']['frames']:
                            stopped=callback_id(frame)
                            if stopped is not None and not include(stopped,closure,bindings,child=True,visiting=visiting):safe=False
        if not has_visual or not safe:return False
        closure[sid]=dict(copy.deepcopy(row),literal_book_source=True)
        if random_source:closure[sid]['literal_random_source']=True
        if prologue_source:closure[sid]['literal_prologue_source']=True
        if tea_source:closure[sid]['literal_tea_source']=True
        return True
    for sid in learned:
        closure={};bindings={}
        if not include(sid,closure,bindings):continue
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
        entries.setdefault(sid,dict(career=profile['id'],name=str(sid),mode='variant',xp=False,literal_book=True))
        if closure[sid].get('literal_prologue_source'):
            entries[sid].update(retain_root_before_logic_casts=True,literal_prologue=True)
        for granted,buffs in bindings.items():
            meta=entries.setdefault(granted,dict(career=profile['id'],name=str(granted),mode='variant',xp=False,literal_book=True))
            meta.setdefault('literal_temporary_sources',{})[sid]=sorted(buffs)
    return dict(rows=rows,entries=entries)


def condition(controller,name,values,context):
    if context['literal_book_root']not in controller.profile['_literal_book_skills']:
        raise ValueError('Literal book root is not learned')
    if name=='CheckBoundingCylinder':
        from fashion_spatial_skills import check
        return check(context['literal_book_root'],values,context)
    if name in('RandomResultGen','RandomResultInRange'):
        from fashion_peach_skills import condition as random_condition
        return random_condition(name,values,context)
    if name=='IsFashionEquip':return int(values[0])in controller.profile['_literal_fashion_equipped']
    # 已准入的时装回调均选自身；客户端当前选中的NPC不是QS的EventTarget。
    if values[0]not in('EventSource','EventTarget'):
        raise ValueError('Original cosmetic target fact unavailable')
    if name=='IsGender':return controller.profile['_role_gender']=={'Male':0,'Female':1,'Loli':2}[values[1]]
    if name=='IsCareer':return controller.profile['id']==int(values[1])
    if name=='IsInMap':return context['scope'][1]in [int(v)for v in values[1:]if v!='0']
    if name=='IsActorLearnSpell':return int(values[1])in(set(controller.profile['skills'])|set(controller.profile['_literal_book_skills']))
    raise ValueError('Unknown original literal book condition '+name)


def before_add_buff(controller,state,target,buff,packets):
    """原 BuffIn 自毁回调，只清除本动作模块发出的同主体实例。"""
    active=state.get('buffs',{}).get(str(target),{})
    previous=[r for r in active.values()if r.get('literal_book_source')]
    if not previous:return
    from native_buff_protocol import build_buff_remove
    for old in previous:
        for frame in buff_material()[old['id']]['functions']['BuffInFunc']['frames']:
            cooked=[]
            for cell in frame['conditions']:
                if cell['operation_name']!='IsEventBuffAttrib':cooked.append(cell);continue
                kind,value=[a['value']for a in cell['arguments']];value=int(value)
                if kind=='ID':matches=buff==value
                elif kind=='Category':
                    definition=buff_material().get(buff)
                    if definition is None:
                        from native_career_enhancements import buff_material as incoming_material
                        definition=incoming_material(buff)['definition']
                    if definition is None or not definition.get('extra_categories_captured'):
                        raise ValueError('Original incoming cosmetic Buff categories unavailable: '+str(buff))
                    matches=value in definition['all_categories']
                else:raise ValueError('Unimplemented cosmetic incoming-Buff attribute')
                cooked.append(dict(operation_name='None',arguments=[]))
                if not matches:cooked.append(dict(operation_name='Not',arguments=[]))
            if controller.condition(cooked,state,{})and str(old['id'])in active:
                del active[str(old['id'])]
                if old['native']:packets.append(build_buff_remove(target,old['id'],old['serial']))
                break
    if target==controller.actor:
        from fashion_tea_skills import reconcile as reconcile_tea
        reconcile_tea(controller,state,packets)


def outgoing(controller,event,state,context,packets,prior):
    """由原 SkillOut 条件清除旧动作，保留此次施法新建的实例。"""
    from native_common_skills import _event_predicate
    from native_buff_protocol import build_buff_remove
    active=state.get('buffs',{}).get(str(controller.actor),{})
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
    from fashion_tea_skills import reconcile as reconcile_tea
    reconcile_tea(controller,state,packets)


def before_cast(controller,event,state,context):
    """原姿态 SkillOut 的 BlockEvent 在事务准备时拦截，不清除现有姿态。"""
    from native_common_skills import _event_predicate
    for old in state.get('buffs',{}).get(str(controller.actor),{}).values():
        if not old.get('literal_book_source')or old['until']<=controller.clock():continue
        for frame in buff_material()[old['id']]['functions']['SkillOutFunc']['frames']:
            if (any(o['operation_name']=='BlockEvent'for o in frame['operations'])
                and _event_predicate(controller,frame['conditions'],event,state,context)):
                raise ValueError('original_cosmetic_SkillOutFunc_blocked')

"""补齐原配置仅在PREPARE阶段存在的主动作，不改变结算阶段。"""
import math,struct

# staged_cast_candidates.json的原始114技能扫描，以及原31协作者技能完整事件捕获。
# 飞燕逐月同时拥有DEFAULT主动作，不能套用此处“仅准备阶段”的规则。
PREPARE_ONLY={(0,18108001):181080,(4,14114001):141071,(4,14101301):141023,(9,20002001):20010001}
# 原资源快照 *_projectile_resources_220001.jsonl：和光flyTime=.51；风花=.51+.30偏移。
# 星雨flyTime未配置，本地采用原PREPARE的1秒时间线，扣除原.40偏移后飞行.60秒。
# 移花hitType=1保留原速度5000，不需要定时飞行覆盖。
FLY_TIME_MS={18108001:510,14114001:810,14101301:1000}

def phase_visual(e,phase,packet,context):
    expected=PREPARE_ONLY.get((e.profile['id'],phase['skill']))
    if expected is None or phase['kind']!='default':return packet
    from native_career_sequence import resolve_phase_row
    row=resolve_phase_row(e,phase,dict(scope=e.scope))
    if row['behaviorID']!=expected:return packet
    # 已选经脉若切到其他原生行为，不将此行为的阶段要求套用过去。
    from common_motion_protocol import _one
    count=packet[32];at=38+8*count;end=len(packet)-8
    while at<end:
        if packet[at]==59 and struct.unpack_from('>i',packet,at+1)[0]!=expected:return packet
        at=_one(packet,at)
    out=bytearray(packet);at=35+8*count
    struct.pack_into('>H',out,at,struct.unpack_from('>H',out,at)[0]|0x10)
    # 名称虽为stStartPos，1b2a344..35d实际计算此点减施法者位置，作为飞行方向。
    # 填施法者自身会得到零向量。Z沿用目标协议坐标，由原消费者按场景比例还原。
    owner=e._career_cast_owner
    from native_career_image_damage import resolve as resolve_image,validate as validate_image
    image=resolve_image(owner,e,context)
    from native_player_combat_heguang import pojun_area_phase
    if pojun_area_phase(e,phase) or (image is None and not context.get('target')):
        # 前方选区和自由施放沿输入方向飞至原技能射程。
        origin=context['wire_position'];distance=row['selection']['distanceMax']
        direction=owner.casts[(phase['root'],phase['flow'])]['request']['caster_direction']
        point=(round(origin[0]+distance*math.cos(direction)),round(origin[1]+distance*math.sin(direction)),origin[2])
    elif image is not None:
        validate_image(image);point=tuple(image.image['wire'])
    else:
        from native_career_target_registry import bind,selected
        point=selected(bind(owner,e,context),context['target']).wire
    if any(type(v)is not int or not 0<=v<2**24 for v in point[:3]):raise ValueError('Original projectile wire destination required')
    event=b'\x01'+b''.join(v.to_bytes(3,'big')for v in point[:3])
    # event8 wFlyTime -> descriptor+A8 -> behavior+74；未提供会得到0秒/负时长，
    # CEffectBehavior将其覆盖到飞行对象上，使剑气创建后下一帧就销毁。
    out[-8:-8]=event;out[37+8*count]+=1
    if phase['skill']in FLY_TIME_MS:
        out[-8:-8]=struct.pack('>BH',8,FLY_TIME_MS[phase['skill']]);out[37+8*count]+=1
    struct.pack_into('>I',out,0,len(out))
    return bytes(out)

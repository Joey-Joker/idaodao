"""姿态Buff授予临时动作；权限来自当前实例，增删包属于现有事务。"""


def grants(controller,state,*,expired=False,at=None):
    from literal_skill_books import buff_material
    from fashion_hufang import ROOT, SOW, THANKS
    from fashion_holding_hands import LINK as HAND_PEER, ROOT as HOLD, RELEASE
    from fashion_paired_flight import ENABLE, DISABLE, MODE, HELD_ENTRY, HELD_SOURCE, CANCEL, cancel_key, enabled as flight_enabled
    import fashion_huxuan as huxuan
    import fashion_carry as carry
    from fashion_buxiu import owns_buff as owns_buxiu_buff
    from fashion_target_transforms import owns_transform
    from fashion_elegant_idle import POSES, LEAVE
    import fashion_cliff_sit as cliff_sit
    import fashion_liuli as liuli
    import fashion_held_props as held
    out={}
    if state is None:return out
    learned=set(controller.profile.get('_literal_book_skills',()))
    buffs=state.get('buffs',{}).get(str(controller.actor),{})
    now=controller.clock()if at is None else at
    if cancel_key(state,controller.actor,now) is not None:
        out[CANCEL]={HELD_ENTRY}
    owned=(r for r in buffs.values()if r.get('literal_book_source'))
    for row in sorted(owned,key=lambda r:r['serial']):
        if not expired and row['until']<=now:continue
        anchor=row.get('literal_book_anchor',row['literal_book_source'])
        if HAND_PEER in row:
            out.setdefault(RELEASE,set()).add(HOLD)
            if (row['id']==HELD_SOURCE and row['literal_book_source']==anchor==HOLD
                and flight_enabled(controller.actor,buffs,learned,now)):
                out.setdefault(HELD_ENTRY,set()).add(HOLD)
            continue
        if carry.LINK in row and row['id'] in carry.CARRIERS:
            out.setdefault(carry.RELEASE,set()).add(carry.ROOT)
            continue
        if row['id']==THANKS and anchor==row['literal_book_source']==ROOT:
            # 300030的原DynamicSkill按Buff持有者显示唤野，包括未学呼芳的受益者。
            out.setdefault(SOW,set()).add(ROOT)
            continue
        if anchor not in learned and not (owns_transform(row) or owns_buxiu_buff(row)):continue
        if row['id'] == held.PANEL and anchor == row['literal_book_source'] == held.ROOT and row['source'] == controller.actor:
            equipped = controller.profile.get('_literal_fashion_equipped', ())
            for skill, garment in held.original()['garments'].items():
                meta = controller.data['entries'].get(skill, {})
                if garment in equipped and held.PANEL in meta.get('literal_temporary_sources', {}).get(held.ROOT, ()):
                    out.setdefault(skill, set()).add(held.ROOT)
        if liuli.owns(row, controller.actor):
            out.setdefault(liuli.CANCEL, set()).add(liuli.ROOT)
            continue
        if row['id']==POSES.get(anchor) and row['literal_book_source']==anchor:
            out.setdefault(LEAVE,set()).add(anchor)
            continue
        if (row['id']==cliff_sit.POSE and anchor==row['literal_book_source']==cliff_sit.SIT
            and cliff_sit.PASSIVE in learned):
            out.setdefault(cliff_sit.STAND,set()).add(anchor)
            continue
        if huxuan.owns_pose(controller,row):
            out.setdefault(huxuan.FINISH,set()).add(huxuan.ROOT)
            continue
        if row['id']==MODE and anchor==row['literal_book_source']==ENABLE:
            out.setdefault(DISABLE,set()).add(ENABLE)
            continue
        for frame in buff_material()[row['id']]['functions']['PersistFunc']['frames']:
            for op in frame['operations']:
                if op['operation_name']!='LearnSkill':continue
                sid=int(op['arguments'][0]['value'])
                sources=controller.data['entries'].get(sid,{}).get('literal_temporary_sources',{})
                if row['id']in sources.get(anchor,()):out.setdefault(sid,set()).add(anchor)
    return out


def anchor(controller,spell,state):
    if spell in controller.profile.get('_literal_book_skills',()):return spell
    if spell in controller.profile.get('skills',()):
        return min(controller.data['entries'][spell]['literal_temporary_sources'])
    roots=grants(controller,state).get(spell)
    if not roots:raise ValueError('original_cosmetic_temporary_skill_not_active')
    return min(roots)


def changes(controller,before,after,*,at=None):
    """先撤销已失去的临时项，再恢复同组持有项或原永久187记录。"""
    from fashion_skill_protocol import build_skill_change
    from skill_protocol import SkillEntry,build_learn_all
    from fashion_hufang import SOW
    from fashion_holding_hands import RELEASE
    from fashion_paired_flight import DISABLE, HELD_ENTRY, CANCEL
    from fashion_huxuan import FINISH
    from fashion_carry import RELEASE as CARRY_RELEASE
    from fashion_cliff_sit import STAND
    from fashion_held_props import original as held_props
    previous=set(grants(controller,before,expired=True,at=at));ordered=grants(controller,after,at=at);current=set(ordered)
    # 原动态技能、替换技能和边缘起身键都由客户端随Buff显示。
    for skill in (SOW,RELEASE,DISABLE,HELD_ENTRY,CANCEL,FINISH,CARRY_RELEASE,STAND,*held_props()['garments']):
        previous.discard(skill);current.discard(skill);ordered.pop(skill,None)
    removed=previous-current;added=current-previous
    if not removed and not added:return []
    group=lambda sid:controller.rows[sid]['group_at8']
    changed_groups={group(sid)for sid in removed}
    packets=[build_skill_change(sid,forget=True,source_type=1)for sid in sorted(removed)]
    # 原forget按组删除。另一来源仍持有同组临时技能时，必须重新发布其原ID。
    packets.extend(build_skill_change(sid,forget=False,source_type=1)
        for sid in ordered if sid in added or group(sid)in changed_groups)
    occupied={group(s)for s in current}
    from native_career_max_ranks import upgrade_entries
    permanent=[SkillEntry(**row)for row in controller.profile['skill_entries']
        if row['group_id']in changed_groups-occupied]
    if permanent:packets.append(build_learn_all(controller.actor,upgrade_entries(permanent)))
    return packets

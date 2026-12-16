"""首领与同场附属战斗单位共用目标集合和角色Store，机关不领取首领奖励。"""
import dungeon_journal


def _registered_units(owner,boss):
    units=getattr(owner,'dungeon_units',{})
    if boss is not None or not units:return units
    from story_tangmen import puppet_wave
    if puppet_wave(owner):return units
    if owner.active() and (owner.context['map_id'],owner.context['plane_id']) in ((521725,521725),(521727,521727),(521728,521728),(521729,521729)):
        return units
    if owner.active() and (owner.context['map_id'],owner.context['plane_id']) in ((10109,500309),(10112,500312),(10317,501324),(10319,501326),(10324,501327),(10508,502308),(10510,502310),(10512,502312),(10513,502313),(13850,517250),(13870,517270),(13872,517272),(13873,517273),(13887,430001),(13889,517289),(13892,517292),(13894,517294),(13961,620523),(13979,620538),(250020,74310),(160104,160104),(160106,160106),(160107,160107),(10800,506300),(10801,506301),(10802,506302),(11100,505300),(11101,505301),(11102,505302),(11103,505303),(11104,505304),(11106,505306),(11107,505307),(11112,505311),(11113,505312),(11300,508300),(11303,508303),(11307,508311),(11310,508314),(11500,511300),(11503,511303),(11504,511304),(11505,511305),(11506,511306),(11507,511307),(11508,511308),(11510,511310),(11900,513300),(11901,513301),(11902,513302),(11903,513303),(11904,513304),(120007,501338),(13555,521505),(13557,521507),(13559,521509),(13901,518301),(13902,518302),(13904,518304),(13905,518305),(14302,520302),(14303,520303),(14304,520304),(14305,520305),(14603,522303),(14604,522304),(14605,522305),(14606,522306),(13813,517213),(13816,517216),(13818,517218),(13822,517222),(13823,517223),(13824,517224),(13825,517225)):
        return units
    if owner.active() and (owner.context['map_id'],owner.context['plane_id'])==(10911,504311):
        if owner.hangzhou_battle.wave_ready:return units
    return {}


def rows(owner):
    boss=owner.boss
    units=_registered_units(owner,boss)
    if boss is None or units.get(boss['actor'])is boss:return tuple(units.items())
    return ((boss['actor'],boss),)+tuple(units.items())


def target(owner,actor=0):
    boss=owner.boss
    if not actor:return boss
    units=_registered_units(owner,boss)
    if boss is not None and actor==boss['actor']:return units.get(actor,boss)
    return units.get(actor)


def request_target(request):
    selected=request.get('selected_target_id',0)
    raw=request.get('target_raw','')
    return selected or (int(raw,16)if request.get('target_type')in(1,5)and raw else 0)


def position(node,now):
    """战斗命中与控制停止共用已提交的单段或多点地形路径。"""
    step=node.get('step')
    if not step:return node['physical'],node['wire']
    if step.get('career_target_motion'):
        fraction=max(0,min(1,(now-step['begin'])/(step['end_at']-step['begin'])))
        slot=min(2,int(fraction*3));local=fraction*3-slot
        a,b=step['path'][slot:slot+2];u,v=step['wires'][slot:slot+2]
        return (tuple(a[j]+local*(b[j]-a[j])for j in range(3))+(a[3],),
                tuple(round(u[j]+local*(v[j]-u[j]))for j in range(3))+(u[3],))
    if 'wires'in step:
        if now>=step['end_at']:return step['path'][-1],step['wires'][-1]
        remaining=max(0,(now-step['begin'])/(step['end_at']-step['begin']))*sum(step['lengths'])
        for i,length in enumerate(step['lengths']):
            if length and remaining<=length:
                ratio=remaining/length;a,b=step['path'][i:i+2];u,v=step['wires'][i:i+2]
                return tuple(a[j]+ratio*(b[j]-a[j])for j in range(3))+(a[3],),tuple(round(u[j]+ratio*(v[j]-u[j]))for j in range(3))+(u[3],)
            remaining-=length
        return step['path'][-1],step['wires'][-1]
    ratio=max(0,min(1,(now-step['begin'])/(step['end_at']-step['begin'])))
    a,b=step['start'],step['end'];u,v=step.get('wire_start',node['wire']),step['wire_end']
    return tuple(a[j]+ratio*(b[j]-a[j])for j in range(3))+(a[3],),tuple(round(u[j]+ratio*(v[j]-u[j]))for j in range(3))+(u[3],)


def prepare_death(owner,proposed,node,rng,*,root=None,at=None):
    """只修改本次事务提案；调用方在既有Store提交后安装单位状态。"""
    if target(owner,node['actor'])is not node:raise ValueError('话本死亡目标已换代')
    context=proposed.travel['instance']
    if 'hunyuan' in context:
        from native_yulingong_hunyuan import prepare_death as prepare_hunyuan_death
        prepare_hunyuan_death(owner,proposed,node,rng,root=root,at=at)
        return
    if 'yulingong' in context:
        from native_yulingong import prepare_death
        prepare_death(proposed,owner.rows,node['actor'],root=root,
                       now=int(owner.store.wall_clock()))
        return
    from native_dungeon_sisters import Sisters
    from native_dungeon_heloumingyue import Heloumingyue
    mechanic=getattr(owner,'document_mechanics',None)
    if type(mechanic)is Sisters:
        if node is not owner.boss and (mechanic.nodes.get(node['actor'])is not node or node['kind']!='companion'):
            raise ValueError('双姝死亡目标不是当前双姝本体')
        # 同场3/4与唯一原奖励只由已封存的Combat推进。
        return
    from native_dungeon_conglongyu import Conglongyu
    mechanic=getattr(owner,'document_mechanics',None)
    if type(mechanic)is Conglongyu and node is not owner.boss:
        if mechanic.nodes.get(node['actor'])is not node or node['kind']!='dream':
            raise ValueError('从龙宇附属死亡目标不是当前梦境')
        # 三梦只由封存Combat推进；原死亡owner不另写辅助dead或领取奖励。
        return
    if node['actor']in context['dead']:raise ValueError('话本单位重复死亡')
    context['dead'].append(node['actor'])
    if 'shensi' in context:
        from native_shensi import prepare_victory
        prepare_victory(owner,proposed,rng)
        return
    from native_dungeon_zhaoyunbi import Zhaoyunbi
    if type(mechanic) is Zhaoyunbi:
        mechanic.stage_death(context, node)
    from native_tianbofu import MAPS as TIANBOFU_MAPS,prepare_victory
    if context['map_id']in TIANBOFU_MAPS:
        prepare_victory(owner,proposed)
        return
    if (context['map_id'],context['plane_id']) in ((521725,521725),(521727,521727),(521728,521728),(521729,521729)):
        owner.school_event.prepare_death(proposed,node)
        return
    if (context['map_id'],context['plane_id']) == (11312,508316):
        from story_xuhai_tokens import mark_victory
        mark_victory(proposed,node)
        return
    if (context['map_id'],context['plane_id']) in ((10109,500309),(10112,500312),(10317,501324),(10319,501326),(10324,501327),(10508,502308),(10510,502310),(10512,502312),(10513,502313),(13850,517250),(13870,517270),(13872,517272),(13873,517273),(13887,430001),(13889,517289),(13892,517292),(13894,517294),(13961,620523),(13979,620538),(250020,74310),(160104,160104),(160106,160106),(160107,160107),(10800,506300),(10801,506301),(10802,506302),(11100,505300),(11101,505301),(11102,505302),(11103,505303),(11104,505304),(11106,505306),(11107,505307),(11112,505311),(11113,505312),(11300,508300),(11303,508303),(11307,508311),(11310,508314),(11500,511300),(11503,511303),(11504,511304),(11505,511305),(11506,511306),(11507,511307),(11508,511308),(11510,511310),(11900,513300),(11901,513301),(11902,513302),(11903,513303),(11904,513304),(120007,501338),(13557,521507),(13559,521509),(13902,518302),(13904,518304),(13905,518305),(14303,520303),(14304,520304),(14305,520305),(14603,522303),(14604,522304),(14605,522305),(14606,522306),(13813,517213),(13818,517218),(13822,517222),(13823,517223),(13824,517224),(13825,517225)):
        owner.school_event.defeated(proposed.story_opening,node['row']['boss_id'])
        return
    if (context['map_id'],context['plane_id']) in ((13555,521505),(13901,518301),(14302,520302)):
        owner.school_event.defeated(proposed.story_opening,node['row']['boss_id'],root)
        return
    if (context['map_id'],context['plane_id']) == (12303,515303):
        owner.school_event.defeated(proposed.story_opening,node['row']['boss_id'],root)
        return
    if (context['map_id'],context['plane_id'])==(10911,504311) and node is not owner.boss:
        owner.hangzhou_battle.defeat_guard(proposed.story_opening,node['row']['boss_id'])
        return
    from native_dungeon_lanfengyue import Lanfengyue
    from native_dungeon_yeer import Yeer
    from native_dungeon_mingyuexin import Mingyuexin
    from native_dungeon_yekai import Yekai
    from native_dungeon_liyutang import Liyutang
    from native_dungeon_yezhiqiu import Yezhiqiu
    from native_dungeon_quwuyi import Quwuyi
    from native_dungeon_tangqingfeng import Tangqingfeng
    from native_dungeon_guibuyang import Guibuyang
    from native_dungeon_guibuyin import Guibuyin
    from native_dungeon_conglonghuang import Conglonghuang
    from native_dungeon_shenguhong import Shenguhong
    from native_dungeon_situyin import Situyin
    from native_dungeon_tangxuanling import Tangxuanling
    from native_dungeon_shichenzhou import Shichenzhou
    from native_dungeon_jiaowang import Jiaowang
    mechanic=getattr(owner,'document_mechanics',None)
    if type(mechanic)in(Lanfengyue,Yeer,Mingyuexin,Yekai,Liyutang,Yezhiqiu,Quwuyi,Tangqingfeng,Guibuyang,Guibuyin,Conglonghuang,Shenguhong,Situyin,Tangxuanling,Shichenzhou,Jiaowang):mechanic.prepare_death(proposed,node)
    if node is not owner.boss:return
    if (context['map_id'],context['plane_id']) in ((10501,502301),(10300,501301)):
        owner.school_event.defeated(proposed.story_opening,node['row']['boss_id'])
        return
    if (context['map_id'],context['plane_id'])==(13703,517303):
        from story_zhenwu_lesson import defeated
        defeated(proposed.story_opening,owner.index,node['row']['boss_id'],owner.rows[owner.index]['boss_id'])
        return
    if context['map_id']==13811 and context['plane_id']==517211:
        from story_shaolin_array import defeated
        defeated(proposed.story_opening,owner.index,node['row']['boss_id'])
        return
    from story_places import SHARED_SCENES,TIANQUAN_MANOR,SWORD_VALLEY,FENGQIAO_TOWN,JIANGNAN_COUPLE,FEIXUE_BEACH,PUPPET_TRIAL,WANGYOU_VALLEY,SUIXING_HALL,SIHAI_HALL,TIANXIANG_VALLEY,ZHENWU_DOJO,SHANHAI_LIBRARY,CHANGSHENG_DUEL,LIU_CHASE,SWORD_ASSEMBLY,LAND_TEMPLE,FENGHE_BRIDGE,FENGHUANG_SIEGE,PANLONG_TOWN,SWORD_FORGE,TIANXING_VAULT,TIANDAO_CAMP,FEIDAO,CAPTURE_JIANGFENG,YANGJIA_ASSAULT,TAIBAI_TRIAL,SWORD_PAVILION,YUAN_YUNHE,ALTAR_BATTLE
    scene={10051:TIANDAO_CAMP,10301:FEIDAO,10303:CAPTURE_JIANGFENG,10304:YANGJIA_ASSAULT,10500:TAIBAI_TRIAL,10502:SWORD_PAVILION,10503:YUAN_YUNHE,10504:ALTAR_BATTLE,12300:PUPPET_TRIAL,12304:WANGYOU_VALLEY,12305:SUIXING_HALL,14602:SIHAI_HALL,13900:TIANXIANG_VALLEY,13700:ZHENWU_DOJO,13702:SHANHAI_LIBRARY,13705:CHANGSHENG_DUEL,13706:LIU_CHASE,13709:SWORD_ASSEMBLY}.get(context['map_id']) or SHARED_SCENES.get(context['map_id'])
    if scene and context['plane_id']==scene.plane:
        row=proposed.story_opening
        expected=owner.index
        if scene==SIHAI_HALL:
            expected+=3 if owner.index==26 else 2
        elif scene in (TIANXIANG_VALLEY,SHANHAI_LIBRARY,CHANGSHENG_DUEL,SWORD_ASSEMBLY):
            expected+=1
        elif scene in (TIANQUAN_MANOR,SWORD_VALLEY,FENGQIAO_TOWN,JIANGNAN_COUPLE,FEIXUE_BEACH,LAND_TEMPLE,FENGHE_BRIDGE,FENGHUANG_SIEGE,PANLONG_TOWN,SWORD_FORGE,TIANXING_VAULT):
            expected=owner.hangzhou_battle.combat_steps[owner.index]
        elif scene==LIU_CHASE:
            expected=4
        elif scene in (TIANDAO_CAMP,FEIDAO,CAPTURE_JIANGFENG,YANGJIA_ASSAULT,PUPPET_TRIAL,WANGYOU_VALLEY,SUIXING_HALL,ZHENWU_DOJO,TAIBAI_TRIAL,SWORD_PAVILION,YUAN_YUNHE,ALTAR_BATTLE):
            expected=owner.school_event.combat_steps[owner.index]
        if (row.get('quest')!=scene.quest or row['bits']!=expected
                or node['row']['boss_id']!=owner.rows[owner.index]['boss_id']):
            raise ValueError('剧情与当前击败进度不符')
        row['bits']+=1
        return
    final=final_boss(owner)
    if final:context['phase']='complete'
    story={(10042,10101):(2,0,1),(10041,10100):(4,1,2),(10043,10102):(7,1,2),(10044,10103):(9,0,1)}.get((context['map_id'],context['plane_id']))
    if story:
        if final:
            quest,prior,done=story
            if (proposed.story_opening.get('quest')!=quest or proposed.story_opening['bits']!=prior
                    or len(context['dead'])!=len(owner.rows)):
                raise ValueError('九华剧情与实际战斗进度不一致')
            proposed.story_opening['bits']=done
        return
    loot=owner.reward_provider(context['map_id'],node['row']['boss_id'],rng)
    tongxin_distance=owner.c.team.tongxin_partner_distance() if final else None
    friend_in_team=owner.c.team.has_friend_in_team() if final else False
    dungeon_journal.death(proposed,owner.instance,context['map_id'],node['row']['boss_id'],loot,
                          final=final,started_at=context['created'],now=at,
                          tongxin_distance=tongxin_distance,friend_in_team=friend_in_team)


def stage_hits(owner,proposed,quotes,rng,*,jiuchi=None,impact_receipt=None,root=None,death_at=None):
    deaths=[]
    context=proposed.travel['instance']
    for quote in quotes:
        node=target(owner,quote['target']);plan=quote['damage_plan']
        if node is None:raise ValueError('话本伤害目标不再属于本次战斗')
        if context['hp'].get(str(node['actor']))!=list(plan['expected_hp']):raise ValueError('话本单位HP事务冲突')
        if (context['map_id'],context['plane_id'])==(10324,501327):
            owner.school_event.reflect(proposed,plan)
        context['hp'][str(node['actor'])]=list(plan['new_hp'])
        if plan['killed']:
            deaths.append(node['actor'])
    if jiuchi is not None and quotes:
        from native_dungeon_combat import advance
        advance(jiuchi,proposed,impact_receipt,[q['damage_plan']for q in quotes],rng)
    # 本体清场会删除附属HP；同一范围命中的全部HP必须先结算。
    primary=owner.boss['actor'] if owner.boss is not None else None
    for actor in sorted(deaths,key=lambda actor:actor==primary):
        prepare_death(owner,proposed,target(owner,actor),rng,root=root,at=death_at)
    return tuple(deaths)


def final_boss(owner):
    if owner.index==len(owner.rows)-1:return True
    return (owner.context['map_id']in(10906,10924)and owner.boss['row']['boss_id']==3
            and owner.store.wall_clock()-owner.context['created']>1800)


def committed_hp(owner,node,plan):
    context=owner.store.state.travel['instance']
    from native_dungeon_jiuchi import Jiuchi
    from native_dungeon_conglongyu import Conglongyu
    mechanic=owner.document_mechanics
    from native_dungeon_sisters import Sisters
    from native_dungeon_heloumingyue import Heloumingyue
    if type(mechanic)is Sisters:
        from native_dungeon_sisters_combat import committed_hp as sisters_hp
        return sisters_hp(owner,node,plan)
    if type(mechanic)is Conglongyu:
        from native_dungeon_conglongyu_combat import committed_hp as conglongyu_hp
        return conglongyu_hp(owner,node,plan)
    if type(mechanic)is Jiuchi and node['actor']in mechanic.terminal_retired:return(0,node['hp'][1])
    if str(node['actor'])not in context['hp'] and node is not owner.boss and owner.boss['actor']in context['dead']:
        # 首领同事务清场后的附属收尾仍发布真实报价，不重建持久HP。
        return tuple(plan['new_hp'])
    return tuple(context['hp'][str(node['actor'])])


def install_hits(owner,quotes,*,derived=(),effects=None):
    """一个已提交事务中，每个真实受击单位分别安装HP/定力。"""
    from native_dungeon_packets import build_unit_powers
    from native_dungeon_mechanics import hit_committed
    plans={q['target']:q['damage_plan']for q in (*quotes,*derived)}
    packets=[]
    for actor,plan in plans.items():
        node=target(owner,actor)
        node['hp']=committed_hp(owner,node,plan)
        if effects is None or not any(p.target.actor==actor and 'dingli'in p.changes for p in effects.primitive.targets):
            node['dingli']=tuple(plan['new_dingli'])
        node['aggro']=True
        packets.append(build_unit_powers(actor,hp=node['hp'],dingli=node['dingli']))
        packets.extend(hit_committed(owner,node))
        if node is owner.boss and node['hp'][0]<=0:
            owner.next_stage=owner.clock()+3
            if plan['killed']:
                cry={(10900,504300,1083):98347,(10900,504300,1087):98351,
                     (10910,504310,475):181239,(10910,504310,479):256661}.get(
                        (owner.context['map_id'],owner.context['plane_id'],node['row']['boss_id']))
                if cry:packets.append(owner.hangzhou_battle.cue(cry,actor))
    from native_dungeon_jiaowang_combat import installed as install_jiaowang
    packets.extend(install_jiaowang(owner,[q["damage_plan"]for q in (*quotes,*derived)]))
    from native_dungeon_conglongyu import Conglongyu
    from native_dungeon_sisters import Sisters
    from native_dungeon_heloumingyue import Heloumingyue
    if type(getattr(owner,'document_mechanics',None))in(Conglongyu,Sisters,Heloumingyue):
        from native_dungeon_combat import finish_targets
        packets.extend(finish_targets(owner.document_mechanics.target_transition))
    return packets

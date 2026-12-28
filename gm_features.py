"""GM presentation of existing save systems; never manufactures progress."""
from functools import lru_cache

PRESENTATION_VERSION=5

PRESETS={
    'xinfa':('心法入门',[ (6304,1,0) ]),
    'jingmai':('砭石与石母',[ (110101,1,0),(140101,3,0) ]),
    'lingshi':('绿色化灵材料',[ (3333001,3,1) ]),
    'jingwei':('经纬棋子',[ (45000101,1,1) ]),
    'longzhu':('珑铸材料',[ (180901,1,0),(180904,1,0) ]),
    'bag':('十八格扩展包',[ (9554009,1,1) ]),
    'identity':('身份工具与补给',[ (4022002,1,1),(4024004,1,0),(2100123,1,1) ]),
    'equipment_growth':('精工与琢磨材料',[ (180931,10,1) ]),
    'affix':('词缀洗练与升级',[ (150241,10,1),(1801608,10,1) ]),
    'dye':('丰彩染料',[ (2490091,60,1) ]),
    'fitting':('神池问影晶石',[ (3000774,10,1) ]),
    'encore':('返场幸运之钥',[ (3000779,10,1) ]),
    'social':('聚义令牌（建帮）',[ (2002063,1,1) ]),
    'activities_1228':('万金倍返与珍品洛阳铲',[ (2100125,10,0),(18050445,1,1),(18050207,5,0),(18050206,5,0),(151401,50,0) ]),
}

@lru_cache(maxsize=1)
def tool_items():
    from identity_tools import rows
    return {str(r['id']):dict(template_id=r['id'],name=r['name'],kind='equipment',
        level_min=r['min_level'],stack_limit=1,ext_type=r['ext_type'],type_param=r['type_param']) for r in rows().values()}

def item_catalog(catalog):
    from gift_composite_use_rules import resources as auction_items
    from key_box_catalog import BREAKTHROUGH_BOX, BREAKTHROUGH_KEY
    rows = {**tool_items(),**catalog.items}
    names = {str(BREAKTHROUGH_BOX):'四十级突破活动宝箱（江湖万象）',
             str(BREAKTHROUGH_KEY):'四十级突破活动钥匙（江湖万象）',
             '2400140':'礼包（天涯跨年礼）','2400145':'礼包（未注明活动）'}
    for key,link in auction_items()['wrappers'].items():
        original = str(link['original_template'])
        if key in rows and original in rows and rows[key]['name']==rows[original]['name']:
            names[key] = rows[key]['name']+'（拍卖包装）'
    for key,name in names.items():
        if key in rows:
            rows[key] = dict(rows[key],name=name)
    return rows

@lru_cache(maxsize=1)
def groups():
    from native_bag_expansion import catalog as bags
    from native_longzhu import catalog as longzhu
    from native_equipment_growth import resources as growth
    from affix_catalog import resources as affix
    from affix_refine_catalog import resources as refine
    return {'bag':set(map(int,bags())), 'identity':set(map(int,tool_items()))|{2100123,2100125},
            'longzhu':set(longzhu().materials),
            'lingshi':{3333001,3333002,3333003,3333004},
            'equipment_growth':{r['nItemID'] for r in growth()['EquipMaterialTable']},
            'affix':set(affix()['material_ids'])|{r['material_id'] for r in refine()['stages'].values()},
            'dye':{2490091},'fitting':{3000728,3000774},'encore':{3000779},'social':{2002063}}

def category(row):
    tid=row['template_id']
    for key,ids in groups().items():
        if tid in ids:return key
    return {14:'xinfa',13:'jingmai',36:'jingwei',34:'affix'}.get(row.get('ext_param_type',row.get('ext_type')),'')

def supplement(mall,role,profile):
    state=mall.store.state;c=state.cultivation;catalog=item_catalog(mall.catalog)
    presets={key:[dict(template_id=t,count=n,bound=b,name=catalog.get(str(t),{}).get('name',str(t)))
        for t,n,b in rows if t in mall.catalog.policies] for key,(_,rows) in PRESETS.items()}
    x=c.get('xinfa',{});j=c.get('jingmai',{});q=c.get('jingwei',{})
    identity=state.identity;v=identity.get('vitality',{});core=identity.get('core',{})
    longzhu_progress=c.get('longzhu',{});hearts=longzhu_progress.get('slots',[])
    active_hearts=0
    from native_longzhu import effects as longzhu_effects
    active_hearts=sum(row.get('mode')!='legacy' for row in longzhu_effects(longzhu_progress,role['career']))
    shenbing=state.shenbing['rows'];affix=c.get('affix',{});books=state.skill_books
    literal_books=books.get('literal',{}).get('items',[])
    langwen=longzhu_progress.get('langwen',{})
    fitting=state.fitting_lottery;encore=state.fashion_encore
    weekly=state.weekly_calendar;daily=state.daily_calendar;experience=state.actor_experience
    social=state.social;family=social['owned_family'];alliances={5:'天峰盟',6:'青龙会'}
    from achievement_progress import completed as completed_achievements,totals as achievement_totals
    import partner_state
    achievement_state=state.achievements
    achievement_count=len(completed_achievements(state))
    achievement_points,achievement_score=achievement_totals(state)
    children=state.children
    partners=state.partners
    from yulingong_state import MAX_STAMINA as YULINGONG_MAX_STAMINA,progress as yulingong_progress
    yulingong=yulingong_progress(state.travel)
    has_yulingong_record='yulingong' in state.travel
    alliance_detail='已加入 '+alliances[social['alliance_id']] if social['alliance_id'] else '尚未加入'
    alliance_detail+=' · 卦象 '+alliances[social['divination']] if social['divination'] else ' · 尚未测卦'
    family_detail=(f"{family['name']} · Lv.{family['level']} · 帮主 · 资金 {family['money']} · 玉石 {family['jade']}"
                   if family else f"已加入 · 编号 {social['family_id']}" if social['family_id'] else '尚未加入')
    activity=state.actor_activity
    if activity['level']:
        from actor_activity_state import limits
        active_limit,daily_limit=limits(activity['level'])
        activity_detail=f"已保存 {activity['active']}/{active_limit} · 当日累计 {activity['daily']}/{daily_limit}"
    else:activity_detail='尚未初始化本角色周期'
    force_schedule=state.force_calendar
    force_schedule_detail=(f"已保存分配 {len(force_schedule['tasks'])} 项 · Lv.{force_schedule['level']}"
                           if force_schedule['level'] else '尚未初始化本角色周期')
    force_round=state.force_completion
    force_round_detail=(f"已保存 {force_round['rounds']}/3 轮 · 保留完成任务 {len(force_round['finished'])} 项"
                        if force_round['level'] else '尚未初始化本角色周期')
    from legacy_longzhu_effects import panel as longzhu_panel
    from gift_offline_activity_rules import activity_value
    from rare_rewards import points as collection_points
    from housing_sumeru_gifts import unlocked as room_unlocks
    from rare_collection_state import BACKGROUND_GIFTS,HIDDEN_BACKGROUND
    weather = [catalog[key]['name'].removeprefix('天气背景·')+('（本机菜单未列出）' if bid==HIDDEN_BACKGROUND else '')
               for key,bid in BACKGROUND_GIFTS.items() if bid in state.rare_backgrounds]
    atlas=identity['activities'].get('atlas',{})
    return dict(longzhu=longzhu_panel(longzhu_progress,role['career']),presentation_version=PRESENTATION_VERSION,presets=presets,preset_labels={k:v[0] for k,v in PRESETS.items()},
        attributes=dict(zip(('力道','根骨','气劲','身法','洞察'),profile.get('primary',[])[:5])),
        ratings=profile.get('_ratings',{}),
        progression=[
            dict(name='心法',detail=f"已收藏 {len(x.get('bag',[]))} 部 · 配置 {len(x.get('pages',[]))} 页"),
            dict(name='经脉',detail=f"已解锁 {len(j.get('unlocked_locks',[]))} 槽 · 砭石 {len(j.get('gems',[]))} 颗"),
            dict(name='灵势',detail=f"已装备 {sum(i.container==52 for i in state.equipped)} 件"),
            dict(name='经纬',detail=f"背包棋子 {sum(q.get('bag',{}).values())} 枚 · 棋盘 {len(q.get('boards',[]))} 页"),
            dict(name='珑铸',detail=f'已激活心意 {active_hearts} 项'),
            dict(name='领悟',detail=f"配置 {len(c.get('knack',{}).get('pages',[]))} 页"),
            dict(name='身份',detail=f"已加入 {sum(r.get('identity_state')==2 for r in core.get('identities',[]))} 项"),
            dict(name='琉璃宝盒',detail=f"心力 {collection_points(state)} · 奇珍 {len(state.rare_collection)} 种 · 已领套系 {len(state.rare_cond_rewards)} 套"),
            dict(name='书画图鉴',detail=f"已收藏 {len(atlas.get('collections',{}))} 幅 · 已创作 {len(atlas.get('recipes',[]))} 幅"),
            dict(name='须弥山室',detail=f"礼包解锁 {len(room_unlocks(state.sumeru_furniture))} 种 · 已摆放 {len(state.sumeru_furniture.get('entities',[]))} 件 · 道具解锁天气 {len(state.rare_backgrounds)} 款"),
            *([dict(name='已解锁天气',detail='、'.join(weather))] if weather else []),
            dict(name='盟会',detail=alliance_detail),
            dict(name='帮派',detail=family_detail),
            dict(name='帮派申请',detail=f"已保存 {len(social['applications'])} 份申请 · 等待审核" if social['applications'] else '暂无已保存申请'),
            dict(name='成就',detail=f"已完成 {achievement_count} 项 · 条件进度 {len(achievement_state.get('counters',{}))} 条 · 积分 {achievement_points} · 评分 {achievement_score}"),
            dict(name='师妹培养',detail=f"已收养 {len(children['children'])} 名 · 技能库 {len(children['skills']['entries'])} 项 · 收藏卡片 {len(children['cards']['entries'])} 张"),
            dict(name='伙伴培养',detail=f"已解锁 {len(partners['owned'])}/{partner_state.MAX_PARTNERS} 名 · 阵容 {sum(bool(partner_id) for partner_id in partners['battle_array'])}/{len(partners['battle_array'])} 位 · 装备 {len(partners['equipment'])} 件 · 派遣 {len(partners['dispatches'])} 项"),
            dict(name='角色活跃',detail=activity_detail),
            dict(name='天涯渔场',detail=f"累计兑换渔乐牌 {activity_value(state,1278)} 枚"),
            dict(name='中秋赠酒',detail=f"累计赠酒 {activity_value(state,1611)} 坛"),
            dict(name='势力任务分配',detail=force_schedule_detail),
            dict(name='势力日轮',detail=force_round_detail),
            dict(name='神兵',detail=f"已激活 {len(shenbing)} 件 · 注解 {sum(len(r['zhiliao']) for r in shenbing.values())} 项"),
            dict(name='装备页',detail='当前生效 '+('PVP' if c.get('equipment',{}).get('active_container',1)==8 else 'PVE')),
            dict(name='精工',detail=f"已培养 {sum(r.get('jinggong_level',0)>0 for r in hearts)} 部位 · 最高 {max((r.get('jinggong_level',0) for r in hearts),default=0)} 级"),
            dict(name='琢磨',detail=f"已培养 {sum(r.get('zhuomo_level',0)>0 for r in hearts)} 部位 · 最高 {max((r.get('zhuomo_level',0) for r in hearts),default=0)} 级"),
            dict(name='天心铸',detail=f"已学秘谱 {len(longzhu_progress.get('fumo_learned',[]))} 项"),
            dict(name='琅纹',detail=f"已镶嵌 {sum(bool(tid) for r in hearts for _,tid in r.get('langwen',[]))} 颗 · 保存 {len(langwen.get('schemes',[]))} 套方案"),
            dict(name='词缀',detail=f"已装配 {len(affix.get('slots',{}))} 槽 · 保存幸运值 {len(affix.get('luck',{}))} 项"),
            dict(name='技能书',detail=f"已学习 {len(literal_books)+bool(books.get('receipt'))} 种 · 原轻功解锁 {'已保存' if books.get('unlocks') else '未记录'}"),
            dict(name='衣柜',detail=f"收藏记录 {len(state.fashion_owned)} 件 · 搭配 {len(state.fashion_sets)} 套"),
            dict(name='染色',detail=f"已有记录 {len(state.fashion_dyes)} 件 · 永久色 {sum(sum(value is not None for value in r['saved']) for r in state.fashion_dyes.values())} 槽"),
            dict(name='神池问影',detail=f"已抽取 {sum(r['count'] for r in fitting['pools'].values())} 次 · 奖池记录 {len(fitting['pools'])} 个"),
            dict(name='返场活动',detail=f"第 {encore['phase']} 期 · 累计 {encore['total']} 次 · 完成拼图 {sum(bool(r['completed']) for r in encore['garments'].values())} 项" if encore['phase'] else '尚无本角色活动记录'),
            dict(name='每周目标',detail=f"已领取 {len(weekly['claimed'])} 项目标 · {len(weekly['rewards'])} 项阶段奖励" if weekly['week'] else '尚未初始化本角色周期'),
            dict(name='每日必玩',detail=f"剩余阅历池 {sum(daily['exp_pool'])} · 修为池 {sum(daily['xiuwei_pool'])}" if daily['level'] else '尚未初始化本角色周期'),
            dict(name='东陵羽林宫',detail=f"已通关 {len(yulingong['cleared_nodes'])} 节点 · 存档体力 {yulingong['stamina']}/{YULINGONG_MAX_STAMINA}" if has_yulingong_record else '尚无已保存的羽林宫记录'),
            dict(name='角色阅历',detail=f"当前 {experience['current']} · 跨级余量 {experience['extra']}" if experience else '尚无已保存阅历记录'),
            dict(name='势力任务',detail=f"持有记录 {len(state.force_ordinary['accepted'])} 项 · 完成记录 {len(state.force_ordinary['finished'])} 项"),
        ],vitality={k:v[k] for k in ('current','maximum') if k in v})

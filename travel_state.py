"""Transport reservation/location journal, committed with the same wallet."""
import copy,hashlib,math,re

MAP_TELEPORT_COOLDOWN_SAVE_VERSION = 228
XUEWUMEI_PROTECTION_SAVE_VERSION = 258
from native_dungeon_dingqiu_state import SAVE_VERSION as DINGQIU_SAVE_VERSION
from yulingong_state import (CAMPAIGN_SAVE_VERSION as YULINGONG_CAMPAIGN_SAVE_VERSION,
                             FORGE_SAVE_VERSION as YULINGONG_FORGE_SAVE_VERSION,
                             LOCAL_SAVE_VERSION as YULINGONG_LOCAL_SAVE_VERSION,
                             REWARD_SAVE_VERSION as YULINGONG_REWARD_SAVE_VERSION,
                             SAVE_VERSION as YULINGONG_SAVE_VERSION)

def default_progress():return dict(location=None,pending=None,history={},instance=None,entries={})

def school_flight_career(context):
    if context and type(context.get('school_flight')) is int and context['school_flight'] in (1, 2):
        return {(517232, 13832): 6, (517296, 13896): 10}.get((context['plane_id'], context['map_id']))

def instance(value,*,actor=None,player_hp=None,source_version=25):
    if value is None:return
    required={'id','plane_id','map_id','origin','location','created','phase','session','hp','dead','casts'}
    if type(value) is not dict or not required<=set(value)or set(value)-required-{'mechanics','admission','drunk_visit','xiaoye_family','league_match','manor_match','heart_sword','dingqiu','qinmo','anuan','luxiaojia_weak','chunyumodi','yeer','puppet_xiaosiwu','mingyuexin','liyutang','yezhiqiu','kuilei_errors','zhaoyunbi','leizang','haochuzi','miaotianwang','xianhe','xuewumei','peidaoshi','xuanjia','xuezi','ximen','luxiaofeng','huamanlou','rongsuwen','suyelai','gongsun_opening','liqinglian','zhuque','wanchunliu','tujiaojiao','yannantian','jiangxiaoyu','zhangjing','weiwuya','yaoyue','huawuque','huawuque_opening','huawuque_realm','xingliujian','wanrentu','gaolaoda','lvxiangchuan','conglongxuan','tianbofu_expedition','shensi','yulingong','hunyuan','school_flight'}:raise ValueError('Invalid local instance progress')
    for key in ('id','plane_id','map_id','created'):
        if type(value[key]) is not int or not 0<=value[key]<(2**64 if key=='id' else 2**31):raise ValueError('Invalid local instance '+key)
    if not value['id'] or not value['plane_id'] or not value['map_id']:raise ValueError('Missing local instance identity')
    location(value['origin']);location(value['location'])
    if value['location']['map_id']!=value['map_id']:raise ValueError('Instance map differs from location')
    if value['phase'] not in ('loading','active','complete'):raise ValueError('Invalid local instance phase')
    if type(value['session']) is not str or len(value['session'])>128:raise ValueError('Invalid instance session')
    if 'school_flight' in value and school_flight_career(value) is None:
        raise ValueError('意凌云教学位面或训练进度无效')
    if 'miaotianwang' in value:
        from native_dungeon_miaotianwang import validate_saved
        validate_saved(value['miaotianwang'], value, actor)
    if 'haochuzi' in value:
        from native_dungeon_haochuzi import validate_saved
        validate_saved(value['haochuzi'],value)
    monster_limit=512
    if 'heart_sword'in value:
        from heart_sword_content import SAVE_VERSION,validate as validate_heart_sword
        if source_version<SAVE_VERSION:raise ValueError('旧版本存档不能预带心剑挑战计划')
        validate_heart_sword(value['heart_sword'],value)
    if 'tianbofu_expedition' in value:
        from native_tianbofu_expedition import expedition_level
        level=expedition_level(value['tianbofu_expedition'])
        if value['plane_id']!=int(level['nPlaneID'])or value['map_id']!=int(level['nPlaneID'])//1000*1000:
            raise ValueError('天波府远征位面与关卡不符')
    if 'yulingong' in value:
        if source_version < YULINGONG_SAVE_VERSION:
            raise ValueError('旧版本存档不能预带东陵羽林宫挑战状态')
        challenge = value['yulingong']
        if (type(challenge) is not dict
                or challenge.keys() - {'wood', 'fire', 'affixes', 'fixed_reward_claimed', 'cycle_result', 'final'} != {'level', 'camp_pos', 'node_pos', 'node_id', 'training', 'double_drop', 'wave'}
                or any(type(challenge[key]) is not int or challenge[key] < 0
                       for key in ('level', 'camp_pos', 'node_pos', 'node_id', 'double_drop', 'wave'))
                or challenge['double_drop'] not in (0, 1)
                or type(challenge['training']) is not bool
                or 'fixed_reward_claimed' in challenge and (
                    source_version < YULINGONG_FORGE_SAVE_VERSION
                    or type(challenge['fixed_reward_claimed']) is not bool
                    or challenge['fixed_reward_claimed'] and (
                        challenge['training'] or value['phase'] == 'loading'))):
            raise ValueError('东陵羽林宫挑战位面或节点状态错误')
        if 'cycle_result' in challenge:
            result = challenge['cycle_result']
            if (source_version < YULINGONG_CAMPAIGN_SAVE_VERSION
                    or type(result) is not str or result not in ('win', 'loss', 'training')
                    or value['phase'] != 'complete'
                    or (result == 'training') != challenge['training']):
                raise ValueError('东陵羽林宫周期结算结果与实例阶段或训练状态不符')
        from yulingong_catalog import node_at as yulingong_node, route_level, scene as yulingong_scene
        node = yulingong_node(challenge['level'], challenge['camp_pos'], challenge['node_pos'])
        scene = yulingong_scene(challenge['level'], value['plane_id'])
        if (route_level(challenge['level']) is None or node is None or scene is None
                or (value['plane_id'], value['map_id'], challenge['node_id'])
                != (scene['plane_id'], scene['activity_map_id'], scene['node_id'])
                or int(node['Id']) != challenge['node_id']):
            raise ValueError('东陵羽林宫挑战位面或节点状态错误')
        if 'final' in challenge:
            from yulingong_final import _validate_snapshot as validate_final_snapshot
            if source_version < YULINGONG_CAMPAIGN_SAVE_VERSION:
                raise ValueError('旧版本不能预带羽林宫终局挑战快照')
            run = challenge['final']
            validate_final_snapshot(run)
            if (run['route_id'], run['node_id']) != (challenge['level'], challenge['node_id']):
                raise ValueError('东陵羽林宫终局快照与当前路线或节点不符')
        if 'affixes' in challenge:
            from yulingong_affixes import npc_buffs
            if source_version < YULINGONG_LOCAL_SAVE_VERSION:
                raise ValueError('旧版本不能预带羽林宫本地词缀')
            npc_buffs(challenge['affixes'])
        if 'fire' in challenge:
            from yulingong_fire import validate as validate_fire
            if source_version < YULINGONG_LOCAL_SAVE_VERSION:
                raise ValueError('旧版本不能预带羽林宫本地离火')
            validate_fire(challenge['fire'], value)
        from yulingong_catalog import wood_event
        if wood_event(value['plane_id']) is not None:
            wood = challenge.get('wood')
            wood_fields = {'phase', 'score', 'rings', 'captured', 'baby_buffs', 'reward_tier'}
            if type(wood) is dict and wood.get('phase') == 'complete':
                wood_fields |= {'boss_actor'}
                valid_complete_fields = (wood_fields, wood_fields | {'reward_until'})
            else:
                valid_complete_fields = (wood_fields,)
            if (type(wood) is not dict
                    or wood.get('phase') not in ('capture', 'boss', 'complete', 'failed')
                    or set(wood) not in valid_complete_fields
                    or type(wood['score']) is not int or not 0 <= wood['score'] <= 100
                    or type(wood['rings']) is not int or not 0 <= wood['rings'] <= 5
                    or type(wood['captured']) is not list or len(wood['captured']) > 5 - wood['rings']
                    or len(set(wood['captured'])) != len(wood['captured'])
                    or any(type(actor_id) is not int or not 0 < actor_id < 2**64
                           for actor_id in wood['captured'])
                    or not set(wood['captured']) <= set(value['dead'])
                    or type(wood['baby_buffs']) is not int
                    or not 0 <= wood['baby_buffs'] <= len(wood['captured'])
                    or wood['reward_tier'] not in (None, 'low', 'medium', 'high')
                    or wood['phase'] == 'capture' and challenge['wave'] != 0
                    or wood['phase'] in ('boss', 'complete') and challenge['wave'] != 1
                    or wood['phase'] == 'failed' and challenge['wave'] not in (0, 1)
                    or wood['phase'] in ('capture', 'boss') and wood['reward_tier'] is not None
                    or wood['phase'] == 'complete' and wood['reward_tier'] != (
                        'high' if wood['score'] >= 70 else 'medium' if wood['score'] >= 40 else 'low')
                    or wood['phase'] == 'complete'
                       and (type(wood['boss_actor']) is not int
                            or wood['boss_actor'] not in value['dead']
                            or 'reward_until' in wood
                               and source_version < YULINGONG_REWARD_SAVE_VERSION
                            or ('reward_until' in wood
                                and (type(wood['reward_until']) is not int
                                     or not 0 <= wood['reward_until'] < 2**63)))
                    or wood['phase'] != 'complete' and wood['reward_tier'] is not None):
                raise ValueError('东陵羽林宫震木事件状态错误')
            if ((value['phase'], wood['phase']) not in (
                    ('loading', 'capture'), ('active', 'capture'), ('active', 'boss'),
                    ('complete', 'complete'), ('complete', 'failed'))):
                raise ValueError('东陵羽林宫震木事件状态错误')
            from yulingong_catalog import wood_event
            event = wood_event(value['plane_id'])
            if event['logic_id'] != scene['event_id']:
                raise ValueError('东陵羽林宫震木事件状态错误')
            slot_templates = {}
            for slot, point in event['points'].items():
                template = point['template_id']
                if template in (2692001, 2692002, 2692003):
                    actor = (2 << 48) | int.from_bytes(hashlib.sha256(
                        f"offline-boss:{value['id']}:{int(slot)}".encode()).digest()[:6], 'big')
                    slot_templates[actor] = template
            capture_scores = {2692001: 3, 2692002: 20}
            captured_templates = [slot_templates.get(actor) for actor in wood['captured']]
            if (any(template not in capture_scores for template in captured_templates)
                    or sum(capture_scores[template] for template in captured_templates) != wood['score']
                    or sum(template == 2692002 for template in captured_templates) != wood['baby_buffs']
                    or wood['phase'] == 'complete' and slot_templates.get(wood['boss_actor']) != 2692003):
                raise ValueError('东陵羽林宫震木事件状态错误')
        else:
            groups=scene['groups']
            if 'wood' in challenge or challenge['wave'] not in {group['wave'] for group in groups}:
                raise ValueError('东陵羽林宫挑战位面或节点状态错误')
            monster_limit=max(monster_limit,sum(group['total'] for group in groups))
    if 'shensi' in value:
        from native_shensi import level_row
        expedition=value['shensi']
        if (type(expedition) is not dict or set(expedition)!={'season','level','script_id'}
                or type(expedition['script_id']) is not int):
            raise ValueError('Invalid ShenSi level credentials')
        level=level_row(expedition['season'],expedition['level'])
        if (value['plane_id'],value['map_id'],expedition['script_id']) != (
                int(level['nMapId']),int(level['nMapId']),int(level['nScriptId'])):
            raise ValueError('神思之战关卡位面与地图不符')
    if 'xiaoye_family' in value:
        from family_xiaoye import FINAL, instance_id, routes
        from weekly_calendar_state import week_start

        family, week, map_id = value['xiaoye_family'], value['created'], value['map_id']
        if (source_version < 110 or type(family) is not int or not 0 < family < 2**64
                or 'admission' not in value or not week or week_start(week) != week
                or value['plane_id'] != map_id or not (map_id in routes()[0] or source_version >= 114 and map_id in routes(FINAL)[0])
                or instance_id(map_id, week) != value['id'] or {'drunk_visit', 'mechanics'} & value.keys()):
            raise ValueError('无效枭野位面凭据')
    if 'league_match' in value:
        import family_league as league
        from weekly_calendar_state import week_start

        match = value['league_match']
        week = value['created']
        if (source_version < 136 or (value['plane_id'], value['map_id']) != (league.PLANE, league.MAP)
                or 'admission' not in value or {'drunk_visit', 'mechanics', 'xiaoye_family'} & value.keys()
                or week_start(week) != week or type(match) is not dict or set(match) - {'round', 'playoff'} != {'pair', 'side'}
                or 'round' in match and (source_version < league.ROUND2_SAVE_VERSION
                                        or type(match['round']) is not int or match['round'] != 2)
                or 'playoff' in match and (source_version < league.PLAYOFF_SAVE_VERSION or match['playoff'] is not True)):
            raise ValueError('无效天地风云联赛位面凭据')
        round_no = match.get('round', 1)
        starts = week + league.ROUND_WINDOWS[round_no - 1][2]
        playoff = match.get('playoff', False)
        pair, side = match['pair'], match['side']
        if (type(pair) is not list or len(pair) != 2 or any(type(g) is not int or not 0 <= g < 2**64 for g in pair)
                or pair[0] == pair[1] or type(side) is not int or side not in (1, 2)
                or not pair[0] or (not pair[1] and (side != 1 or source_version < league.BYE_SAVE_VERSION))
                or not league.saved_battle_at(starts, playoff=playoff)
                or value['id'] != league.round_id(week, pair, round_no, playoff=playoff)):
            raise ValueError('天地风云联赛对阵凭据不符')
    if 'manor_match' in value:
        from actor_activity_state import DAY, day_start
        from family_manor_battle import SAVE_VERSION, CombatSide, routes, validate_side
        from family_manor_raid import MATCH_SAVE_VERSION, scheduled_day

        match, day = value['manor_match'], value['created']
        if (source_version < SAVE_VERSION or type(match) is not dict or match.keys() - {'raid'} != {'site', 'pair', 'side'}
                or 'admission' not in value or {'drunk_visit', 'mechanics', 'xiaoye_family', 'league_match'} & value.keys()
                or not 0 < day < 2**31 - 2 * DAY or day_start(day) != day):
            raise ValueError('无效领地战入场凭据。')
        validate_side(match)
        if 'raid' in match and (source_version < MATCH_SAVE_VERSION or match['raid'] is not True or not scheduled_day(day)):
            raise ValueError('无效地盘掠夺入场凭据。')
        route = routes()[match['site']]
        if (value['plane_id'], value['map_id'], value['id']) != (route['plane'], route['map'], CombatSide.from_context(value).instance):
            raise ValueError('领地战入场位面不符。')
    if 'admission' in value:
        from family_haihe import PLANE, MAP
        from family_feitian import PLANE as FEITIAN_PLANE, MAP as FEITIAN_MAP
        scene = value['plane_id'], value['map_id']
        if 'xiaoye_family' in value or 'manor_match' in value:
            allowed = (scene,)
        elif 'league_match' in value:
            allowed = ((league.PLANE, league.MAP),)
        elif scene in ((512015, 11617), (512016, 11618), (508499, 11305), (508496, 11496)):
            allowed = (scene,)
        else:
            allowed = ((74304, 250014),) if 'drunk_visit' in value else ((PLANE, MAP), (FEITIAN_PLANE, FEITIAN_MAP))
        if (source_version < 74 or scene not in allowed or (scene == (FEITIAN_PLANE, FEITIAN_MAP) and source_version < 99)
                or type(value['admission']) is not str or not re.fullmatch('[0-9a-f]{64}', value['admission'])):
            raise ValueError('Invalid local instance admission receipt')
    if 'drunk_visit' in value:
        visit = value['drunk_visit']
        if (source_version < 84 or 'admission' not in value or type(visit) is not dict
                or set(visit) - {'party'} != {'home', 'return', 'started'} or type(visit['home']) is not int
                or not 0 < visit['home'] < 2**64 or visit['home'] == value['id']
                or type(visit['started']) is not int or not 0 < visit['started'] <= value['created']):
            raise ValueError('无效跨帮挑战场景')
        if location(visit['return'])['map_id'] != 250014:
            raise ValueError('无效跨帮挑战返回位置')
        if 'party' in visit:
            from family_drunk_state import REQUEST, valid_party_members
            party = visit['party']
            if (source_version < 85 or type(party) is not dict or set(party) != {'leader', 'key', 'members'}
                    or type(party['leader']) is not int or not valid_party_members(party['members'], party['leader'])
                    or actor not in party['members'] or type(party['key']) is not str or not REQUEST.fullmatch(party['key'])
                    or (actor == party['leader']) != (value['admission'] == party['key'])):
                raise ValueError('无效跨帮挑战小队凭据')
    if type(value['hp']) is not dict or len(value['hp'])>monster_limit:raise ValueError('Instance monster count exceeded')
    for key,hp in value['hp'].items():
        if type(key) is not str or not key.isascii() or not key.isdecimal() or str(int(key))!=key or not 0<int(key)<2**64:raise ValueError('Invalid saved monster RID')
        if type(hp) is not list or len(hp)!=2 or any(type(v) is not int for v in hp) or not 0<=hp[0]<=hp[1]<2**31:raise ValueError('Invalid saved monster HP')
    if type(value['dead']) is not list or len(value['dead'])>monster_limit or len(set(value['dead']))!=len(value['dead']) or any(type(v) is not int or not 0<v<2**64 for v in value['dead']):raise ValueError('Invalid defeated instance units')
    if type(value['casts']) is not list or len(value['casts'])>256 or any(type(v) is not str or len(v)>128 for v in value['casts']):raise ValueError('Invalid instance cast receipts')
    if 'hunyuan' in value:
        if source_version < YULINGONG_CAMPAIGN_SAVE_VERSION:
            raise ValueError('旧Store版本不能预带魂渊实例状态')
        from native_yulingong_hunyuan import validate_context
        validate_context(value['hunyuan'], value)
    if 'mechanics'in value:
        if source_version<25:raise ValueError('旧Store版本不能预带阿筑机制字段')
        if actor is None or player_hp is None:raise ValueError('阿筑机制校验需要原Store角色与HP')
        from native_dungeon_azhu_state import validate as validate_azhu
        validate_azhu(value['mechanics'],value,actor=actor,player_hp=player_hp)
    if 'yezhiqiu'in value:
        from native_dungeon_yezhiqiu import validate_saved
        validate_saved(value['yezhiqiu'],value)
    if 'liyutang'in value:
        from native_dungeon_liyutang import validate_saved
        validate_saved(value['liyutang'],value)
    if 'mingyuexin'in value:
        from native_dungeon_mingyuexin import validate_saved
        validate_saved(value['mingyuexin'],value)
    if 'puppet_xiaosiwu'in value:
        from native_dungeon_puppet_xiaosiwu import validate_saved
        validate_saved(value['puppet_xiaosiwu'],value)
    if 'yeer' in value:
        from native_dungeon_yeer import validate_saved
        validate_saved(value['yeer'],value)
    if 'chunyumodi' in value:
        q=value['chunyumodi']
        if ((value['map_id'],value['plane_id']) not in ((11600,512000),(11601,512001))
                or type(q)is not dict or set(q)!={'eagle','gray','squats','lava_ms'}
                or type(q['eagle'])is not int or str(q['eagle'])not in value['hp']
                or type(q['gray'])is not int or type(q['squats'])is not int or not 0<=q['gray']<=q['squats']
                or (q['squats']!=0 if q['lava_ms']is None else type(q['lava_ms'])is not int or q['lava_ms']<0)):
            raise ValueError('淳于末迪鹰王或熔岩进度不符')
    if 'luxiaojia_weak' in value and ((value['map_id'],value['plane_id'])!=(11562,511411) or value['luxiaojia_weak'] is not True):
        raise ValueError('路小佳虚弱进度不符')
    if 'anuan' in value:
        q=value['anuan']
        keys={'stage','wave_done','wave_success','anger','inventory','caught','peck_pending','dive_done','dive_first','dive_success','acu_done','locked','until_ms','spin_at_ms'}
        species={'mouse','rabbit','marten'}
        if ((value['map_id'],value['plane_id']) not in ((11561,511410),(11562,511411))
                or type(q)is not dict or set(q)!=keys or q['stage'] not in ('feeding','countdown','final')
                or any(type(q[k])is not int or not 0<=q[k]<=limit for k,limit in
                       (('wave_done',5),('wave_success',5),('dive_done',2),('anger',7),('acu_done',3),('until_ms',2**53-1)))
                or type(q['spin_at_ms'])is not int or not 0<q['spin_at_ms']<2**53
                or q['wave_success']>q['wave_done'] or any(type(q[k])is not bool for k in ('peck_pending','dive_success','locked'))):
            raise ValueError('阿暖地图、阶段、次数或截止时间无效')
        if (type(q['inventory'])is not dict or set(q['inventory'])!=species
                or any(type(v)is not int or v not in (0,1) for v in q['inventory'].values())
                or type(q['caught'])is not list or any(type(k)is not str or k not in species for k in q['caught'])
                or len(q['caught'])!=len(set(q['caught']))):
            raise ValueError('阿暖持肉或夹中猎物无效')
        if (q['stage']=='feeding' and q['wave_done']==5 and (q['peck_pending'] or q['until_ms'])
                or q['peck_pending'] and (q['stage']!='feeding' or q['until_ms'])
                or q['stage']=='countdown' and q['dive_done']==2 and q['until_ms']
                or q['dive_first'] is not None and (q['stage']!='countdown' or not q['until_ms'] or q['dive_first'] not in ('mouse','rabbit','marten'))
                or q['dive_success'] and (q['dive_first'] is None or q['dive_done']>=2 or q['dive_first']!=('mouse','rabbit')[q['dive_done']])
                or q['stage']=='final' and not q['until_ms'] or q['stage']!='final' and (q['acu_done'] or q['locked'])
                or q['locked'] and q['acu_done']==3):
            raise ValueError('阿暖投喂、俯冲或解穴进度不符')
    if 'qinmo' in value:
        q=value['qinmo']
        if ((value['map_id'],value['plane_id'])!=(16004,502336) or type(q)is not dict or set(q)!={'locks','basic'}
                or type(q['locks'])is not int or not 0<=q['locks']<=3
                or type(q['basic'])is not int or not 0<=q['basic']<=27):
            raise ValueError('琴魔锁血进度、普攻次数或位面无效')
    if 'kuilei_errors' in value:
        errors=value['kuilei_errors']
        if (value['map_id'],value['plane_id'])!=(10127,500509) or type(errors)is not int or not 1<=errors<=3:
            raise ValueError('傀儡杀场错投次数或位面无效')
    if 'dingqiu' in value:
        if source_version < DINGQIU_SAVE_VERSION:raise ValueError('旧Store版本不能预带丁裘机制状态')
        from native_dungeon_dingqiu_state import validate as validate_dingqiu
        validate_dingqiu(value['dingqiu'],value)
    if 'conglongxuan' in value:
        from native_dungeon_conglongxuan import validate_saved as validate_clx
        validate_clx(value['conglongxuan'],value)
    if 'zhangjing' in value:
        from native_dungeon_zhangjing import validate_saved as validate_zhang
        validate_zhang(value['zhangjing'],value)
    if 'weiwuya' in value:
        from native_dungeon_weiwuya import validate_saved as validate_wei
        validate_wei(value)
    if 'yaoyue' in value:
        from native_dungeon_yaoyue import validate_saved as validate_yaoyue
        validate_yaoyue(value)
    if 'huawuque' in value:
        from native_dungeon_huawuque import validate_saved as validate_wuque
        validate_wuque(value)
    if 'huawuque_opening' in value:
        from native_dungeon_huawuque_opening import validate_saved as validate_wuque_opening
        validate_wuque_opening(value)
    if 'huawuque_realm' in value:
        from native_dungeon_huawuque_realm import validate_saved as validate_realm
        validate_realm(value)
    if 'xingliujian' in value:
        from native_dungeon_xingliujian import validate_saved as validate_xing
        validate_xing(value)
    if 'wanrentu' in value:
        from native_dungeon_wanrentu import validate_saved as validate_wanrentu
        validate_wanrentu(value)
    if 'gaolaoda' in value:
        from native_dungeon_gaolaoda import validate_saved as validate_gaolaoda
        validate_gaolaoda(value)
    if 'lvxiangchuan' in value:
        from native_dungeon_lvxiangchuan import validate_saved as validate_lvxiangchuan
        validate_lvxiangchuan(value)
    if 'jiangxiaoyu' in value:
        from native_dungeon_jiangxiaoyu import validate_saved as validate_yan
        validate_yan(value['jiangxiaoyu'],value)
    if 'yannantian' in value:
        from native_dungeon_yannantian import validate_saved as validate_yan
        validate_yan(value['yannantian'],value)
    if 'tujiaojiao' in value:
        from native_dungeon_tujiaojiao import validate_saved as validate_tu
        validate_tu(value['tujiaojiao'],value)
    if 'wanchunliu' in value:
        from native_dungeon_wanchunliu import validate_saved as validate_wan
        validate_wan(value['wanchunliu'],value)
    if 'gongsun_opening' in value:
        from native_dungeon_gongsunling import validate_saved as validate_gsl
        validate_gsl(value['gongsun_opening'],value)
    if 'liqinglian' in value:
        from native_dungeon_liqinglian import validate_saved as validate_li
        validate_li(value['liqinglian'],value)
    if 'zhuque' in value:
        from native_dungeon_zhuque import validate_saved as validate_zhu
        validate_zhu(value['zhuque'],value,actor)
    if 'suyelai' in value:
        from native_dungeon_suyelai import validate_saved as validate_su
        validate_su(value['suyelai'],value)
    if 'rongsuwen' in value:
        from native_dungeon_rongsuwen import validate_saved as validate_rong
        validate_rong(value['rongsuwen'],value)
    if 'huamanlou' in value:
        from native_dungeon_huamanlou import validate_saved as validate_hua
        validate_hua(value['huamanlou'],value)
    if 'luxiaofeng' in value:
        from native_dungeon_luxiaofeng import validate_saved as validate_lu
        validate_lu(value['luxiaofeng'], value)
    if 'ximen' in value:
        from native_dungeon_ximen import validate_saved as validate_ximen
        validate_ximen(value['ximen'], value)
    if 'xuezi' in value:
        from native_dungeon_xuezi import validate_saved as validate_xuezi
        validate_xuezi(value['xuezi'], value)
    if 'xuanjia' in value:
        from native_dungeon_xuanjia import validate_saved as validate_xuanjia
        validate_xuanjia(value['xuanjia'], value)
    if 'peidaoshi' in value:
        from native_dungeon_peidaoshi import validate_saved as validate_pei
        validate_pei(value['peidaoshi'], value)
    if 'xuewumei' in value:
        from native_dungeon_xuewumei import validate_saved as validate_xue
        validate_xue(value['xuewumei'], value)
    if 'xianhe' in value:
        from native_dungeon_xianhe import validate_saved
        validate_saved(value['xianhe'], value, actor)
    if 'leizang' in value:
        from native_dungeon_leizang import SAVE_VERSION, validate_state
        if source_version < SAVE_VERSION:
            raise ValueError('旧Store版本不能预带藏之缚状态')
        validate_state(value,actor=actor)
    if 'zhaoyunbi' in value:
        from native_dungeon_zhaoyunbi import SAVE_VERSION, validate_state
        if source_version < SAVE_VERSION:
            raise ValueError('旧Store版本不能预带赵允弼机制状态')
        validate_state(value)

def location(value):
    if type(value) is not dict or set(value)!={'map_id','x','y','z','layer','direction'}:raise ValueError('Invalid saved map location')
    for key in ('map_id','x','y','z','layer'):
        if type(value[key]) is not int or not -2**31<=value[key]<2**31:raise ValueError('Invalid saved map '+key)
    if value['map_id']<=0 or not 0<=value['layer']<=255:raise ValueError('Invalid saved map/layer')
    if type(value['direction']) not in (int,float) or not math.isfinite(value['direction']):raise ValueError('Invalid saved map direction')
    return value

def _validate_map_teleport_cooldown(cooldown, source_version):
    if (source_version < MAP_TELEPORT_COOLDOWN_SAVE_VERSION or type(cooldown) is not dict
            or set(cooldown) != {'until_ms', 'duration_ms'}
            or type(cooldown['until_ms']) is not int or not 0 < cooldown['until_ms'] < 2**63
            or type(cooldown['duration_ms']) is not int or not 0 < cooldown['duration_ms'] < 2**32):
        raise ValueError('Invalid map teleport cooldown')


def validate(progress,*,actor=None,player_hp=None,source_version=25):
    if type(progress) is not dict or not {'location','pending','history'}<=set(progress) or set(progress)-{'location','pending','history','instance','entries','dungeons','dungeon_difficulty','skill_cd_overrides','map_teleport_cooldown','legacy_land_cd','tianbofu','shensi_progress','yulingong'}:raise ValueError('Invalid travel progress')
    if 'dungeon_difficulty' in progress:
        from dungeon_difficulty import DIFFICULTIES
        if progress['dungeon_difficulty'] not in DIFFICULTIES:raise ValueError('Invalid dungeon difficulty')
    if 'skill_cd_overrides' in progress:
        ov=progress['skill_cd_overrides']
        if type(ov) is not dict or set(ov)-{'peacock','dabei','zhenpai'}:raise ValueError('Invalid skill_cd_overrides')
        for _v in ov.values():
            if _v is not None and (type(_v) is not int or not 0<=_v<=3600):raise ValueError('Invalid skill_cd_overrides value')
    if 'shensi_progress' in progress:
        from shensi_state import SAVE_VERSION, validate as validate_shensi
        if source_version < SAVE_VERSION:raise ValueError('神思之战进度需要对应的存档版本')
        validate_shensi(progress['shensi_progress'])
    if 'tianbofu'in progress:
        from tianbofu_state import SAVE_VERSION,validate as validate_tianbofu
        if source_version<SAVE_VERSION:raise ValueError('天波府进度需要对应的存档版本')
        validate_tianbofu(progress['tianbofu'])
    if 'yulingong' in progress:
        from yulingong_state import validate as validate_yulingong
        if source_version < YULINGONG_SAVE_VERSION:
            raise ValueError('东陵羽林宫进度需要对应的存档版本')
        validate_yulingong(progress['yulingong'], source_version=source_version)
    if 'map_teleport_cooldown' in progress:
        _validate_map_teleport_cooldown(progress['map_teleport_cooldown'], source_version)
    if 'legacy_land_cd' in progress:
        from housing_land_teleport import SAVE_VERSION, validate_cooldowns
        if source_version < SAVE_VERSION:raise ValueError('旧地皮传送冷却需要对应的存档版本')
        validate_cooldowns(progress['legacy_land_cd'])
    if 'dungeons' in progress:
        from dungeon_journal import validate as validate_dungeons
        validate_dungeons(progress['dungeons'])
    instance(progress.get('instance'),actor=actor,player_hp=player_hp,source_version=source_version)
    local = progress.get('yulingong', {}).get('local', {})
    if 'hunyuan' in local and local['hunyuan']['current_run'] is not None:
        run = local['hunyuan']['current_run']
        context = progress.get('instance')
        if (context is None or context['id'] != run['instance_id']
                or context['map_id'] != 20501 or context['plane_id'] != 20501
                or context['phase'] not in ('loading', 'active')
                or 'hunyuan' not in context
                or context['hunyuan']['layer'] != run['layer']
                or context['hunyuan']['drop_index'] != run['drop_index']):
            raise ValueError('魂渊当前挑战与存档实例不匹配')
    entries=progress.get('entries',{})
    if type(entries) is not dict or len(entries)>256:raise ValueError('Invalid instance period count')
    for key,count in entries.items():
        if type(key) is not str or not re.fullmatch(r'[1-9][0-9]{0,9}:\d{4}-W\d{2}',key) or type(count) is not int or not 0<=count<2**31:raise ValueError('Invalid local instance entry count')
    if progress['location'] is not None:location(progress['location'])
    if type(progress['history']) is not dict or len(progress['history'])>256:raise ValueError('Invalid travel history')
    for key,status in progress['history'].items():
        if type(key) is not str or len(key)!=64 or any(c not in '0123456789abcdef' for c in key) or status not in ('complete','refunded'):
            raise ValueError('Invalid travel receipt')
    pending=progress['pending']
    if pending is None:return
    base={'token','origin','target','costs','teleport_id','skip_cd'}
    if type(pending) is not dict or not base<=set(pending) or set(pending)-base-{'scope','previous_instance','entry_key','manor_early_exit','map_teleport_cooldown','legacy_land_cd','yulingong_stamina','fybattle_previous'}:raise ValueError('Invalid pending travel')
    if 'map_teleport_cooldown' in pending:
        if pending.get('scope','world') != 'world':
            raise ValueError('Unexpected map teleport cooldown for instance travel')
        _validate_map_teleport_cooldown(pending['map_teleport_cooldown'], source_version)
    if pending.get('entry_key') is not None and (pending.get('scope')!='instance_enter' or type(pending['entry_key']) is not str or not re.fullmatch(r'[1-9][0-9]{0,9}:\d{4}-W\d{2}',pending['entry_key'])):raise ValueError('Invalid pending entry period')
    if pending.get('scope','world') not in ('world','instance_enter','instance_exit'):raise ValueError('Invalid transition scope')
    if 'fybattle_previous' in pending:
        from native_fybattle_lifecycle import is_context
        from native_fybattle_backend import validate_state as validate_fybattle
        if pending.get('scope') != 'instance_enter' or not is_context(progress['instance']):
            raise ValueError('Unexpected saved Fybattle entry reservation')
        saved = pending['fybattle_previous']
        if saved is not None:
            validate_fybattle(saved)
            if saved['phase'] != 'ended':raise ValueError('Previous Fybattle entry is still active')
    previous = pending.get('previous_instance')
    instance(previous,actor=actor,player_hp=player_hp,source_version=source_version)
    if 'yulingong_stamina' in pending:
        amount=pending['yulingong_stamina'];challenge=progress.get('instance')
        expected = 0
        if challenge is not None and 'hunyuan' in challenge:
            from yulingong_hunyuan import drop_options
            marker = challenge['hunyuan']
            expected = drop_options(marker['layer'], now=challenge['created'])[marker['drop_index']]['stamina_cost']
        elif challenge is not None and 'yulingong' in challenge:
            from yulingong_catalog import node_at as yulingong_node
            marker = challenge['yulingong']
            node = yulingong_node(marker['level'], marker['camp_pos'], marker['node_pos'])
            if node is not None and not marker['training']:
                expected = int(node['Tili']) * (1 + marker['double_drop'])
        if (source_version<YULINGONG_SAVE_VERSION or type(amount)is not int or not 0<amount<=800
                or pending.get('scope')!='instance_enter'
                or amount != expected):raise ValueError('Invalid reserved 羽林宫 stamina')
    if 'manor_early_exit' in pending:
        from family_manor_battle import EARLY_EXIT_SAVE_VERSION

        if (source_version < EARLY_EXIT_SAVE_VERSION or pending['manor_early_exit'] is not True
                or pending.get('scope') != 'instance_exit' or previous is None
                or 'manor_match' not in previous or previous['phase'] != 'active'):
            raise ValueError('Invalid manor departure reservation')
    if type(pending['token']) is not str or len(pending['token'])!=64 or any(c not in '0123456789abcdef' for c in pending['token']):raise ValueError('Invalid pending travel identity')
    location(pending['origin']);location(pending['target'])
    if type(pending['costs']) is not dict or set(pending['costs'])-{'bound_silver','silver'}:raise ValueError('Invalid reserved travel currency')
    for amount in pending['costs'].values():
        if type(amount) is not int or not 0<=amount<=2**63-1:raise ValueError('Invalid reserved travel amount')
    if type(pending['teleport_id']) is not int or not 0<=pending['teleport_id']<2**31 or type(pending['skip_cd']) is not int or pending['skip_cd'] not in (0,1):raise ValueError('Invalid pending original travel point')
    if pending.get('scope','world')=='world' and not pending['teleport_id']:raise ValueError('Missing original travel point')
    if 'legacy_land_cd' in pending:
        from housing_land_teleport import SAVE_VERSION, validate_pending
        if source_version < SAVE_VERSION:raise ValueError('旧地皮传送需要对应的存档版本')
        validate_pending(pending)

def migrate_progress(progress,source_version,*,actor,player_hp):
    from native_purchase_store import VERSION
    if type(source_version)is not int or not 2<=source_version<=VERSION:raise ValueError('Invalid travel source version')
    migrated=copy.deepcopy(progress)
    if source_version < XUEWUMEI_PROTECTION_SAVE_VERSION and type(migrated) is dict:
        contexts = [migrated.get('instance')]
        pending = migrated.get('pending')
        if type(pending) is dict:
            contexts.append(pending.get('previous_instance'))
        for context in contexts:
            if type(context) is not dict or 'xuewumei' not in context:
                continue
            state = context['xuewumei']
            if type(state) is not dict:
                continue
            value = state.get('p2')
            if type(value) is not dict or 'protection' in value:
                continue
            legacy_fields = {'mode', 'cycle', 'entered_ms', 'started_ms', 'required', 'carried',
                'energy', 'next_energy_ms', 'arrows', 'generated', 'next_arrow_ms', 'spawned',
                'next_ball_ms', 'actors', 'yue', 'yan', 'platforms', 'balls', 'full_cast_ms',
                'full_due_ms', 'full_started', 'interrupt_ms', 'weak_until_ms', 'ground'}
            if (set(value) != legacy_fields or type(value['entered_ms']) is not int
                    or value['entered_ms'] < 0):
                raise ValueError('旧薛无眉P2存档字段不符')
            from native_xuewumei_protection import initial
            value['protection'] = initial(value['entered_ms'])
    validate(migrated,actor=actor,player_hp=player_hp,source_version=source_version)
    if 'yulingong' in migrated and source_version < YULINGONG_FORGE_SAVE_VERSION:
        from yulingong_catalog import resources
        state = migrated['yulingong']
        cleared = set(state['cleared_nodes'])
        state['forge_total_score'] = sum(
            int(node.get('FirstPassForgeScore', 0))
            for node_id, node in resources()['node_catalog'].items()
            if int(node_id) in cleared)
    contexts=[migrated.get('instance')]
    if migrated['pending'] is not None:contexts.append(migrated['pending'].get('previous_instance'))
    for context in contexts:
        if context is None or 'mechanics' not in context:continue
        mechanics=context['mechanics']
        if mechanics['version']==1:
            # 旧时间轴在场地初始化后立即运行，续场继续沿用该开战语义。
            mechanics['version']=2
            mechanics['state']['started']=True
    return migrated


def receipt(progress,token,status):
    progress['history'][token]=status
    while len(progress['history'])>256:del progress['history'][next(iter(progress['history']))]

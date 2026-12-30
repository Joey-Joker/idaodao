"""帮派查询、成员快照与创建/退出回执；原客户端字段证据见 static/social。"""
import struct

import family_free_war as free_war
import family_dkp
import family_free_war_aid as free_war_aid
import family_manor
import family_tech
import family_tour
import family_manor_bids as manor_bids
import family_manor_buildings as manor_build
import family_manor_guards as manor_guards
import family_manor_production as manor_production
import family_manor_quests as manor_quest
import family_union
import family_union_war
import family_free_war_report as free_war_report
import family_friendship as friendship
from family_league import REQUESTS as LEAGUE_REQUESTS
from build_create_role_probe import Reader, cs
from family_haihe import ACTIVITY as HAIHE_ACTIVITY
from skill_protocol import request_body, response

LIST_REQ, LIST_RSP = 0x251d, 0x251e
SEARCH_REQ, SEARCH_RSP = 0x251f, 0x2520
CREATE_REQ, CREATE_RSP = 0x2521, 0x2522
JOIN_REQ, JOIN_RSP = 0x2523, 0x2524
RENAME_REQ, RENAME_RSP = 0x2526, 0x2527
USED_NAMES_REQ, USED_NAMES_RSP = 0x2528, 0x2529
USED_NAMES_LIMIT = 64
EVENT_LIST_REQ, EVENT_LIST_RSP = 0x255a, 0x255b
EVENT_RING_SIZE = 500
EVENT_LIST_LIMIT = 200
RENAME_EVENT = 32
LEAVE_REQ, LEAVE_RSP = 0x2530, 0x2531
INVITE_REQ, INVITE_RSP, INVITE_NFY = 0x2535, 0x2536, 0x253a
ANSWER_INVITE_REQ, ANSWER_INVITE_RSP, INVITE_RESULT_NFY = 0x253b, 0x253c, 0x253d
INVITE_RESPONSES = {INVITE_REQ: INVITE_RSP, ANSWER_INVITE_REQ: ANSWER_INVITE_RSP}
INVITE_SECONDS = 30
MEMBER_JOIN_NFY = 0x264a
KICK_REQ, KICK_RSP = 0x253f, 0x2540
KICK_LIST_REQ, KICK_LIST_RSP, KICK_NFY = 0x2541, 0x2542, 0x264b
KICK_RESPONSES = {KICK_REQ: KICK_RSP, KICK_LIST_REQ: KICK_LIST_RSP}
MAX_KICK_MEMBERS = 20
SIMPLE_REQ, SIMPLE_RSP = 0x2544, 0x2545
UPGRADE_REQ, UPGRADE_RSP = 0x2564, 0x2565
DONATE_REQ, DONATE_RSP = 0x2567, 0x2568
DAY_DONATE_REQ, DAY_DONATE_RSP = 0x2683, 0x2684
MEMBER_REQ, MEMBER_RSP = 0x2546, 0x2547
JOIN_LIST_REQ, JOIN_LIST_RSP = 0x2549, 0x254a
SALARY_REQ, SALARY_RSP = 0x254b, 0x254c
REVIEW_REQ, REVIEW_RSP = 0x254d, 0x254e
SET_DUTY_REQ, SET_DUTY_RSP, DUTY_CHANGED = 0x2551, 0x2552, 0x264c
SET_LOGO_REQ, SET_LOGO_RSP = 0x2555, 0x2556
BADGE_DISPLAY_REQ, BADGE_DISPLAY_RSP, BADGE_DISPLAY_NFY = range(0x267c, 0x267f)
DISPLAY_UNION, DISPLAY_FAMILY = range(2)
SET_LOGO_DUTIES = frozenset((1, 2, 12))
SET_LOGO_AUTH = 1 << 9
SET_LOGO_ACTION = 'family_badge'
TRANSFER_LEADER_REQ, TRANSFER_LEADER_RSP = 0x2562, 0x2563
DUTY_MEMBER = 10
# FamilyAuthTable rows 0–13 in the installed client resource.
DUTY_NAMES = ('', '帮主', '副帮主', '长老', '香主', '坛主', '骨干', '精英', '豪杰', '好汉', '帮众', '临时帮众', '军师', '佳人')
DUTY_LIMITS = {2: 3, 3: 7, 12: 1, 13: 1}
ASSIGNABLE_DUTIES = frozenset((*DUTY_LIMITS, DUTY_MEMBER))
# Original FamilyCanSetDuty / FamilyCanSetJingying / FamilyCanSetShouling.
LEADER_MANAGEMENT_AUTH = (1 << 3) | (1 << 6) | (1 << 20)
INVITE_AUTH = 1 << 0
INVITE_DUTIES = frozenset((1, 2, 3, 4, 5, 6, 7, 8, 9, 12))
KICK_AUTH = 1 << 2
KICK_DUTIES = frozenset((1, 2, 3, 12))
# FamilyAuthTable.bTreasury / TIPS_FAMILY_AUTH_13.
TREASURY_AUTH = 1 << 13
TREASURY_DUTIES = frozenset((1, 2, 12))
FUZZY_REQ, FUZZY_RSP = 0x26dd, 0x26de
INFO_NFY = 0x25e5
SET_ONE_ELITE_REQ, SET_ONE_ELITE_RSP = 0x2593, 0x2594
ELITES_REQ, ELITES_RSP = 0x2595, 0x2596
SET_ELITES_REQ, SET_ELITES_RSP, ELITE_NFY = 0x2597, 0x2598, 0x2599
DEL_ELITES_REQ, DEL_ELITES_RSP = 0x269c, 0x269d
ELITE_ACTIONS = {SET_ONE_ELITE_REQ: SET_ONE_ELITE_RSP, SET_ELITES_REQ: SET_ELITES_RSP, DEL_ELITES_REQ: DEL_ELITES_RSP}
MAX_ELITES = 80
CHANCELLOR_REQ, CHANCELLOR_RSP = 0x259a, 0x259b
SET_CHANCELLORS_REQ, SET_CHANCELLORS_RSP, CHANCELLOR_NFY = 0x259c, 0x259d, 0x259e
MAX_CHANCELLORS = 4
QUEST_INFO_REQ, QUEST_INFO_RSP = 0x25d1, 0x25d2
BUILD_REQ, BUILD_RSP = 0x259f, 0x25a0
BUILD_INFO_REQ, BUILD_INFO_RSP = 0x25a1, 0x25a2
BUILD_STOP_REQ, BUILD_STOP_RSP = 0x25a3, 0x25a4
QUEST_CANCEL_REQ, QUEST_CANCEL_RSP = 0x25c5, 0x25c6
QUEST_ACCEPT_REQ, QUEST_ACCEPT_RSP = 0x25c7, 0x25c8
QUEST_COMMIT_REQ, QUEST_COMMIT_RSP = 0x25c9, 0x25ca
XIULUOCHENG_SET_REQ, XIULUOCHENG_SET_RSP, XIULUOCHENG_STATE = 0x261f, 0x2620, 0x2621
XIULUOCHENG_REQ, XIULUOCHENG_RSP = 0x2622, 0x2623
FINISH_PLAY_NFY = 0x262a
FREE_WAR_REQ, FREE_WAR_RSP = free_war.INFO_REQ, free_war.INFO_RSP
FRIEND_REQ, FRIEND_RSP = friendship.INFO_REQ, friendship.INFO_RSP
ACTIVITY_REQ, ACTIVITY_SYNC = 0x2671, 0x2672
ACTIVITY_START_REQ, ACTIVITY_START_RSP = 0x2673, 0x2674
ACTIVITY_ENTER_REQ, ACTIVITY_ENTER_RSP = 0x2675, 0x2676
SELF_CONT_REQ, SELF_CONT_RSP = 0x26b2, 0x26b3
SELF_CONT_NFY = 0x26b4
ENTER_HOME_REQ, ENTER_HOME_RSP = 0x2694, 0x2695
HEALTH_REQ, HEALTH_RSP = 0x269a, 0x269b
DKP_CURRENT_REQ, DKP_CURRENT_RSP = 0x269e, 0x269f
DKP_MEMBERS_REQ, DKP_MEMBERS_RSP = 0x26a0, 0x26a1
DKP_RECORD_REQ, DKP_RECORD_RSP = 0x26a8, 0x26a9
DKP_ADJUST_REQ, DKP_ADJUST_RSP = 0x26aa, 0x26ab
DKP_TEAM_REQ, DKP_TEAM_RSP = 0x26ac, 0x26ad
DKP_RULES_REQ, DKP_RULES_RSP = 0x26a2, 0x26a3
DKP_RULE_LOG_REQ, DKP_RULE_LOG_RSP = 0x26a4, 0x26a5
DKP_RULE_COUNT_REQ, DKP_RULE_COUNT_RSP = 0x26a6, 0x26a7
DKP_RULE_SET_REQ, DKP_RULE_SET_RSP = 0x26ae, 0x26af
UNION_DKP_RULES_REQ, UNION_DKP_RULES_RSP, UNION_DKP_RULE_LOG_REQ, UNION_DKP_RULE_LOG_RSP, UNION_DKP_RULE_SET_REQ, UNION_DKP_RULE_SET_RSP = range(0x5e1d, 0x5e23)
UNION_DKP_RULE_REQUESTS = frozenset((UNION_DKP_RULES_REQ, UNION_DKP_RULE_LOG_REQ, UNION_DKP_RULE_SET_REQ))
DKP_RULE_REQUESTS = frozenset((DKP_RULES_REQ, DKP_RULE_LOG_REQ, DKP_RULE_COUNT_REQ, DKP_RULE_SET_REQ)) | UNION_DKP_RULE_REQUESTS
DKP_CHANGES = {DKP_ADJUST_REQ: DKP_ADJUST_RSP, DKP_TEAM_REQ: DKP_TEAM_RSP}
DKP_REQUESTS = frozenset((DKP_CURRENT_REQ, DKP_MEMBERS_REQ, DKP_RECORD_REQ, *DKP_CHANGES, *DKP_RULE_REQUESTS))
FOLLOWUP_REQUEST_IDS = frozenset((ELITES_REQ, CHANCELLOR_REQ, XIULUOCHENG_REQ, FREE_WAR_REQ, FRIEND_REQ, ACTIVITY_REQ, SELF_CONT_REQ))
COMMISSION_ACTIONS = {BUILD_REQ: 'start', BUILD_STOP_REQ: 'pause', QUEST_ACCEPT_REQ: 'accept',
                      QUEST_CANCEL_REQ: 'cancel', QUEST_COMMIT_REQ: 'commit'}
REQUEST_IDS = frozenset((LIST_REQ, SEARCH_REQ, CREATE_REQ, JOIN_REQ, LEAVE_REQ, SIMPLE_REQ, MEMBER_REQ, FUZZY_REQ,
                         JOIN_LIST_REQ, REVIEW_REQ, ENTER_HOME_REQ, UPGRADE_REQ, DONATE_REQ, DAY_DONATE_REQ,
                         SALARY_REQ, HEALTH_REQ, QUEST_INFO_REQ, BUILD_INFO_REQ,
                         ACTIVITY_START_REQ, ACTIVITY_ENTER_REQ, XIULUOCHENG_SET_REQ, RENAME_REQ, USED_NAMES_REQ, EVENT_LIST_REQ,
                         SET_CHANCELLORS_REQ, SET_DUTY_REQ, TRANSFER_LEADER_REQ, SET_LOGO_REQ,
                         BADGE_DISPLAY_REQ, family_tech.INFO_REQ)) | FOLLOWUP_REQUEST_IDS | frozenset(COMMISSION_ACTIONS) | frozenset(ELITE_ACTIONS) | DKP_REQUESTS | LEAGUE_REQUESTS | KICK_RESPONSES.keys() | INVITE_RESPONSES.keys() | free_war.ACTIONS.keys() | free_war_report.REQUESTS | friendship.MUTATIONS.keys() | free_war_aid.MUTATIONS.keys() | family_union.REQUESTS | family_union_war.REQUESTS | family_manor.REQUESTS | family_tech.ACTIONS.keys() | family_tour.REQUESTS
LOCAL_REJECT = -120008


def valid_badge_word(word):
    return 1 <= len(word) <= 2 and all('\u3400' <= char <= '\u9fff' for char in word)


def _string(reader, capacity):
    length = reader.number('I')
    if not 1 <= length <= capacity:
        raise ValueError('帮派请求字符串超出原生容量')
    value = reader.take(length)
    if value[-1:] != b'\0' or b'\0' in value[:-1]:
        raise ValueError('帮派请求字符串结束符错误')
    return value[:-1]


def decode_request(mid, inner, actor):
    body = request_body(mid, inner)
    if struct.unpack_from('>Q', inner, 16)[0] != actor:
        raise ValueError('帮派请求角色不符')
    reader = Reader(body)
    if mid == LIST_REQ:
        result = dict(page=reader.number('i'), count=reader.number('i'), kind=reader.number('i'))
    elif mid == SEARCH_REQ:
        result = dict(family=reader.number('Q'), name=_string(reader, 32), kind=reader.number('B'))
    elif mid == FUZZY_REQ:
        result = dict(name=_string(reader, 32), kind=reader.number('B'))
    elif mid == CREATE_REQ:
        result = dict(npc=reader.number('Q'), name=_string(reader, 32), logo=reader.number('i'), word=_string(reader, 7))
    elif mid == SET_LOGO_REQ:
        result = dict(logo=reader.number('i'), word=_string(reader, 7))
    elif mid == BADGE_DISPLAY_REQ:
        choice = reader.number('i')
        if choice not in (DISPLAY_UNION, DISPLAY_FAMILY):
            raise ValueError('无效帮派徽章展示选项')
        result = dict(choice=choice)
    elif mid == JOIN_REQ:
        result = dict(family=reader.number('Q'), reason=_string(reader, 64))
    elif mid == RENAME_REQ:
        result = dict(name=_string(reader, 32))
    elif mid == USED_NAMES_REQ:
        count = reader.number('i')
        if not 0 <= count <= USED_NAMES_LIMIT:
            raise ValueError('帮派曾用名查询超过原生容量')
        result = dict(families=tuple(reader.number('Q') for _ in range(count)))
    elif mid == EVENT_LIST_REQ:
        category, index, version, count = (reader.number('B'), reader.number('i'), reader.number('i'), reader.number('i'))
        cursor = version * EVENT_RING_SIZE + index
        if (category not in (0, 1, 2) or not 0 <= index <= EVENT_RING_SIZE or version < 0
                or cursor > 2**31 - 1 or not 1 <= count <= EVENT_LIST_LIMIT):
            raise ValueError('无效帮派事件分页请求')
        result = dict(category=category, cursor=cursor, count=count)
    elif mid == INVITE_REQ:
        mode = reader.number('i')
        if mode == 1:
            target = reader.number('Q')
        elif mode == 2:
            target = _string(reader, 32).decode('utf-8')
        else:
            raise ValueError('无效帮派邀请方式')
        result = dict(target=target)
    elif mid == ANSWER_INVITE_REQ:
        agree, inviter, family = reader.number('B'), reader.number('Q'), reader.number('Q')
        if agree not in (0, 1) or not inviter or not family:
            raise ValueError('无效帮派邀请应答')
        result = dict(agree=bool(agree), inviter=inviter, guild=family)
    elif mid == friendship.ADD_REQ:
        result = dict(name=_string(reader, 32))
        if not result['name']:
            raise ValueError('请输入目标帮派名称')
    elif mid in (friendship.ANSWER_REQ, friendship.REMOVE_REQ, free_war_aid.REQUEST, free_war_aid.ANSWER):
        result = dict(target=reader.number('Q'))
        if not result['target']:
            raise ValueError('请选择目标帮派')
        if mid in (friendship.ANSWER_REQ, free_war_aid.ANSWER):
            agree = reader.number('B')
            if agree not in (0, 1):
                raise ValueError('无效的帮派应答')
            result['agree'] = bool(agree)
    elif mid in free_war.ACTIONS:
        target = reader.number('Q')
        count = reader.number('B') if mid == free_war.DECLARE_REQ else 0
        if count > free_war.MAP_LIMIT:
            raise ValueError('帮派宣战最多指定三个地图')
        slots = tuple(reader.number('i') for _ in range(free_war.MAP_LIMIT)) if mid == free_war.DECLARE_REQ else ()
        maps = slots[:count]
        if not target or any(map_id <= 0 for map_id in maps) or len(set(maps)) != len(maps):
            raise ValueError('无效帮派宣战目标或地图')
        result = dict(target=target, maps=maps)
    elif mid == family_union_war.AUTO_REQ:
        enabled = reader.number('B')
        if enabled not in (0, 1):
            raise ValueError('无效的联盟自动协战状态')
        result = dict(enabled=bool(enabled))
    elif mid == family_union_war.ANSWER_REQ:
        war_id, enter, target = (reader.number(fmt) for fmt in ('Q', 'B', 'Q'))
        if not war_id or enter not in (0, 1) or not target:
            raise ValueError('无效的联盟协战应答')
        result = dict(war_id=war_id, enter=bool(enter), target=target)
    elif mid == family_union.CREATE_REQ:
        result = dict(name=_string(reader, 32), word=_string(reader, 7))
    elif mid == family_union.CREATE_ANSWER:
        session, agree = reader.number('Q'), reader.number('B')
        if not session or agree not in (0, 1):
            raise ValueError('无效帮派联盟创建确认')
        result = dict(session=session, agree=bool(agree))
    elif mid in (family_union.INVITE_REQ, family_union.KICK_REQ):
        target, name = reader.number('Q'), _string(reader, 32)
        reader.take(16)  # 帮主编号、等级、徽标
        _string(reader, 7)
        reader.take(40)  # 赛区、经验、资金、玉石、行动力、人数、曾用名时间
        names = reader.number('i')
        if not name or not 0 <= names <= 2:
            raise ValueError('无效帮派联盟目标或曾用名数量')
        for _ in range(names+1):
            _string(reader, 32)
        reader.take(5)  # 赛区类型和季后赛标记
        result = dict(target=target, name=name)
    elif mid in (family_union.APPLY_REQ, family_union.APPLY_ANSWER, family_union.INVITE_ANSWER):
        target = reader.number('Q')
        if not target:
            raise ValueError('无效帮派联盟目标编号')
        result = dict(target=target)
        if mid != family_union.APPLY_REQ:
            agree = reader.number('B')
            if agree not in (0, 1):
                raise ValueError('无效帮派联盟应答')
            result['agree'] = bool(agree)
    elif mid in (family_union.DUTY_REQ, family_union.GRANT_ELITES_REQ, family_union.REMOVE_ELITES_REQ,
                 *family_union.DKP_ADMIN_ACTIONS):
        duty = reader.number('B') if mid == family_union.DUTY_REQ else None
        count = reader.number('i')
        if mid in family_union.DKP_ADMIN_ACTIONS:
            limit = family_union.MAX_DKP_ADMINS
            if not count:
                raise ValueError('请选择要任免的联盟DKP管理员。')
        else:
            limit = family_union.MAX_ACTORS if duty is not None else family_union.MAX_ELITES
        if not 0 <= count <= limit:
            raise ValueError('无效帮派联盟职务或精英人数')
        actors = [reader.number('Q') for _ in range(count)]
        if not all(actors) or len(set(actors)) != len(actors):
            raise ValueError('帮派联盟成员编号无效或重复')
        result = dict(actors=actors)
        if duty is not None:
            if duty not in (family_union.ELDER, family_union.SPECIAL, family_union.NO_DUTY):
                raise ValueError('该帮派联盟职务不可任免')
            result['duty'] = duty
    elif mid == family_union.AUTH_REQ:
        duty, mask = reader.number('B'), reader.number('I')
        if duty not in (family_union.VICE, family_union.ELDER, family_union.SPECIAL):
            raise ValueError('请指定要修改权限的联盟职务')
        result = dict(duty=duty, mask=mask)
    elif mid in (family_union.TRANSFER_REQ, family_union.ACTORS_REQ, family_union.ELITE_CANDIDATES_REQ,
                 family_union.DKP_ADMINS_REQ):
        target = reader.number('Q')
        if not target:
            raise ValueError('无效帮派联盟编号或移交对象')
        result = dict(target=target)
    elif mid == family_union.ELITES_REQ:
        reader.number('i')
        result = {}
    elif mid == family_union.LIST_REQ:
        kind, page, size = reader.number('B'), reader.number('i'), reader.number('i')
        if kind not in (0, 1) or page < 0 or not 1 <= size <= family_union.PAGE_LIMIT:
            raise ValueError('无效帮派联盟查询页码或页容量')
        result = dict(kind=kind, page=max(page, 1), size=size)
    elif mid in (family_union.SEARCH_REQ, family_union.RENAME_REQ, family_union.CHECK_NAME_REQ):
        result = dict(name=_string(reader, 32))
    elif mid in (family_union.SET_BADGE_REQ, family_union.CHECK_BADGE_REQ):
        result = dict(word=_string(reader, 7))
    elif mid == family_union.PAYUP_REQ:
        amount = reader.number('i')
        if amount <= 0:
            raise ValueError('请填写正数的联盟上缴金额')
        result = dict(amount=amount)
    elif mid in (family_manor.LIST_REQ, family_manor.QUEST_REQ):
        reader.number('i')  # 原保留字段
        result = {}
    elif mid == family_manor.REPAIR_REQ:
        if reader.number('Q') != actor:
            raise ValueError('只能维修当前角色所属帮派的总舵。')
        result = {}
    elif mid == family_manor.RENAME_REQ:
        result = dict(name=_string(reader, 32))
    elif mid == family_tech.INFO_REQ:
        result = dict(guild=reader.number('Q'))
    elif mid == family_tour.LIST_REQ:
        result = dict(alliance=reader.number('B'))
    elif mid in (family_tour.OPEN_REQ, family_tour.PRICE_REQ):
        price, kind = reader.number('i'), reader.number('B')
        if not family_tour.valid_price(kind, price):
            raise ValueError('无效帮派游学报价。')
        result = dict(price=price, kind=kind)
    elif mid in (family_tour.STOP_REQ, family_tour.BLACK_LIST_REQ):
        result = dict(reserved=reader.number('i'))
    elif mid == family_tour.JOIN_REQ:
        result = dict(targets=(reader.number('Q'),))
    elif mid in (family_tour.UPDATE_REQ, family_tour.SET_BLACK_LIST_REQ):
        count = reader.number('i')
        limit = family_tour.VISIT_LIMIT if mid == family_tour.UPDATE_REQ else free_war.rules()[0]['iTourBlackListMaxCount']
        if not 0 <= count <= limit:
            raise ValueError('帮派游学名单超过上限。')
        targets = tuple(reader.number('Q') for _ in range(count))
        if 0 in targets or len(set(targets)) != count:
            raise ValueError('无效帮派游学名单。')
        result = dict(targets=targets)
    elif mid == family_tech.AUTO_REQ:
        flag = reader.number('B')
        if flag not in (0, 1):
            raise ValueError('无效帮派科技自动研究模式。')
        result = dict(flag=flag)
    elif mid in family_tech.ACTIONS:
        tech = reader.number('i')
        flag = reader.number('B') if mid == family_tech.STOP_REQ else 0
        if tech not in family_tech.tech_ids() or flag not in (0, 1):
            raise ValueError('无效帮派科技编号或暂停标记。')
        result = dict(tech=tech, flag=flag)
    elif mid == manor_bids.BID_REQ:
        result = dict(kind=reader.number('B'), site=reader.number('B'), price=reader.number('q') * manor_bids.PRICE_UNIT,
                      group=reader.number('i'))
    elif mid == manor_bids.TOP_REQ:
        result = dict(site=reader.number('B'), kind=reader.number('B'), defend=reader.number('B'))
        if result['defend'] not in (0, 1):
            raise ValueError('无效竞标方。')
    elif mid in manor_quest.ACTIONS:
        result = dict(slot=reader.number('i'))
        if mid == manor_quest.SUBMIT_REQ:
            result['quest'] = reader.number('i')
    elif mid in (family_manor.INFO_REQ, family_manor.BUILDINGS_REQ, manor_production.STATUS_REQ,
                 family_manor.HISTORY_REQ, family_manor.RECORD_REQ):
        site = reader.number('B')
        if (site or mid in (family_manor.HISTORY_REQ, family_manor.RECORD_REQ)) and site not in family_manor.sites():
            raise ValueError('无效帮派联盟领地编号')
        result = dict(site=site)
    elif mid == manor_production.START_REQ:
        result = dict(slot=reader.number('i'), item=reader.number('i'), count=reader.number('i'))
    elif mid == manor_guards.HIRE_REQ:
        site, level, count = (reader.number(fmt) for fmt in 'BBi')
        if site not in family_manor.sites() or not 1 <= level <= 10 or not 1 <= count <= 3:
            raise ValueError('无效领地、建筑等级或雇佣条数。')
        orders = tuple((reader.number('B'), reader.number('i')) for _ in range(count))
        manor_guards.validate_orders(orders)
        result = dict(site=site, level=level, orders=orders)
    elif mid == manor_production.CANCEL_REQ:
        result = dict(slot=reader.number('i'))
    elif mid == manor_production.STOCK_REQ:
        reader.number('i')  # 原保留字段
        result = {}
    elif mid == manor_production.GIVE_REQ:
        result = dict(recipient=reader.number('Q'), item=reader.number('i'), count=reader.number('i'),
                      reason=_string(reader, 60))
    elif mid == manor_build.BUY_REQ:
        resource = reader.number('B')
        if resource not in (0, 1):
            raise ValueError('无效领地资源类型。')
        result = dict(resource=resource)
    elif mid in manor_build.ACTIONS:
        result = dict(slot=reader.number('i'))
        if mid == manor_build.BUILD_REQ:
            result['kind'] = reader.number('B')
        elif mid == manor_build.STOP_REQ:
            result['flag'] = reader.number('B')
            if result['flag'] not in (0, 1):
                raise ValueError('无效领地施工标记。')
    elif mid == family_union.EVENT_REQ:
        category, index, version, count = (reader.number('B'), reader.number('i'), reader.number('i'), reader.number('i'))
        limit = family_union.EVENT_RING_SIZE
        cursor = version*limit + index
        if (category not in (family_union.EVENT_GENERAL, family_union.EVENT_GIFTS) or not 0 <= index <= limit
                or version < 0 or cursor > 2**31-1 or not 1 <= count <= limit):
            raise ValueError('无效帮派联盟事件分页请求')
        result = dict(category=category, cursor=cursor, count=count)
    elif mid in family_union.DISTRIBUTIONS:
        count = reader.number('B')
        if not 1 <= count <= family_union.MAX_DISTRIBUTION_ROWS:
            raise ValueError('无效联盟金库分配帮派数量')
        guilds = tuple(reader.number('Q') for _ in range(count))
        amounts = tuple(reader.number('i') for _ in range(count))
        if not all(guilds) or len(set(guilds)) != count or min(amounts) < 0 or not any(amounts):
            raise ValueError('请填写有效的联盟金库分配帮派及金额')
        result = dict(shares=dict(zip(guilds, amounts)))
    elif mid in (family_union.QUERY_REQ, family_union.EXIT_REQ, family_union.BUY_POWER_REQ):
        if reader.number('B') != 0:
            raise ValueError('无效帮派联盟请求标记')
        result = {}
    elif mid in (LEAVE_REQ, JOIN_LIST_REQ, UPGRADE_REQ, DAY_DONATE_REQ, SALARY_REQ):
        result = dict(reserved=reader.number('i'))
    elif mid == DONATE_REQ:
        result = dict(amount=reader.number('Q'))
    elif mid == REVIEW_REQ:
        agree, count = reader.number('B'), reader.number('i')
        if agree not in (0, 1) or not 1 <= count <= 32:
            raise ValueError('无效帮派审核标记或申请数量')
        applicants = [reader.number('Q') for _ in range(count)]
        if 0 in applicants or len(set(applicants)) != count:
            raise ValueError('无效或重复的入帮申请角色')
        result = dict(agree=bool(agree), applicants=applicants)
    elif mid in (ELITES_REQ, CHANCELLOR_REQ, BUILD_INFO_REQ):
        result = dict(family=reader.number('Q'))
    elif mid == TRANSFER_LEADER_REQ:
        result = dict(target=reader.number('Q'))
    elif mid in KICK_RESPONSES:
        count = 1 if mid == KICK_REQ else reader.number('i')
        if not 1 <= count <= MAX_KICK_MEMBERS:
            raise ValueError('无效帮派逐出人数')
        members = [reader.number('Q') for _ in range(count)]
        if 0 in members or len(set(members)) != count:
            raise ValueError('无效或重复的帮派逐出角色')
        result = dict(members=members)
    elif mid in (DKP_CURRENT_REQ, DKP_RECORD_REQ):
        result = dict(actor=reader.number('Q'))
    elif mid in (DKP_RULES_REQ, DKP_RULE_LOG_REQ, UNION_DKP_RULES_REQ, UNION_DKP_RULE_LOG_REQ):
        result = dict(guild=reader.number('Q'))
    elif mid == DKP_RULE_COUNT_REQ:
        reader.number('B')
        result = {}
    elif mid in (DKP_RULE_SET_REQ, UNION_DKP_RULE_SET_REQ):
        if reader.number('Q') != actor:
            raise ValueError('DKP规则经办角色不符。')
        guild = reader.number('Q')
        reason = _string(reader, 31)
        count = reader.number('i')
        if not 1 <= count <= 16:
            raise ValueError('无效的DKP规则数量。')
        changes = {}
        for _ in range(count):
            kind, score = reader.number('i'), reader.number('q')
            arg = reader.number('q' if kind == family_dkp.MONEY else 'i') if 0 <= kind <= 5 else None
            rule = next((index for index, (configured, _, _, value) in family_dkp.RULES.items()
                         if kind == configured and arg == value), None)
            if rule is None or rule in changes or not 0 <= score <= 100:
                raise ValueError('无效或重复的DKP规则。')
            changes[rule] = score
        result = dict(guild=guild, reason=reason, changes=changes)
    elif mid == DKP_MEMBERS_REQ:
        play, guild = reader.number('B'), reader.number('Q')
        if play not in (0, 1):
            raise ValueError('无效帮派DKP类型')
        result = dict(play=play, guild=guild)
    elif mid in DKP_CHANGES:
        play, delta = reader.number('B'), reader.number('q')
        reason = _string(reader, 31)
        if play not in (0, 1) or not 0 < abs(delta) <= family_dkp.MAX_ADJUST:
            raise ValueError('无效帮派DKP调整。')
        result = dict(play=play, delta=delta, reason=reason)
        if mid == DKP_TEAM_REQ:
            team = reader.number('Q')
            if not team:
                raise ValueError('无效帮派DKP调整队伍。')
            result['team'] = team
        else:
            count = reader.number('i')
            if not 1 <= count <= 180:
                raise ValueError('无效帮派DKP调整人数。')
            members = tuple(reader.number('Q') for _ in range(count))
            if 0 in members or len(set(members)) != count:
                raise ValueError('无效或重复的帮派DKP调整对象。')
            result['members'] = members
    elif mid in ELITE_ACTIONS:
        count = 1 if mid == SET_ONE_ELITE_REQ else reader.number('i')
        if not 0 <= count <= MAX_ELITES:
            raise ValueError('无效帮派精英人数')
        members = [reader.number('Q') for _ in range(count)]
        if 0 in members or len(set(members)) != count:
            raise ValueError('无效或重复的帮派精英角色')
        result = dict(members=members)
    elif mid == SET_CHANCELLORS_REQ:
        count = reader.number('i')
        if not 0 <= count <= MAX_CHANCELLORS:
            raise ValueError('无效帮派指挥官人数')
        members = [reader.number('Q') for _ in range(count)]
        if 0 in members or len(set(members)) != count:
            raise ValueError('无效或重复的帮派指挥官角色')
        result = dict(members=members)
    elif mid == SET_DUTY_REQ:
        duty, count = reader.number('B'), reader.number('i')
        if duty not in ASSIGNABLE_DUTIES or not 0 <= count <= 20:
            raise ValueError('无效帮派职务或任免人数')
        members = [reader.number('Q') for _ in range(count)]
        if 0 in members or len(set(members)) != count:
            raise ValueError('无效或重复的帮派任免角色')
        result = dict(duty=duty, members=members)
    elif mid == BUILD_REQ:
        result = dict(kind=reader.number('B'))
    elif mid == BUILD_STOP_REQ:
        result = dict(kind=reader.number('B'), flag=reader.number('B'))
        if result['flag'] not in (0, 1):
            raise ValueError('无效施工标记')
    elif mid == XIULUOCHENG_SET_REQ:
        opened = reader.number('B')
        if opened not in (0, 1):
            raise ValueError('无效非天之境开启标记')
        result = dict(opened=bool(opened))
    elif mid == free_war_report.CURRENT_REQ:
        result = dict(actor=reader.number('Q'))
        if result['actor'] != actor:
            raise ValueError('帮派宣战战事请求角色不符')
    elif mid == free_war_report.HISTORY_REQ:
        result = dict(page=reader.number('i'), size=reader.number('i'))
        if result['page'] < 0 or not 1 <= result['size'] <= free_war_report.MAX_PAGE_SIZE:
            raise ValueError('无效帮派宣战战报分页')
    elif mid in (free_war_report.CURRENT_DETAIL_REQ, free_war_report.HISTORY_DETAIL_REQ):
        result = dict(war=reader.number('Q'))
        if not result['war']:
            raise ValueError('无效帮派宣战场次')
    elif mid == QUEST_CANCEL_REQ:
        result = dict(quest=reader.number('i'))
    elif mid in (QUEST_ACCEPT_REQ, QUEST_COMMIT_REQ):
        result = dict(kind=reader.number('B'), level=reader.number('B'))
        if mid == QUEST_COMMIT_REQ:
            result['count'] = reader.number('i')
            if not 0 <= result['count'] <= 50:
                raise ValueError('无效委任交付次数')
    elif mid in (XIULUOCHENG_REQ, FREE_WAR_REQ, FRIEND_REQ, SELF_CONT_REQ, ENTER_HOME_REQ, HEALTH_REQ):
        result = dict(reserved=reader.number('B'))
    elif mid in LEAGUE_REQUESTS:
        result = {'option': reader.number('B')}
    elif mid in (ACTIVITY_REQ, QUEST_INFO_REQ):
        result = dict(reserved=reader.number('i'))
    elif mid in (ACTIVITY_START_REQ, ACTIVITY_ENTER_REQ):
        result = dict(activity=reader.number('i'))
    elif mid in (SIMPLE_REQ, MEMBER_REQ):
        result = dict(kind=reader.number('i'))
    else:
        raise ValueError('未知帮派请求')
    reader.end()
    return result


def build_empty_list(page, kind):
    return response(LIST_RSP, struct.pack('>iiiii', 0, 0, page, 0, kind))


def build_dkp_current(actor, pve, pvp):
    return response(DKP_CURRENT_RSP, struct.pack('>Qqq', actor, pve, pvp))


def build_dkp_members(play, guild, members):
    body = struct.pack('>Bi', play, len(members))
    for actor, ((earned, week, month), (spent, spent_week, spent_month)) in sorted(members.items()):
        body += struct.pack('>QQ7q', actor, guild, earned-spent, week, month, earned, spent_week, spent_month, spent)
    return response(DKP_MEMBERS_RSP, body)


def build_dkp_record(actor, guild, records, totals):
    recent = sorted(records[0] + records[1], reverse=True)[:100]
    body = struct.pack('>QQi', actor, guild, len(recent))
    for at, kind, points, *details in recent:
        body += struct.pack('>iiq', at, kind, points)
        if kind in family_dkp.ADJUST_KINDS:
            operator, reason = details
            body += struct.pack('>Q', operator) + cs(reason.encode('utf-8'))
        elif details:
            body += struct.pack('>q' if kind == family_dkp.MONEY else '>i', details[0])
    for (earned, week, month), (spent, spent_week, spent_month) in totals:
        body += struct.pack('>5q', earned-spent, week, spent_week, month, spent_month)
    return response(DKP_RECORD_RSP, body)


def build_dkp_adjust_result(mid, actor, error=0):
    return response(DKP_CHANGES[mid], struct.pack('>Qi', actor, error))


def build_dkp_rules(family, *, union=False):
    body = bytearray(struct.pack('>Qi', family['id'] if family else 0, len(family_dkp.RULES) if family else 0))
    if family:
        for index, (kind, play, _, arg) in family_dkp.RULES.items():
            body.extend(struct.pack('>iBq', kind, play, family_dkp.rule_score(family, index)))
            if arg is not None:
                body.extend(struct.pack('>q' if kind == family_dkp.MONEY else '>i', arg))
    return response(UNION_DKP_RULES_RSP if union else DKP_RULES_RSP, body)


def build_dkp_rule_log(family, *, union=False):
    rows = [(at, actor, reason, index, old, new)
            for at, actor, reason, entries in (family.get(family_dkp.RULE_LOG, ()) if family else ())
            for index, old, new in entries][-50:]
    body = bytearray(struct.pack('>Qi', family['id'] if family else 0, len(rows)))
    for at, actor, reason, index, old, new in reversed(rows):
        kind, _, _, arg = family_dkp.RULES[index]
        body.extend(struct.pack('>iQi', at, actor, kind))
        if arg is not None:
            body.extend(struct.pack('>2q' if kind == family_dkp.MONEY else '>2i', arg, arg))
        body.extend(struct.pack('>qq', old, new) + cs(reason.encode('utf-8')))
    return response(UNION_DKP_RULE_LOG_RSP if union else DKP_RULE_LOG_RSP, body)


def build_empty_fuzzy(kind):
    return response(FUZZY_RSP, struct.pack('>iiB', 0, 0, kind))


def build_missing_search(kind):
    # 39cd2b0 的五个空 CString 均必须保留长度1及结尾NUL；其余为原结构的零值标量。
    info = bytes(8) + cs(b'') + bytes(24) + cs(b'') + bytes(4) + cs(b'') + bytes(2) + cs(b'') + bytes(17) + cs(b'') + bytes(89)
    return response(SEARCH_RSP, struct.pack('>i', LOCAL_REJECT) + info + bytes((kind,)))


def build_no_family(mid):
    # 2545/2547 的错误字段为64位；失败时原decoder仍读取完整嵌套结构。
    error = struct.pack('>q', LOCAL_REJECT)
    if mid == SIMPLE_REQ:
        body = error + bytes(16) + cs(b'') + bytes(62) + cs(b'') + bytes(160) + cs(b'') + bytes(38)
        return response(SIMPLE_RSP, body)
    if mid == MEMBER_REQ:
        return response(MEMBER_RSP, error + bytes(4))
    raise ValueError('未知帮派信息请求')


def build_create_rejected(name):
    return response(CREATE_RSP, struct.pack('>iQ', LOCAL_REJECT, 0) + cs(name))


def build_join_rejected():
    return response(JOIN_RSP, struct.pack('>i', LOCAL_REJECT))


def build_join_list(entries, error=0):
    rows = b''.join(struct.pack('>Qiiiii', row['actor'], row['level'], row['career'], row['created_at'], 0, 0)
                    + cs(row['reason'].encode('utf-8')) for row in entries)
    return response(JOIN_LIST_RSP, struct.pack('>ii', error, len(entries)) + rows + bytes(52))


def build_review_result(error=0):
    return response(REVIEW_RSP, struct.pack('>i', error))


def build_enter_home_result(error=0):
    return response(ENTER_HOME_RSP, struct.pack('>i', error))


def build_activity_state(running, opened, weekly_count):
    mask = (1 << HAIHE_ACTIVITY) if running else 0
    count = int(bool(opened))
    body = struct.pack('>ii', mask, count)
    if count:
        body += struct.pack('>iIIHHHi', HAIHE_ACTIVITY, HAIHE_ACTIVITY, opened, 0, weekly_count, 0, 0)
    return response(ACTIVITY_SYNC, body)


def build_activity_result(mid, activity, error=0):
    return response(mid, struct.pack('>ii', activity, error))


def build_feitian_result(opened, error=0):
    return response(XIULUOCHENG_SET_RSP, struct.pack('>Bi', opened, error))


def build_feitian_state(opened, *, notify=False):
    return response(XIULUOCHENG_STATE if notify else XIULUOCHENG_RSP, struct.pack('>Bi', opened, 0))


def build_feitian_clear():
    return response(FINISH_PLAY_NFY, struct.pack('>i', 1))


def build_upgrade_result(error=0):
    return response(UPGRADE_RSP, struct.pack('>i', error))


def build_salary_result(level, error=0):
    return response(SALARY_RSP, struct.pack('>ii', level, error))


def build_health_data(family, income, projected, current, previous):
    body = bytearray(struct.pack('>Qqi', family, sum(income.values()), len(income)))
    for source, amount in sorted(income.items()):
        body += struct.pack('>iQ', int(source), amount)
    body += struct.pack('>qqq', projected, current, previous)
    return response(HEALTH_RSP, bytes(body))


def build_construction(family, projects, error=0):
    body = bytearray(struct.pack('>iQi', error, family, len(projects)))
    for kind, (level, running, exp, completed) in projects.items():
        body.extend(struct.pack('>BBiBBi', int(kind), level, exp, bool(running), running == 2, completed))
    return response(BUILD_INFO_RSP, bytes(body))


def build_commission_list(order):
    if order is None:
        return response(QUEST_INFO_RSP, bytes(4))
    from family_commission import quests_by_id

    _, kind, level, task, material, accepted_at = order
    if not material:
        return response(QUEST_INFO_RSP, struct.pack('>iBBiiii', 1, int(kind), level, task, accepted_at, 0, 0))
    count = quests_by_id()[task]['iRecycleNum']
    return response(QUEST_INFO_RSP, struct.pack('>iBBiiiIIiII', 1, int(kind), level, task, accepted_at,
                                              1, material, count, 1, material, count))


def build_commission_result(mid, request, *, error=0, awards=(), level=0):
    if mid == BUILD_REQ:
        body = struct.pack('>iB', error, request['kind'])
    elif mid == BUILD_STOP_REQ:
        body = struct.pack('>iBBB', error, request['kind'], level, request['flag'])
    elif mid == QUEST_CANCEL_REQ:
        body = struct.pack('>ii', error, request['quest'])
    elif mid == QUEST_ACCEPT_REQ:
        body = struct.pack('>i', error)
    else:
        body = (struct.pack('>iii', error, 0, len(awards))
                + b''.join(struct.pack('>II', *item) for item in awards) + bytes(5))
    return response(mid + 1, body)


def build_donate_result(amount=0, contribution=0, *, error=0):
    return response(DONATE_RSP, struct.pack('>iiQ', error, contribution, amount))


def build_day_donate(amount):
    return response(DAY_DONATE_RSP, struct.pack('>i', amount // 2))


def build_self_contribution(amount, *, notify=False):
    return response(SELF_CONT_NFY if notify else SELF_CONT_RSP, struct.pack('>i', amount))


def _family_record(family):
    # 39cd2b0：零条曾用名/科技、固定4项入帮条件；五个CString不能省略。
    body = bytearray(169)
    struct.pack_into('>Q', body, 0, family['id'])
    struct.pack_into('>iiiQi', body, 13, family['level'], family['exp'], len(family['members']), family['leader'], family['logo'])
    body[51] = family['alliance']
    struct.pack_into('>i', body, 58, family.get('union_count', 0))
    struct.pack_into('>i', body, 63, family['member_max'])
    struct.pack_into('>qiq', body, 80, family['money'], family['jade'], family['health'])
    for offset, value in ((75, family['name']), (53, family.get('union_name', '')), (46, ''), (37, family['word']), (8, family['name'])):
        body[offset:offset + 5] = cs(value.encode('utf8'))
    return bytes(body)


def _family_member(member):
    # 39c6920：26项固定三周期统计占624B；成员姓名由客户端RID名称缓存提供。
    body = bytearray(723)
    struct.pack_into('>QiBBB', body, 0, member['id'], member['level'], member['school'], 0, member['duty'])
    struct.pack_into('>i', body, 0xf, member.get('contribution', 0))
    struct.pack_into('>q', body, 0x26, member.get('donation', 0))
    struct.pack_into('>3Q', body, 0xaa, *member.get('resource_money', (0, 0, 0)))
    struct.pack_into('>3Q', body, 0xc2, *member.get('resource_jade', (0, 0, 0)))
    body[27] = int(member['online'])
    struct.pack_into('>i', body, 710, member['joined_at'])
    # 解码器将此字段落在成员对象714，供返利贡献排行读取。
    struct.pack_into('>i', body, 718, min(member.get('rebate_points', 0), 2**31 - 1))
    return bytes(body)


def build_create_success(family):
    return response(CREATE_RSP, struct.pack('>iQ', 0, family['id']) + cs(family['name'].encode('utf8')))


def _used_name_record(last, previous, initial):
    return (struct.pack('>ii', last, len(previous)) + b''.join(cs(name.encode('utf8')) for name in previous)
            + cs(initial.encode('utf8')))


def build_rename_result(name='', history=(0, (), ''), *, error=0):
    return response(RENAME_RSP, struct.pack('>i', error) + cs(name.encode('utf8')) + _used_name_record(*history))


def build_used_names(rows):
    body = struct.pack('>i', len(rows))
    return response(USED_NAMES_RSP, body + b''.join(struct.pack('>Q', guild) + _used_name_record(*history)
                                                   for guild, history in rows))


def build_rename_events(category, cursor, rows=(), *, error=0):
    version, index = divmod(cursor + len(rows), EVENT_RING_SIZE)
    body = struct.pack('>iBiii', error, category, index, version, len(rows))
    for row in rows:
        body += struct.pack('>ii', RENAME_EVENT, row['at'])
        body += cs(row['old_name'].encode('utf8')) + cs(row['name'].encode('utf8'))
    return response(EVENT_LIST_RSP, body)


def build_leave_result(family, error=0):
    family_id, name = (0, '') if family is None else (family['id'], family['name'])
    return response(LEAVE_RSP, struct.pack('>iQ', error, family_id) + cs(name.encode('utf8')))


def build_family_list(families, page, kind, *, page_size=14):
    selected = families[(page - 1) * page_size:page * page_size]
    max_page = (len(families) + page_size - 1) // page_size
    body = struct.pack('>iiiii', 0, max_page, page, len(selected), kind)
    return response(LIST_RSP, body + b''.join(_family_record(family) for family in selected))


def build_family_search(family, kind):
    return response(SEARCH_RSP, struct.pack('>i', 0) + _family_record(family) + bytes((kind,)))


def build_family_fuzzy(families, kind):
    body = struct.pack('>ii', 0, len(families))
    return response(FUZZY_RSP, body + b''.join(_family_record(family) for family in families) + bytes((kind,)))


def build_family_members(family):
    body = struct.pack('>Qi', 0, len(family['members']))
    return response(MEMBER_RSP, body + b''.join(_family_member(member) for member in family['members']))


def build_member_join_notice(member):
    return response(MEMBER_JOIN_NFY, _family_member(member))


def build_family_simple(family, *, now=None):
    # 39ce880：此结构不含帮派名称/帮主，名称仅出现在曾用名的初始名称字段。
    body = bytearray(291)
    struct.pack_into('>Qii', body, 0, family['id'], family['level'], family['logo'])
    struct.pack_into('>QQ', body, 30, family['exp'], family['exp'])
    struct.pack_into('>i', body, 50, family.get('last_week_rank', 0))
    struct.pack_into('>i', body, 63, family.get('power', 0))
    struct.pack_into('>q', body, 67, family['money'])
    struct.pack_into('>i', body, 96, family['jade'])
    struct.pack_into('>q', body, 100, family.get('treasury', 0))
    body[121] = family['alliance']
    rows = family.get('tour_rows', ())
    kind, price = family.get('tour', {}).get('offer') or (0, 0)
    struct.pack_into('>i4iiB', body, 136, len(rows), *family.get('tour_totals', (0, 0, 0, 0)), price, kind)
    struct.pack_into('>2i', body, 215, *family.get('manor_purchases', (0, 0)))
    body[223] = family.get('auto_war', True)
    if now is not None:
        struct.pack_into('>Bi', body, 286, *manor_bids.penalty_at(family.get('manor_penalty'), now))
    body[248:253] = cs(family['name'].encode('utf8'))
    body[140:140] = b''.join(family_tour.wire_row(*row) for row in rows)
    auth = family.get('warehouse_auth', ())
    body[116:120] = struct.pack('>i', len(auth)) + b''.join(
        struct.pack('>BBi', page, mode, threshold) for page, (mode, threshold) in enumerate(auth))
    for offset, value in ((83, ''), (16, family['word'])):
        body[offset:offset + 5] = cs(value.encode('utf8'))
    return response(SIMPLE_RSP, bytes(8) + bytes(body))


def build_family_info(family, *, now=None):
    # 39ca6a0：完整初始快照。空可变数组保留固定权限、职务名称、QT及曾用名结构。
    body = bytearray(540)
    struct.pack_into('>Qii', body, 0, family['id'], family['level'], family['logo'])
    struct.pack_into('>QQ', body, 36, family['exp'], family['exp'])
    struct.pack_into('>i', body, 56, family.get('last_week_rank', 0))
    struct.pack_into('>i', body, 68, family.get('power', 0))
    struct.pack_into('>q', body, 72, family['money'])
    struct.pack_into('>i', body, 84, family['created_at'])
    struct.pack_into('>Q', body, 102, family['leader'])
    struct.pack_into('>i', body, 110, len(family['members']))
    manor_duties = frozenset(manor_build.rules()['duties'])
    for duty in (INVITE_DUTIES | KICK_DUTIES | free_war.DUTIES | friendship.DUTIES | family_union.PAYUP_DUTIES
                 | SET_LOGO_DUTIES | manor_duties | manor_production.DUTIES | TREASURY_DUTIES):
        access = INVITE_AUTH if duty in INVITE_DUTIES else 0
        if duty in KICK_DUTIES:
            access |= KICK_AUTH
        if duty in free_war.DUTIES:
            access |= free_war.AUTH
        if duty in friendship.DUTIES:
            access |= friendship.AUTH
        if duty in family_union.PAYUP_DUTIES:
            access |= family_union.PAYUP_AUTH
        if duty in SET_LOGO_DUTIES:
            access |= SET_LOGO_AUTH
        if duty in manor_duties:
            access |= manor_build.BUILD_AUTH | manor_build.BUY_AUTH
        if duty in family_tech.rules()['duties']:
            access |= family_tech.AUTH
        if duty in manor_production.DUTIES:
            access |= manor_production.AUTH
        if duty in TREASURY_DUTIES:
            access |= TREASURY_AUTH
        if duty in family_dkp.ADMIN_DUTIES:
            access |= family_dkp.ADMIN_AUTH
        if duty == 1:
            access |= LEADER_MANAGEMENT_AUTH
        struct.pack_into('>Q', body, 114 + duty * 8, access)
    rows = family.get('tour_rows', ())
    kind, price = family.get('tour', {}).get('offer') or (0, 0)
    struct.pack_into('>i4i', body, 296, len(rows), *family.get('tour_totals', (0, 0, 0, 0)))
    struct.pack_into('>i', body, 316, family['jade'])
    struct.pack_into('>q', body, 320, family.get('treasury', 0))
    body[341] = family['alliance']
    struct.pack_into('>iB', body, 356, price, kind)
    struct.pack_into('>2i', body, 527, *family.get('manor_purchases', (0, 0)))
    if now is not None:
        struct.pack_into('>Bi', body, 535, *manor_bids.penalty_at(family.get('manor_penalty'), now))
    # 从高地址替换，成员插入点之前的可变字符串最后处理。
    for offset in (436, 371, 366, 361):
        value = family['name'] if offset == 436 else ''
        body[offset:offset + 5] = cs(value.encode('utf8'))
    body[300:300] = b''.join(family_tour.wire_row(*row) for row in rows)
    body[226:296] = b''.join(cs(name.encode('utf8')) for name in DUTY_NAMES)
    body[114:114] = b''.join(_family_member(member) for member in family['members'])
    for offset, value in ((93, ''), (31, family['name']), (16, family['word'])):
        body[offset:offset + 5] = cs(value.encode('utf8'))
    return response(INFO_NFY, bytes(body))


def build_elites(members, *, error=0):
    return response(ELITES_RSP, struct.pack(f'>ii{len(members)}Q', error, len(members), *members))


def build_elite_result(request, results=(), *, error=0):
    if request == SET_ELITES_REQ:
        body = struct.pack('>ii', error, len(results))
        body += b''.join(struct.pack('>Qi', actor, status) for actor, status in results)
    else:
        body = struct.pack('>i', results[0][1] if results and request == SET_ONE_ELITE_REQ else error)
    return response(ELITE_ACTIONS[request], body)


def build_elite_notice(family, operator, granted):
    return response(ELITE_NFY, struct.pack('>Q', family) + cs(operator.encode('utf-8')) + bytes((granted,)))


def build_chancellors(members, *, error=0):
    return response(CHANCELLOR_RSP, struct.pack(f'>ii{len(members)}Q', error, len(members), *members))


def build_set_chancellors_result(error=0):
    return response(SET_CHANCELLORS_RSP, struct.pack('>i', error))


def build_chancellor_notice(family, operator, granted):
    return response(CHANCELLOR_NFY, struct.pack('>Q', family) + cs(operator.encode('utf-8')) + bytes((granted,)))


def build_set_duty_result(error=0):
    return response(SET_DUTY_RSP, struct.pack('>i', error))


def build_set_logo_result(error=0):
    return response(SET_LOGO_RSP, struct.pack('>i', error))


def build_badge_display(choice, *, error=0):
    return response(BADGE_DISPLAY_RSP, struct.pack('>ii', error, choice))


def build_badge_display_notice(choice):
    return response(BADGE_DISPLAY_NFY, struct.pack('>i', choice))


def build_transfer_leader_result(error=0):
    return response(TRANSFER_LEADER_RSP, struct.pack('>i', error))


def build_invite_reply(request, error=0):
    return response(INVITE_RESPONSES[request], struct.pack('>i', error))


def build_invite_notice(inviter, inviter_name, family, family_name):
    body = struct.pack('>Q', inviter) + cs(inviter_name.encode('utf-8'))
    return response(INVITE_NFY, body + struct.pack('>Q', family) + cs(family_name.encode('utf-8')))


def build_invite_result(actor, name, accepted):
    return response(INVITE_RESULT_NFY, struct.pack('>iBQ', 0, accepted, actor) + cs(name.encode('utf-8')))


def build_kick_result(request, error=0):
    return response(KICK_RESPONSES[request], struct.pack('>i', error))


def build_kick_notice(family, name, operator, operator_name, target):
    body = struct.pack('>Q', family) + cs(name.encode('utf-8'))
    body += struct.pack('>Q', operator) + cs(operator_name.encode('utf-8'))
    return response(KICK_NFY, body + struct.pack('>Q', target))


def build_duty_change(actor, operator, old, duty):
    return response(DUTY_CHANGED, struct.pack('>Q', actor) + cs(operator.encode('utf-8')) + bytes((old, duty)))


def build_family_followup(mid, family, actor):
    if mid == ELITES_REQ:
        return build_elites(() if family is None else family.get('elites', ()), error=LOCAL_REJECT if family is None else 0)
    if mid == CHANCELLOR_REQ:
        return build_chancellors(() if family is None else family.get('commanders', ()),
                                error=LOCAL_REJECT if family is None else 0)
    if mid == FREE_WAR_REQ:
        # 39debf0：三个u8数组计数，i32宣战锚点，u8宣战次数。
        return response(FREE_WAR_RSP, bytes(8))
    if mid == FRIEND_REQ:
        return friendship.build_info(())
    if mid == ACTIVITY_REQ:
        return build_activity_state(False, 0, 0)
    if mid == QUEST_INFO_REQ:
        # 39dd040：count=0；消费端解除该任务列表的查询等待标记。
        return response(QUEST_INFO_RSP, bytes(4))
    if mid == SELF_CONT_REQ:
        member = next((member for member in family['members'] if member['id'] == actor), None) if family else None
        return build_self_contribution(member.get('contribution', 0) if member else 0)
    raise ValueError('未知帮派后续查询')

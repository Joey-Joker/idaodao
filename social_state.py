"""帮派与盟会身份的统一存档结构。"""
import family_brewing_state as brewing
import family_commission as commission
import family_dkp as dkp
import family_donation as donation
import family_drunk_state as drunk
import family_economy as economy
import family_feitian as feitian_rules
import family_free_war as free_war
import family_free_war_aid as free_war_aid
import family_union
import family_manor
import family_tech
import family_tour
import family_farm
import family_wish as wish
import family_manor_buildings as manor_build
import family_manor_bids as manor_bids
import family_manor_battle as manor_battle
import family_manor_guards as manor_guards
import family_manor_imprints as manor_imprints
import family_manor_production as manor_production
import family_manor_quests as manor_quest
import family_manor_raid as manor_raid
import family_manor_raid_guards as raid_guards
import family_rebate as rebate
import family_resource_donation as resources
import family_union_war
import family_free_war_report as free_war_report
import family_friendship as friendship
import family_gift_depot as gift_depot
import family_haihe as haihe
import family_health as health
import family_league as league
import family_league_rewards as league_rewards
import family_league_shades as league_shades
import family_league_siege as league_siege
import family_warehouse as warehouse
import family_xiaoye as xiaoye
from actor_activity_state import day_start
from family_protocol import SET_LOGO_ACTION
from weekly_calendar_state import week_start


def feitian_initial():
    return dict(last_prosperity=None, open_week=0, opened_at=0)


COMMANDERS_SAVE_VERSION = 156
DUTIES_SAVE_VERSION = 157
LEADERSHIP_TRANSFER_SAVE_VERSION = 159
MEMBER_EXPULSION_SAVE_VERSION = 160
FAMILY_INVITATION_SAVE_VERSION = 161
FAMILY_FREE_WAR_SAVE_VERSION = 162
FREE_WAR_RECOVERY_SAVE_VERSION = 163
FREE_WAR_REPORT_SAVE_VERSION = 164
FREE_WAR_WARD_SAVE_VERSION = 165
FAMILY_FRIENDSHIP_SAVE_VERSION = 166
FREE_WAR_AID_SAVE_VERSION = 167
FAMILY_RENAME_SAVE_VERSION = 170
FAMILY_UNION_SAVE_VERSION = 169
FAMILY_UNION_MEMBERS_SAVE_VERSION = 171
FAMILY_UNION_GOVERNANCE_SAVE_VERSION = 172
FAMILY_UNION_WAR_SAVE_VERSION = 173
FAMILY_UNION_ECONOMY_SAVE_VERSION = 174
FAMILY_BADGE_SAVE_VERSION = 175
BADGE_DISPLAY_SAVE_VERSION = 177
FAMILY_UNION_TREASURY_SAVE_VERSION = 178
FAMILY_UNION_EVENT_SAVE_VERSION = 179


TONGXIN_SAVE_VERSION = 231
JINLAN_SAVE_VERSION = 232
PERSONAL_FRIEND_SAVE_VERSION = 233
FLOWER_SAVE_VERSION = 234


def initial():
    from personal_mail import initial as personal_mail_initial

    return dict(alliance_id=0, alliance_joined_at=0, family_id=0, joined_at=0, owned_family=None, badge_display=0,
                divination=0, applications=[], operations={}, reviews={}, family_funds={},
                family_invitations=dict(pending={}, results={}),
                family_friendship=friendship.initial(), family_friend_results={},
                free_war_aid=free_war_aid.initial(),
                family_union=family_union.initial(), manor_quest=manor_quest.initial(), manor_combat={}, manor_revive_at=0,
                manor_imprint=None,
                family_free_war=free_war.initial(), free_war_revive_at=0, free_war_ward=None,
                free_war_reports={}, free_war_stats=free_war_report.initial_stats(),
                brewing=brewing.initial(), wine_scores={}, drunk_challenge=drunk.initial(), donation=donation.initial(),
                rebate_spending={},
                resource_donation=resources.initial(),
                family_economy=economy.initial(), salary_day=0, salary_contributions={}, health_income={}, salary_jade={},
                commission=commission.initial(), warehouse=warehouse.initial(), gift_depot=gift_depot.initial(),
                haihe=None, haihe_damage={}, haihe_rewards={}, haihe_revive_at=0, feitian=feitian_initial(), feitian_damage={},
                family_elites={}, family_commanders={}, family_duties={}, feitian_sales={}, feitian_revive_at=0,
                xiaoye_prior_open=0, xiaoye_damage={},
                xiaoye_final_claims={}, xiaoye_focus=[], xiaoye_gifts={}, xiaoye_pvp={}, xiaoye_revive_at=0, xiaoye_rewards={},
                item_contributions={}, xiaoye_sales={}, xiaoye_moon={}, xiaoye_dkp={}, family_dkp={}, family_league={},
                league_hits={}, league_revive_at=0, league_towers={}, league_rewards={},
                personal_mail=personal_mail_initial(), crop_mail={}, tongxin=None, jinlan={}, personal_friends={}, flowers={})


def load(progress, *, version):
    if type(progress) is dict:
        from personal_mail import load as load_personal_mail

        progress = dict(progress, personal_mail=load_personal_mail(progress, version))
        if version < TONGXIN_SAVE_VERSION and 'tongxin' in progress:
            raise ValueError('旧版存档包含同心关系')
        progress.setdefault('tongxin', None)
        if version < JINLAN_SAVE_VERSION and 'jinlan' in progress:
            raise ValueError('旧版存档包含金兰关系')
        progress.setdefault('jinlan', {})
        if version < PERSONAL_FRIEND_SAVE_VERSION and 'personal_friends' in progress:
            raise ValueError('旧版存档包含角色好友关系')
        progress.setdefault('personal_friends', {})
        if version < FLOWER_SAVE_VERSION and 'flowers' in progress:
            raise ValueError('旧版存档包含献花记录')
        progress.setdefault('flowers', {})
        operations = progress.get('operations')
        owned = progress.get('owned_family')
        crops = owned.get(family_farm.LEDGER) if type(owned) is dict else None
        if version < family_farm.SAVE_VERSION and (type(owned) is dict and family_farm.LEDGER in owned
                or type(operations) is dict and any(type(row) is dict and row.get('action') in
                    family_farm.ACTIONS.values() for row in operations.values())):
            raise ValueError('旧版存档包含驻地作物状态。')
        if version < family_farm.CARE_SAVE_VERSION:
            if (type(crops) is dict and any(type(crop) is dict and 'care' in crop for crop in crops.values())
                    or type(operations) is dict and any(type(row) is dict and row.get('action') in
                        (family_farm.CARE_ACTION, family_farm.HELP_CARE_ACTION) for row in operations.values())):
                raise ValueError('旧版存档包含驻地作物照料状态。')
        if version < family_farm.HELP_HARVEST_SAVE_VERSION and (
                progress.get(family_farm.MAIL)
                or type(crops) is dict and any(type(crop) is dict and 'helpers' in crop for crop in crops.values())
                or type(operations) is dict and any(type(row) is dict and row.get('action') ==
                    family_farm.HELP_HARVEST_ACTION for row in operations.values())):
            raise ValueError('旧版存档包含驻地协助采集状态。')
        progress.setdefault(family_farm.MAIL, {})
        if version < family_farm.STEAL_SAVE_VERSION and (
                type(crops) is dict and any(type(crop) is dict and 'thieves' in crop for crop in crops.values())
                or type(operations) is dict and any(type(row) is dict and row.get('action') ==
                    family_farm.STEAL_ACTION for row in operations.values())
                or type(progress[family_farm.MAIL]) is dict and any(type(row) is dict and 'stolen' in row
                    for row in progress[family_farm.MAIL].values())):
            raise ValueError('旧版存档包含驻地作物私摘状态。')
        if (version < family_farm.TIMEOUT_MAIL_SAVE_VERSION and type(progress[family_farm.MAIL]) is dict
                and any(type(row) is dict and 'timeout' in row for row in progress[family_farm.MAIL].values())):
            raise ValueError('旧版存档包含驻地作物照料超时邮件。')
        if version < wish.SAVE_VERSION and (
                type(owned) is dict and (wish.GIFT_TOTAL in owned or wish.SAPLING_WEEK in owned)
                or type(crops) is dict and any(type(crop) is dict and 'wish' in crop for crop in crops.values())
                or type(operations) is dict and any(type(row) is dict and row.get('action') in
                    wish.ACTIONS for row in operations.values())):
            raise ValueError('旧版存档包含帮派许愿树状态。')
        if version < family_manor.RENAME_SAVE_VERSION and type(operations) is dict and any(
                type(row) is dict and row.get('action') == family_manor.RENAME_ACTION for row in operations.values()):
            raise ValueError('领地改名回执要求角色存档版本213。')
        if version < family_tech.SAVE_VERSION and (type(owned) is dict and 'tech' in owned
                or type(operations) is dict and any(type(row) is dict and row.get('action') in family_tech.ACTIONS.values()
                                                    for row in operations.values())):
            raise ValueError('帮派科技研究要求角色存档版本214。')
        if version < family_tech.AUTO_SAVE_VERSION and (type(owned) is dict and 'tech_auto' in owned
                or type(operations) is dict and any(type(row) is dict and row.get('action') == 'tech_auto'
                                                    for row in operations.values())):
            raise ValueError('帮派科技自动研究要求角色存档版本215。')
        if version < family_tour.SAVE_VERSION and (type(owned) is dict and 'tour' in owned
                or type(operations) is dict and any(type(row) is dict and row.get('action') in family_tour.RECEIPTS
                                                    for row in operations.values())):
            raise ValueError('帮派游学要求角色存档版本216。')
        if version < rebate.SAVE_VERSION and (rebate.SPENDING in progress or
                type(owned) is dict and rebate.CLAIMS in owned):
            raise ValueError('帮主返利账目要求角色存档版本204。')
        progress.setdefault(rebate.SPENDING, {})
        if version < resources.SAVE_VERSION and ('resource_donation' in progress or
                type(operations) is dict and any(type(row) is dict and row.get('action') == resources.ACTION
                                                 for row in operations.values())):
            raise ValueError('帮派资源上交账目要求角色存档版本205。')
        progress.setdefault('resource_donation', resources.initial())
        dkp_ledgers = progress.get('family_dkp')
        if version < dkp.SAVE_VERSION and type(dkp_ledgers) is dict and any(
                type(ledger) is dict and 'activities' in ledger for ledger in dkp_ledgers.values()):
            raise ValueError('帮派PvP DKP活动账目要求角色存档版本207。')
        if version < dkp.ADJUST_SAVE_VERSION and (
                type(dkp_ledgers) is dict and any(type(row) is dict and 'adjustments' in row for row in dkp_ledgers.values())
                or type(operations) is dict and any(type(row) is dict and row.get('action') == dkp.ADJUST_ACTION
                                                   for row in operations.values())):
            raise ValueError('帮派DKP调整账目要求角色存档版本224。')
        if version < dkp.RULE_SAVE_VERSION and (
                type(owned) is dict and dkp.RULE_LOG in owned
                or type(operations) is dict and any(type(row) is dict and row.get('action') == dkp.RULE_ACTION
                                                   for row in operations.values())
                or type(dkp_ledgers) is dict and any(type(row) is dict and type(row.get('records')) is list
                    and any(type(record) is list and len(record) == 4 for record in row['records'])
                    for row in dkp_ledgers.values())):
            raise ValueError('帮派DKP计分规则要求角色存档版本225。')
        if version < dkp.EVENT_SAVE_VERSION and type(dkp_ledgers) is dict and any(
                type(ledger) is dict and any(type(rows) is list
                    and any(type(row) is list and len(row) > 1 and row[1] == kind for row in rows)
                    for rows, kind in ((ledger.get('records'), dkp.DRUNK), (ledger.get('activities'), dkp.MANOR_CHALLENGE)))
                for ledger in dkp_ledgers.values()):
            raise ValueError('醉侠和地盘挑战DKP要求角色存档版本226。')
        economy_ledger = progress.get('family_economy')
        if (version < manor_raid.MATCH_SAVE_VERSION and type(economy_ledger) is dict
                and 'jade_spent' in economy_ledger):
            raise ValueError('地盘掠夺资源账目要求角色存档版本201。')
        if version < manor_bids.PENALTY_SAVE_VERSION and type(owned) is dict:
            bids = owned.get('manor_bids')
            if 'manor_penalty' in owned or type(bids) is dict and any(
                    type(row) is dict and 'paid' in row for row in bids.values()):
                raise ValueError('领地士气低落和加价账目要求角色存档版本194')
        if version < manor_battle.REPAIR_SAVE_VERSION and type(operations) is dict and any(
                type(row) is dict and row.get('action') == manor_battle.REPAIR_ACTION for row in operations.values()):
            raise ValueError('总舵守备维修要求角色存档版本192')
        if version < manor_battle.SAVE_VERSION and {'manor_combat', 'manor_revive_at'} & progress.keys():
            raise ValueError('帮派领地参战要求角色存档版本187')
        battles = progress.get('manor_combat')
        if version < raid_guards.SAVE_VERSION and type(battles) is dict and any(
                type(row) is dict and row.get('raid') and 'guard_hits' in row for row in battles.values()):
            raise ValueError('掠夺战守将伤害要求角色存档版本210。')
        if version < manor_guards.HIRE_SAVE_VERSION and type(operations) is dict and any(
                type(row) is dict and row.get('action') == manor_guards.HIRE_ACTION for row in operations.values()):
            raise ValueError('领地战守卫雇佣要求角色存档版本209。')
        if version < manor_guards.SAVE_VERSION and type(battles) is dict and any(
                type(row) is dict and 'guard_hits' in row for row in battles.values()):
            raise ValueError('领地战守卫伤害要求角色存档版本208。')
        if version < manor_raid.MATCH_SAVE_VERSION and type(battles) is dict and any(
                type(row) is dict and 'raid' in row for row in battles.values()):
            raise ValueError('地盘掠夺参战记录要求角色存档版本201。')
        if version < manor_raid.REWARD_SAVE_VERSION and type(battles) is dict and any(
                type(row) is dict and {'reward_level', 'rewarded', 'commander_killers'} & row.keys()
                for row in battles.values()):
            raise ValueError('地盘掠夺奖励账目要求角色存档版本202。')
        if version < manor_battle.TIMED_LOSS_VERSION and type(battles) is dict and any(
                type(row) is dict and 'losses' in row for row in battles.values()):
            raise ValueError('领地阵亡时间要求角色存档版本189')
        if version < manor_battle.BOARD_SAVE_VERSION and type(battles) is dict and any(
                type(row) is dict and 'killers' in row for row in battles.values()):
            raise ValueError('领地击败记录要求角色存档版本193')
        if version < manor_battle.COMMAND_LOSS_SAVE_VERSION and type(battles) is dict and any(
                type(row) is dict and 'commander_losses' in row for row in battles.values()):
            raise ValueError('领地指挥官阵亡要求角色存档版本195')
        if version < manor_battle.EARLY_EXIT_SAVE_VERSION and type(battles) is dict and any(
                type(row) is dict and 'early_exits' in row for row in battles.values()):
            raise ValueError('领地提前离场记录要求角色存档版本196')
        if version < manor_battle.ASSIST_SAVE_VERSION and type(battles) is dict and any(
                type(row) is dict and {'contacts', 'assists'} & row.keys() for row in battles.values()):
            raise ValueError('领地助攻记录要求角色存档版本197')
        if version < manor_imprints.SAVE_VERSION and progress.get('manor_imprint') is not None:
            raise ValueError('领地印记要求角色存档版本198')
        if version < manor_raid.SAVE_VERSION and (type(owned) is dict and manor_raid.LEDGER in owned
                or type(operations) is dict and any(type(row) is dict and row.get('action') == manor_raid.ACTION
                                                   for row in operations.values())):
            raise ValueError('领地掠夺竞拍要求角色存档版本199')
        if version < 185 and (type(owned) is dict and 'manor_bids' in owned
                              or type(operations) is dict and any(type(row) is dict and
                                  row.get('action') == manor_bids.BID_ACTION for row in operations.values())):
            raise ValueError('帮派领地竞标要求角色存档版本185')
        if version < 181 and 'manor_quest' in progress:
            raise ValueError('领地委任要求角色存档版本181')
        manor = progress.get('manor_quest')
        if version < 182 and type(manor) is dict and type(manor.get('active')) is dict and 'related' in manor['active']:
            raise ValueError('主建筑委任要求角色存档版本182')
        if 'manor_quest' not in progress:
            progress = dict(progress, manor_quest=manor_quest.initial())
        if version < 180 and (type(owned) is dict and 'manor' in owned
                              or type(operations) is dict and any(type(row) is dict and row.get('action') in
                                  manor_build.ACTIONS.values() for row in operations.values())):
            raise ValueError('帮派领地建设要求角色存档版本180')
        if version < BADGE_DISPLAY_SAVE_VERSION and 'badge_display' in progress:
            raise ValueError('个人徽章展示要求角色存档版本177')
        if version < FAMILY_BADGE_SAVE_VERSION and type(operations) is dict and any(
                type(row) is dict and row.get('action') in (SET_LOGO_ACTION, family_union.BADGE_ACTION)
                for row in operations.values()):
            raise ValueError('帮派徽字修改要求角色存档版本175')
        if version < FAMILY_UNION_WAR_SAVE_VERSION:
            ledger = progress.get('family_free_war')
            wars = ledger.get('records') if type(ledger) is dict else None
            reports = progress.get('free_war_reports')
            if (type(operations) is dict and any(
                    type(row) is dict and row.get('action') == family_union_war.ANSWER_ACTION
                    for row in operations.values())
                    or type(ledger) is dict and 'auto' in ledger
                    or type(wars) is dict and any(type(row) is dict and {'allies', 'union_offer'} & row.keys()
                                                  for row in wars.values())
                    or type(reports) is dict and any(type(row) is dict and 'allies' in row for row in reports.values())):
                raise ValueError('帮派联盟协战要求角色存档版本173')
        union = progress.get('family_union')
        if version < 183 and (type(union) is dict and type(union.get('owned')) is dict
                              and any(type(row) is dict and {'production', 'gift_events'} & row.keys()
                                      for row in union['owned'].values())
                              or type(operations) is dict and any(type(row) is dict and row.get('action') in
                                  manor_production.ACTIONS.values() for row in operations.values())):
            raise ValueError('领地生产要求角色存档版本183')
        if (version < FAMILY_UNION_EVENT_SAVE_VERSION and type(union) is dict and type(union.get('owned')) is dict
                and any(type(row) is dict and 'events' in row for row in union['owned'].values())):
            raise ValueError('帮派联盟事件要求角色存档版本179')
        if version < FAMILY_UNION_TREASURY_SAVE_VERSION and (
                type(operations) is dict and any(type(row) is dict and row.get('action') in family_union.DISTRIBUTIONS.values()
                                                 for row in operations.values())
                or type(union) is dict and type(union.get('owned')) is dict and any(
                    type(row) is dict and not row.keys().isdisjoint(family_union.TREASURY_FIELDS)
                    for row in union['owned'].values())):
            raise ValueError('帮派联盟激励金库要求角色存档版本178')
        if version < FAMILY_UNION_ECONOMY_SAVE_VERSION and (
                type(operations) is dict and any(type(row) is dict and row.get('action') in family_union.ECONOMY.values()
                                                 for row in operations.values())
                or type(union) is dict and type(union.get('owned')) is dict and any(
                    type(row) is dict and {'money', 'power_account'} & row.keys() for row in union['owned'].values())):
            raise ValueError('帮派联盟资金与行动力要求角色存档版本174')
        if version < dkp.UNION_RULE_SAVE_VERSION and (
                type(operations) is dict and any(type(row) is dict and row.get('action') == dkp.UNION_RULE_ACTION
                                                 for row in operations.values())
                or type(union) is dict and type(union.get('owned')) is dict and any(type(row) is dict
                    and {dkp.RULE_LOG, dkp.UNION_RULE_PERIODS} & row.keys() for row in union['owned'].values())):
            raise ValueError('联盟统一DKP计分规则要求角色存档版本230。')
        if version < family_union.DKP_ADMIN_SAVE_VERSION and (
                type(operations) is dict and any(type(row) is dict and row.get('action') in family_union.DKP_ADMIN_ACTIONS.values()
                                                 for row in operations.values())
                or type(union) is dict and (
                    type(union.get('owned')) is dict and any(type(row) is dict and type(row.get('governance')) is dict
                        and 'dkp_admins' in row['governance'] for row in union['owned'].values())
                    or type(union.get('notices')) is dict and any(type(row) is list and row[:1] == [family_union.DKP_ADMIN_NFY]
                                                                for row in union['notices'].values()))):
            raise ValueError('联盟DKP管理员要求角色存档版本229。')
        if version < FAMILY_UNION_GOVERNANCE_SAVE_VERSION and (
                type(operations) is dict and any(type(row) is dict and row.get('action') in family_union.GOVERNANCE.values()
                                                 for row in operations.values())
                or type(union) is dict and (
                    type(union.get('owned')) is dict and any(type(row) is dict and 'governance' in row
                                                            for row in union['owned'].values())
                    or type(union.get('notices')) is dict and any(
                        type(row) is list and row[:1] == [family_union.ELITE_NFY]
                        for row in union['notices'].values()))):
            raise ValueError('帮派联盟职务管理要求角色存档版本172')
        if version < FAMILY_UNION_MEMBERS_SAVE_VERSION and (
                type(operations) is dict and any(type(row) is dict and row.get('action') in family_union.MEMBERSHIP.values()
                                                 for row in operations.values())
                or type(union) is dict and ('notices' in union or type(union.get('owned')) is dict and any(
                    type(row) is dict and {'requests', 'departed'}.intersection(row) for row in union['owned'].values()))):
            raise ValueError('帮派联盟成员操作要求角色存档版本171')
        if version < FAMILY_RENAME_SAVE_VERSION and type(operations) is dict and any(
                type(row) is dict and row.get('action') == 'rename' for row in operations.values()):
            raise ValueError('帮派改名要求角色存档版本170')
        if version < FAMILY_UNION_SAVE_VERSION and (
                'family_union' in progress or type(operations) is dict and any(
                    type(row) is dict and row.get('action') in family_union.MUTATIONS.values()
                    for row in operations.values())):
            raise ValueError('帮派联盟要求角色存档版本169')
        if version < FREE_WAR_AID_SAVE_VERSION and (
                'free_war_aid' in progress or type(operations) is dict and any(
                    type(row) is dict and row.get('action') in free_war_aid.MUTATIONS.values()
                    for row in operations.values())):
            raise ValueError('帮派宣战援助要求角色存档版本167')
        if version < FAMILY_FRIENDSHIP_SAVE_VERSION and (
                {'family_friendship', 'family_friend_results'} & progress.keys()
                or type(operations) is dict and any(type(row) is dict and row.get('action') in friendship.MUTATIONS.values()
                                                     for row in operations.values())):
            raise ValueError('友好帮派要求角色存档版本166')
        if version < FREE_WAR_WARD_SAVE_VERSION and 'free_war_ward' in progress:
            raise ValueError('帮派自由宣战佑护要求角色存档版本165')
        if version < FREE_WAR_REPORT_SAVE_VERSION and {'free_war_reports', 'free_war_stats'} & progress.keys():
            raise ValueError('帮派自由宣战战报要求角色存档版本164')
        if version < FREE_WAR_RECOVERY_SAVE_VERSION and 'free_war_revive_at' in progress:
            raise ValueError('帮派自由宣战复活要求角色存档版本163')
        if version < FAMILY_FREE_WAR_SAVE_VERSION and (
                'family_free_war' in progress or type(operations) is dict and any(
                    type(row) is dict and row.get('action') in ('free_war_declare', 'free_war_finish')
                    for row in operations.values())):
            raise ValueError('帮派自由宣战要求角色存档版本162')
        if version < FAMILY_INVITATION_SAVE_VERSION and (
                'family_invitations' in progress or type(operations) is dict and any(
                    type(receipt) is dict and receipt.get('action') in ('invite', 'answer_invite')
                    for receipt in operations.values())):
            raise ValueError('帮派邀请要求角色存档版本161')
        if version < MEMBER_EXPULSION_SAVE_VERSION and type(operations) is dict and any(
                type(receipt) is dict and receipt.get('action') in ('expel', 'expelled') for receipt in operations.values()):
            raise ValueError('帮派逐出操作要求角色存档版本160')
        if version < LEADERSHIP_TRANSFER_SAVE_VERSION and type(operations) is dict and any(
                type(receipt) is dict and receipt.get('action') == 'transfer' for receipt in operations.values()):
            raise ValueError('帮主移交操作要求角色存档版本159')
        if version < DUTIES_SAVE_VERSION and 'family_duties' in progress:
            raise ValueError('旧版角色存档不能包含帮派职务记录')
        if version < COMMANDERS_SAVE_VERSION and 'family_commanders' in progress:
            raise ValueError('旧版角色存档不能包含帮派指挥官名单')
        if version < league_rewards.SAVE_VERSION and 'league_rewards' in progress:
            raise ValueError('旧版存档不能包含天地风云联赛个人奖励')
        if version < 141 and 'league_towers' in progress:
            raise ValueError('旧版存档不能包含天地风云联赛建筑记录')
        targets = progress.get('league_towers')
        if version < league_shades.SAVE_VERSION and type(targets) is dict and any(
                type(rows) is dict and league_shades.WAVES.keys() & rows.keys() for rows in targets.values()):
            raise ValueError('旧版存档不能包含无双之影战斗记录')
        if version < league_siege.SAVE_VERSION and type(targets) is dict and any(
                type(rows) is dict and league_siege.POINTS & rows.keys() for rows in targets.values()):
            raise ValueError('旧版存档不能包含破城之影战斗记录')
        if version < 138 and {'league_hits', 'league_revive_at'} & progress.keys():
            raise ValueError('旧版存档不能包含天地风云联赛战斗记录')
        hits = progress.get('league_hits')
        if version < league.BYE_SAVE_VERSION and type(hits) is dict and any(
                type(row) is dict and type(row.get('pair')) is list and row['pair'][-1:] == [0]
                for row in hits.values()):
            raise ValueError('天地风云联赛轮空参赛记录要求角色存档版本227。')
        if version < league_rewards.SAVE_VERSION and type(hits) is dict and any(
                type(row) is dict and 'level' in row for row in hits.values()):
            raise ValueError('旧版存档不能包含天地风云联赛参赛等级')
        if version < league.PLAYOFF_SAVE_VERSION and type(hits) is dict and any(
                type(row) is dict and 'playoff' in row for row in hits.values()):
            raise ValueError('旧版存档不能包含天地风云天阶赛战斗记录')
        if version < league.ROUND2_SAVE_VERSION and type(hits) is dict and any(
                type(row) is dict and {'round', 'gongli'} & row.keys() for row in hits.values()):
            raise ValueError('旧版存档不能包含天地风云联赛次轮或参战功力')
        if version < 134 and 'family_league' in progress:
            raise ValueError('旧版角色存档不能包含风云联赛报名')
        if version < 132 and 'family_dkp' in progress:
            raise ValueError('旧版角色存档不能包含帮派活动DKP凭据')
        if version < 130 and 'xiaoye_dkp' in progress:
            raise ValueError('旧版角色存档不能包含枭野DKP凭据')
        if version < 129 and 'xiaoye_moon' in progress:
            raise ValueError('旧版角色存档不能包含枭野月食')
        if version < 127 and 'xiaoye_sales' in progress:
            raise ValueError('旧版角色存档不能包含枭野拍卖结算')
        if version < 126 and 'xiaoye_rewards' in progress:
            raise ValueError('旧版角色存档不能包含枭野个人奖励')
        if version < 121 and {'xiaoye_pvp', 'xiaoye_revive_at'} & progress.keys():
            raise ValueError('旧版角色存档不能包含枭野对战伤害')
        if version < 120 and 'item_contributions' in progress:
            raise ValueError('旧版角色存档不能包含道具帮贡记录')
        if version < 119 and 'xiaoye_gifts' in progress:
            raise ValueError('旧版角色存档不能包含枭野礼盒结算')
        if version < 118 and 'xiaoye_focus' in progress:
            raise ValueError('旧版角色存档不能包含枭野据点标记')
        if version < 115 and 'xiaoye_final_claims' in progress:
            raise ValueError('旧版角色存档不能包含枭野决战归属记录')
        if version < 112 and 'xiaoye_damage' in progress:
            raise ValueError('旧版角色存档不能包含枭野争锋伤害记录')
        if version < 108 and 'xiaoye_prior_open' in progress:
            raise ValueError('旧版角色存档不能包含枭野争锋开启时间')
        if version < 107 and 'feitian_revive_at' in progress:
            raise ValueError('旧版角色存档不能包含非天之境复起时间')
        if version < 104 and 'feitian_sales' in progress:
            raise ValueError('旧版角色存档不能包含非天之境拍品')
        if version == 104 and 'feitian_sales' in progress:
            sales = progress['feitian_sales']
            if type(sales) is not dict:
                raise ValueError('无效旧版非天之境拍品')
            migrated = {}
            for key, row in sales.items():
                if type(row) is not dict or row.keys() != {'guild', 'bosses'} or type(row['bosses']) is not dict:
                    raise ValueError('无效旧版非天之境拍品记录')
                migrated[key] = dict(row, bosses={point: [health, [], []] for point, health in row['bosses'].items()})
            progress = dict(progress, feitian_sales=migrated)
        if version < 102 and 'family_elites' in progress:
            raise ValueError('旧版角色存档不能包含帮派精英名单')
        if version < 101 and 'feitian_damage' in progress:
            raise ValueError('旧版角色存档不能包含非天之境伤害')
        if version < 97 and 'feitian' in progress:
            raise ValueError('旧版角色存档不能包含非天之境状态')
        if 97 <= version < 99 and type(progress.get('feitian')) is dict:
            previous = progress['feitian']
            if previous.keys() != {'last_prosperity', 'open_week'}:
                raise ValueError('无效旧版非天之境状态')
            progress = dict(progress, feitian=dict(previous, opened_at=previous['open_week']))
        if version < 79 and 'haihe_revive_at' in progress:
            raise ValueError('旧版角色存档不能包含血战海河洲复起时间')
        if version < 77 and 'haihe_rewards' in progress:
            raise ValueError('旧版角色存档不能包含血战海河洲奖励')
        if version < 74 and 'haihe' in progress:
            raise ValueError('旧版角色存档不能包含血战海河洲场次')
        if version < 75 and 'haihe_damage' in progress:
            raise ValueError('旧版角色存档不能包含血战海河洲伤害')
        if version == 74 and progress.get('haihe') is not None:
            old = progress['haihe']
            if type(old) is not dict or set(old) != {'opened', 'request'}:
                raise ValueError('无效旧版血战海河洲场次')
            progress = dict(progress, haihe=dict(old, level=int(haihe.rules()['definition']['iActorLevel'])))
        if version < 71 and 'gift_depot' in progress:
            raise ValueError('旧版角色存档不能包含帮派礼盒字段')
        if 71 <= version < 73 and 'gift_depot' in progress:
            record = progress['gift_depot']
            if type(record) is not dict or set(record) != gift_depot.initial().keys() - {'warehouse_mail', 'drunk_weeks', 'auction'}:
                raise ValueError('无效旧版帮派礼盒存档')
            progress = dict(progress, gift_depot=dict(record, warehouse_mail={}))
        if version < 89 and type(progress.get('gift_depot')) is dict:
            record = progress['gift_depot']
            if record.get('drunk_weeks'):
                raise ValueError('旧版存档不能包含醉侠帮派周奖')
            progress = dict(progress, gift_depot=dict(record, drunk_weeks=record.get('drunk_weeks', {})))
        if version < 91 and type(progress.get('gift_depot')) is dict:
            from family_auction import initial as auction_initial

            record = progress['gift_depot']
            initial_auction = auction_initial()
            if 'auction' in record and record['auction'] != initial_auction:
                raise ValueError('旧版存档不能包含帮派竞拍回执')
            progress = dict(progress, gift_depot=dict(record, auction=initial_auction))
        if 91 <= version < 93 and type(progress.get('gift_depot')) is dict:
            record = progress['gift_depot']
            auction = record.get('auction')
            if type(auction) is not dict or {'payouts', 'cleared'} & auction.keys():
                raise ValueError('无效旧版帮派竞拍存档')
            progress = dict(progress, gift_depot=dict(record, auction=dict(auction, payouts={}, cleared=[])))
        if version < 69 and 'warehouse' in progress:
            raise ValueError('旧版角色存档不能包含帮派仓库字段')
        if version == 69 and 'warehouse' in progress:
            record = progress['warehouse']
            if type(record) is not dict or set(record) != {'auth', 'families'}:
                raise ValueError('无效旧版帮派仓库存档')
            progress = dict(progress, warehouse=dict(record, reward_rates={}))
        progress = dict(progress, warehouse=progress.get('warehouse', warehouse.initial()),
                        gift_depot=progress.get('gift_depot', gift_depot.initial()), haihe=progress.get('haihe'),
                        haihe_damage=progress.get('haihe_damage', {}), haihe_rewards=progress.get('haihe_rewards', {}),
                        haihe_revive_at=progress.get('haihe_revive_at', 0), feitian=progress.get('feitian', feitian_initial()),
                        feitian_damage=progress.get('feitian_damage', {}), family_elites=progress.get('family_elites', {}),
                        family_commanders=progress.get('family_commanders', {}),
                        family_duties=progress.get('family_duties', {}),
                        badge_display=progress.get('badge_display', 0),
                        family_invitations=progress.get('family_invitations', dict(pending={}, results={})),
                        family_friendship=progress.get('family_friendship', friendship.initial()),
                        free_war_aid=progress.get('free_war_aid', free_war_aid.initial()),
                        family_union=progress.get('family_union', family_union.initial()),
                        manor_combat=progress.get('manor_combat', {}), manor_revive_at=progress.get('manor_revive_at', 0),
                        manor_imprint=progress.get('manor_imprint'),
                        family_friend_results=progress.get('family_friend_results', {}),
                        family_free_war=progress.get('family_free_war', free_war.initial()),
                        free_war_revive_at=progress.get('free_war_revive_at', 0),
                        free_war_ward=progress.get('free_war_ward'),
                        free_war_reports=progress.get('free_war_reports', {}),
                        free_war_stats=progress.get('free_war_stats', free_war_report.initial_stats()),
                        feitian_sales=progress.get('feitian_sales', {}), feitian_revive_at=progress.get('feitian_revive_at', 0),
                        xiaoye_prior_open=progress.get('xiaoye_prior_open', 0), xiaoye_damage=progress.get('xiaoye_damage', {}),
                        xiaoye_final_claims=progress.get('xiaoye_final_claims', {}),
                        xiaoye_focus=progress.get('xiaoye_focus', []), xiaoye_gifts=progress.get('xiaoye_gifts', {}),
                        xiaoye_pvp=progress.get('xiaoye_pvp', {}), xiaoye_revive_at=progress.get('xiaoye_revive_at', 0),
                        item_contributions=progress.get('item_contributions', {}),
                        alliance_joined_at=progress.get('alliance_joined_at', 0),
                        xiaoye_rewards=progress.get('xiaoye_rewards', {}),
                        xiaoye_sales=progress.get('xiaoye_sales', {}),
                        xiaoye_moon=progress.get('xiaoye_moon', {}), xiaoye_dkp=progress.get('xiaoye_dkp', {}),
                        family_dkp=progress.get('family_dkp', {}), family_league=progress.get('family_league', {}),
                        league_hits=progress.get('league_hits', {}), league_revive_at=progress.get('league_revive_at', 0),
                        league_towers=progress.get('league_towers', {}), league_rewards=progress.get('league_rewards', {}))
    if version < 50:
        return initial()
    if version < 65 and type(progress) is dict and 'commission' in progress:
        raise ValueError('无效旧版帮派委任存档结构')
    if 65 <= version < 67 and type(progress) is dict and 'commission' in progress:
        old = progress['commission']
        if type(old) is not dict or 'field' in old:
            raise ValueError('无效旧版帮派委任存档字段')
        progress = dict(progress, commission=dict(old, field=None))
    if version < 64 and type(progress) is dict:
        if {'health_income', 'salary_jade'} & progress.keys():
            raise ValueError('无效旧版帮派健康度存档结构')
        owned = progress.get('owned_family')
        if type(owned) is dict and owned.get('health') == 0:
            progress = dict(progress, owned_family=dict(owned, health=health.rules()['default']))
        record = progress.get('family_economy')
        if type(record) is dict and set(record) == economy.initial().keys() - {'last_health'}:
            last = progress['owned_family'].get('health') if record['day'] and type(owned) is dict else 0
            progress = dict(progress, family_economy=dict(record, last_health=last))
    if version < 55:
        if type(progress) is not dict or set(progress) != set(initial()) - {
                'reviews', 'family_funds', 'brewing', 'wine_scores', 'drunk_challenge', 'donation', 'family_economy',
                'salary_day', 'salary_contributions', 'health_income', 'salary_jade', 'commission'}:
            raise ValueError('无效旧版社交存档结构')
        entries = progress['applications']
        if type(entries) is not list or len(entries) > 10:
            raise ValueError('无效旧版帮派申请列表')
        for entry in entries:
            if type(entry) is not dict or set(entry) != {'family_id', 'reason', 'created_at'}:
                raise ValueError('无效旧版帮派申请记录')
            _integer(entry['created_at'], 1, 2**31 - 1, 'application.created_at')
        progress = dict(progress, reviews={}, family_funds={}, applications=[
            dict(entry, token=f"{entry['created_at']:032x}") for entry in entries])
    if version < 56:
        if type(progress) is not dict or {'brewing', 'wine_scores', 'drunk_challenge', 'donation', 'family_economy',
                                        'salary_day', 'salary_contributions', 'health_income', 'salary_jade'} & progress.keys():
            raise ValueError('无效旧版帮派活动存档结构')
        return dict(progress, brewing=brewing.initial(), wine_scores={}, drunk_challenge=drunk.initial(),
                    donation=donation.initial(), family_economy=economy.initial(), salary_day=0, salary_contributions={},
                    health_income={}, salary_jade={}, commission=commission.initial())
    if type(progress) is dict and 'brewing' in progress:
        if version < 60 and 'donation' in progress:
            raise ValueError('无效旧版帮派捐献存档结构')
        if version < 61 and 'family_economy' in progress:
            raise ValueError('无效旧版帮派维护存档结构')
        if version < 62 and {'salary_day', 'salary_contributions'} & progress.keys():
            raise ValueError('无效旧版帮派俸禄存档结构')
        return dict(progress, brewing=brewing.load(progress['brewing']), wine_scores=progress.get('wine_scores', {}),
                    drunk_challenge=drunk.load(progress.get('drunk_challenge', drunk.initial()), version=version),
                    donation=progress.get('donation', donation.initial()),
                    family_economy=progress.get('family_economy', economy.initial()),
                    salary_day=progress.get('salary_day', 0), salary_contributions=progress.get('salary_contributions', {}),
                    health_income=progress.get('health_income', {}), salary_jade=progress.get('salary_jade', {}),
                    commission=progress.get('commission', commission.initial()))
    return progress


def _hex(value, size, label):
    if type(value) is not str or len(value) != size or any(c not in '0123456789abcdef' for c in value):
        raise ValueError('无效社交存档编号：' + label)


def _id_key(value, label):
    _hex(value, 16, label)
    _integer(int(value, 16), 1, 2**64 - 1, label)


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('无效社交存档字段：' + label)


def _text(value, capacity, label, *, empty=False):
    if type(value) is not str or '\0' in value or not (0 if empty else 1) <= len(value.encode('utf-8')) <= capacity:
        raise ValueError('无效社交存档文字：' + label)


def validate(progress, *, actor):
    if type(progress) is not dict or set(progress) != set(initial()):
        raise ValueError('无效社交存档结构')
    from personal_mail import validate as validate_mail

    validate_mail(progress['personal_mail'], actor)
    relation = progress['tongxin']
    if relation is not None:
        if type(relation) is not dict or relation.keys() - {'inscription'} != {'partner', 'id', 'created_at'}:
            raise ValueError('无效同心关系存档结构')
        _integer(relation['partner'], 1, 2**64 - 1, 'tongxin.partner')
        _integer(relation['id'], 1, 2**64 - 1, 'tongxin.id')
        _integer(relation['created_at'], 1, 2**32 - 1, 'tongxin.created_at')
        if relation['partner'] == actor:
            raise ValueError('同心关系双方须为不同角色')
        if 'inscription' in relation:
            inscription = relation['inscription']
            if type(inscription) is not dict or inscription.keys() != {'name', 'color'}:
                raise ValueError('无效同心刻字存档结构')
            _text(inscription['name'], 31, 'tongxin.inscription.name')
            _integer(inscription['color'], 0, 2**64 - 1, 'tongxin.inscription.color')
    from native_jinlan_protocol import MAX_GROUPS, MAX_MEMBERS, MIN_MEMBERS, NAME_BYTES

    groups = progress['jinlan']
    if type(groups) is not dict or len(groups) > MAX_GROUPS:
        raise ValueError('无效金兰存档容量')
    for gid, group in groups.items():
        _id_key(gid, 'jinlan.id')
        if type(group) is not dict or group.keys() != {'name', 'icon', 'level', 'members'}:
            raise ValueError('无效金兰谱存档结构')
        _text(group['name'], NAME_BYTES, 'jinlan.name')
        _integer(group['icon'], 0, 2**31 - 1, 'jinlan.icon')
        _integer(group['level'], 1, 2**31 - 1, 'jinlan.level')
        members = group['members']
        if type(members) is not list or not MIN_MEMBERS <= len(members) <= MAX_MEMBERS:
            raise ValueError('无效金兰成员容量')
        for member in members:
            _integer(member, 1, 2**64 - 1, 'jinlan.member')
        if actor not in members or len(set(members)) != len(members):
            raise ValueError('无效金兰成员记录')
    friends = progress['personal_friends']
    if type(friends) is not dict:
        raise ValueError('无效角色好友存档结构')
    for key, score in friends.items():
        _id_key(key, 'personal_friends.actor')
        _integer(score, 0, 2**31 - 1, 'personal_friends.score')
        if int(key, 16) == actor:
            raise ValueError('角色好友关系须为不同角色')
    from native_flower_gifts import validate as validate_flowers
    validate_flowers(progress['flowers'], actor)
    family_farm.validate_mail(progress[family_farm.MAIL])
    donated = progress['resource_donation']
    if type(donated) is not dict or donated.keys() != resources.initial().keys():
        raise ValueError('无效帮派资源上交账目')
    day, spent, credited = donated['day'], donated['spent'], donated['families']
    weeks = donated['weeks']
    _integer(day, 0, 2**31 - 1, 'resource_donation.day')
    if (day and day_start(day) != day or type(spent) is not list or len(spent) != 2
            or type(credited) is not dict or type(weeks) is not dict or credited.keys() != weeks.keys()
            or bool(day) != bool(credited) or bool(day) != any(spent)):
        raise ValueError('无效帮派资源上交额度')
    for count, limit in zip(spent, (r[0] for r in resources.rules().values()) if day else (0, 0), strict=True):
        _integer(count, 0, limit, 'resource_donation.spent')
    for guild, amounts in credited.items():
        _id_key(guild, 'resource_donation.family')
        if type(amounts) is not list or len(amounts) != 2 or not any(amounts):
            raise ValueError('无效帮派资源上交明细')
        _integer(amounts[0], 0, 2**63 - 1, 'resource_donation.money')
        _integer(amounts[1], 0, 2**31 - 1, 'resource_donation.jade')
        periods = weeks[guild]
        if type(periods) is not dict or not 1 <= len(periods) <= 2:
            raise ValueError('无效帮派资源上交周账目')
        for period, values in periods.items():
            if (type(period) is not str or not period.isascii() or not period.isdecimal()
                    or str(int(period)) != period or not 0 < int(period) <= day or week_start(int(period)) != int(period)
                    or type(values) is not list or len(values) != 2 or not any(values)):
                raise ValueError('无效帮派资源上交周记录')
            for value, maximum in zip(values, amounts, strict=True):
                _integer(value, 0, maximum, 'resource_donation.week_amount')
        if any(sum(values[index] for values in periods.values()) > maximum for index, maximum in enumerate(amounts)):
            raise ValueError('帮派资源上交周账目超过累计值')
    spending = progress[rebate.SPENDING]
    if type(spending) is not dict:
        raise ValueError('无效帮主返利消费账目')
    for season, guilds in spending.items():
        if season != rebate.SEASON or type(guilds) is not dict or not guilds:
            raise ValueError('无效帮主返利消费记录')
        for guild, points in guilds.items():
            _id_key(guild, 'rebate.guild')
            _integer(points, 1, 2**63 - 1, 'rebate.points')
    manor_quest.validate(progress['manor_quest'])
    manor_battle.validate_records(progress['manor_combat'])
    manor_imprints.validate(progress['manor_imprint'])
    _integer(progress['manor_revive_at'], 0, 2**31 - 1, 'manor_revive_at')
    if type(progress['alliance_id']) is not int or progress['alliance_id'] not in (0, 5, 6):
        raise ValueError('无效盟会身份')
    _integer(progress['alliance_joined_at'], 0, 2**31 - 1, 'alliance_joined_at')
    if progress['alliance_joined_at'] and not progress['alliance_id']:
        raise ValueError('入盟时间缺少盟会身份')
    if type(progress['divination']) is not int or progress['divination'] not in (0, 5, 6):
        raise ValueError('无效盟会卦象')
    _integer(progress['family_id'], 0, 2**64 - 1, 'family_id')
    _integer(progress['badge_display'], 0, 1, 'badge_display')
    _integer(progress['joined_at'], 0, 2**31 - 1, 'joined_at')
    if bool(progress['family_id']) != bool(progress['joined_at']):
        raise ValueError('帮派身份与加入时间不一致')
    if progress['family_id'] and not progress['alliance_id']:
        raise ValueError('帮派成员缺少盟会身份')
    family = progress['owned_family']
    free_war.validate(progress['family_free_war'], family)
    friendship.validate(progress['family_friendship'], family, progress['family_friend_results'])
    free_war_aid.validate(progress['free_war_aid'], family)
    family_union.validate(progress['family_union'], actor)
    _integer(progress['free_war_revive_at'], 0, 2**31 - 1, 'free_war_revive_at')
    ward = progress['free_war_ward']
    if ward is not None:
        if type(ward) is not dict or ward.keys() != {'map_id', 'until_ms'}:
            raise ValueError('无效帮派自由宣战佑护')
        _integer(ward['map_id'], 1, 2**31-1, 'war.ward.map')
        _integer(ward['until_ms'], 1, (2**31-1)*1000, 'war.ward.until')
    free_war_report.validate_reports(progress['free_war_reports'])
    free_war_report.validate_stats(progress['free_war_stats'])
    registrations = progress['family_league']
    if type(registrations) is not dict or registrations and family is None:
        raise ValueError('无效天地风云联赛存档')
    for season_id, row in registrations.items():
        if season_id not in league.SEASONS or type(row) is not dict or set(row) != {'tendency', 'applied_at'}:
            raise ValueError('无效天地风云联赛报名记录')
        _integer(row['tendency'], 0, 2, 'family_league.tendency')
        at = row['applied_at']
        _integer(at, 0, 2**31 - 1, 'family_league.applied_at')
        if (at and not (league.SEASONS[season_id].applying(at) or league.LEGACY_SEASONS[season_id].applying(at))
                or not (at or row['tendency'])):
            raise ValueError('无效天地风云联赛报名时间或赛区倾向')
    hits = progress['league_hits']
    if type(hits) is not dict:
        raise ValueError('无效天地风云联赛战斗记录')
    for instance, row in hits.items():
        if type(row) is not dict or set(row) - {'round', 'gongli', 'playoff', 'level'} != {'week', 'pair', 'side', 'sources'}:
            raise ValueError('无效天地风云联赛场次记录')
        week, pair, side, sources = row['week'], row['pair'], row['side'], row['sources']
        if 'round' in row:
            _integer(row['round'], 2, 2, 'league_hits.round')
        if 'gongli' in row:
            _integer(row['gongli'], 0, 2**31 - 1, 'league_hits.gongli')
        if 'level' in row:
            _integer(row['level'], league.MIN_LEVEL, 200, 'league_hits.level')
        round_no = row.get('round', 1)
        if 'playoff' in row and row['playoff'] is not True:
            raise ValueError('无效天地风云天阶赛标记')
        playoff = row.get('playoff', False)
        _integer(week, 1, 2**31 - 1, 'league_hits.week')
        _integer(side, 1, 2, 'league_hits.side')
        if type(pair) is not list or len(pair) != 2 or pair[0] == pair[1]:
            raise ValueError('无效天地风云联赛交战帮派')
        _integer(pair[0], 1, 2**64 - 1, 'league_hits.guild')
        _integer(pair[1], 0, 2**64 - 1, 'league_hits.opponent')
        if not pair[1] and (side != 1 or sources):
            raise ValueError('天地风云联赛轮空不含对手或伤害记录。')
        starts = week + league.ROUND_WINDOWS[round_no - 1][2]
        if (instance != str(league.round_id(week, pair, round_no, playoff=playoff)) or week != league.week_start(week)
                or not league.saved_battle_at(starts, playoff=playoff)
                or type(sources) is not dict):
            raise ValueError('无效天地风云联赛场次或受击记录')
        for source, score in sources.items():
            _id_key(source, 'league_hits.source')
            if int(source, 16) == actor or type(score) is not list or len(score) != 2:
                raise ValueError('无效天地风云联赛对手得分')
            damage, kills = score
            _integer(damage, 1, 2**63 - 1, 'league_hits.damage')
            _integer(kills, 0, damage, 'league_hits.kills')
    _integer(progress['league_revive_at'], 0, 2**31 - 1, 'league_revive_at')
    from family_league_towers import validate as validate_league_towers
    validate_league_towers(progress['league_towers'], hits)
    league_rewards.validate(progress['league_rewards'], hits)
    from family_protocol import DUTY_LIMITS, MAX_CHANCELLORS, MAX_ELITES

    elites = progress['family_elites']
    if type(elites) is not dict or len(elites) > MAX_ELITES or elites and family is None:
        raise ValueError('无效帮派精英名单')
    for target, joined in elites.items():
        _id_key(target, 'family_elites.actor')
        _integer(joined, 1, 2**31 - 1, 'family_elites.joined_at')
    commanders = progress['family_commanders']
    if type(commanders) is not dict or len(commanders) > MAX_CHANCELLORS or commanders and family is None:
        raise ValueError('无效帮派指挥官名单')
    for target, membership in commanders.items():
        _id_key(target, 'family_commanders.actor')
        if type(membership) is not list or len(membership) != 2:
            raise ValueError('无效帮派指挥官入帮记录')
        _integer(membership[0], 1, 2**31 - 1, 'family_commanders.joined_at')
        _integer(membership[1], 0, 4096, 'family_commanders.leave_count')
    duties = progress['family_duties']
    if type(duties) is not dict or len(duties) > sum(DUTY_LIMITS.values()) or duties and family is None:
        raise ValueError('无效帮派职务记录')
    for target, row in duties.items():
        _id_key(target, 'family_duties.actor')
        if (int(target, 16) == actor or type(row) is not list or len(row) != 3
                or type(row[0]) is not int or row[0] not in DUTY_LIMITS):
            raise ValueError('无效帮派成员职务')
        _integer(row[1], 1, 2**31 - 1, 'family_duties.joined_at')
        _integer(row[2], 0, 4096, 'family_duties.leave_count')
    if any(sum(row[0] == duty for row in duties.values()) > limit for duty, limit in DUTY_LIMITS.items()):
        raise ValueError('帮派职务记录超过人数上限')
    warehouse.validate(progress['warehouse'], family)
    gift_depot.validate(progress['gift_depot'])
    if family is not None:
        fields = {'id', 'name', 'leader', 'alliance', 'logo', 'word', 'created_at', 'level', 'exp',
                  'money', 'jade', 'health', 'member_max'}
        optional = {'manor', 'manor_bids', 'manor_penalty', 'tech', 'tech_auto', 'tour', manor_raid.LEDGER, rebate.CLAIMS,
                    family_farm.LEDGER, wish.GIFT_TOTAL, wish.SAPLING_WEEK, dkp.RULE_LOG}
        if type(family) is not dict or family.keys() - optional != fields:
            raise ValueError('无效帮派存档结构')
        if dkp.RULE_LOG in family:
            dkp.validate_rule_log(family[dkp.RULE_LOG])
        if rebate.CLAIMS in family:
            claims = family[rebate.CLAIMS]
            if type(claims) is not dict or claims.keys() != {rebate.SEASON}:
                raise ValueError('无效帮主返利领取账目')
            tiers = claims[rebate.SEASON]
            if (type(tiers) is not list or not tiers or any(type(tier) is not int or tier not in rebate.TIERS
                    for tier in tiers) or tiers != sorted(set(tiers))):
                raise ValueError('无效帮主返利领取档位')
        if 'manor' in family:
            manor_build.validate(family['manor'])
        if 'tech' in family:
            family_tech.validate(family['tech'])
        if 'tech_auto' in family and (type(family['tech_auto']) is not bool or family['tech_auto'] and 'tech' not in family):
            raise ValueError('无效帮派科技自动研究模式。')
        if 'tour' in family:
            family_tour.validate(family['tour'], family['id'])
        if family_farm.LEDGER in family:
            family_farm.validate(family[family_farm.LEDGER])
        if wish.GIFT_TOTAL in family:
            _integer(family[wish.GIFT_TOTAL], 0, 2**31 - 1, wish.GIFT_TOTAL)
        if wish.SAPLING_WEEK in family:
            week = family[wish.SAPLING_WEEK]
            _integer(week, 1, 2**31 - 1, wish.SAPLING_WEEK)
            if week_start(week) != week:
                raise ValueError('无效帮派许愿树苗库存周期。')
        if 'manor_bids' in family:
            manor_bids.validate(family['manor_bids'])
        if manor_raid.LEDGER in family:
            manor_raid.validate(family[manor_raid.LEDGER])
        if 'manor_penalty' in family:
            penalty = family['manor_penalty']
            if type(penalty) is not list or len(penalty) != 2:
                raise ValueError('无效领地士气低落状态')
            _integer(penalty[0], 1, len(manor_bids.PENALTY_PRICES) - 1, 'family.manor_penalty.layers')
            _integer(penalty[1], 1, 2**31 - 1, 'family.manor_penalty.at')
        _integer(family['id'], 1, 2**64 - 1, 'family.id')
        _integer(family['leader'], 1, 2**64 - 1, 'family.leader')
        if family['leader'] != actor or family['id'] != progress['family_id'] or family['alliance'] != progress['alliance_id']:
            raise ValueError('帮主与角色成员身份不一致')
        _text(family['name'], 31, 'family.name')
        _text(family['word'], 6, 'family.word', empty=True)
        for key in ('logo', 'exp', 'jade'):
            _integer(family[key], 0, 2**31 - 1, key)
        _integer(family['money'], 0, 2**63 - 1, 'money')
        _integer(family['health'], 0, health.rules()['tiers'][-1]['maximum'], 'health')
        _integer(family['created_at'], 1, 2**31 - 1, 'family.created_at')
        _integer(family['level'], 1, max(economy.levels()), 'family.level')
        _integer(family['member_max'], 150, 150, 'family.member_max')
    haihe.validate(progress['haihe'], family)
    haihe.validate_damage(progress['haihe_damage'])
    haihe.validate_rewards(progress['haihe_rewards'])
    _integer(progress['haihe_revive_at'], 0, 2**31 - 1, 'haihe_revive_at')
    _integer(progress['feitian_revive_at'], 0, 2**31 - 1, 'feitian_revive_at')
    feitian_rules.validate_damage(progress['feitian_damage'])
    feitian_rules.validate_sales(progress['feitian_sales'], progress['feitian_damage'], actor)
    xiaoye_open = progress['xiaoye_prior_open']
    xiaoye.validate_damage(progress['xiaoye_damage'])
    xiaoye.validate_moon(progress['xiaoye_moon'])
    xiaoye.validate_dkp(progress['xiaoye_dkp'], progress['xiaoye_damage'], actor)
    ledgers = progress['family_dkp']
    if type(ledgers) is not dict:
        raise ValueError('无效帮派活动DKP存档')
    for guild, ledger in ledgers.items():
        _id_key(guild, 'family_dkp.guild')
        if (type(ledger) is not dict or set(ledger) - {'activities', 'adjustments'} != {'commissions', 'records'}
                or type(ledger['records']) is not list or type(ledger.get('activities', [])) is not list):
            raise ValueError('无效帮派活动DKP记录')
        _integer(ledger['commissions'], 0, dkp.TIMES_PER_POINT[dkp.COMMISSION] - 1, 'family_dkp.commissions')
        for row in ledger['records']:
            if type(row) is not list or len(row) not in (3, 4):
                raise ValueError('无效帮派活动DKP明细')
            at, kind, points, *quantity = row
            _integer(at, 1, 2**31 - 1, 'family_dkp.at')
            _integer(kind, dkp.MONEY, dkp.DRUNK, 'family_dkp.kind')
            if kind == dkp.DRUNK:
                if quantity:
                    raise ValueError('醉侠DKP不含计分数量。')
                _integer(points, 1, 100, 'family_dkp.drunk_points')
                continue
            unit = dkp.TIMES_PER_POINT[kind]
            _integer(points, 1, ((2**31 - 1) // unit) * (100 if quantity else 1), 'family_dkp.points')
            if quantity:
                _integer(quantity[0], unit, 2**31 - 1, 'family_dkp.quantity')
                events, remainder = divmod(quantity[0], unit)
                if remainder or points % events or not 2 <= points // events <= 100:
                    raise ValueError('无效帮派DKP实际计分数量。')
        for row in ledger.get('activities', []):
            if type(row) is not list or len(row) != 3:
                raise ValueError('无效帮派PvP DKP活动明细')
            at, activity, points = row
            _integer(at, 1, 2**31 - 1, 'family_dkp.activity_at')
            _integer(activity, 0, 2**31 - 1, 'family_dkp.activity')
            if activity not in dkp.RECORDED_PVP_ACTIVITIES:
                raise ValueError('未知帮派PvP DKP活动类型')
            _integer(points, 1, 2**63 - 1, 'family_dkp.activity_points')
        adjustments = ledger.get('adjustments', [])
        if type(adjustments) is not list:
            raise ValueError('无效帮派DKP调整账目。')
        for row in adjustments:
            if type(row) is not list or len(row) != 5:
                raise ValueError('无效帮派DKP调整记录。')
            at, play, delta, operator, reason = row
            _integer(at, 1, 2**31 - 1, 'family_dkp.adjust.at')
            _integer(play, 0, 1, 'family_dkp.adjust.play')
            _integer(delta, -dkp.MAX_ADJUST, dkp.MAX_ADJUST, 'family_dkp.adjust.delta')
            _integer(operator, 1, 2**64 - 1, 'family_dkp.adjust.operator')
            _text(reason, 30, 'family_dkp.adjust.reason', empty=True)
            if not delta:
                raise ValueError('帮派DKP调整分值不能为零。')
    xiaoye.validate_final_claims(progress['xiaoye_final_claims'])
    xiaoye.validate_pvp_damage(progress['xiaoye_pvp'], actor)
    _integer(progress['xiaoye_revive_at'], 0, 2**31 - 1, 'xiaoye_revive_at')
    xiaoye.validate_focus(progress['xiaoye_focus'], family)
    gift_depot.validate_xiaoye_awards(progress['xiaoye_gifts'])
    from family_xiaoye_mail import validate as validate_xiaoye_rewards
    from family_xiaoye_sales import validate as validate_xiaoye_sales
    validate_xiaoye_rewards(progress['xiaoye_rewards'])
    validate_xiaoye_sales(progress['xiaoye_sales'])
    _integer(xiaoye_open, 0, 2**31 - 1, 'xiaoye_prior_open')
    if xiaoye_open and (family is None or xiaoye_open < family['created_at']
                        or not xiaoye.stage(xiaoye.PRIOR, xiaoye_open)):
        raise ValueError('无效枭野争锋开启时间')
    feitian = progress['feitian']
    if (type(feitian) is not dict or feitian.keys() != feitian_initial().keys()
            or family is None and feitian != feitian_initial()):
        raise ValueError('无效非天之境状态')
    opened = feitian['open_week']
    _integer(opened, 0, 2**31 - 1, 'feitian.open_week')
    _integer(feitian['opened_at'], opened, 2**31 - 1, 'feitian.opened_at')
    if opened and opened != week_start(opened):
        raise ValueError('无效非天之境开启周期')
    previous = feitian['last_prosperity']
    if previous is not None:
        if type(previous) is not list or len(previous) != 2:
            raise ValueError('无效非天之境上周繁荣度')
        cycle, prosperity = previous
        _integer(cycle, family['created_at'] + 1, 2**31 - 1, 'feitian.ranking_week')
        _integer(prosperity, 0, 2**31 - 1, 'feitian.prosperity')
        if cycle != week_start(cycle):
            raise ValueError('无效非天之境排行周期')
    applications = progress['applications']
    if type(applications) is not list or len(applications) > 10:
        raise ValueError('无效帮派申请列表')
    seen = set()
    for entry in applications:
        if type(entry) is not dict or set(entry) != {'family_id', 'reason', 'created_at', 'token'}:
            raise ValueError('无效帮派申请记录')
        _integer(entry['family_id'], 1, 2**64 - 1, 'application.family_id')
        _integer(entry['created_at'], 1, 2**31 - 1, 'application.created_at')
        _text(entry['reason'], 63, 'application.reason', empty=True)
        _hex(entry['token'], 32, 'application.token')
        if entry['family_id'] in seen:
            raise ValueError('重复帮派申请')
        seen.add(entry['family_id'])
    operations = progress['operations']
    if type(operations) is not dict or len(operations) > 4096:
        raise ValueError('无效帮派操作收据列表')
    for key, receipt in operations.items():
        _hex(key, 64, 'operation')
        if type(receipt) is not dict or receipt.get('action') not in (
                'create', 'leave', 'rename', 'review', 'donate', 'upgrade', 'feitian', 'elite', 'commanders', 'duty',
                'transfer', 'expel', 'expelled', 'invite', 'answer_invite', 'free_war_declare', 'free_war_finish',
                *friendship.MUTATIONS.values(), *free_war_aid.MUTATIONS.values(), *family_union.MUTATIONS.values(),
                *manor_build.ACTIONS.values(), *manor_production.ACTIONS.values(), family_union_war.ANSWER_ACTION,
                SET_LOGO_ACTION, manor_bids.BID_ACTION, manor_raid.ACTION, manor_battle.REPAIR_ACTION, resources.ACTION,
                manor_guards.HIRE_ACTION, family_manor.RENAME_ACTION, *family_tech.ACTIONS.values(), *family_tour.RECEIPTS,
                *family_farm.CROP_ACTIONS, dkp.ADJUST_ACTION, dkp.RULE_ACTION, dkp.UNION_RULE_ACTION):
            raise ValueError('无效帮派操作收据')
        fields = {'action', 'family_id', 'at'}
        if receipt['action'] == 'donate':
            fields |= {'amount', 'contribution', 'session'}
        if receipt['action'] == resources.ACTION:
            fields.add('session')
        if receipt['action'] == 'elite':
            fields.add('results')
        if receipt['action'] == 'transfer':
            fields.add('target')
        if receipt['action'] == 'expelled':
            fields |= {'family_name', 'operator', 'operator_name'}
        if receipt['action'] == 'answer_invite':
            fields |= {'inviter', 'accepted'}
        if receipt['action'] == 'rename':
            fields |= {'old_name', 'name', 'recipients'}
        if receipt['action'] in manor_build.ACTIONS.values():
            fields.add('building')
        if receipt['action'] == manor_battle.REPAIR_ACTION:
            fields.add('repair')
        if set(receipt) != fields:
            raise ValueError('无效帮派操作收据字段')
        if 'building' in fields:
            building = receipt['building']
            if type(building) is not list or len(building) != 2:
                raise ValueError('无效领地建筑回执。')
            _integer(building[0], 0, 255, 'manor.receipt.kind')
            _integer(building[1], 0, 255, 'manor.receipt.level')
        if 'repair' in fields:
            receipt_row = receipt['repair']
            if (type(receipt_row) is not list or len(receipt_row) != 2
                    or type(receipt_row[0]) is not int or receipt_row[0] not in (10, 15)):
                raise ValueError('无效总舵守备维修回执。')
            _integer(receipt_row[1], 1, len(manor_battle.REPAIR_COST), 'manor.repair.count')
        if receipt['action'] == 'donate':
            _integer(receipt['amount'], donation.MIN_DONATION, donation.DAILY_LIMIT, 'donation.receipt.amount')
            _integer(receipt['contribution'], 0, 2**31 - 1, 'donation.receipt.contribution')
        if 'session' in fields:
            _hex(receipt['session'], 64, 'donation.receipt.session')
        if receipt['action'] == 'transfer':
            _integer(receipt['target'], 1, 2**64 - 1, 'transfer.receipt.target')
            if receipt['target'] == actor:
                raise ValueError('帮主移交回执中的角色与原帮主相同')
        if receipt['action'] == 'rename':
            _text(receipt['old_name'], 31, 'rename.old_name')
            _text(receipt['name'], 31, 'rename.name')
            recipients = receipt['recipients']
            if (receipt['name'] == receipt['old_name'] or type(recipients) is not list
                    or not 1 <= len(recipients) <= 150):
                raise ValueError('无效帮派改名记录')
            for recipient in recipients:
                _integer(recipient, 1, 2**64 - 1, 'rename.recipient')
            if recipients != sorted(set(recipients)) or actor not in recipients:
                raise ValueError('无效帮派改名通知名单')
        if receipt['action'] == 'expelled':
            _integer(receipt['operator'], 1, 2**64 - 1, 'expelled.receipt.operator')
            if receipt['operator'] == actor:
                raise ValueError('帮派逐出回执中的操作者与目标相同')
            _text(receipt['family_name'], 31, 'expelled.receipt.family_name')
            _text(receipt['operator_name'], 31, 'expelled.receipt.operator_name')
        if receipt['action'] == 'answer_invite':
            _integer(receipt['inviter'], 1, 2**64 - 1, 'invitation.receipt.inviter')
            if receipt['inviter'] == actor or type(receipt['accepted']) is not bool:
                raise ValueError('无效帮派邀请应答回执')
        if receipt['action'] == 'elite':
            results = receipt['results']
            if type(results) is not list or not 1 <= len(results) <= MAX_ELITES:
                raise ValueError('无效帮派精英操作回执')
            for row in results:
                if type(row) is not list or len(row) != 2:
                    raise ValueError('无效帮派精英操作明细')
                _integer(row[0], 1, 2**64 - 1, 'elite.receipt.actor')
                _integer(row[1], -2**31, 0, 'elite.receipt.result')
        _integer(receipt['family_id'], 1, 2**64 - 1, 'operation.family_id')
        _integer(receipt['at'], 1, 2**31 - 1, 'operation.at')
    invitations = progress['family_invitations']
    if type(invitations) is not dict or invitations.keys() != {'pending', 'results'}:
        raise ValueError('无效帮派邀请存档')
    pending, results = invitations['pending'], invitations['results']
    if type(pending) is not dict or type(results) is not dict or len(pending) + len(results) > len(operations):
        raise ValueError('无效帮派邀请明细')
    for target, row in pending.items():
        _id_key(target, 'invitation.target')
        if int(target, 16) == actor or type(row) is not dict or row.keys() != {'family_id', 'at', 'membership', 'token'}:
            raise ValueError('无效帮派邀请记录')
        _integer(row['family_id'], 1, 2**64 - 1, 'invitation.family_id')
        _integer(row['at'], 1, 2**31 - 1, 'invitation.at')
        _hex(row['token'], 64, 'invitation.token')
        membership = row['membership']
        if type(membership) is not list or len(membership) != 2:
            raise ValueError('无效帮派邀请人入帮记录')
        _integer(membership[0], 1, 2**31 - 1, 'invitation.joined_at')
        _integer(membership[1], 0, 4096, 'invitation.leave_count')
        receipt = operations.get(row['token'])
        if receipt != dict(action='invite', family_id=row['family_id'], at=row['at']):
            raise ValueError('帮派邀请缺少原操作回执')
    for token, row in results.items():
        _hex(token, 64, 'invitation.result')
        if (type(row) is not dict or row.keys() != {'actor', 'name', 'accepted'} or type(row['accepted']) is not bool
                or token not in operations or operations[token]['action'] != 'invite'):
            raise ValueError('无效帮派邀请结果')
        _integer(row['actor'], 1, 2**64 - 1, 'invitation.result.actor')
        if row['actor'] == actor:
            raise ValueError('邀请结果中目标与邀请人相同')
        _text(row['name'], 31, 'invitation.result.name')
    reviews = progress['reviews']
    if type(reviews) is not dict or len(reviews) > 10 or (reviews and family is None):
        raise ValueError('无效帮派审核记录')
    for key, review in reviews.items():
        _id_key(key, 'review.actor')
        if type(review) is not dict or set(review) != {'token', 'accepted', 'at'} or type(review['accepted']) is not bool:
            raise ValueError('无效帮派审核记录')
        _hex(review['token'], 32, 'review.token')
        _integer(review['at'], 1, 2**31 - 1, 'review.at')
    funds = progress['family_funds']
    if type(funds) is not dict:
        raise ValueError('无效帮派资金记录')
    for key, amount in funds.items():
        _id_key(key, 'family_funds.family')
        _integer(amount, 1, 2**63 - 1, 'family_funds.amount')
    scores = progress['wine_scores']
    if type(scores) is not dict:
        raise ValueError('无效醉侠积分记录')
    for key, amount in scores.items():
        _id_key(key, 'wine_scores.family')
        _integer(amount, 1, 2**31 - 1, 'wine_scores.amount')
    brewing.validate(progress['brewing'])
    drunk.validate(progress['drunk_challenge'], actor=actor)
    donations = progress['donation']
    if type(donations) is not dict or set(donations) != set(donation.initial()):
        raise ValueError('无效帮派捐献存档')
    _integer(donations['day'], 0, 2**31 - 1, 'donation.day')
    _integer(donations['spent'], 0, donation.DAILY_LIMIT, 'donation.spent')
    if (bool(donations['day']) != bool(donations['spent']) or
            donations['day'] and donation.day_start(donations['day']) != donations['day']):
        raise ValueError('无效帮派捐献日周期')
    if type(donations['families']) is not dict:
        raise ValueError('无效帮派捐献明细')
    for key, row in donations['families'].items():
        _id_key(key, 'donation.family')
        if type(row) is not dict or set(row) != {'amount', 'treasury', 'contribution'}:
            raise ValueError('无效帮派捐献明细字段')
        _integer(row['amount'], donation.MIN_DONATION, 2**63 - 1, 'donation.amount')
        _integer(row['treasury'], 1, row['amount'] // 2, 'donation.treasury')
        _integer(row['contribution'], 0, 2**31 - 1, 'donation.contribution')
    record = progress['family_economy']
    if type(record) is not dict or record.keys() - {'jade_spent'} != economy.initial().keys():
        raise ValueError('无效帮派维护存档')
    _integer(record['day'], 0, 2**31 - 1, 'family_economy.day')
    _integer(record['member_spent'], 0, 2**63 - 1, 'family_economy.member_spent')
    if 'jade_spent' in record:
        _integer(record['jade_spent'], 1, 2**31 - 1, 'family_economy.jade_spent')
    _integer(record['last_health'], 0, health.rules()['tiers'][-1]['maximum'], 'family_economy.last_health')
    for key in ('building_exp', 'tech_exp'):
        _integer(record[key], 0, 2**31 - 1, 'family_economy.' + key)
    if (family is None and any(record.values()) or record['day'] and
            (day_start(record['day']) != record['day'] or record['day'] <= day_start(family['created_at']))):
        raise ValueError('无效帮派维护周期')
    _integer(progress['salary_day'], 0, 2**31 - 1, 'salary_day')
    if progress['salary_day'] and day_start(progress['salary_day']) != progress['salary_day']:
        raise ValueError('无效帮派俸禄日期')
    contributions = progress['salary_contributions']
    if type(contributions) is not dict or bool(contributions) != bool(progress['salary_day']):
        raise ValueError('无效帮派俸禄贡献存档')
    for key, amount in contributions.items():
        _id_key(key, 'salary_contributions.family')
        donated = donations['families'].get(key, {}).get('contribution', 0)
        _integer(amount, 1, 2**31 - 1 - donated, 'salary_contributions.amount')
    item_contributions = progress['item_contributions']
    if type(item_contributions) is not dict:
        raise ValueError('无效道具帮贡记录')
    for key, amount in item_contributions.items():
        _id_key(key, 'item_contributions.family')
        _integer(amount, 1, 2**31-1, 'item_contributions.amount')
    raid_contributions = haihe.contributions(progress['haihe_rewards'])
    for key in raid_contributions.keys() | item_contributions.keys():
        donated = donations['families'].get(key, {}).get('contribution', 0)
        total = raid_contributions.get(key, 0) + item_contributions.get(key, 0) + contributions.get(key, 0) + donated
        _integer(total, 1, 2**31 - 1, 'family.total_contribution')
    income = progress['health_income']
    if type(income) is not dict or len(income) > 2:
        raise ValueError('无效帮派健康度收入存档')
    for day, families in income.items():
        if (type(day) is not str or not day.isascii() or not day.isdecimal() or len(day) > 10
                or not 0 < int(day) <= 2**31 - 1 or day_start(int(day)) != int(day) or type(families) is not dict):
            raise ValueError('无效帮派健康度收入日期')
        for key, rows in families.items():
            _id_key(key, 'health_income.family')
            if type(rows) is not dict or not rows or rows.keys() - health.rules()['rates'].keys():
                raise ValueError('无效帮派健康度收入来源')
            for amount in rows.values():
                _integer(amount, 1, 2**63 - 1, 'health_income.amount')
    jade = progress['salary_jade']
    if type(jade) is not dict:
        raise ValueError('无效俸禄帮派玉石存档')
    for key, amount in jade.items():
        _id_key(key, 'salary_jade.family')
        _integer(amount, 1, 2**31 - 1, 'salary_jade.amount')
    _validate_commission(progress['commission'], family, progress['family_id'])
    return progress


def _validate_commission(state, family, membership):
    if type(state) is not dict or state.keys() != commission.initial().keys():
        raise ValueError('无效帮派委任存档')
    for key in ('projects', 'work', 'jade', 'receipts'):
        if type(state[key]) is not dict:
            raise ValueError('无效帮派委任明细：' + key)
    types = commission.rules()['building_types']
    if (state['projects'] and family is None) or state['projects'].keys() - types.keys():
        raise ValueError('无效帮派建筑存档')
    for kind, row in state['projects'].items():
        if type(row) is not list or len(row) != 3:
            raise ValueError('无效帮派建筑进度')
        level, running, exp = row
        _integer(running, 0, 2, 'commission.running')
        _integer(level, 0, types[kind]['maximum'] - bool(running), 'commission.building_level')
        _integer(exp, 0, commission.profile(kind, level)['iNeedExp'] - 1 if running else 0, 'commission.exp')
    for guild, jobs in state['work'].items():
        _id_key(guild, 'commission.family')
        if type(jobs) is not dict or not jobs:
            raise ValueError('无效帮派施工记录')
        for key, row in jobs.items():
            kind, _, level = key.partition(':')
            if kind not in types or level not in commission.rules()['buildings'][kind] or type(row) is not list or len(row) != 3:
                raise ValueError('无效帮派施工明细')
            _integer(row[0], 1, 2**31 - 1, 'commission.work.exp')
            _integer(row[1], 1, 2**31 - 1, 'commission.work.day')
            _integer(row[2], 1, row[0], 'commission.work.count')
            if day_start(row[1]) != row[1]:
                raise ValueError('无效帮派施工日期')
    for guild, amount in state['jade'].items():
        _id_key(guild, 'commission.jade.family')
        _integer(amount, 1, 2**31 - 1, 'commission.jade.amount')
    day = state['day']
    _integer(day, 0, 2**31 - 1, 'commission.day')
    _integer(state['count'], int(bool(day)), 2**31 - 1 if day else 0, 'commission.count')
    if day and day_start(day) != day:
        raise ValueError('无效帮派委任日期')
    order = state['order']
    if order is not None:
        if (type(order) is not list or len(order) != 6 or not membership or order[0] != membership
                or type(order[1]) is not str or order[1] not in types or type(order[2]) is not int
                or not 0 <= order[2] < types[order[1]]['maximum']):
            raise ValueError('无效帮派委任订单')
        _integer(order[3], 1, 2**31 - 1, 'commission.quest')
        _integer(order[4], 1, 2**31 - 1, 'commission.material')
        _integer(order[5], 1, 2**31 - 1, 'commission.accepted_at')
        task = commission.quests_by_id().get(order[3])
        if task is None or task['iBuildLevel'] != order[2] or not task['iRecycleID']:
            raise ValueError('无效帮派委任配置编号')
        if order[4] not in commission.rules()['recycle'][str(task['iRecycleID'])]['items']:
            raise ValueError('无效帮派委任制造材料')
    field = state['field']
    if field is not None:
        if (type(field) is not dict or field.keys() != {'family', 'kind', 'level', 'row', 'quest', 'at', 'point', 'token'}
                or not membership or field['family'] != membership or order is not None):
            raise ValueError('无效帮派出行委任')
        _integer(field['kind'], 0, 8, 'commission.field.kind')
        if field['kind'] and str(field['kind']) not in types:
            raise ValueError('无效帮派出行委任类别')
        _integer(field['level'], 0, 2, 'commission.field.level')
        _integer(field['row'], 1, 2**31 - 1, 'commission.field.row')
        _integer(field['quest'], 1, 2**31 - 1, 'commission.field.quest')
        _integer(field['at'], 1, 2**31 - 1, 'commission.field.at')
        _integer(field['point'], 0, 2**31 - 1, 'commission.field.point')
        _hex(field['token'], 64, 'commission.field.token')
        row = commission.quests_by_id().get(field['row'])
        resources = commission.field_resources()
        quest = resources['quests'].get(str(field['quest']))
        if row is None or not row['bNoBuildDemand'] or row['iBuildLevel'] != field['level'] or quest is None:
            raise ValueError('无效帮派出行委任配置')
        acceptable = row['iAcceptQuestId'] == field['quest'] if row['iAcceptQuestId'] else quest['group'] == row['iAcceptQuestGroupId']
        if not acceptable or (field['point'] and (len(quest['targets']) != 2 or not any(
                p['instance_id'] == field['point'] for p in resources['entities'][str(quest['targets'][0])]['points']))):
            raise ValueError('无效帮派委任任务或采集点')
    if state['session'] or state['receipts']:
        _hex(state['session'], 64, 'commission.session')
    elif state['session'] != '':
        raise ValueError('无效帮派委任会话')
    if len(state['receipts']) > 4096:
        raise ValueError('无效帮派委任回执数量')
    for key, items in state['receipts'].items():
        _hex(key, 64, 'commission.receipt')
        if type(items) is not list or len(items) > 10:
            raise ValueError('无效帮派委任奖励回执')
        for pair in items:
            if type(pair) is not list or len(pair) != 2:
                raise ValueError('无效帮派委任奖励明细')
            _integer(pair[0], 1, 2**31 - 1, 'commission.receipt.template')
            _integer(pair[1], 1, 65535, 'commission.receipt.count')

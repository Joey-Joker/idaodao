"""Pure Wudu description contracts; proposals, never a second game owner.

Numeric description literals have priority. Missing values use the explicitly
approved local policy below. Existing Bianfu, Chuanfeng, Feique entry/landing,
XP and Tracking still own their fees, native statuses and resource receipts.
This module never grants20% soul recovery, charges Feique, or imports an I/O
owner. Actions must execute on the existing trusted registry and single Store
transaction; an action is not a claim of live/visual support.
"""
import math
from native_career_mechanic_state import Draft
import native_wudu_fusion as fusion

CAREER=5
BASIC=17100001;BAOHUN=17101001;PHOENIX=17102001;BIANFU=17103001
FEIQUE=17104001;BLACK=17105001;LINGSHE=17106001;SUOMING=17107001
PARASITE=17110001;STEALTH=17111001;SHENYI=17112001;XP=17120001
KUANGFENG=17121901;CHUANFENG=17130801;SOUL=17131101
ROOTS=(BASIC,BAOHUN,PHOENIX,BIANFU,FEIQUE,BLACK,LINGSHE,KUANGFENG,
       SUOMING,PARASITE,STEALTH,SHENYI,XP,CHUANFENG,SOUL,*sorted(fusion.ROOTS))
ROLLS=frozenset(range(1107001,1107009))
GROUPS=(19001100,19001200,19001300,19002100,19002200,19002300,
        19003100,19003200,19003300,19004100,19004200,19004300,
        19005100,19005200,19005300,17110101,17110201,17110301)
POLICY='human-approved-description-wudu-pure-mechanics-v1'
POLICY_VALUES=dict(control_seconds=2,control_radius_cm=500,combo_window_seconds=3,
    retreat_window_seconds=.8,retreat_distance_cm=300,near_distance_cm=300,
    pull_front_distance_cm=150,
    blood_elite_heal_percent=30,
    feique_pojun_per_extra_target=.2,
    feique_pojun_multiplier_cap=2.,feique_whiff_paid_cost_refund_ratio=.5,
    parasite_seconds=15,parasite_detonation_flat=0,parasite_detonation_attack_factor=1.,
    parasite_qisha_extra_multiplier=1.,parasite_pojun_many_target_multiplier=1.5,
    poison_missing_target_grace_seconds=1,blood_threshold_inclusive=True,
    shaqi_native_refresh_seconds=1,
    shadow_aggregate='sum original three base segments; not3x guessed first hit',
    resource_recovery='Tracking owns prepare_consume/same Store/commit_consume/cancel expiry; no20% credit here')

# Each row is a separately testable visible clause, not merely a root count.
FEATURES=(
 ('basic.damage',BASIC,'原三段系数与编号执行，范围另补','native_basic_attacks'),
 ('basic.area',BASIC,'按实际原阶段选区替换旧单目标选集','new'),
 ('basic.launch',BASIC,'翻滚/索命后的上挑，10秒间隔','new'),
 ('basic.shadow',BASIC,'潜行影刺汇总原三段、命中刷新凤凰并植蛊','new'),
 ('basic.final_reset',BASIC,'最后一击命中结束黑雾调息','new'),
 ('baohun.damage',BAOHUN,'原阶段伤害系数','native_entry_skills'),
 ('baohun.area',BAOHUN,'原阶段范围攻击替换旧单目标选集','new'),
 ('baohun.rush',BAOHUN,'快速移动；未有原地形路径时沿本地规则提出移动','new'),
 ('baohun.second',BAOHUN,'翻滚触发原第二段','new'),
 ('baohun.evade',BAOHUN,'受击自动后撤/第二段及0.5秒免伤压制','new'),
 ('baohun.soul',BAOHUN,'第二段真命中植蛊','new'),
 ('phoenix.chain',PHOENIX,'原六式实际伤害阶段','native_entry_skills'),
 ('phoenix.suppress',PHOENIX,'真命中压制','new'),
 ('phoenix.soul',PHOENIX,'末段真命中植蛊','new'),
 ('phoenix.air',PHOENIX,'明确低空事实允许施展','new'),
 ('bianfu.retreat',BIANFU,'后撤与解除自身控制','new'),
 ('bianfu.immunity',BIANFU,'后撤窗口免疫普通伤害/控制','new'),
 ('bianfu.shield',BIANFU,'15秒盾、二次取消及原23秒CD','native_wudu_bianfu'),
 ('feique.damage',FEIQUE,'原0.9秒落地伤害/入口费用一次','native_wudu_advanced'),
 ('feique.tracking',FEIQUE,'追踪本人同scope30米魂标','native_wudu_dungeon'),
 ('feique.immunity',FEIQUE,'发动中不能被控制','new'),
 ('feique.single',FEIQUE,'第二段实际只命中一人增伤50%','new'),
 ('feique.whiff',FEIQUE,'第二段空放返还实际已扣蜃气的一部分','new'),
 ('feique.longzhu',FEIQUE,'实际珑铸资格：每额外命中12%/6秒/封顶60%，追踪+8米','new'),
 ('black.damage',BLACK,'原破定与伤害','native_gameplay'),
 ('black.area',BLACK,'原前向选区群伤替换旧单目标选集','new'),
 ('black.broken',BLACK,'破定敌人击倒','new'),
 ('lingshe.damage',LINGSHE,'原前向群体伤害','native_world_mob_runtime'),
 ('lingshe.pull',LINGSHE,'所有真命中目标拉到身前','new'),
 ('lingshe.longzhu',LINGSHE,'实际珑铸资格：距离+2米/85%植蛊','new'),
 ('kuang.damage',KUANGFENG,'原饮血技能基础命中','native_gameplay'),
 ('kuang.near',KUANGFENG,'近身击倒','new'),
 ('kuang.soul',KUANGFENG,'真命中植入10秒魂蛊','new'),
 ('kuang.execute',KUANGFENG,'20%以下双倍及必会心；不重复现有饮血投影','new'),
 ('kuang.elite',KUANGFENG,'饮血终结明确精英：回复大量HP并刷新调息','new'),
 ('kuang.air',KUANGFENG,'明确低空事实允许施展','new'),
 ('suoming.rush',SUOMING,'原15米资格内向可信目标突进，交地形owner落点','new'),
 ('suoming.launch',SUOMING,'真命中开启十字上挑','new'),
 ('suoming.air',SUOMING,'明确低空事实允许施展','new'),
 ('suoming.longzhu',SUOMING,'实际珑铸资格100%植蛊','new'),
 ('parasite.implant',PARASITE,'本人寄生标记','new'),
 ('parasite.stacks',PARASITE,'每次真打击加深，最高10层','new'),
 ('parasite.detonate',PARASITE,'蜃意引爆按层放大/满层击飞','new'),
 ('stealth.base',STEALTH,'5秒潜行；施法或真受击移除','new'),
 ('stealth.ghost',STEALTH,'初始1.5秒规避普通伤害/控制','new'),
 ('stealth.sense',STEALTH,'三次真实感知，每次+1.5秒/上限4.5，禁轻功3秒','new'),
 ('stealth.shadow',STEALTH,'潜行十字影刺及真命中刷新/植蛊','new'),
 ('shenyi.activate',SHENYI,'仅消费本人scope中的寄生与魂蛊','new'),
 ('xp.damage',XP,'原杀意费用与多段范围伤害','native_wudu_xp_area'),
 ('passive.chuanfeng',CHUANFENG,'真命中后三秒下一次快翻免内息','native_wudu_chuanfeng'),
 ('soul.burst',SOUL,'原文字KNIFE4/.216毒爆；重植/到期/主动引爆','new'),
 ('soul.mark',SOUL,'10秒本人魂标','native_wudu_dungeon'),
 ('soul.restore',SOUL,'实际Tracking mark只消费一次并取消expiry','native_wudu_dungeon'),
 ('soul.restore_bonus',SOUL,'描述所述首领/玩家额外回复10个百分点；由唯一Tracking owner执行LOCAL30%','native_wudu_dungeon'),
 ('soul.shaqi',SOUL,'战斗且蜃气聚满：外功+10%/移动+20%','new'),
 ('knack.50202',BLACK,'武曲：黑雾命中刷新上挑并可立即上挑','new'),
 ('knack.50203',BLACK,'七杀：原地施放，对非玩家目标伤害提高20%','new'),
 ('knack.50204',BLACK,'破军：原地施放，命中玩家越多伤害越高（多人增幅待核）','new'),
 ('knack.50402',FEIQUE,'武曲：飞雀夺怀命中时击飞目标','new'),
 ('knack.50403',FEIQUE,'七杀：对非玩家目标伤害提高30%','new'),
 ('knack.50404',FEIQUE,'破军：命中玩家目标越多伤害越高，百鬼潜行切换为破军形态','new'),
 ('knack.50602',KUANGFENG,'武曲：近距离成功击倒降低灵蛇2秒','new'),
 ('knack.50603',KUANGFENG,'七杀：明确霸体敌人双倍','new'),
 ('knack.50604',KUANGFENG,'破军：饮血时造成范围伤害，外功攻击提升10%，持续20秒','new'),
 ('knack.50802',SOUL,'武曲：主动魂爆增伤100%及非霸体5秒降伤30%','new'),
 ('knack.50803',SOUL,'七杀：本人的蛊期间目标受到伤害+5%','new'),
 ('knack.50804',SOUL,'破军：毒爆范围且传染没有本人的蛊者','new'),
 ('knack.51002',BIANFU,'武曲：破盾击飞/主动取消返35%','native_wudu_bianfu'),
 ('knack.51003',BIANFU,'七杀：加速降仇恨/明确非控制CD减5秒','native_bianfu_local_bridge'),
 ('knack.51004',BIANFU,'破军：周期耗气与每10%回2%HP','native_bianfu_local_bridge'),
 ('knack.50002',PARASITE,'武曲：调息减3秒，不重复原tail已生效行','new'),
 ('knack.50003',PARASITE,'七杀：非玩家10层引爆增加一次高额伤害','new'),
 ('knack.50004',PARASITE,'破军：双倍施距/施放霸体/植蛊/范围引爆不麻痹；>3人高伤回满','new'))


def _hit(c):
    shadow_contact=(c.get('root')==BASIC and c.get('target_is_player') is True
                    and c.get('wudu_pojun_shadow')==17109010)
    return (c.get('hit')is True and type(c.get('damage'))is int
            and (c['damage']>0 or shadow_contact and c['damage']==0)
            and type(c.get('target'))is int and c['target']>0 and type(c.get('killed'))is bool)


def feique_player_multiplier(players):
    return min(POLICY_VALUES['feique_pojun_multiplier_cap'],1+POLICY_VALUES['feique_pojun_per_extra_target']*max(0,players-1))


def _count(c):
    value=c.get('target_count')
    return value if type(value)is int and value>=0 else None


def _castkey(c):return f"{c.get('root')}:{c.get('flow',0)}:{c.get('generation',0)}"


def _cd(d,root,delta=None):
    if root in d.profile.get('skills',()):d.cooldown(root,reset=delta is None,delta_ms=delta)


def _control(d,target,kind,seconds=2,feature=None):
    d.action('control',target=target,control=kind,seconds=seconds,radius_cm=500,
        require_trusted_hostile=True,require_not_control_immune=True,native_animation_verified=False)
    if feature:d.handled.add(feature)


def _delegate(d,owner,operation,feature,**values):
    d.action('delegate',owner=owner,operation=operation,receipt=d.key,scope=list(d.scope),**values)
    d.handled.add(feature)


def _source_action(d,source,kind,**values):
    d.action(kind,**values)
    d.actions[-1].update(source_root=source,trigger_root=d.root)


def _soul_burst(d,target,mark,reason,c):
    start=len(d.actions)
    multiplier=2 if reason=='activate'and d.selected(19004100)else 1
    _delegate(d,'native_wudu_dungeon','prepare_consume','soul.restore',target=target,
        source_actor=d.actor,reason=reason,commit_consume_after_same_store=True,
        cancel_expiry=True,no_resource_credit_here=True,
        target_is_boss=c.get('target_is_boss')if type(c.get('target_is_boss'))is bool else None,
        target_is_player=c.get('target_is_player')if type(c.get('target_is_player'))is bool else None,
        extra_recovery_policy='LOCAL ordinary target20%, verified boss or signed player30%; sole Tracking owner; no independent bonus here')
    d.action('soul_damage',target=target,flat=4,attack_factor=.216,attack_type='KNIFE',
             multiplier=multiplier,reason=reason,original_description_operands=True,
             requires_tracking_owned_mark=True,consume_receipt=d.key,source_actor=d.actor)
    d.handled.add('soul.burst')
    if reason=='activate'and d.selected(19004100):
        d.handled.add('knack.50802')
        if c.get('target_super_armor')is False:
            d.action('target_debuff',target=target,seconds=5,outgoing_damage_multiplier=.7)
    if d.selected(19004300):
        d.action('soul_area_and_spread',center_target=target,radius_cm=500,exclude_owned_soul=True,
                 seconds=10,damage_flat=4,damage_factor=.216,no_resource_credit_here=True,
                 consume_receipt=d.key,source_actor=d.actor)
        d.handled.add('knack.50804')
    for action in d.actions[start:]:action.update(source_root=SOUL,trigger_root=d.root)


def _implant(d,c,feature):
    if SOUL not in d.profile.get('skills',())or c.get('killed')is not False:return
    target=c['target'];souls=d.own['counters'].setdefault('souls',{})
    old=souls.get(str(target))
    if old:_soul_burst(d,target,old,'expiry'if d.now>=old['until']else'reimplant',c)
    souls[str(target)]=dict(until=d.now+10,target_generation=c.get('target_generation'),source=d.actor)
    _delegate(d,'native_wudu_dungeon','implant_owned_mark',feature,target=target,seconds=10,
              resource_recovery_owner_only=True)
    d.handled.add('soul.mark')
    if d.selected(19004200):
        d.action('target_debuff',target=target,seconds=10,status='wudu_soul_vulnerability',
                 source_root=SOUL,incoming_damage_multiplier=1.05)
        d.handled.add('knack.50803')


def _tail_applied(profile,c,row_id,field):
    rows=[c.get('effective_row',{}),*(r for r in profile.get('resources',{}).get('rows',())if r.get('id')==c.get('root'))]
    return any(op.get('row_id')==row_id and op.get('field')==field
               for row in rows for op in row.get('_knack_semantics',{}).get('applied',()))


def _low(c):
    hp=c.get('target_hp_before',c.get('target_hp'))
    return (isinstance(hp,(tuple,list))and len(hp)==2 and all(type(v)is int for v in hp)
            and 0<hp[0]<=hp[1]and hp[0]*5<=hp[1])


def _shape(d,c,feature):
    row=c.get('effective_row')
    if not isinstance(row,dict):
        sid=c.get('phase',d.root)
        row=next((r for r in d.profile.get('resources',{}).get('rows',())if r['id']==sid),None)
    if not row or not isinstance(row.get('selection'),dict):return
    d.action('attack_shape_from_original_selection',skill=row['id'],selection=dict(row['selection']),
        replace_single_target_selection=True,no_extra_damage=True,no_extra_charge=True,
        require_native_aim_and_trusted_targets=True)
    d.handled.add(feature)


def shaqi_damage_multiplier(profile,battle,power):
    if(profile.get('_description_semantics_enabled')is True and profile.get('id')==CAREER
       and SOUL in profile.get('skills',())and battle is True and power[0]==power[1]>0):return 1.1
    return 1.


def _before(d,c):
    root=d.root;count=_count(c);souls=d.own['counters'].get('souls',{})
    fusion.before_damage(d)
    if root in(BASIC,BAOHUN,BLACK):
        _shape(d,c,{BASIC:'basic.area',BAOHUN:'baohun.area',BLACK:'black.area'}[root])
    if root==KUANGFENG and c.get('wudu_drinking_qualified',_low(c)):
        if 'wudu_blood_execute'not in c.get('existing_effects',()):
            d.modify('damage_multiplier',2,operation='multiply');d.modify('crit_add',1)
        if 'wudu_force_crit'not in c.get('existing_effects',()):d.modify('force_crit',1,operation='replace')
        d.handled.add('kuang.execute')
    if(root==KUANGFENG and d.selected(19003200)and c.get('target_super_armor')is True
       and 19003200 not in c.get('native_event_damage_groups',())):
        d.modify('damage_multiplier',2,operation='multiply');d.handled.add('knack.50603')
    if root==BLACK:
        if d.selected(19001200):
            d.modify('self_movement_multiplier',0,operation='replace')
            if c.get('target_is_player') is False:d.modify('damage_multiplier',1.2,operation='multiply')
            d.handled.add('knack.50203')
        if d.selected(19001300):
            d.modify('self_movement_multiplier',0,operation='replace')
            d.handled.add('knack.50204')
    if root==FEIQUE:
        landing=c.get('phase')==17104301 or c.get('phase_role')=='landing'
        pojun=d.selected(19002300)
        if landing and not pojun and count==1:d.modify('damage_multiplier',1.5,operation='multiply');d.handled.add('feique.single')
        if d.selected(19002200)and c.get('target_is_player')is False:
            d.modify('damage_multiplier',1.3,operation='multiply');d.handled.add('knack.50403')
        players=c.get('target_player_count')
        if pojun and type(players) is int and players>1:
            d.modify('damage_multiplier',feique_player_multiplier(players),operation='multiply');d.handled.add('knack.50404')
        if not pojun and c.get('longzhu_feique')is True and c.get('target_has_owned_soul')is True:
            d.modify('tracking_radius_add_cm',800);d.handled.add('feique.longzhu')
    if root==LINGSHE and c.get('longzhu_lingshe')is True:
        d.modify('cast_range_add_cm',200);d.handled.add('lingshe.longzhu')
    if root==BASIC and c.get('wudu_pojun_shadow')==17109010 and c.get('target_is_player') is True:
        if _low(c):d.modify('damage_multiplier',2,operation='multiply')
    if root==BASIC and d.status('shadow_cast:'+_castkey(c)):
        d.handled.update(('basic.shadow','stealth.shadow'))
    if root==SHENYI:
        pending=d.status('parasite_detonation:'+str(c.get('target')))
        if pending:
            stacks=pending['stacks'];d.modify('damage_multiplier',max(1,stacks),operation='multiply')
            d.handled.add('parasite.detonate')
            if pending['variant']==17110301 and count is not None and count>3:
                d.modify('damage_multiplier',1.5,operation='multiply');d.handled.add('knack.50004')
    if d.selected(19004200)and str(c.get('target'))in souls and d.now<souls[str(c['target'])]['until']:
        if 'wudu_soul_vulnerability'not in c.get('existing_effects',()):d.modify('damage_multiplier',1.05,operation='multiply')
        d.handled.add('knack.50803')
    if shaqi_damage_multiplier(d.profile,c.get('battle'),d.pair(9))>1:
        d.modify('damage_multiplier',1.1,operation='multiply')
        d.handled.add('soul.shaqi')


def _cast(d,c):
    root=d.root
    if c.get('accepted')is not True:return
    if d.status('baohun_second_armor'):
        d.remove_status('baohun_second_armor')
    armed=d.status('baohun_armed')
    if armed and 'armor_until' in armed and root not in ROLLS:
        d.remove_status('baohun_armed')
    if fusion.cast(d):return
    roll=root in ROLLS and c.get('movement_accepted')is True
    if roll:
        if fusion.selected(d.profile)!=fusion.QISHA:d.set_status('launch_ready',3);d.handled.add('basic.launch')
        if d.status('baohun_armed'):_baohun_release(d,'accepted_roll')
        return
    if root==STEALTH:
        old=d.status('stealth')
        if old is None:
            from native_wudu_advanced import QIANXING_MARKER,POJUN_QIANXING_MARKER
            pojun=d.selected(19002300);duration=10 if pojun else 5
            d.set_status('stealth',duration,base_until=d.now+duration,senses=0,ghost_until=d.now+1.5,
                marker=POJUN_QIANXING_MARKER if pojun else QIANXING_MARKER)
            d.action('stealth',active=True,seconds=duration);d.handled.update(('stealth.base','stealth.ghost'))
        elif (old.get('marker')!=171113 and c.get('target_in_front')is True and c.get('target_is_enemy')is True
              and type(c.get('target'))is int and c['target']>0
              and type(c.get('distance'))in(int,float)and 0<=c['distance']<=2000 and old['senses']<3):
            senses=old['senses']+1;until=old['base_until']+min(4.5,senses*1.5)
            d.own['statuses']['stealth']=dict(old,senses=senses,until=until)
            d.action('stealth',active=True,until=until,sensed_target=c['target'])
            if senses==3:d.action('target_debuff',target=c['target'],status='qinggong_lock',disable_qinggong=True,seconds=3)
            d.handled.add('stealth.sense')
        return
    stealth=d.status('stealth')
    if stealth:
        if root==BASIC:
            marker=stealth.get('marker',171110)
            if marker==171113 and (c.get('target_is_enemy') is not True or not c.get('target')
                                   or c.get('distance',701)>700):
                raise ValueError('影刺·破军需要七米内的敌对目标')
            d.set_status('shadow_cast:'+_castkey(c),5,marker=marker)
        d.remove_status('stealth');d.action('stealth',active=False,reason='accepted_martial_cast');d.handled.add('stealth.base')
    if root==BAOHUN:
        # The original first leaf carries a 1500 ms cast length. Use it as
        # the local input window while the original server scheduler is absent.
        pojun=d.selected(19002300)
        d.set_status('baohun_armed',1.5,incoming_until=d.now if pojun else d.now+.8,cast_key=_castkey(c),
                     flow=c.get('flow',0),generation=c.get('generation',0))
        if pojun:d.own['statuses']['baohun_armed']['armor_until']=d.now+1.5
        d.handled.add('baohun.second')
        if c.get('native_motion_already_owned')is not True:
            d.action('self_rush',distance_cm=300,relative='facing',require_ground=True,same_layer=True,
                     unless_existing_authorized_motion=True,local_distance=True)
            d.handled.add('baohun.rush')
    if root==BIANFU and c.get('bianfu_operation')=='open':
        d.action('cleanse_self_control');d.action('retreat',distance_cm=300,relative='backward',same_layer=True)
        d.set_status('retreat_immunity',.8);d.handled.update(('bianfu.retreat','bianfu.immunity'))
    if root==FEIQUE and not d.selected(19002300):
        d.set_status('feique_control_immunity',1);d.handled.add('feique.immunity')
        _delegate(d,'native_wudu_advanced','entry_fee_and_landing','feique.damage',no_second_charge=True)
        _delegate(d,'native_wudu_dungeon','owned_mark_pursuit','feique.tracking',radius_cm=3000)
    if root in(PHOENIX,SUOMING,KUANGFENG)and c.get('source_low_airborne')is True:
        d.modify('allow_low_airborne',1,operation='replace')
        d.handled.add({PHOENIX:'phoenix.air',SUOMING:'suoming.air',KUANGFENG:'kuang.air'}[root])
    if (root==SUOMING and type(c.get('target'))is int and c['target']>0
        and c.get('target_alive')is True and c.get('target_is_enemy')is True
        and type(c.get('distance'))in(int,float)and 0<=c['distance']<=1500):
        d.action('rush_target',target=c['target'],maximum_range_cm=1500,stop_distance_cm=150,
                 require_ground=True,same_layer=True,require_trusted_target=True,no_extra_charge=True)
        d.handled.add('suoming.rush')
    if root==PARASITE:
        if d.selected(17110101):
            if not _tail_applied(d.profile,c,17110101,64):d.modify('cooldown_delta_ms',-3000)
            d.handled.add('knack.50002')
        variant=17110301 if d.selected(17110301)else 17110201 if d.selected(17110201)else 0
        target=c.get('target')
        if type(target)is int and target>0:
            d.set_status('parasite:'+str(target),15,stacks=0,variant=variant)
            d.action('target_status',target=target,status='parasite',stacks=0,max_stacks=10,seconds=15)
            d.handled.add('parasite.implant')
            if variant==17110301:
                d.modify('cast_range_multiplier',2,operation='multiply');d.set_status('parasite_cast_armor',.8)
                d.action('control_immunity',seconds=.8,scope='self_during_cast')
                if c.get('target_alive')is True:_implant(d,dict(c,killed=False),'knack.50004')
                d.handled.add('knack.50004')
    if root==SHENYI:
        target=c.get('target');parasite=d.remove_status('parasite:'+str(target))
        if parasite:
            d.set_status('parasite_detonation:'+str(target),5,stacks=parasite['stacks'],variant=parasite['variant'])
            d.action('parasite_damage',target=target,flat=0,attack_factor=1.,attack_type='KNIFE',
                multiplier=max(1,parasite['stacks']),local_base_formula=True)
            if parasite['variant']==17110301:
                d.action('area_detonation',center_target=target,radius_cm=800,no_paralysis=True)
            else:_control(d,target,'paralysis')
            if parasite['stacks']>=10:
                _control(d,target,'knockup')
                if parasite['variant']==17110201 and c.get('target_is_player')is False:
                    d.action('extra_parasite_damage',target=target,base_damage_multiplier=1.,local_rule=True)
                    d.handled.add('knack.50003')
            d.handled.add('parasite.detonate')
        souls=d.own['counters'].setdefault('souls',{})
        mark=souls.pop(str(target),None)
        if mark:_soul_burst(d,target,mark,'activate'if d.now<mark['until']else'expiry',c)
        d.handled.add('shenyi.activate')


def _baohun_release(d,reason):
    armed=d.remove_status('baohun_armed')
    if not armed:return
    _source_action(d,BAOHUN,'authorized_followup',root=BAOHUN,skill=17101201,reason=reason,
        one_original_phase=True,original_cast_key=armed['cast_key'],flow=armed['flow'],
        generation=armed['generation'],at_position=d.context.get('position'),
        no_new_charge=True,require_original_entry_receipt=True)
    if 'armor_until' in armed:return
    _source_action(d,BAOHUN,'retreat',distance_cm=300,relative='backward',same_layer=True,
                   facing_source='current_owned_player')
    d.set_status('baohun_immunity',.5)
    d.own['statuses']['baohun_immunity']['source']=BAOHUN
    d.handled.update(('baohun.second','baohun.evade'))


def _hit_event(d,c):
    root=d.root;count=_count(c)
    if root==FEIQUE and (c.get('phase')==17104301 or c.get('phase_role')=='landing')and count==0:
        paid=c.get('paid_costs',{}).get(9)
        if type(paid)is int and paid>0 and d.once('feique_whiff:'+_castkey(c)):
            d.change(9,paid//2);d.handled.add('feique.whiff')
    players=c.get('player_target_count',0)
    if (root==FEIQUE and c.get('phase')==17104404 and d.selected(19002300)
        and c.get('target_is_player') is True and c.get('hit') is True and players>=1
        and d.once('feique_duohun:'+_castkey(c))):
        # 玩家提供每人3秒，诀要注明最多10秒。人数来自同段已提交的玩家命中。
        reduction=-min(10000,3000*players)
        _cd(d,FEIQUE,reduction)
        _cd(d,STEALTH,reduction)
        if players>=2:
            _cd(d,BAOHUN)
            d.action('superarmor_request',seconds=5,feature='knack.50404')
        d.handled.add('knack.50404')
    if not _hit(c):return
    fusion.hit(d)
    target=c['target']
    if root==BASIC:
        if c.get('phase')==17100301 or c.get('final_phase')is True:
            _cd(d,BLACK);d.handled.add('basic.final_reset')
        if d.status('shadow_cast:'+_castkey(c)):
            if d.once('shadow_hit:'+_castkey(c)+':'+str(target)):
                _cd(d,PHOENIX);_implant(d,c,'basic.shadow')
        same_launch_cast=d.own['counters'].get('launch_cast')==_castkey(c)
        if d.status('launch_ready')and(d.now>=d.own['counters'].get('launch_ready_at',0)or same_launch_cast):
            _control(d,target,'knockup',feature='basic.launch')
            # Window remains for other true targets in this same area phase.
            if not same_launch_cast:
                d.own['counters']['launch_ready_at']=d.now+10
                d.own['counters']['launch_cast']=_castkey(c)
    if root==BLACK:
        if c.get('target_dingli_broken')is True:
            if c.get('effect_owners',{}).get('wudu_player_control')=='receiver':d.handled.add('black.broken')
            else:_control(d,target,'knockdown',feature='black.broken')
        if d.selected(19001100):
            d.own['counters']['launch_ready_at']=d.now;d.set_status('launch_ready',3)
            d.handled.add('knack.50202')
    if root==LINGSHE:
        d.action('pull_target',target=target,relative='front',distance_cm=150,same_layer=True,requires_ground=True)
        d.handled.add('lingshe.pull')
        if c.get('longzhu_lingshe')is True:
            roll=c.get('proc_roll')
            if type(roll)in(int,float)and 0<=roll<.85:_implant(d,c,'lingshe.longzhu')
    if root==SUOMING:
        if fusion.selected(d.profile)!=fusion.QISHA:d.set_status('launch_ready',3);d.handled.add('suoming.launch')
        if c.get('longzhu_suoming')is True:_implant(d,c,'suoming.longzhu')
    if root==BAOHUN and not d.selected(19002300) and (c.get('phase')==17101201 or c.get('phase_role')=='second'):
        _implant(d,c,'baohun.soul')
    if root==PHOENIX:
        _control(d,target,'suppress',feature='phoenix.suppress')
        if c.get('phase')==17102601 or c.get('final_phase')is True:_implant(d,c,'phoenix.soul')
    if root==KUANGFENG:
        near=type(c.get('distance'))in(int,float)and 0<=c['distance']<=300
        if near:
            _control(d,target,'knockdown',feature='kuang.near')
            if d.selected(19003100)and c.get('target_super_armor')is False and c.get('target_control_immune')is False:
                _cd(d,LINGSHE,-2000);d.handled.add('knack.50602')
        _implant(d,c,'kuang.soul')
        blood=c.get('blood_triggered',c.get('wudu_drinking_qualified',_low(c)))
        if blood and c.get('killed')is True and c.get('target_is_elite')is True and d.once('elite:'+_castkey(c)+':'+str(target)):
            d.heal(30);_cd(d,KUANGFENG);d.handled.add('kuang.elite')
        if blood and d.selected(19003300)and d.once('blood_area:'+_castkey(c)):
            if c.get('effect_owners',{}).get('wudu_blood_area')!='player_receiver':
                d.action('area_damage_from_committed_hit',center_target=target,radius_cm=500,
                         exclude_targets=[target],damage=c['damage'],local_scale=1.)
            d.action('stat_lease',feature='knack.50604',target=d.actor,seconds=20,external_attack_multiplier=1.1)
            d.handled.add('knack.50604')
    if root==FEIQUE:
        if c.get('phase')==17104404 and d.selected(19002300) and c.get('target_is_player') is False and not c['killed']:
            # 原受方832动作以GeneralHurt播放2秒，本地NPC硬直对齐该时段。
            _control(d,target,'hit_stun',seconds=2,feature='knack.50404')
        if d.selected(19002100):_control(d,target,'knockup',feature='knack.50402')
        if not d.selected(19002300) and c.get('longzhu_feique')is True and count is not None and count>1:
            d.set_status('feique_reduction',6,reduction=min(.6,.12*(count-1)));d.handled.add('feique.longzhu')
    if root==SHENYI:
        pending=d.status('parasite_detonation:'+str(target))
        if pending and pending['variant']==17110301 and count is not None and count>3 and d.once('parasite_full:'+_castkey(c)):
            d.change(9,d.pair(9)[1]);d.handled.add('knack.50004')
    parasite=d.status('parasite:'+str(target))
    if parasite and root not in(PARASITE,SOUL,CHUANFENG,STEALTH,BIANFU)and c.get('killed')is False:
        parasite['stacks']=min(10,parasite['stacks']+1)
        d.own['statuses']['parasite:'+str(target)]=parasite
        d.action('target_status',target=target,status='parasite_depth',stacks=parasite['stacks'],until=parasite['until'])
        d.handled.add('parasite.stacks')
    if c.get('killed')is True:
        d.own['counters'].get('souls',{}).pop(str(target),None)
        d.remove_status('parasite:'+str(target))


def _incoming(d,c):
    ordinary=c.get('incoming_ordinary')is True and c.get('bypass_immunity')is not True
    ghost=d.status('stealth');immune=(d.status('retreat_immunity')or d.status('baohun_immunity'))
    if ordinary and(immune or ghost and d.now<ghost['ghost_until']):
        d.modify('damage_multiplier',0,operation='replace')
        d.modify('immune_control',1,operation='replace')
        if ghost and d.now<ghost['ghost_until']:
            d.modify('wudu_ghost_prevent_dingli_damage',1,operation='replace')
        d.handled.add('stealth.ghost'if ghost else'bianfu.immunity'if d.status('retreat_immunity')else'baohun.evade')
    elif c.get('hit')is True and type(c.get('damage'))is int and(c['damage']>0 or ghost and ghost.get('fusion_source')==fusion.QISHA):
        if ghost and ghost.get('marker')!=171113:
            d.remove_status('stealth');_source_action(d,ghost.get('fusion_source',STEALTH),'stealth',active=False,reason='actual_incoming_hit')
            d.handled.add('stealth.base')
        armed=d.status('baohun_armed')
        if armed and d.now<armed['incoming_until']:_baohun_release(d,'actual_incoming_hit')
    armed=d.status('baohun_armed')
    if (armed and d.now<armed.get('armor_until',0)) or d.status('baohun_second_armor'):
        d.modify('immune_control',1,operation='replace');d.handled.add('knack.50404')
    if d.status('feique_control_immunity')or d.status('parasite_cast_armor'):
        d.modify('immune_control',1,operation='replace')
        d.handled.add('feique.immunity'if d.status('feique_control_immunity')else'knack.50004')
    reduction=d.status('feique_reduction')
    if reduction:d.modify('damage_multiplier',1-reduction['reduction'],operation='multiply');d.handled.add('feique.longzhu')


def _tick(d,c):
    facts=c.get('targets',{})
    if isinstance(facts,list):facts={str(r['actor']):r for r in facts}
    souls=d.own['counters'].setdefault('souls',{})
    for target,mark in list(souls.items()):
        view=facts.get(target,facts.get(int(target)))if isinstance(facts,dict)else None
        if view and view.get('alive')is False:souls.pop(target,None);continue
        if d.now<mark['until']:continue
        if view and view.get('alive')is True and view.get('enemy')is True and view.get('visible')is True:
            _soul_burst(d,int(target),mark,'expiry',view);souls.pop(target,None)
        elif d.now>mark['until']+1:souls.pop(target,None)
    d.own['counters'].pop('bleeds',None)  # 清除旧版黑雾七杀留在角色身上的跳伤计时。
    if SOUL in d.profile.get('skills',())and c.get('battle')is True and d.pair(9)[0]==d.pair(9)[1]>0:
        _source_action(d,SOUL,'conditional_stat_buff',buff_id=171087,external_attack_multiplier=1.1,
                 speed_multiplier=1.2,refresh_seconds=1,
                 expires_when='not_in_battle_or_pool_not_full',native_id_proved=True)
        d.own['counters']['shaQi_active']=True
        d.handled.add('soul.shaqi')
    elif d.own['counters'].get('shaQi_active'):
        _source_action(d,SOUL,'remove_conditional_stat_buff',buff_id=171087,owned_only=True)
        d.own['counters']['shaQi_active']=False;d.handled.add('soul.shaqi')


def evaluate(event,profile,state,context):
    if profile.get('id')!=CAREER:return None
    if event not in('cast','hit','incoming','tick','before_damage','reset'):raise ValueError('Unknown Wudu mechanic event')
    root=context.get('root');roll=root in ROLLS and context.get('movement_accepted')is True
    if event in('cast','hit','before_damage')and root not in profile.get('skills',())and not roll:return None
    if event in('cast','hit','before_damage')and root not in ROOTS and not roll:return None
    if event=='cast'and root in(SOUL,CHUANFENG):return None
    c=dict(context)
    if event=='tick'and not c.get('event_id'):c['event_id']='tick:'+str(math.floor(c['now']*1000))
    d=Draft(event,profile,state,c)
    if d.actor<=0 or d.pair(0)[0]<=0 and event not in('reset','tick'):return None
    if d.own.get('scope')not in(None,list(d.scope)):
        d.data[str(CAREER)]=dict(statuses={},once=[],counters={},scope=list(d.scope));d.own=d.data[str(CAREER)];d.duplicate=False
    d.own['scope']=list(d.scope)
    for gid in GROUPS:d.selected(gid)
    for start in range(0,18,3):
        if sum(gid in profile.get('_knack_deco_groups',())for gid in GROUPS[start:start+3])>1:
            raise ValueError('Conflicting current Wudu Knack forms')
    if event=='reset':
        d.data[str(CAREER)]=dict(statuses={},once=[],counters={},scope=list(d.scope));d.own=d.data[str(CAREER)];d.duplicate=False
        d.action('revoke_wudu_mechanic_sources',scope=list(d.scope),no_resource_credit=True)
    elif event=='tick'and d.pair(0)[0]==0:
        d.data[str(CAREER)]=dict(statuses={},once=[],counters={},scope=list(d.scope));d.own=d.data[str(CAREER)]
        d.action('revoke_wudu_mechanic_sources',scope=list(d.scope),no_resource_credit=True)
    elif not d.duplicate:
        if event=='cast':_cast(d,c)
        elif event=='hit':_hit_event(d,c)
        elif event=='before_damage':_before(d,c)
        elif event=='incoming':_incoming(d,c)
        elif event=='tick':_tick(d,c)
    return d.finish()


def feature_matrix():
    return [dict(feature_id=f,root=r,description=desc,owner=owner,
        status='pure_candidate_owner_adapter_pending'if owner=='new'else'existing_owner_delegation',
        runtime_executed_by_this_module=False,source='current visible skill/KnackCfg description',
        policy=POLICY)for f,r,desc,owner in FEATURES]

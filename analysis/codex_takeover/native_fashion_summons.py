"""当前角色的时装召唤物，复用原地形/空间查询与Store边界。"""
from contextlib import nullcontext
from dataclasses import replace
from functools import lru_cache
import copy,hashlib,math,secrets,struct,time
import fashion_bonfire_resources as bonfire
import fashion_jiujiule as jiujiule
import fashion_fish_skills as fish
import fashion_fold_cloud_resources as fold_cloud
import fashion_yulun_resources as yulun
import fashion_duck_dance as duck_dance
import fashion_spirit_formation as spirit
import fashion_red_bean_rest as red_bean
import fashion_xiangsi as xiangsi
import fashion_carp as carp
import fashion_star_stack as star_stack
import fashion_knights as knights
import fashion_clock_rabbit as clock_rabbit
import fashion_couch as couch
import fashion_wenxin as wenxin
import fashion_wenxin_reading as wenxin_reading
import fashion_ruxi as ruxi
import fashion_zhuoji as zhuoji
import fashion_sheyue as sheyue
import fashion_sheyue_firing as sheyue_firing
import fashion_sheyue_flight as sheyue_flight
import fashion_sheyue_passenger as sheyue_passenger
import fashion_dance_mat as dance_mat
import fashion_moonlight as moonlight
import fashion_panda_bamboo as bamboo
import fashion_pet_fishing as pet_fishing
import fashion_mount_charge as mount_charge
import fashion_peanut as peanut
import fashion_liuli as liuli
import fashion_bamboo_motion as bamboo_motion
import fashion_lotus_aircraft as lotus
import fashion_shangwan as shangwan
import fashion_ground_passenger as ground_passenger
import fashion_picnic as picnic
import fashion_mahjong as mahjong
import fashion_mahjong_table as mahjong_table
import fashion_multi_duet as duet
import fashion_multi_interact as multi
import fashion_multi_performance as solo
import fashion_truth_feather as feather
import fashion_truth_feather_guest as feather_guest
import fashion_truth_feather_recruit as feather_recruit
import fashion_rest_drag as rest_drag
import fashion_zengyou as zengyou
import fashion_swing_exit as swing_exit
import fashion_child_companion as child_companion
from fashion_panda_resources import ROOT,POLICY,LEASE_MS,material,points
from fashion_pendant_resources import (FUZHAO, INTERACTIVE, INTERACTIVE_POLICY,
    POLICY as PENDANT_POLICY, SOURCES as SIMPLE_PENDANTS, SPELLS as PENDANTS, material as pendant_material)
from fashion_placement_bridge import FASHION_GROUND_SKILLS as GROUND_SKILLS,SELF_SUMMON_SKILLS as PLACEMENT_SELF_SUMMONS
from native_skill_target_point import decode as decode_point
from native_fashion_spatial_cast import point as physical_point
from skill_protocol import decode_cast_request,build_cast_visual_probe
from skill_support import SKILL_RESTRICTED,build_cast_failure
from native_system_chat import build_system_chat
from native_skill_cooldowns import binding,build_skill_cooldown
from cooldown_protocol import CooldownRow,build_cooldown_instance,decode_cooldown
from npc_protocol import NpcSpawn,build_npc_spawn,build_npc_leave
from native_buff_protocol import BUFF_REMOVE_REQUEST,build_buff_add,build_buff_remove,decode_buff_remove_request

IMMEDIATE_SELF_SUMMONS=frozenset((FUZHAO,clock_rabbit.ROOT,moonlight.ROOT))
RELATIVE_GROUND_SUMMONS=frozenset((red_bean.ROOT,star_stack.ROOT))
HEIGHT_ONLY_SUMMONS=RELATIVE_GROUND_SUMMONS|{peanut.ROOT}
SELF_SUMMON_SKILLS=PLACEMENT_SELF_SUMMONS|RELATIVE_GROUND_SUMMONS
STAGE_ACTIONS={**dict.fromkeys((wenxin.STAGE,wenxin.INVITE,wenxin.JOIN,*wenxin_reading.ACTIONS),('问心',wenxin.interact)),
               child_companion.SPELL:(child_companion.NAME,child_companion.cast),
               xiangsi.LEAN:(xiangsi.NAME,xiangsi.lean),
               carp.INTERACT:(carp.NAME,carp.interact),
               feather.LEAVE:(feather.NAME,feather.leave),
               bamboo.ACTION:('夺笋',bamboo.cast),
               pet_fishing.ROOT:(pet_fishing.NAME,pet_fishing.cast),
               mount_charge.ROOT:(mount_charge.NAME,mount_charge.cast),
               star_stack.JOIN:(star_stack.NAME,star_stack.join),
               knights.FLOWERS:('世界与花',knights.flowers),
               ruxi.SING:('入戏',ruxi.sing),
               **dict.fromkeys(sheyue_flight.ACTIONS,('射月',sheyue_flight.action)),
               **dict.fromkeys((sheyue.CONTROL,sheyue.INVITE,sheyue.SIT,*sheyue.FIRE,sheyue.WASH),
                               ('射月',sheyue_passenger.interact)),
               **dict.fromkeys(ruxi.REACTIONS,('入戏',ruxi.react))}
PROP_PARENTS=dict.fromkeys(fold_cloud.PROPS,fold_cloud.ROOT)|dict.fromkeys(picnic.PROPS,picnic.ROOT)
PROP_PERMITS={fold_cloud.ROOT:fold_cloud.PLACEMENT_BUFF,picnic.ROOT:picnic.PLACEMENT_BUFF}
GCD_SUMMONS=knights.CALLS|{FUZHAO,red_bean.ROOT,xiangsi.ROOT,zengyou.ROOT,jiujiule.ROOT,duck_dance.ROOT,bonfire.ROOT,clock_rabbit.ROOT,fold_cloud.RHINO,
    *INTERACTIVE,multi.SWING,fish.ROOT,zhuoji.ROOT,yulun.ROOT,lotus.ROOT,ROOT,dance_mat.ROOT,
    20182667,20182863,20201310,*multi.TEETERBOARD_MODES}
NONZERO_GROUP_SUMMONS=frozenset((yulun.ROOT,lotus.ROOT,*multi.TEETERBOARD_MODES))
SEATED_INVITE_ROOTS=(picnic.TABLE,zengyou.ROOT,*duet.PERFORM)


@lru_cache(maxsize=len(GROUND_SKILLS)+len(SELF_SUMMON_SKILLS)+4)
def summon_resources(spell,gender=0):
    if spell == bonfire.ROOT: return bonfire.material()
    if spell == jiujiule.ROOT: return jiujiule.material()
    if spell == fold_cloud.RHINO: return fold_cloud.rhino_material()
    if spell == fold_cloud.ROOT or spell in fold_cloud.PROPS: return fold_cloud.material(spell)
    if spell == fish.ROOT: return fish.material()
    if spell == yulun.ROOT: return yulun.material()
    if spell == dance_mat.ROOT: return dance_mat.material()
    if spell == moonlight.ROOT: return moonlight.material()
    if spell == red_bean.ROOT: return red_bean.material()
    if spell == xiangsi.ROOT: return xiangsi.material()
    if spell == carp.ROOT: return carp.material()
    if spell == peanut.ROOT: return peanut.material()
    if spell == star_stack.ROOT: return star_stack.material()
    if spell in knights.CALLS: return knights.material(spell)
    if spell == lotus.ROOT: return lotus.material()
    if spell in multi.ROOTS: return multi.material(spell)
    if spell==picnic.ROOT or spell in picnic.PROPS:return picnic.material(spell)
    if spell in duck_dance.SPELLS: return duck_dance.material(spell)
    if spell==clock_rabbit.ROOT: return clock_rabbit.material(gender)
    if spell != ROOT: return pendant_material(spell)
    return dict(material(), name='竹悠悠', parents=(20186052,20186053,20186054),
                lease_ms=LEASE_MS, policy=POLICY, remove_birth_on_leave=False)


def prepare_cast_state(entry,row,scope,sample,store,*,anchor=None,precast=False,logic=False,on_operation=None,target=None):
    before=entry.fresh_state(scope);state=copy.deepcopy(before);status=[]
    worker=copy.copy(entry);worker.state=state
    from native_basic_attacks import interrupt
    interrupt(state)
    context=dict(scope=scope,powers=store.state.powers,literal_book_root=row['id'] if anchor is None else anchor)
    if sample is not None:
        context.update(position=tuple(sample['physical_position'])+(sample['position'][3],),
                       wire_position=tuple(sample['position']))
        battle=sample.get('native_status',{}).get('battle',{})
        if battle.get('known')is True:context['battle']=battle['value']
    if target is not None:context['target']=target
    if row['id']==shangwan.BAMBOO_JUMP:
        buffs=shangwan.bamboo_material()['buffs']
        context['cosmetic_stack_caps']={bid:buffs[bid]['definition']['max_stack'] for bid in ('400640','400647')}
    if precast:
        for frame in row['functions']['PreCastFunc']['frames']:
            if (any(op['operation_name']=='BlockEvent' for op in frame['operations'])
                    and worker.condition(frame['conditions'],state,context)):
                raise ValueError('original_cosmetic_PreCastFunc_blocked')
        worker.operations(row,'PreCastFunc',state,context,status,on_operation=on_operation)
    from native_common_skills import apply_skill_out
    apply_skill_out(worker,row,state,context,status,prior_state=before,recipient=entry)
    from literal_skill_books import outgoing
    outgoing(entry,row,state,context,status,before)
    if logic:
        from fashion_shangwan import BAMBOO_DISMOUNT, MOUNTED_SUMMONS, clear_bamboo_stages
        from native_mount_status import bind_fashion_ride
        mounted = MOUNTED_SUMMONS.get(row['id'])
        worker.operations(dict(row,literal_book_source=True,shangwan_mount=mounted is not None),'LogicFunc',state,context,status,on_operation=on_operation)
        if mounted is not None:
            bind_fashion_ride(worker,state,mounted)
        if row['id']==BAMBOO_DISMOUNT:
            clear_bamboo_stages(worker,state,status)
    from fashion_temporary_skills import changes
    status.extend(changes(entry,before,state))
    from fashion_speed_skills import stage
    return stage(entry,state,context,status),worker.serial,status


def add_owned_buff(entry,state,serial,packets,spell,buff,duration,*,anchor,layers=1):
    worker=copy.copy(entry);worker.state=state;worker.serial=serial
    worker.add_buff(state,entry.actor,buff,duration,packets,literal_book=True,layers=layers)
    if worker.serial==serial:raise ValueError('当前状态无法施加召唤所需效果')
    row=state['buffs'][str(entry.actor)][str(buff)]
    row['literal_book_source']=spell;row['literal_book_anchor']=anchor
    return worker.serial


def has_prop_permit(group,entry,state,now):
    owner,buff,serial=group['owned_buffs'][0]
    if entry is not owner or state is None:return False
    marker=state['buffs'].get(str(entry.actor),{}).get(str(buff))
    return marker is not None and marker['serial']==serial and marker['until']>now


class FashionSummons:
    default_spell=ROOT

    def __init__(self,coordinator,terrain,emit,*,clock=time.monotonic):
        self.c=coordinator;self.terrain=terrain;self.emit=emit;self.clock=clock
        self.placement=None
        self.pending=None;self.groups={};self.cooldowns={};self.seen={};self.serial=0
        self.mahjong_seat=None
        self.mahjong_watch=None
        self.dance_offer=None
        self._performance_gcd=None
        self.performance_gcd_records={}
        self.shared_group_records={}
        self.shared_group_sources={}
        self.guest_performance=None
        self.feather_guest=None
        self.jinlan_fallbacks={}
        self.star_member=None
        self.swing_exit=None
        self.sheyue_flight=None
        self.sheyue_guest_launch=None
        self.bamboo_motion=None
        self.child_companion=None
        from fashion_child_delivery import Delivery as ChildDelivery
        self.child_delivery=ChildDelivery(self)

    @property
    def performance_gcd(self):
        return self._performance_gcd

    @performance_gcd.setter
    def performance_gcd(self,value):
        if value is not None:
            actor,until,total=value
            self.performance_gcd_records[actor]=(until,total)
        self._performance_gcd=value

    @property
    def group(self):
        return self.groups.get(self.default_spell)

    @group.setter
    def group(self,value):
        if value is None:self.groups.pop(self.default_spell,None)
        else:self.groups[self.default_spell]=value

    def _scope(self):
        c=self.c
        if not c.scene_ready or not c.role or not c.npcs or len(c.active)<3:return None
        return c.role['actor_id'],c.npcs.map_id,c.npcs.scene,c.instance_id

    def _online_team(self):
        from native_raid_team import RaidTeam
        team=self.c.team
        return team if type(team)is RaidTeam and not team.detached else None

    def share_rest_summon(self, group):
        team = self._online_team()
        if team is not None:
            with team.registry.lock:
                team.registry.rest_summons.register(team.lease, group, self.clock)

    def _seated_invite(self, team, scope, host, invitee, slot):
        invites = team.registry.interaction_invites
        with team.registry.lock:
            guest = self.guest_performance
            room_owner = None
            for root in SEATED_INVITE_ROOTS:
                group = self.groups.get(root)
                if group is not None and group['room'].host == host:
                    if group['scope'] != scope:
                        return False
                    performance = group.get('performance')
                    performer = group['stage']['entry']
                    break
            else:
                if guest is None or guest.group['room'].host != host:
                    return None
                root = solo.START[guest.join_spell]
                if root not in SEATED_INVITE_ROOTS:
                    return None
                if guest.guest_scope != scope:
                    return False
                group, performance = guest.group, guest.joined
                performer = performance['entry']
                room_owner = (guest.owner, guest.owner_scope)
            now = self.clock()
            if performance is None or group.get('room_closed') or now >= group['until']:
                return False
            room = group['room']
            seat = room.slot_of(scope[0])
            entry = self.c.active[0].entry_skills
            if not seat or performer is not entry:
                return False
            state = entry.fresh_state(scope)
            waiting = None
            if root == picnic.TABLE:
                if slot == -1:
                    available = multi.free_slots(room)
                    if len(available) != 1:
                        return False
                    slot, = available
                if not solo.bound_live(entry, state, performance['pose'], now):
                    return False
                row = picnic.source()['rows'][str(picnic.INVITE)]
            else:
                binding = duet.waiting_seat(group, scope[0], root)
                if binding is None or binding[0] != scope:
                    return False
                invitation_slot = multi.seated_invitation_slots().get((room.kind, seat))
                if invitation_slot is None or slot != invitation_slot[0]:
                    return False
                _, skill = invitation_slot
                waiting = (root, binding)
                row = solo.source()['rows'][str(skill)]
            sample = self.terrain.player_sample(scope[2], scope[0], scope[1])
            battle = sample.get('native_status', {}).get('battle', {}) if sample else {}
            if battle.get('known') is not True:
                return False
            powers = self.c.active[2].store.state.powers
            context = dict(scope=scope, powers=powers, battle=battle['value'])
            if waiting is not None:
                target = team.registry.peers.get(team.registry.actors.get(invitee))
                if target is None:
                    return False
                context.update(literal_book_root=root, multi_interact_guest=room_owner is not None,
                               target=invitee, owned_duet_target=dict(gender=target.member['gender']))
            try:
                entry.check(row, state, context)
                if waiting is not None:
                    for frame in row['functions']['PreCastFunc']['frames']:
                        # 目标的状态由目标连接在投递和入座时检查。
                        if (frame['conditions'][0]['operation_name'] == 'IsGender'
                                and entry.condition(frame['conditions'], state, context)):
                            return False
            except ValueError:
                return False
            team._publish()
            if room_owner is not None and not invites.current(team.lease, scope, guest):
                return False
            return invites.invite(team.lease, scope, group, invitee, slot, room_owner=room_owner,
                                  radius=row['selection']['distanceMax'], waiting=waiting)

    def _performance(self,packet,scope,spell,flow):
        team=self._online_team()
        with team.registry.lock if team is not None else nullcontext():
            invitation=None
            root=solo.action_root(self,spell)
            if team is not None and root in multi.PEER_ROOTS:
                invites=team.registry.interaction_invites
                if spell in solo.START:
                    request=decode_cast_request(packet)
                    host=request['selected_target_id']
                    if not host and request['target_type'] in (1,5):host=int(request['target_raw'],16)
                    if not host and spell==dance_mat.START:host=dance_mat.target_hint(self,scope)
                    invitation=invites.find(team.lease,scope,host,spell,entry=self.c.active[0].entry_skills)
                elif self.guest_performance is not None and solo.START[self.guest_performance.join_spell]==root:
                    invitation=self.guest_performance
                    if not invites.current(team.lease,scope,invitation):
                        raise ValueError('当前演出场地已关闭')
                packets=solo.action(self,packet,scope,spell,flow,invitation=invitation)
                group=invitation.group if invitation is not None else self.groups[root]
                opening=None
                if spell in solo.START:
                    performer=invitation.joined if invitation is not None else group['performance']
                    opening=(scope[0],*performer['pose'])
                public = packets
                if spell == solo.SWING_LEAVE and self.c.fashion_youyu is not None:
                    own = self.c.active[0].entry_skills.state['buffs'][str(scope[0])]
                    # The actor view tracks these instances after the seat is released.
                    actor_buffs = {bytes.fromhex(own[str(buff)]['literal_native_add'])
                                   for buff in (solo.SWING_DISMOUNT, solo.LOCK)}
                    public = [packet for packet in packets if packet not in actor_buffs]
                invites.publish(team.lease.token,group,public,participant=invitation,opening=opening)
                if root==dance_mat.ROOT and spell in solo.START:
                    packets.extend(dance_mat.clear_offer(self,scope))
                return packets
            packets=solo.action(self,packet,scope,spell,flow)
            if root==dance_mat.ROOT and spell in solo.START:
                packets.extend(dance_mat.clear_offer(self,scope))
            return packets

    def _check(self,scope,point,data):
        if self._scope()!=scope:raise ValueError('角色或场景已改变')
        c=self.c;store=c.active[2].store
        row=data['root'];spell=row['id'];name=data['name']
        learned_spell=duck_dance.ROOT if spell==duck_dance.ACTION else spell
        if spell in multi.TEETERBOARD_MODES or spell==shangwan.SNOWBALL_START:learned_spell=shangwan.ROOT
        learned_spell=PROP_PARENTS.get(spell,learned_spell)
        learned=c.profile.get('_literal_book_skills',())
        if learned_spell not in learned:raise ValueError('尚未学习'+name)
        if spell==shangwan.SNOWBALL_START and shangwan.equipped(c) is not shangwan.SNOWBALL:
            raise ValueError('请穿戴吟风·大大雪球')
        if spell in fold_cloud.PROPS and spell not in learned:
            raise ValueError('尚未学会这个折纸动物')
        if spell==fold_cloud.RHINO and not fold_cloud.owned_props(learned):
            raise ValueError('请先学会一个折纸动物')
        if store.state.powers[0][0]<=0:raise ValueError('角色已重伤')
        if store.state.travel.get('pending')is not None:raise ValueError('正在切换地图')
        if self.clock()<self.cooldowns.get((scope[0],spell),0):raise ValueError(name+'尚在冷却')
        if (learned_spell in PROP_PERMITS or spell in GCD_SUMMONS) and spell!=picnic.TABLE and self.clock()<self.cooldowns.get((scope[0],0),0):
            raise ValueError(name+'动作尚在公共冷却')
        if spell in NONZERO_GROUP_SUMMONS:
            for group in binding(spell)['groups']:
                if group['id'] and self.clock()<self.cooldowns.get((scope[0],group['id']),0):
                    raise ValueError(name+'动作尚在共享冷却')
        sample=self.terrain.player_sample(scope[2],scope[0],scope[1])if self.terrain else None
        if sample is None or (point is not None and sample['position'][3]!=point['terrain_layer']):
            raise ValueError('无法确认当前地面位置')
        battle=sample.get('native_status',{}).get('battle',{})
        if battle.get('known')is not True and spell!=red_bean.ROOT:raise ValueError('暂时无法确认角色状态')
        entry=c.active[0].entry_skills
        context=dict(scope=scope,powers=store.state.powers,battle=battle.get('value'),literal_book_root=learned_spell,
            position=tuple(sample['physical_position'])+(sample['position'][3],),wire_position=tuple(sample['position']))
        state=entry.fresh_state(scope);entry.check(row,state,context)
        if spell==red_bean.ROOT:red_bean.check(entry,row,state,context)
        if spell in multi.TEETERBOARD_MODES:
            menu=state['buffs'].get(str(entry.actor),{}).get(str(shangwan.TEETERBOARD_MENU))
            if (shangwan.equipped(c) is not shangwan.TEETERBOARD or menu is None
                or menu.get('literal_book_source')!=shangwan.TEETERBOARD.summon
                or menu.get('literal_book_anchor')!=shangwan.ROOT):
                raise ValueError('请穿戴不争高低并先使用赏玩')
        if spell in PROP_PARENTS:
            parent=self.groups.get(learned_spell)
            if parent is None or parent['scope']!=scope or self.clock()>=parent['until']:
                raise ValueError('本次摆件场景已结束')
            if not has_prop_permit(parent,entry,state,self.clock()):
                raise ValueError('当前角色没有摆件许可')
            if learned_spell==fold_cloud.ROOT and fold_cloud.placed_props(parent)>=fold_cloud.MAX_PROPS:
                raise ValueError('本次折云最多摆放十个摆件')
        if spell==duck_dance.ACTION:
            parent=self.groups.get(duck_dance.ROOT)
            marker=state['buffs'].get(str(entry.actor),{}).get(str(duck_dance.OWNER_BUFF))
            if (parent is None or self.clock()>=parent['until'] or marker is None or not entry.handles(spell)
                or parent['owned_buff']!=(entry,duck_dance.OWNER_BUFF,marker['serial'])):
                raise ValueError('当前没有可用的鸭鸭留声机')
        from literal_skill_books import before_cast
        before_cast(entry,row,state,context)
        from native_common_skills import apply_skill_out
        worker=copy.copy(entry);worker.state=state
        apply_skill_out(worker,row,state,context,[],prior_state=copy.deepcopy(state),recipient=entry)
        radius=row['selection']['range'] if spell==peanut.ROOT else row['selection']['distanceMax']
        if (point is not None and
            math.hypot(point['x']-sample['physical_position'][0],point['y']-sample['physical_position'][1])>radius):
            raise ValueError('所选位置超出施放距离')
        return sample

    def _install_shared_groups(self,actor,cd_binding,now):
        rows=[CooldownRow(0,group['id'],int(group['duration_ms']),int(group['duration_ms']))
              for group in cd_binding['groups']if group['id'] and group['duration_ms']>0]
        if not rows:return []
        packet=build_cooldown_instance(rows)
        for row in rows:
            until=now+row.total/1000
            self.cooldowns[(actor,row.id)]=until
            # 回执总时长绑定本次提交；门禁仍只读统一cooldowns截止账本。
            self.shared_group_records[(actor,row.id)]=(until,row.total)
            self.shared_group_sources[(actor,row.id)]=(cd_binding['id'],until,row.total)
        return [packet]

    def _reject(self,spell,flow,reason):
        if spell==fish.ROOT or spell in fish.ACTIONS:name,policy=fish.NAME,fish.POLICY
        elif spell in couch.ACTIONS:name,policy='享榻',INTERACTIVE_POLICY
        elif spell in STAGE_ACTIONS:name,policy=STAGE_ACTIONS[spell][0],INTERACTIVE_POLICY
        elif spell in (feather_guest.JOIN,*feather_recruit.ACTIONS):name,policy=feather.NAME,multi.POLICY
        elif spell in rest_drag.ACTIONS:name,policy=rest_drag.ACTIONS[spell][-1],multi.POLICY
        elif spell in solo.ACTIONS:name,policy=multi.source()[solo.ACTIONS[spell]]['name'],multi.POLICY
        elif spell==yulun.ROOT:name,policy=yulun.NAME,yulun.POLICY
        elif spell==bonfire.ROOT:name,policy=bonfire.NAME,bonfire.POLICY
        elif spell==jiujiule.ROOT:name,policy=jiujiule.NAME,jiujiule.POLICY
        elif spell==fold_cloud.RHINO:name,policy=fold_cloud.RHINO_NAME,fold_cloud.rhino_material()['policy']
        elif spell==fold_cloud.ROOT or spell in fold_cloud.PROPS:name,policy=fold_cloud.NAME,fold_cloud.POLICY
        elif spell==picnic.ROOT or spell in picnic.PROPS:name,policy=picnic.NAME,picnic.POLICY
        elif spell==dance_mat.ROOT:name,policy=dance_mat.NAME,dance_mat.POLICY
        elif spell==moonlight.ROOT or spell in moonlight.ACTIONS:name,policy=moonlight.NAME,moonlight.POLICY
        elif spell==red_bean.ROOT:name,policy=red_bean.NAME,red_bean.POLICY
        elif spell==xiangsi.ROOT:name,policy=xiangsi.NAME,xiangsi.POLICY
        elif spell==carp.ROOT:name,policy=carp.NAME,carp.POLICY
        elif spell==peanut.ROOT:name,policy=peanut.NAME,peanut.POLICY
        elif spell==star_stack.ROOT:name,policy=star_stack.NAME,star_stack.POLICY
        elif spell in knights.CALLS:name,policy=knights.NAME,knights.POLICY
        elif spell==lotus.ROOT:name,policy=lotus.NAME,lotus.POLICY
        elif spell in shangwan.GALLOP_SPELLS:name,policy='疾驰',shangwan.POLICY
        elif spell==shangwan.ROOT or spell in shangwan.CASTS|shangwan.LEAVES:name,policy=shangwan.NAME,shangwan.POLICY
        elif spell in mahjong.ACTIONS:name,policy=mahjong.NAME,mahjong.POLICY
        elif spell in (*mahjong_table.JOIN,mahjong_table.LEAVE):name,policy='雀牌桌',multi.POLICY
        elif spell in multi.ROOTS:name,policy=multi.source()[spell]['name'],multi.POLICY
        elif spell in duck_dance.SPELLS:name,policy=duck_dance.NAME,duck_dance.POLICY
        elif spell==clock_rabbit.ROOT:name,policy=clock_rabbit.NAME,clock_rabbit.POLICY
        elif spell in shangwan.BOOK_NAMES:name,policy=shangwan.BOOK_NAMES[spell],shangwan.POLICY
        elif spell in (shangwan.SWORD_BOOST,shangwan.SWORD_GETOFF):name,policy='御剑',shangwan.POLICY
        elif spell==ROOT:name,policy='竹悠悠',POLICY
        elif spell in INTERACTIVE:name,policy=INTERACTIVE[spell][0],INTERACTIVE_POLICY
        else:name,policy=SIMPLE_PENDANTS[spell][0],PENDANT_POLICY
        self.emit('fashion_summon_rejected',spell=spell,flow=flow,reason=str(reason),policy=policy)
        text={'original_NeedsStatusFunc_blocked':'当前状态或地图无法使用'+name,
              'original_NeedsCostExtraFunc_blocked':'内息不足，无法使用'+name,
              'original_cosmetic_PreCastFunc_blocked':'当前姿态无法使用'+name,
              'original_owned_Buff_SkillOut_blocked':'当前姿态无法使用'+name,
              'original_cosmetic_SkillOutFunc_blocked':'当前姿态无法使用'+name}.get(str(reason),str(reason))
        return [build_cast_failure(spell,flow),build_system_chat('【'+name+'】'+text,server_time=int(time.time()))]

    def _dismiss_owned_buff(self,packet):
        try:
            buff,serial,_=decode_buff_remove_request(packet)
        except ValueError:
            return []
        if buff in (pet_fishing.ASSIST,liuli.POSE):
            scope=self._scope()
            if scope is None or int.from_bytes(packet[16:24],'big')!=scope[0]:return []
            dismiss = liuli.dismiss if buff==liuli.POSE else pet_fishing.dismiss
            return dismiss(self.c.active[0].entry_skills,scope,serial)
        root={ruxi.READY:ruxi.ROOT,carp.PERMIT:carp.ROOT}.get(buff)
        if root is None:return None
        scope=self._scope();group=self.groups.get(root)
        if (scope is None or group is None or group['scope']!=scope
                or int.from_bytes(packet[16:24],'big')!=scope[0]):
            return []
        entry=self.c.active[0].entry_skills
        binding=(entry,buff,serial)
        if entry.scope!=scope or binding not in group['owned_buffs']:return []
        owned=entry.state['buffs'].get(str(entry.actor),{})
        row=owned.get(str(buff))
        if row is None or row['serial']!=serial:return []
        del owned[str(buff)]
        entry.state['version']+=1
        group['owned_buffs']=tuple(row for row in group['owned_buffs'] if row!=binding)
        return [build_buff_remove(entry.actor,buff,serial)]

    def handle(self,mid,packet):
        if mid==BUFF_REMOVE_REQUEST:return self._dismiss_owned_buff(packet)
        if mid in mahjong_table.REQUESTS:
            return mahjong_table.request(self,mid,packet)
        if mid in ground_passenger.REQUESTS:
            team=self._online_team()
            if team is not None:
                packets=team.registry.ground_passengers.handle(self,team.lease,self._scope(),mid,packet)
                if packets is not None:return packets
        packets=shangwan.handle(self,mid,packet)
        if packets is not None:return packets
        if mid in (lotus.GETON_REQUEST,lotus.GETOFF_REQUEST,lotus.TAKE_SEAT_REQUEST,
                   lotus.INVITE_REQUEST,lotus.INVITE_ANSWER,lotus.ACTION_REQUEST,
                   lotus.GETIN_REQUEST,lotus.GETIN_ANSWER):
            return self._lotus_request(mid,packet)
        if mid in (multi.INVITE,multi.QUERY,multi.APPLY,multi.AUTHORIZE):
            scope=self._scope()
            if scope is None or int.from_bytes(packet[16:24],'big')!=scope[0]:return []
            try:
                if mid==multi.INVITE:host,invitee,slot=multi.invite_fields(packet)
                elif mid==multi.AUTHORIZE:host,invitee=multi.authorization_fields(packet)
                else:host=multi.request_host(mid,packet)
            except ValueError:return []
            now=self.clock()
            team=self._online_team()
            if mid==multi.APPLY:
                if team is None:return [multi.apply_reply(-1)]
                team._publish()
                applied=team.registry.interaction_invites.apply(team.lease,scope,host)
                return [multi.apply_reply(0 if applied else -1)]
            if mid==multi.INVITE and team is not None:
                sent=self._seated_invite(team,scope,host,invitee,slot)
                if sent is not None:return [multi.invite_reply(invitee,result=0 if sent else -1)]
            for spell in multi.ROOTS:
                group=self.groups.get(spell)
                if group is None or group['scope']!=scope or now>=group['until']:continue
                room=group['room']
                if room.host!=host:continue
                if mid==multi.QUERY:return [room.query_reply()]
                learned=shangwan.ROOT if spell in multi.TEETERBOARD_MODES else PROP_PARENTS.get(spell,spell)
                if team is not None and learned in self.c.profile.get('_literal_book_skills', ()):
                    team._publish()
                    invites=team.registry.interaction_invites
                    if mid==multi.AUTHORIZE:
                        approved=invites.authorize(team.lease,scope,group,invitee)
                        return [multi.authorize_reply(invitee,0 if approved else -1)]
                    sent=invites.invite(team.lease,scope,group,invitee,slot)
                    return [multi.invite_reply(invitee,result=0 if sent else -1)]
            if mid==multi.INVITE:return [multi.invite_reply(invitee,result=-1)]
            if mid==multi.AUTHORIZE:return [multi.authorize_reply(invitee,-1)]
            if team is not None:return team.registry.interaction_invites.query(team.lease,scope,host)
            return []
        if mid!=0x172 or len(packet)<39:return None
        spell=int.from_bytes(packet[32:36],'big')
        if spell==spirit.LEAVE:
            packets=spirit.leave(self,packet)
            if packets is not None:return packets
        if spell==lotus.GETOFF_SKILL:
            packets=self._lotus_getoff_skill(packet)
            if packets is not None:return packets
        if spell==20201314:
            room=self.groups.get(multi.DANCE_MAT)
            guest=self.guest_performance
            own_mat=room is not None and room['scope']==self._scope() and room['room'].owner_slot
            guest_mat=guest is not None and guest.guest_scope==self._scope() and guest.join_spell in (20201312,20201329)
            if not own_mat and not guest_mat:return None
        if spell not in (feather_guest.JOIN,*feather_recruit.ACTIONS,*rest_drag.ACTIONS,*moonlight.ACTIONS,*mahjong.ACTIONS,*mahjong_table.JOIN,mahjong_table.LEAVE) and spell not in (GROUND_SKILLS|HEIGHT_ONLY_SUMMONS|SELF_SUMMON_SKILLS|IMMEDIATE_SELF_SUMMONS|couch.ACTIONS|fish.ACTIONS.keys()|STAGE_ACTIONS.keys()|solo.ACTIONS.keys()):return None
        scope=self._scope()
        if scope is None or int.from_bytes(packet[16:24],'big')!=scope[0]:return []
        for sid, group in tuple(self.groups.items()):
            if group['scope']!=scope:
                if sid in multi.ROOTS:group['room_closed']=True
                if sid in (ROOT,lotus.ROOT,shangwan.ROOT,mahjong.REVEAL,zhuoji.ROOT,fish.ROOT,couch.ROOT,xiangsi.ROOT,carp.ROOT,star_stack.ROOT,feather.ROOT,peanut.ROOT):self.clear_group(sid)
                else:del self.groups[sid]
        flow=int.from_bytes(packet[36:38],'big');key=(scope,spell,flow)
        if key in self.seen or self.pending and self.pending['key']==key:return []
        if spell in mahjong_table.JOIN:
            try:return mahjong_table.begin(self,packet,scope,key)
            except ValueError as error:return self._reject(spell,flow,error)
        if spell==mahjong_table.LEAVE:
            try:return mahjong_table.leave_skill(self,packet,scope,key)
            except ValueError as error:return self._reject(spell,flow,error)
        if spell==feather_guest.JOIN:
            try:return feather_guest.begin(self,packet,scope,key)
            except ValueError as error:return self._reject(spell,flow,error)
        if spell in feather_recruit.ACTIONS:
            try:return feather_recruit.find(self,packet,scope,key)
            except ValueError as error:return self._reject(spell,flow,error)
        if spell in rest_drag.ACTIONS:
            try:return rest_drag.find(self,packet,scope,key)
            except ValueError as error:return self._reject(spell,flow,error)
        if spell in couch.ACTIONS:
            try:return couch.action(self,packet,scope,spell,flow,key)
            except OSError:return self._reject(spell,flow,'暂时无法完成卧榻动作，请重试')
            except ValueError as error:return self._reject(spell,flow,error)
        if spell in fish.ACTIONS or spell in STAGE_ACTIONS or spell in solo.ACTIONS or spell in (*moonlight.ACTIONS,*mahjong.ACTIONS):
            try:
                if spell in STAGE_ACTIONS:
                    name, action=STAGE_ACTIONS[spell]
                    out=action(self,packet,scope,flow)
                elif spell in solo.ACTIONS:
                    name=multi.source()[solo.ACTIONS[spell]]['name']
                    out=self._performance(packet,scope,spell,flow)
                elif spell in moonlight.ACTIONS:
                    name=moonlight.NAME
                    out=moonlight.action(self,packet,scope,spell,flow)
                elif spell in mahjong.ACTIONS:
                    name=mahjong.NAME
                    team=self._online_team()
                    with team.registry.lock if team is not None else nullcontext():
                        out=mahjong.action(self,packet,scope,spell,flow,team=team)
                else:
                    name=fish.NAME
                    out=fish.cast_action(self,packet,scope,spell,flow)
            except OSError:return self._reject(spell,flow,'暂时无法完成'+name+'动作，请重试')
            except ValueError as error:return self._reject(spell,flow,error)
            self.seen[key]=True
            if len(self.seen)>256:self.seen.pop(next(iter(self.seen)))
            return out
        try:
            if spell not in IMMEDIATE_SELF_SUMMONS and self.pending:raise ValueError('正在确认召唤落点')
            gender=self.c.profile['_role_gender']
            data=summon_resources(spell,gender) if spell==clock_rabbit.ROOT else summon_resources(spell)
            req=decode_cast_request(packet)
            if not math.isfinite(req['caster_direction']):raise ValueError('施放方向无效')
            point=None if spell in (IMMEDIATE_SELF_SUMMONS|SELF_SUMMON_SKILLS) else decode_point(req)
            sample=self._check(scope,point,data)
            entry=self.c.active[0].entry_skills
            job=dict(key=key,scope=scope,spell=spell,data=data,flow=flow,request=req,point=point,
                     deadline=self.clock()+10,profile=self.c.profile,entry=entry,
                     gender=gender,sender=self.terrain.sender,
                     store=self.c.active[2].store,cancel_serial=entry.cancellation_serial)
            if spell in PROP_PARENTS:job['prop_parent']=self.groups[PROP_PARENTS[spell]]
            if spell in IMMEDIATE_SELF_SUMMONS:return self._cast_at_sample(job,sample)
            if spell not in HEIGHT_ONLY_SUMMONS and self.placement is None:self.placement=self.terrain.enable_fashion_placement()
            if point is None:
                position=physical_point(sample)
                x,y,_,layer=sample['position']
                job.update(position=position,layer=layer)
                if spell==fold_cloud.RHINO:
                    child,template,distance=fold_cloud.choose_rhino(self.c.profile['_literal_book_skills'],secrets.randbelow)
                    direction=req['caster_direction']
                    places=[dict(key='animal',x=round(x+distance*math.cos(direction)),
                                 y=round(y+distance*math.sin(direction)),layer=layer,direction=direction)]
                    job.update(rhino_child=child,data=dict(data,parents=(template,)))
                elif spell==jiujiule.ROOT:
                    places=[jiujiule.landing(x,y,req['caster_direction'],layer)]
                elif spell==star_stack.ROOT:
                    places=[star_stack.placement(sample,req['caster_direction'],data)]
                elif spell==feather.ROOT:
                    places=feather.places(x,y,layer)
                elif spell==red_bean.ROOT:
                    recipe=data['recipes'][gender]
                    places=[red_bean.placement(sample,req['caster_direction'],recipe)]
                    if int(recipe[8])==0:
                        job.update(places=places,heights=[dict(wire_z=sample['position'][2],physical_z=position[2])])
                        return self._cast(job,sample=sample)
                elif spell!=fold_cloud.ROOT:
                    space=self.placement.request(scope[2],scope[0],scope[1],spell,position)
                    if space is None:raise ValueError('暂时无法确认'+data['name']+'的施放空间')
                    job['space']=space
                    self.pending=job
                    return []
                else:places=fold_cloud.points(x,y,req['caster_direction'],layer)
            else:
                if spell==ROOT:
                    places=points(point['x'],point['y'],req['caster_direction'],point['terrain_layer'])
                elif spell==dance_mat.ROOT:
                    places=dance_mat.points(data,point['x'],point['y'],point['terrain_layer'])
                else:
                    places=[dict(key='carrier',x=point['x'],y=point['y'],layer=point['terrain_layer'],
                                 direction=req['caster_direction'])]
                    if spell in multi.TEETERBOARD_MODES:
                        places.append(dict(places[0],key='panda'))
            ticket=self.terrain.request(scope[2],scope[0],scope[1],
                [{k:p[k]for k in('key','x','y','layer')}for p in places],sample['position'][2])
            if ticket is None:raise ValueError('暂时无法读取召唤位置的地面')
            job.update(places=places,ticket=ticket,heights=None)
        except OSError:return self._reject(spell,flow,'暂时无法完成召唤，请重试')
        except ValueError as error:return self._reject(spell,flow,error)
        self.pending=job
        return []

    def queue_snowball(self,scope,request,key):
        from literal_skill_books import material as book_material

        if self.pending:raise ValueError('正在确认施放位置')
        if not math.isfinite(request['caster_direction']):raise ValueError('施放方向无效')
        spell=shangwan.SNOWBALL_START
        data=dict(root=book_material()['rows'][spell],name='大大雪球')
        sample=self._check(scope,None,data)
        position=physical_point(sample)
        if self.placement is None:self.placement=self.terrain.enable_fashion_placement()
        space=self.placement.request(scope[2],scope[0],scope[1],spell,position)
        if space is None:raise ValueError('暂时无法确认大大雪球的施放空间')
        entry=self.c.active[0].entry_skills
        self.pending=dict(key=key,scope=scope,spell=spell,data=data,flow=request['request_flow'],request=request,
                          point=None,deadline=self.clock()+10,profile=self.c.profile,entry=entry,
                          gender=self.c.profile['_role_gender'],sender=self.terrain.sender,store=self.c.active[2].store,
                          cancel_serial=entry.cancellation_serial,position=position,layer=sample['position'][3],space=space)

    def _validate_job(self,job):
        c=self.c;scope=job['scope'];data=job['data'];sample=self._check(scope,job['point'],data)
        if job['spell'] in PROP_PARENTS and self.groups.get(PROP_PARENTS[job['spell']]) is not job['prop_parent']:
            raise ValueError('本次摆件场景已改变')
        if(c.active[2].store is not job['store']or c.profile is not job['profile']
           or c.active[0].entry_skills is not job['entry']or c.profile['_role_gender']!=job['gender']
           or self.terrain.sender is not job['sender']or job['entry'].cancellation_serial!=job['cancel_serial']):
            raise ValueError('角色技能状态已改变')
        if job['point'] is None:
            if physical_point(sample)!=job['position'] or sample['position'][3]!=job['layer']:
                raise ValueError('位置已改变，请重新使用'+data['name'])
            return sample
        root=job['heights'][0]
        target=(job['point']['x'],job['point']['y'],root['physical_z'])
        if job['spell']==peanut.ROOT:
            if abs(sample['physical_position'][2]-target[2])>2200:
                raise ValueError('所选花生位置高度超出范围')
        elif math.dist(sample['physical_position'],target)>data['root']['selection']['distanceMax']:
            raise ValueError('所选位置超出施放距离')
        return sample

    def poll(self):
        out=[];scope=self._scope()
        for spell,(expected,due,direction) in tuple(self.jinlan_fallbacks.items()):
            if scope!=expected:
                del self.jinlan_fallbacks[spell]
            elif self.clock()>=due:
                del self.jinlan_fallbacks[spell]
                find=feather_recruit.execute if spell==feather_recruit.FIND_JINLAN else rest_drag.execute
                try:out.extend(find(self,scope,spell,0,direction))
                except ValueError as error:self.emit('fashion_jinlan_fallback_cancelled',spell=spell,reason=str(error))
        out.extend(child_companion.poll(self,scope))
        out.extend(red_bean.cleanup_finished(self))
        out.extend(sheyue_flight.poll_passenger_launch(self,scope))
        out.extend(sheyue_flight.poll(self,scope))
        team=self._online_team()
        with team.registry.lock if team is not None else nullcontext():
            out.extend(shangwan.poll(self,scope))
            out.extend(feather_guest.poll(self,scope,team))
            out.extend(star_stack.release_member(self,scope,team))
            for spell,group in list(self.groups.items()):
                if spell==shangwan.ROOT:continue
                learned_spell=duck_dance.ROOT if spell==duck_dance.ACTION else PROP_PARENTS.get(spell,spell)
                if spell==mahjong.REVEAL:learned_spell=mahjong.ROOT
                if spell in multi.TEETERBOARD_MODES:learned_spell=shangwan.ROOT
                if spell not in self.groups:continue
                if group['scope']!=scope:
                    if spell in multi.ROOTS:group['room_closed']=True
                    if spell==ruxi.ROOT and team is not None:team.registry.ruxi_audience.retract(group)
                    if ('scene_prop' in group or spell in (ROOT,lotus.ROOT,mahjong.REVEAL,zhuoji.ROOT,couch.ROOT,
                            xiangsi.ROOT,carp.ROOT,star_stack.ROOT,feather.ROOT,peanut.ROOT)):
                        self.clear_group(spell)
                    else:del self.groups[spell]
                elif self.clock()>=group['until']:
                    if spell==peanut.ROOT and team is not None and group['peanut']['phase']=='throw':
                        team.registry.peanuts.finish_miss(group,self.clock())
                    else:out.extend(self.clear_group(spell))
                elif(self.c.active[2].store.state.powers[0][0]<=0
                     or learned_spell not in self.c.profile.get('_literal_book_skills',())
                     and not (spell==peanut.ROOT and group['peanut']['automatic'])):out.extend(self.clear_group(spell))
                elif spell in knights.CALLS:
                    if self.clock()>=group['created_at']+knights.BIRTH_MS/1000:
                        out.extend(group['birth_removals'])
                        group['birth_removals']=()
                    out.extend(knights.expire_buffs(group,self.clock()))
                elif spell==peanut.ROOT and team is None:
                    sample=self.terrain.player_sample(scope[2],scope[0],scope[1])
                    try:out.extend(peanut.wait(self,group,sample))
                    except OSError:
                        # 结算失败，保留本次落点，重试仍使用同一地形回执。
                        pass
                    except ValueError:out.extend(peanut.miss(group,self.clock()))
                elif spell==star_stack.ROOT:
                    out.extend(star_stack.expire_members(group,team.registry if team is not None else None))
                elif spell==feather.ROOT:
                    entry=self.c.active[0].entry_skills
                    if not has_prop_permit(group,entry,entry.state,self.clock()):
                        out.extend(self.clear_group(spell))
                elif spell in PROP_PERMITS:
                    entry=self.c.active[0].entry_skills
                    if not has_prop_permit(group,entry,entry.state,self.clock()):
                        out.extend(self.clear_group(spell))
                    elif spell==fold_cloud.ROOT:
                        previous=group['prop_panel']
                        current=fold_cloud.owned_props(self.c.profile['_literal_book_skills'])
                        if current!=previous:
                            out.extend(fold_cloud.panel((s for s in previous if s not in current),forget=True))
                            out.extend(fold_cloud.panel((s for s in current if s not in previous),forget=False))
                            group['prop_panel']=current
                elif spell==couch.ROOT:
                    show=group['couch'].get('show')
                    if show and self.clock()>=show[1]:out.extend(couch.clear_show(self,group))
                elif spell==xiangsi.ROOT:
                    expired=xiangsi.expire_marks(group,self.clock())
                    if team is None or group['actors'][0] not in team.registry.xiangsi.groups:out.extend(expired)
                elif spell==moonlight.ROOT:out.extend(moonlight.poll(self,group))
                elif spell==wenxin.ROOT:
                    out.extend(wenxin.poll(group,self.clock()))
                    if team is not None:out.extend(team.registry.wenxin_invites.owner_poll(group,self.clock()))
                    out.extend(wenxin_reading.poll_host(group))
                elif spell==sheyue.ROOT:
                    out.extend(sheyue.poll(group,self.clock()))
                    if team is not None:out.extend(team.registry.cannon_guests.owner_poll(group,self.clock()))
                    out.extend(sheyue_firing.poll(group,self.clock()))
                elif spell==ruxi.ROOT:out.extend(ruxi.poll(self,group,scope))
                elif spell==zhuoji.ROOT and team is None:
                    sample=self.terrain.player_sample(scope[2],scope[0],scope[1])
                    if zhuoji.trigger(group,sample,self.clock()):
                        actor,=group['actors']
                        out.extend((zhuoji.remove(actor,zhuoji.BIRTH),zhuoji.add(actor,zhuoji.SPENT),
                                    zhuoji.visual(actor,group)))
                elif spell==mahjong.REVEAL and not group.get('collected'):
                    entry=self.c.active[0].entry_skills
                    pose=mahjong.owned_pose(entry,entry.fresh_state(scope))
                    if pose is None or pose['serial']!=group['pose_serial']:out.extend(self.clear_group(spell))
                elif spell in solo.PERFORMANCE_ROOTS:
                    packets=solo.poll(group,self.clock())
                    if packets and team is not None and spell in multi.PEER_ROOTS:
                        team.registry.interaction_invites.publish(team.lease.token,group,packets)
                    out.extend(packets)
            out.extend(mahjong_table.poll(self,scope,team))
            out.extend(mahjong_table.watch.poll(self,scope,team))
            if team is not None:
                lotus_group=self.groups.get(lotus.ROOT)
                tiles=team.registry.mahjong_tiles
                audience=team.registry.ruxi_audience
                chickens=team.registry.zhuoji
                trees=team.registry.xiangsi
                stars=team.registry.star_stacks
                peanuts=team.registry.peanuts
                rest_summons=team.registry.rest_summons
                fish_views=team.registry.fish_views
                couch_views=team.registry.couch_views
                couch_dancers=team.registry.couch_dancers
                cannon_views=team.registry.cannon_views
                wenxin_views=team.registry.wenxin_views
                can_board=(scope is not None and self.terrain is not None and not shangwan.riding(self)
                           and (lotus_group is None or not lotus_group['boarded'])
                           and self.c.active[2].store.state.travel.get('pending') is None)
                sample=(self.terrain.player_sample(scope[2],scope[0],scope[1])
                        if scope is not None and self.terrain is not None and
                        (can_board or tiles.tiles or audience.stages or chickens.groups or trees.groups or stars.groups
                         or peanuts.groups or peanuts.rethrows or rest_summons.groups or fish_views.groups or cannon_views.groups
                         or wenxin_views.groups or couch_views.groups or couch_dancers.groups) else None)
                entry=self.c.active[0].entry_skills if can_board else None
                out.extend(team.registry.lotus_guests.poll(team.lease,scope,sample if can_board else None,entry=entry))
                out.extend(team.registry.ground_passengers.poll(self,team.lease,scope,sample=sample))
                out.extend(tiles.poll(team.lease,scope,sample))
                out.extend(audience.poll(self,team.lease,scope,sample))
                out.extend(chickens.poll(team.lease,scope,sample))
                out.extend(peanuts.poll_owner(self,team.lease,scope,sample))
                out.extend(peanuts.poll(team.lease,scope,sample))
                out.extend(trees.poll(team.lease,scope,sample))
                out.extend(stars.poll(team.lease,scope,sample))
                out.extend(rest_summons.poll(team.lease,scope,sample))
                out.extend(fish_views.poll(team.lease,scope,sample))
                out.extend(couch_views.poll(team.lease,scope,sample))
                out.extend(couch_dancers.poll(team.lease,scope,sample))
                out.extend(wenxin_views.poll(team.lease,scope,sample))
                out.extend(team.registry.wenxin_invites.poll(self,team.lease,scope))
                out.extend(cannon_views.poll(team.lease,scope,sample))
                out.extend(team.registry.cannon_guests.poll(self,team.lease,scope))
                out.extend(solo.poll_guest(self,team,scope))
                entry=self.c.active[0].entry_skills if scope is not None else None
                out.extend(team.registry.interaction_invites.poll(team.lease,scope,entry=entry))
                out.extend(feather_recruit.poll(self,team,scope))
                out.extend(rest_drag.poll(self,team,scope))
            out.extend(dance_mat.poll_offer(self,scope,team))
        out.extend(swing_exit.poll(self,scope))
        job=self.pending
        if job is None:return out
        if scope!=job['scope']:self._cancel_pending();return out
        try:
            if job['spell']==couch.DANCE:
                return [*out,*couch.poll_show(self,job)]
            if self.clock()>=job['deadline']:raise ValueError('确认召唤落点超时，请重试')
            if job['spell']==feather_guest.JOIN:
                return [*out,*feather_guest.settle(self,job)]
            if job['spell'] in mahjong_table.JOIN:
                return [*out,*mahjong_table.settle(self,job)]
            self._check(scope,job['point'],job['data'])
            if 'ticket' in job and job['heights'] is None:
                answer=self.terrain.take(job['ticket'])
                if answer is None:return out
                rows=answer.get('points',[])
                if len(rows)!=len(job['places']):raise ValueError('所选位置没有完整可用地面')
                by_key={p['key']:p for p in rows};heights=[];places=[]
                for p in job['places']:
                    h=by_key.get(p['key'])
                    # 地形桥在原查询层取高，结果保留键和XY，通常不回传层。
                    if (h is None or any(h[k]!=p[k]for k in('x','y'))
                        or h.get('layer',p['layer'])!=p['layer']):raise ValueError('召唤地面结果已改变')
                    if not h['ok']:
                        if job['spell']==dance_mat.ROOT and p['key']!='carrier':continue
                        raise ValueError('所选位置没有完整可用地面')
                    places.append(p)
                    heights.append(h)
                anchor=job['position'] if job['point'] is None else (
                    job['point']['x'],job['point']['y'],heights[0]['physical_z'])
                if job['spell']==ROOT and any(math.dist(anchor,(p['x'],p['y'],h['physical_z']))>600 for p,h in zip(job['places'],heights)):
                    raise ValueError('所选位置无法安置完整竹景')
                job.update(places=places,heights=heights);sample=self._validate_job(job)
                if job['spell'] in HEIGHT_ONLY_SUMMONS:
                    out.extend(self._cast(job,sample=sample))
                    return out
                job['space']=self.placement.request(scope[2],scope[0],scope[1],job['spell'],anchor)
                if job['space']is None:raise ValueError('暂时无法确认召唤空间')
                return out
            result=self.placement.take(job['space'])
            if result is None:return out
            if result['known'] is not True:raise ValueError('暂时无法确认召唤空间')
            if result['cylinder_ok'] is False or result['summon_ok'] is False:
                raise ValueError('当前位置无法施放'+job['data']['name'])
            if job['point'] is None:
                sample=self._validate_job(job)
                if not job.get('rhino_landing') and sample.get('placement_sequence',0)<result['sample_sequence']:
                    raise ValueError('召唤位置样本尚未同步')
                if job['spell']==fold_cloud.RHINO and not job.get('rhino_landing'):
                    place,=job['places']
                    ground,=job['heights']
                    landing=(place['x'],place['y'],ground['physical_z'])
                    if math.dist(job['position'],landing)>job['data']['root']['selection']['distanceMax']:
                        raise ValueError('折犀落点超出施放距离')
                    space=self.placement.request(scope[2],scope[0],scope[1],job['rhino_child'],landing)
                    if space is None:raise ValueError('暂时无法确认折犀落点')
                    job.update(space=space,rhino_landing=True)
                    return out
                if 'places' not in job:
                    out.extend(self._cast_at_sample(job,sample))
                else:
                    out.extend(self._cast(job,sample=sample))
                return out
            out.extend(self._cast(job))
        except OSError:
            self._cancel_pending();out.extend(self._reject(job['key'][1],job['flow'],'暂时无法完成召唤，请重试'))
        except ValueError as error:
            self._cancel_pending();out.extend(self._reject(job['key'][1],job['flow'],error))
        return out

    def _cast_at_sample(self,job,sample):
        if job['spell']==lotus.ROOT:return self._cast_lotus(job,sample)
        if job['spell']==shangwan.SNOWBALL_START:
            packets=shangwan.spawn(self,job['scope'],job['request'],shangwan.SNOWBALL,checked_sample=sample)
            self.pending=None
            self.seen[job['key']]=True
            if len(self.seen)>256:self.seen.pop(next(iter(self.seen)))
            return packets
        x,y,z,layer=sample['position'];direction=job['request']['caster_direction']
        if job['spell']==yulun.ROOT:
            # 本地前方站位为原ADM_REF_DEFENDER提供方向。
            x=round(x+yulun.FORWARD_OFFSET*math.cos(direction))
            y=round(y+yulun.FORWARD_OFFSET*math.sin(direction))
        job['places']=[dict(x=x,y=y,layer=layer,direction=direction)]
        job['heights']=[dict(wire_z=z,physical_z=sample['physical_position'][2])]
        return self._cast(job,sample=sample)

    def _cast_lotus(self,job,sample):
        scope=job['scope'];entry=job['entry'];store=job['store'];spell=lotus.ROOT
        row=job['data']['root'];next_serial=self.serial+1;cd_ms=int(row['cdLength'])
        key=f'fashion-lotus:{self.c.session_nonce}:{scope}:{next_serial}'.encode()
        aircraft=int.from_bytes(hashlib.sha256(key).digest()[:8],'big')
        position=lotus.birth_position(sample)
        enter=lotus.enter(aircraft,scope[0],position,job['request']['caster_direction'])
        result=lotus.cast_result(scope[0],job['flow'])
        cd_binding=binding(spell)
        cooldown=build_skill_cooldown(cd_binding,total_ms=cd_ms)
        duration=int(cd_binding['groups'][0]['duration_ms'])
        shared=build_cooldown_instance([CooldownRow(0,0,duration,duration)])
        state,serial,status=prepare_cast_state(entry,row,scope,sample,store,precast=True)
        store._commit(copy.deepcopy(store.state))
        leaves=self.clear_group(spell)
        self.pending=None;self.serial=next_serial
        entry.cancel('other_accepted_cast');entry.state=state;entry.scope=scope;entry.serial=serial
        self.groups[spell]=dict(scope=scope,aircraft=aircraft,until=math.inf,boarded=False,seat=None,enter=enter,
                                position=position,z_factor=sample['z_factor'])
        team=self._online_team()
        if team is not None:team.registry.lotus_guests.publish(team.lease,self.groups[spell])
        now=self.clock()
        self.cooldowns[(scope[0],spell)]=now+cd_ms/1000
        until=now+duration/1000
        self.cooldowns[(scope[0],0)]=until
        self.performance_gcd=(scope[0],until,duration)
        shared_groups=self._install_shared_groups(scope[0],cd_binding,now)
        self.seen[job['key']]=True
        if len(self.seen)>256:self.seen.pop(next(iter(self.seen)))
        self.emit('fashion_aircraft_committed',spell=spell,flow=job['flow'],owner=scope[0],
                  aircraft=aircraft,config=lotus.CONFIG,policy=lotus.POLICY)
        return [*leaves,*status,enter,result,cooldown,shared,*shared_groups]

    def _lotus_request(self,mid,packet):
        scope=self._scope()
        if scope is None:return None
        actor,map_id,scene,_=scope
        length={lotus.GETOFF_REQUEST:29,lotus.INVITE_ANSWER:40,lotus.GETIN_ANSWER:40,
                lotus.ACTION_REQUEST:60}.get(mid,36)
        if (len(packet)!=length or int.from_bytes(packet[:4],'big')!=length
                or int.from_bytes(packet[4:8],'big')!=mid or int.from_bytes(packet[24:28],'big')!=mid
                or int.from_bytes(packet[16:24],'big')!=actor):return []
        group=self.groups.get(lotus.ROOT)
        if mid in (lotus.GETIN_ANSWER,lotus.INVITE_REQUEST):group=self.groups.get(shangwan.ROOT,group)
        if group is not None and group['scope']!=scope:group=None
        team=self._online_team()
        guests=team.registry.lotus_guests if team is not None else None
        if mid==lotus.GETOFF_REQUEST:
            if packet[28]!=0:return []
            if group is not None and group['boarded']:return self._lotus_owner_getoff(group)
            return guests.leave(team.lease,scope) if guests is not None else None
        if mid==lotus.INVITE_ANSWER:
            owner,agreed=struct.unpack_from('>QI',packet,28)
            if guests is None or agreed not in (0,1):return []
            state=self.c.active[2].store.state
            can_board=(agreed and (group is None or not group['boarded']) and not shangwan.riding(self)
                       and state.travel.get('pending') is None)
            team._publish()
            sample=self.terrain.player_sample(scene,actor,map_id) if can_board else None
            return guests.answer(team.lease,scope,owner,agreed,sample,entry=self.c.active[0].entry_skills)
        if mid==lotus.GETIN_REQUEST:
            aircraft=int.from_bytes(packet[28:],'big')
            if guests is None or self.terrain is None or shangwan.riding(self) or group is not None and group['boarded']:
                return [lotus.getin_result(aircraft,SKILL_RESTRICTED)]
            team._publish()
            state=self.c.active[2].store.state
            sample=self.terrain.player_sample(scene,actor,map_id) if state.travel.get('pending') is None else None
            return guests.apply(team.lease,scope,aircraft,sample)
        if mid in (lotus.TAKE_SEAT_REQUEST,lotus.ACTION_REQUEST):
            state=self.c.active[2].store.state
            ready=(state.powers[0][0]>0 and state.travel.get('pending') is None
                   and (group is None or not group['boarded'] or lotus.ROOT in self.c.profile['_literal_book_skills']))
            if guests is not None and ready:team._publish()
            if mid==lotus.ACTION_REQUEST:
                fields=struct.unpack_from('>iiiiQii',packet,28)
                glider=self.groups.get(shangwan.ROOT)
                if (fields[1]==0 and glider is not None and glider['boarded'] and glider['scope']==scope
                    and glider['glider'].config==shangwan.CRANE_CONFIG):
                    return shangwan.crane(self,scope,glider,fields)
                if guests is None or not ready:return [lotus.action_result(fields,SKILL_RESTRICTED)]
                return guests.action(team.lease,scope,group,fields)
            seat,action=struct.unpack_from('>ii',packet,28)
            carousel=self.groups.get(shangwan.ROOT)
            if not shangwan.is_carousel(carousel) or carousel['scope']!=scope:
                carousel=None
            elif shangwan.equipped(self.c)!=carousel['glider']:
                ready=False
            if guests is not None:
                packets=guests.select_carousel(team.lease,scope,carousel,seat,action,ready=ready)
                if packets is not None:return packets
            elif carousel is not None:
                return shangwan.carousel_seat(carousel,actor,seat,action,now=self.clock(),ready=ready)
            if guests is not None and ready:
                packets=guests.select(team.lease,scope,group,seat,action)
                if packets is not None:return packets
            return self._lotus_seat(group,seat,action) if group is not None else None
        if group is None:return None
        aircraft=group['aircraft']
        if mid==lotus.GETIN_ANSWER:
            applicant,agreed=struct.unpack_from('>QI',packet,28)
            if guests is None or agreed not in (0,1):return []
            team._publish()
            return guests.approve(team.lease,group,applicant,agreed)
        if mid==lotus.INVITE_REQUEST:
            target=int.from_bytes(packet[28:],'big')
            if guests is None or not group['boarded']:return [lotus.invite_result(target,SKILL_RESTRICTED)]
            team._publish()
            invited=guests.invite(team.lease,group,target)
            return [lotus.invite_result(target,0 if invited else SKILL_RESTRICTED)]
        if int.from_bytes(packet[28:],'big')!=aircraft:return []
        state=self.c.active[2].store.state
        if (state.powers[0][0]<=0 or state.travel.get('pending') is not None
                or shangwan.riding(self)
                or lotus.ROOT not in self.c.profile['_literal_book_skills']):
            return [lotus.geton_result(aircraft,SKILL_RESTRICTED)]
        if group['boarded']:return [lotus.geton_result(aircraft,0)]
        sample=self.terrain.player_sample(scene,actor,map_id)
        if (sample is None or not lotus.near(group,sample)
                or guests is not None and guests.riding(team.lease,scope)):
            return [lotus.geton_result(aircraft,SKILL_RESTRICTED)]
        packets=[lotus.board(aircraft,actor),lotus.geton_result(aircraft,0)]
        group['boarded']=True
        return packets

    def _lotus_seat(self,group,seat,action):
        state=self.c.active[2].store.state
        release=seat==lotus.RELEASE_SEAT and action==1
        selection=(seat,action)
        npc_action=selection==lotus.NPC_SEAT_ACTION
        if (not group['boarded'] or state.powers[0][0]<=0 or state.travel.get('pending') is not None
                or lotus.ROOT not in self.c.profile['_literal_book_skills']
                or release and group['seat'] is None
                or not (release or npc_action or seat in lotus.SOLO_SEATS and action in lotus.SOLO_ACTIONS)):
            return [lotus.seat_result(group['aircraft'],seat,action,SKILL_RESTRICTED)]
        packets=[lotus.seat_result(group['aircraft'],seat,action,0)]
        if npc_action and group['seat']!=selection:
            packets.append(lotus.npc_seat_action(group['aircraft'],group['scope'][0]))
        group['seat']=None if release else selection
        return packets

    def _lotus_getoff_skill(self,packet):
        scope=self._scope();group=self.groups.get(lotus.ROOT);team=self._online_team()
        shangwan_group=self.groups.get(shangwan.ROOT)
        carousel=(shangwan.is_carousel(shangwan_group)
                  and shangwan_group['scope']==scope and shangwan_group['boarded'])
        shared=(shangwan.uses_shared_getoff(shangwan_group)
                and shangwan_group['scope']==scope and shangwan_group['boarded']
                and shangwan.riding_buff(shangwan_group,self.c.active[0].entry_skills)is not None)
        owner=group is not None and group['scope']==scope and group['boarded']
        guest=team is not None and team.registry.lotus_guests.riding(team.lease,scope)
        if not carousel and not shared and not owner and not guest:return None
        if int.from_bytes(packet[16:24],'big')!=scope[0]:return []
        try:request=decode_cast_request(packet)
        except ValueError:return []
        if carousel or shared:
            packets=shangwan.getoff(self,shangwan_group)
        elif owner:
            packets=self._lotus_owner_getoff(group)
        else:
            packets=team.registry.lotus_guests.leave(team.lease,scope)
        if not packets:return []
        result=build_cast_visual_probe(lotus.GETOFF_SKILL,scope[0],request['request_flow'],routine=1)
        return [*packets,result]

    def _lotus_owner_getoff(self,group):
        team=self._online_team()
        packets=team.registry.lotus_guests.close(team.lease,group) if team is not None else []
        group['boarded']=False
        group['seat']=None
        return [*packets,lotus.getoff(group['aircraft'],group['scope'][0])]

    def _cast(self,job,*,sample=None):
        data=job['data'];spell=job['spell'];scope=job['scope'];next_serial=self.serial+1
        if spell==peanut.ROOT:data=peanut.configure(job['entry'],scope,data)
        peanut_chain=job.get('peanut_chain',False)
        directed=spell==yulun.ROOT
        lifetime=yulun.VARIANTS[job['gender']][1] if directed else data['lease_ms']
        cd_ms=int(data['root']['cdLength']);direction=job['request']['caster_direction']
        ids=[];birth_removals=[];packets=[];spawns=[];room_props=[];shared_birth=None
        if not directed:
            packets.append(build_cast_visual_probe(spell,scope[0],job['flow'],
                routine=0x101 if spell in (red_bean.ROOT,peanut.ROOT) else 1,caster_direction=direction))
        parents=data['parents']
        templates=[parents[job['gender'] if len(parents)>1 else 0],*data['children']]
        if spell==dance_mat.ROOT:templates=[p['template']for p in job['places']]
        for index,(tid,p,h)in enumerate(zip(templates,job['places'],job['heights'])):
            key=f'fashion-panda:{self.c.session_nonce}:{scope}:{next_serial}:{index}'.encode()
            actor=(2<<48)|int.from_bytes(hashlib.sha256(key).digest()[:6],'big');ids.append(actor)
            row=data['templates'][tid]
            spawn=build_npc_spawn(NpcSpawn(actor,tid,p['x'],p['y'],h['wire_z'],layer=p['layer'],
                name=row['name'],direction=row.get('direction',p['direction']),level=row['level'],hp=row['hp'],
                camp=row['camp'],nature=row['nature'],lord_rid=scope[0]))
            packets.append(spawn)
            spawns.append(spawn)
            prop_births=[]
            for serial,buff in enumerate(row['buffs'],1):
                buff_source=scope[0] if spell==fish.ROOT or buff in row.get('owner_sources',()) else actor
                permanent=buff in row.get('permanent_buffs',())
                buff_ms=row.get('buff_lifetimes',{}).get(buff,lifetime)
                statuses=row.get('birth_statuses',{}).get(buff,())
                birth_packet=build_buff_add(actor,buff,buff_source,serial,0 if permanent else buff_ms,
                                            run_forever=permanent,statuses=statuses)
                packets.append(birth_packet)
                if spell in (xiangsi.ROOT,star_stack.ROOT,peanut.ROOT):shared_birth=birth_packet
                if (spell==dance_mat.ROOT or spell in multi.TEETERBOARD_MODES) and index:
                    prop_births.append((actor,buff,buff_source,serial,buff_ms))
                if data['remove_birth_on_leave']:birth_removals.append(build_buff_remove(actor,buff,serial))
            if (spell==dance_mat.ROOT or spell in multi.TEETERBOARD_MODES) and index:
                room_props.append((spawn,tuple(prop_births)))
        if directed:
            packets.append(build_cast_visual_probe(spell,scope[0],job['flow'],routine=0x101,
                caster_direction=direction,target=ids[0]))
        elif spell in (clock_rabbit.ROOT,moonlight.ROOT,mahjong.REVEAL):
            packets.append(build_cast_visual_probe(spell,scope[0],job['flow'],routine=0x101,
                caster_direction=direction))
        if sample is None:sample=self._validate_job(job)
        entry=job['entry'];store=job['store']
        prop_parent=job.get('prop_parent')
        anchor=mahjong.ROOT if spell==mahjong.REVEAL else PROP_PARENTS.get(spell)
        state,serial,status=prepare_cast_state(entry,data['root'],scope,sample,store,anchor=anchor,
                                              precast=spell==xiangsi.ROOT,logic=spell==carp.ROOT)
        group=dict(scope=scope,actors=tuple(ids),templates=tuple(templates),
                   birth_removals=tuple(birth_removals))
        if spell==peanut.ROOT:
            place,=job['places']
            effect,window,chain_ms=peanut.RECIPES[templates[0]]
            throwing=build_cast_visual_probe(effect,ids[0],0,routine=0x21,caster_direction=direction)
            group['peanut']=dict(action=effect,due=self.clock()+window/1000,chain_ms=chain_ms,
                position=(place['x'],place['y'],job['heights'][0]['physical_z']),layer=place['layer'],
                direction=direction,phase='throw',entry=entry,store=store,sender=self.terrain.sender,
                automatic=peanut_chain,spawn=spawns[0],birth_packet=shared_birth,marks={},cues={'throw':throwing})
            packets.append(throwing)
        elif spell==ROOT:
            index=templates.index(bamboo.NPC)
            place=job['places'][index]
            group['bamboo_panda']=dict(actor=ids[index], layer=place['layer'],
                position=(place['x'],place['y'],job['heights'][index]['physical_z']),
                owner=(entry,store,self.terrain.sender))
        elif spell==red_bean.ROOT:
            place, = job['places']
            position = (place['x'], place['y'], job['heights'][0]['physical_z'], place['layer'])
            group['scene_prop'] = (position, tuple(packets[1:]), group['birth_removals'])
            serial=red_bean.activate(entry,state,serial,packets,data['root'],data['recipes'][job['gender']])
            group['owned_buff']=(entry,red_bean.POSE,serial)
        elif spell in knights.CALLS:
            place,=job['places']
            group['knight']=dict(layer=place['layer'],buffs={})
        elif spell==carp.ROOT:
            carp.bind(group,entry,store,self.terrain.sender,state,job['places'][0])
            state['version']+=1
        elif spell in (xiangsi.ROOT,star_stack.ROOT):
            place,=job['places']
            key='xiangsi' if spell==xiangsi.ROOT else 'star_stack'
            group[key]=dict(layer=place['layer'],
                            position=(place['x'],place['y'],job['heights'][0]['physical_z']),
                            marks={},spawn=spawns[0],birth_packet=shared_birth)
            if spell==xiangsi.ROOT:
                group[key].update(entry=entry,store=store,sender=self.terrain.sender)
                effects=state['buffs'][str(entry.actor)]
                group['owned_buffs']=tuple((entry,buff,effects[str(buff)]['serial']) for buff in xiangsi.PERMITS)
                for buff in xiangsi.PERMITS:effects[str(buff)][xiangsi.TREE_BINDING]=ids[0]
                state['version']+=1
            else:
                group[key].update(members={},stack_serial=1,retired=False)
        elif spell==mahjong.REVEAL:
            group['tile_spawn']=spawns[0]
        elif spell==zhuoji.ROOT:
            place=job['places'][0]
            group['chicken']=dict(point=(place['x'],place['y'],job['heights'][0]['physical_z']),
                                  layer=place['layer'],direction=direction,spawn=spawns[0],scream_at=None)
        elif spell==fish.ROOT:
            buff=fish.VARIANTS[job['gender']][0]
            serial=add_owned_buff(entry,state,serial,status,spell,buff,fish.OWNER_LEASE_MS,anchor=spell)
            place=job['places'][0]
            group['fish']=dict(entry=entry,store=store,sender=self.terrain.sender,buff=buff,serial=serial,
                               layer=place['layer'],position=(place['x'],place['y'],job['heights'][0]['physical_z']),
                               spawn=spawns[0])
            if buff==400402:group['owned_buff']=(entry,buff,serial)
        elif directed:
            serial=add_owned_buff(entry,state,serial,status,spell,yulun.BUFF,lifetime,anchor=spell)
            group['owned_buff']=(entry,yulun.BUFF,serial)
        elif spell==duck_dance.ROOT:
            from fashion_temporary_skills import changes
            before=copy.deepcopy(state)
            buff=duck_dance.OWNER_BUFF
            serial=add_owned_buff(entry,state,serial,status,spell,buff,lifetime,anchor=spell)
            status.extend(changes(entry,before,state))
            action_cooldown=self._cooldown_packet(scope[0],duck_dance.ACTION)
            if action_cooldown is not None:status.append(action_cooldown)
            group['owned_buff']=(entry,buff,serial)
        elif spell==clock_rabbit.ROOT:
            buff=clock_rabbit.OWNER_BUFF
            serial=add_owned_buff(entry,state,serial,status,spell,buff,data['owner_ms'],anchor=spell)
            group['owned_buff']=(entry,buff,serial)
        elif spell==moonlight.ROOT:
            serial=moonlight.open_scene(job,group,state,serial,status)
        elif spell in PROP_PERMITS:
            buff=PROP_PERMITS[spell]
            serial=add_owned_buff(entry,state,serial,status,spell,buff,lifetime,anchor=spell)
            group['owned_buffs']=((entry,buff,serial),)
            if spell==fold_cloud.ROOT:
                group['prop_panel']=fold_cloud.owned_props(self.c.profile['_literal_book_skills'])
                status.extend(fold_cloud.panel(group['prop_panel'],forget=False))
            else:
                status.extend(picnic.panel(forget=False))
        elif spell in fold_cloud.PROPS:
            serial=add_owned_buff(entry,state,serial,status,spell,fold_cloud.COUNT_BUFF,lifetime,
                                  anchor=fold_cloud.ROOT,layers=fold_cloud.placed_props(prop_parent)+1)
        elif spell==zengyou.ROOT:
            marker=zengyou.create_marker(entry,state,serial,status,data['root'],scope)
            group['owned_buff']=marker
            serial=marker[2]
        elif spell in INTERACTIVE or (spell in multi.ROOTS and spell!=feather.ROOT):
            worker=copy.copy(entry);worker.state=state;worker.serial=serial
            row=dict(data['root'],literal_book_source=True)
            context=dict(scope=scope,powers=store.state.powers,literal_book_root=PROP_PARENTS.get(spell,spell),target=entry.actor)
            previous={bid:buff['serial'] for bid,buff in state['buffs'].get(str(entry.actor),{}).items()}
            for callback in ('PreCastFunc','LogicFunc'):
                worker.operations(row,callback,state,context,status)
            owned=state['buffs'].get(str(entry.actor),{})
            group['owned_buffs']=tuple((entry,buff['id'],buff['serial']) for buff in owned.values()
                if buff.get('literal_book_source')==spell and buff['serial']!=previous.get(str(buff['id'])))
            serial=worker.serial
            if spell==couch.ROOT:
                position=job['places'][0]
                group['couch']=dict(entry=entry,store=store,sender=self.terrain.sender,layer=position['layer'],
                    point=(position['x'],position['y'],job['heights'][0]['physical_z']),
                    position=(position['x'],position['y'],job['heights'][0]['physical_z']),spawn=spawns[0],marks={})
            elif spell==wenxin.ROOT:
                position=job['places'][0]
                group['wenxin']=wenxin.bind(self,entry,store,self.terrain.sender,
                    (position['x'],position['y'],job['heights'][0]['physical_z']),position['layer'],ids[0],spawns[0],self.clock())
            elif spell==ruxi.ROOT:
                position=job['places'][0]
                group['ruxi']=dict(entry=entry,store=store,sender=self.terrain.sender,layer=position['layer'],
                    point=(position['x'],position['y'],job['heights'][0]['physical_z']),
                    manager=self,spawn=spawns[0],light_serial=2,
                    births=tuple((bid,self.clock()+ms/1000)
                                 for bid,ms in data['templates'][templates[0]]['buff_lifetimes'].items()))
            elif spell==sheyue.ROOT:
                position=job['places'][0]
                countdown_ms=data['templates'][templates[0]]['buff_lifetimes'][sheyue.COUNTDOWN]
                group['cannon']=sheyue.bind(self,entry,store,self.terrain.sender,
                    (position['x'],position['y'],job['heights'][0]['physical_z']),position['layer'],ids[0],
                    spawns[0],self.clock()+countdown_ms/1000)
        if spell in multi.ROOTS:
            room=multi.Room.create(spell,ids[0],scope[0],int(store.wall_clock()))
            if spell in multi.TEETERBOARD_MODES:
                room=replace(room,npcs=((ids[1],3),))
            if spell==picnic.TABLE:
                remaining=math.ceil(prop_parent['until']-self.clock())
                room=replace(room,expires=min(room.expires,room.created+remaining))
            if spell==feather.ROOT:
                room,serial,group['owned_buffs']=feather.seat_owner(entry,room,state,serial,data['root'],job,sample,packets)
            else:
                packets.append(room.sync())
            group['room']=room
            group['room_spawn']=spawns[0]
            if room_props:group['room_props']=tuple(room_props)
            position=job['places'][0]
            group['room_position']=(position['x'],position['y'],job['heights'][0]['wire_z'],position['layer'])
            if spell in solo.PERFORMANCE_ROOTS or spell in (feather.ROOT,mahjong_table.ROOT):
                group['stage']=solo.bind(entry,store,self.terrain.sender,
                    (position['x'],position['y'],job['heights'][0]['physical_z']),position['layer'],
                    ids[0],data['templates'][templates[0]]['buff_lifetimes'],self.clock())
        if spell in multi.TEETERBOARD_MODES:cd_binding=multi.teeterboard_source()[spell]['cooldown']
        else:cd_binding=picnic.cooldown_binding(spell) if spell in picnic.PROPS else binding(spell)
        if not peanut_chain:packets.append(build_skill_cooldown(cd_binding,total_ms=cd_ms))
        store._commit(copy.deepcopy(store.state))
        # 舞毯换场的收势效果添加到同一份草稿，继续使用新场已分配的编号。
        if spell==dance_mat.ROOT:entry.serial=serial
        leaves=self.clear_group(spell,replacement_state=state)
        if spell==dance_mat.ROOT:serial=entry.serial
        if self.pending is job:self.pending=None
        self.serial=next_serial
        entry.cancel('other_accepted_cast');entry.state=state;entry.scope=scope;entry.serial=serial
        group['created_at']=self.clock()
        group['until']=math.inf if lifetime is None else group['created_at']+lifetime/1000
        if prop_parent is None or spell==picnic.TABLE:
            self.groups[spell]=group
            if spell==picnic.TABLE:
                group['prop_parent']=prop_parent
                group['until']=min(group['until'],prop_parent['until'])
        else:
            for key in ('actors','templates','birth_removals'):prop_parent[key]+=group[key]
            if spell in fold_cloud.PROPS:
                prop_parent['owned_buffs']=(prop_parent['owned_buffs'][0],(entry,fold_cloud.COUNT_BUFF,serial))
        if (spell in PROP_PERMITS or prop_parent is not None or spell in GCD_SUMMONS) and spell!=picnic.TABLE:
            duration=int(cd_binding['groups'][0]['duration_ms'])
            until=group['created_at']+duration/1000
            self.cooldowns[(scope[0],0)]=until
            self.performance_gcd=(scope[0],until,duration)
            packets.append(build_cooldown_instance([CooldownRow(0,0,duration,duration)]))
        if spell in NONZERO_GROUP_SUMMONS:
            packets.extend(self._install_shared_groups(scope[0],cd_binding,group['created_at']))
        if spell in multi.VISIBLE_ROOTS:
            public_join=multi.source()[spell].get('public_join')
            if spell==mahjong_table.ROOT:public_join=dict(slot_spells=tuple(mahjong_table.JOIN))
            if public_join is not None:group['public_join']=public_join
            team=self._online_team()
            if team is not None:team.registry.interaction_invites.register_room(team.lease,scope,group)
        if spell==ruxi.ROOT:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:team.registry.ruxi_audience.register(team.lease,group)
        if spell==zhuoji.ROOT:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:team.registry.zhuoji.register(team.lease,group)
        if spell==sheyue.ROOT and self.c.fashion_youyu is not None:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:
                    team.registry.cannon_views.register(team.lease,group,self.clock)
                    group['public_cannon'] = True
        if spell==wenxin.ROOT and self.c.fashion_youyu is not None:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:
                    team.registry.wenxin_views.register(team.lease,group,self.clock)
                    group['public_wenxin'] = True
        if spell==red_bean.ROOT:
            self.share_rest_summon(group)
        if spell==fish.ROOT:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:team.registry.fish_views.register(team.lease,group,self.clock)
        if spell==couch.ROOT:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:team.registry.couch_views.register(team.lease,group,self.clock)
        if spell in (xiangsi.ROOT,star_stack.ROOT,peanut.ROOT):
            team=self._online_team()
            if team is not None:
                views={xiangsi.ROOT:team.registry.xiangsi,star_stack.ROOT:team.registry.star_stacks,
                       peanut.ROOT:team.registry.peanuts}[spell]
                with team.registry.lock:views.register(team.lease,group,self.clock)
        if not peanut_chain:
            self.cooldowns[(scope[0],spell)]=self.clock()+cd_ms/1000;self.seen[job['key']]=True
            if len(self.seen)>256:self.seen.pop(next(iter(self.seen)))
        self.emit('fashion_summon_committed',spell=spell,flow=job['flow'],templates=templates,
            actors=ids,positions=[(p['x'],p['y'],h['physical_z'],h['wire_z'])for p,h in zip(job['places'],job['heights'])],
            owner=scope[0],lifetime_ms=lifetime,policy=data['policy'])
        return [*leaves,*status,*packets]

    def _cancel_pending(self):
        job=self.pending
        self.pending=None
        if job is None:return
        if 'ticket' in job:self.terrain.cancel_height(job['ticket'])
        if 'space' in job:self.placement.cancel(job['space'])

    def clear(self):
        self._cancel_pending()
        self.jinlan_fallbacks.clear()
        self.swing_exit=None
        bamboo_motion.clear(self)
        team=self._online_team()
        with team.registry.lock if team is not None else nullcontext():
            out=sheyue_flight.clear(self)
            out.extend(feather_guest.poll(self,self._scope(),team,leaving=True))
            out.extend(mahjong_table.poll(self,self._scope(),team,leaving=True))
            out.extend(mahjong_table.watch.poll(self,self._scope(),team,leaving=True))
            out.extend(dance_mat.clear_offer(self,self._scope()))
            out.extend(child_companion.clear(self))
            out.extend(star_stack.release_member(self,self._scope(),team,force=True))
            if team is not None:
                scope=self._scope()
                out.extend(team.registry.lotus_guests.depart(team.lease,scope))
                out.extend(team.registry.ground_passengers.depart(team.lease,scope))
                out.extend(team.registry.mahjong_tiles.depart(team.lease,scope))
                out.extend(team.registry.ruxi_audience.depart(team.lease,scope))
                out.extend(team.registry.zhuoji.depart(team.lease,scope))
                out.extend(team.registry.peanuts.depart(team.lease,scope))
                out.extend(team.registry.wenxin_invites.depart(team.lease,scope))
                out.extend(team.registry.wenxin_views.depart(team.lease,scope))
                out.extend(team.registry.cannon_guests.depart(team.lease,scope))
                out.extend(team.registry.cannon_views.depart(team.lease,scope))
                out.extend(solo.poll_guest(self,team,scope,leaving=True))
                out.extend(feather_recruit.clear(self,team))
                rest_drag.clear(self,team)
                out.extend(team.registry.interaction_invites.depart(team.lease,scope))
            out.extend(packet for spell in list(self.groups) for packet in self.clear_group(spell, animate=False))
            if team is not None:
                out.extend(team.registry.xiangsi.depart(team.lease,self._scope()))
                out.extend(team.registry.star_stacks.depart(team.lease,self._scope()))
                out.extend(team.registry.rest_summons.depart(team.lease,self._scope()))
                out.extend(team.registry.fish_views.depart(team.lease,self._scope()))
                out.extend(team.registry.couch_views.depart(team.lease,self._scope()))
                out.extend(team.registry.couch_dancers.depart(team.lease,self._scope()))
            scope=self._scope()
            if scope is not None:out.extend(shangwan.sync_permit(self.c.active[0].entry_skills,scope,None))
            return out

    def clear_group(self,spell=None,*,replacement_state=None,animate=True):
        spell=self.default_spell if spell is None else spell
        group=self.groups.pop(spell,None)
        if group is None:return []
        if 'scene_prop' in group:
            team = self._online_team()
            if team is not None:
                with team.registry.lock:
                    team.registry.rest_summons.retract(team.lease, group)
        if spell==fish.ROOT:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:team.registry.fish_views.retract(team.lease,group)
        if spell==couch.ROOT:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:team.registry.couch_views.retract(team.lease,group)
        if spell == peanut.ROOT:
            work = group['peanut'].get('work')
            if work is not None:
                peanut.cancel_work(work)
            team = self._online_team()
            if team is not None:
                with team.registry.lock:
                    team.registry.peanuts.retract(team.lease,group)
        if spell==shangwan.ROOT:
            team=self._online_team()
            packets=[]
            with team.registry.lock if team is not None else nullcontext():
                owner_packets=shangwan.cleanup(group,self.c.active[0].entry_skills)
                if team is not None:
                    guests=team.registry.lotus_guests
                    guests.retract(group)
                    packets=guests.close(team.lease,group)
            return [*packets,*owner_packets]
        if spell==lotus.ROOT:
            aircraft=group['aircraft']
            team=self._online_team()
            with team.registry.lock if team is not None else nullcontext():
                if team is not None:team.registry.lotus_guests.retract(group)
                packets=self._lotus_owner_getoff(group) if group['boarded'] else []
            return [*packets,lotus.leave(aircraft)]
        if spell==mahjong.REVEAL:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:
                    team.registry.mahjong_tiles.retract(team.lease,group)
        if spell==ruxi.ROOT:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:team.registry.ruxi_audience.retract(group)
            light=group['ruxi'].get('light')
            if light is not None and self.clock()<light[1]:
                group['birth_removals']+=(build_buff_remove(group['actors'][0],ruxi.LIGHT,light[0]),)
        if spell==zhuoji.ROOT:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:team.registry.zhuoji.retract(team.lease,group)
        out=couch.clear_show(self,group) if spell==couch.ROOT else []
        if self.dance_offer is not None and self.dance_offer.group is group:
            out.extend(dance_mat.clear_offer(self,self._scope()))
        if spell==spirit.REST:out.extend(spirit.revoke(self,group))
        if spell==wenxin.ROOT:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:team.registry.wenxin_views.retract(team.lease,group)
            out.extend(wenxin_reading.stop_host(group))
        if spell==sheyue.ROOT:
            team=self._online_team()
            if team is not None:
                with team.registry.lock:team.registry.cannon_views.retract(team.lease,group)
            out.extend(sheyue.cleanup(group))
        if spell==moonlight.ROOT:out.extend(moonlight.cleanup(group,replacement_state))
        if spell in knights.CALLS:out.extend(knights.expire_buffs(group,math.inf))
        if spell in (xiangsi.ROOT,star_stack.ROOT):
            team=self._online_team()
            with team.registry.lock if team is not None else nullcontext():
                retired=None
                if team is not None:
                    views=team.registry.xiangsi if spell==xiangsi.ROOT else team.registry.star_stacks
                    retired=views.retract(team.lease,group)
                if retired is not None:out.extend(retired)
                if spell==star_stack.ROOT:
                    out.extend(star_stack.retire(group,local=retired is None))
                    if self.star_member is not None and self.star_member.group is group:
                        out.extend(star_stack.release_member(self,self._scope(),team,force=True))
                elif retired is None:
                    out.extend(xiangsi.expire_marks(group,math.inf))
        if spell==picnic.ROOT:
            table=self.groups.get(picnic.TABLE)
            if table is not None and table['prop_parent'] is group:
                out.extend(self.clear_group(picnic.TABLE,replacement_state=replacement_state,animate=animate))
        if spell in multi.ROOTS:
            team=self._online_team()
            with team.registry.lock if team is not None else nullcontext():
                group['room_closed']=True
                if animate and spell==multi.SWING and 'performance' in group:
                    swing_exit.arm(self,group,group['scope'],group['stage']['entry'],group['performance'],
                                   replacing=replacement_state is not None)
                if spell in solo.PERFORMANCE_ROOTS:out.extend(solo.clear(group,replacement_state,animate=animate))
                if spell==feather.ROOT and (guest:=group.get('feather_guest')) is not None:
                    out.append(build_buff_remove(guest.entry.actor,feather_guest.POSE,guest.pose_serial))
                if spell==mahjong_table.ROOT:
                    out.extend(build_buff_remove(actor,bid,serial)
                               for actor,effects in group.get('mahjong_effects',{}).items() if actor!=group['scope'][0]
                               for bid,serial,_ in effects)
                out.extend(sorted(group.pop('host_seat_removals', ())))
                out.append(group['room'].close())
        owned_buffs=(group['owned_buff'],) if 'owned_buff' in group else group.get('owned_buffs',())
        for entry,buff,serial in owned_buffs:
            if entry.scope==group['scope'] and entry.state is not None:
                owned=entry.state['buffs'].get(str(entry.actor),{})
                row=owned.get(str(buff))
                if row and row['serial']==serial:
                    if spell==carp.ROOT and replacement_state is not None:
                        # 本次LogicFunc已经替换两枚许可并发出原实例的撤销。
                        continue
                    if spell in (ROOT,feather.ROOT) and replacement_state is not None:
                        draft=replacement_state['buffs'].get(str(entry.actor),{})
                        if draft.get(str(buff),{}).get('serial')!=serial:continue
                        del draft[str(buff)]
                        replacement_state['version']+=1
                    before=copy.deepcopy(entry.state) if spell in (duck_dance.ROOT,red_bean.ROOT) else None
                    del owned[str(buff)]
                    if spell in (ROOT,red_bean.ROOT,xiangsi.ROOT,carp.ROOT,zengyou.ROOT,feather.ROOT):entry.state['version']+=1
                    out.append(build_buff_remove(entry.actor,buff,serial))
                    if before is not None:
                        from fashion_temporary_skills import changes
                        out.extend(changes(entry,before,entry.state))
        if spell==fold_cloud.ROOT:out.extend(fold_cloud.panel(group['prop_panel'],forget=True))
        elif spell==picnic.ROOT:out.extend(picnic.panel(forget=True))
        return [*out,*group['birth_removals'],*(build_npc_leave(actor)for actor in reversed(group['actors']))]

    def _cooldown_packet(self,actor,spell):
        remaining=math.ceil((self.cooldowns.get((actor,spell),0)-self.clock())*1000)
        if remaining<=0:return None
        if spell in feather_recruit.ACTIONS:
            return feather_recruit.cooldown(spell,remaining)
        if spell in rest_drag.ACTIONS:
            return rest_drag.cooldown(spell,remaining)
        if spell in (bamboo.ACTION,pet_fishing.ROOT,mount_charge.ROOT,feather.LEAVE,child_companion.SPELL):
            cd_ms=int(binding(spell)['native_cd_ms'])
        else:
            cd_ms=int(knights.flowers_row()['cdLength'] if spell==knights.FLOWERS else summon_resources(spell)['root']['cdLength'])
        cd_binding=picnic.cooldown_binding(spell) if spell in picnic.PROPS else binding(spell)
        return build_skill_cooldown(cd_binding,remaining_ms=min(remaining,cd_ms),total_ms=cd_ms)

    def sync_cooldown(self):
        role=self.c.role
        if role is None:return []
        from fashion_dual_idle import sync_cooldowns as sync_dual_idle
        out=sync_dual_idle(self,role['actor_id'],self.c.profile.get('_literal_book_skills',()))
        for spell in (ROOT,*PENDANTS,fish.ROOT,clock_rabbit.ROOT,moonlight.ROOT,xiangsi.ROOT,peanut.ROOT,*sorted(SELF_SUMMON_SKILLS|multi.ROOTS|knights.CALLS)):
            learned=shangwan.ROOT if spell in multi.TEETERBOARD_MODES else PROP_PARENTS.get(spell,spell)
            if learned not in self.c.profile.get('_literal_book_skills',()):continue
            packet=self._cooldown_packet(role['actor_id'],spell)
            if packet is not None:out.append(packet)
        packet=xiangsi.cooldown(self,role['actor_id'],xiangsi.LEAN)
        if packet is not None:out.append(packet)
        packet=self._cooldown_packet(role['actor_id'],knights.FLOWERS)
        if packet is not None:out.append(packet)
        packet=self._cooldown_packet(role['actor_id'],bamboo.ACTION)
        if packet is not None:out.append(packet)
        packet=self._cooldown_packet(role['actor_id'],pet_fishing.ROOT)
        if packet is not None:out.append(packet)
        if feather.LEAVE in self.c.profile.get('_literal_book_skills',()):
            packet=self._cooldown_packet(role['actor_id'],feather.LEAVE)
            if packet is not None:out.append(packet)
        if feather.ROOT in self.c.profile.get('_literal_book_skills',()):
            for spell in feather_recruit.ACTIONS:
                packet=self._cooldown_packet(role['actor_id'],spell)
                if packet is not None:out.append(packet)
        for spell in rest_drag.ACTIONS:
            if spell not in self.c.profile.get('_literal_book_skills',()):continue
            packet=self._cooldown_packet(role['actor_id'],spell)
            if packet is not None:out.append(packet)
        if child_companion.SPELL in self.c.profile.get('_literal_book_skills',()):
            packet=self._cooldown_packet(role['actor_id'],child_companion.SPELL)
            if packet is not None:out.append(packet)
        if mount_charge.ROOT in self.c.profile.get('_literal_book_skills',()):
            packet=self._cooldown_packet(role['actor_id'],mount_charge.ROOT)
            if packet is not None:out.append(packet)
            out.extend(mount_charge.sync_gallop_cooldown(self,role['actor_id']))
        if fish.ROOT in self.c.profile.get('_literal_book_skills',()):
            out.extend(fish.cooldown_packets(self.cooldowns,role['actor_id'],self.clock()))
        if moonlight.ROOT in self.c.profile.get('_literal_book_skills',()):
            out.extend(moonlight.cooldowns(self,role['actor_id']))
        if shangwan.SWORD_BOOKS.intersection(self.c.profile.get('_literal_book_skills',())):
            from literal_skill_books import material as books
            spell=shangwan.SWORD_BOOST
            remaining=math.ceil((self.cooldowns.get((role['actor_id'],spell),0)-self.clock())*1000)
            if remaining>0:
                total=int(books()['rows'][spell]['cdLength'])
                out.append(build_skill_cooldown(binding(spell),remaining_ms=min(remaining,total),total_ms=total))
        for spell,parent in PROP_PARENTS.items():
            if spell not in multi.ROOTS and parent in self.c.profile.get('_literal_book_skills',()):
                packet=self._cooldown_packet(role['actor_id'],spell)
                if packet is not None:out.append(packet)
        if couch.ROOT in self.c.profile.get('_literal_book_skills',()):
            for spell,row in couch.rows().items():
                ms=int(row['cdLength'])
                remaining=math.ceil((self.cooldowns.get((role['actor_id'],spell),0)-self.clock())*1000)
                if remaining>0:
                    out.append(build_cooldown_instance([CooldownRow(1,row['group_at8'],min(ms,remaining),ms)]))
        if wenxin.ROOT in self.c.profile.get('_literal_book_skills',()):
            remaining=math.ceil((self.cooldowns.get((role['actor_id'],wenxin.STAGE),0)-self.clock())*1000)
            if remaining>0:
                ms=int(wenxin.source()['stage']['cdLength'])
                out.append(build_cooldown_instance([CooldownRow(1,wenxin.STAGE,min(ms,remaining),ms)]))
        if ruxi.ROOT in self.c.profile.get('_literal_book_skills',()):
            remaining=math.ceil((self.cooldowns.get((role['actor_id'],ruxi.SING),0)-self.clock())*1000)
            if remaining>0:
                out.append(ruxi.cooldown_packet(remaining))
        if sheyue.ROOT in self.c.profile.get('_literal_book_skills',()):
            gcd=self.performance_gcd_records.get(role['actor_id'])
            owned_groups={group for (actor,group),(until,total) in self.shared_group_records.items()
                          if actor==role['actor_id'] and self.cooldowns.get((actor,group))==until}
            if gcd is not None and self.cooldowns.get((role['actor_id'],0))==gcd[0]:
                owned_groups.add(0)
            for packet in sheyue.cooldowns(self,role['actor_id'],self.clock()):
                if owned_groups:
                    # 当前提交记录统一同步对应共享组，保留玉轮等技能的原总时长。
                    _,rows=decode_cooldown(packet)
                    rows=[row for row in rows if row.type!=0 or row.id not in owned_groups]
                    if not rows:continue
                    packet=build_cooldown_instance(rows)
                out.append(packet)
        if (any(PROP_PARENTS.get(root,root) in self.c.profile.get('_literal_book_skills',()) for root in solo.PERFORMANCE_ROOTS)
                or role['actor_id'] in self.performance_gcd_records):
            out.extend(solo.cooldowns(self,role['actor_id'],self.clock()))
        shared=[]
        for (actor,group),(until,total) in self.shared_group_records.items():
            if actor!=role['actor_id'] or self.cooldowns.get((actor,group))!=until:continue
            remaining=math.ceil((until-self.clock())*1000)
            if remaining>0:shared.append(CooldownRow(0,group,min(remaining,total),total))
        if shared:out.append(build_cooldown_instance(shared))
        return out

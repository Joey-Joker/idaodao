"""话本命中后的禁跳/僵直/击退：伤害同事务准备，成功提交后安装。"""
from dataclasses import dataclass
import copy,math,struct
from native_dungeon_damage import DamageRejected
from native_dungeon_packets import _cast_layout
from skill_movement_protocol import build_move_event,MovePoint
from native_raid_actor_protocol import build_stop
from native_dungeon_leizang import Leizang, LeizangHit, LABEL as LEIZANG_LABEL
from native_dungeon_miaotianwang import MiaoTianwang, MiaoHit, BIND_LABEL as MIAO_BIND_LABEL
from native_miaotianwang_shared import SharedHit as MiaoSharedHit, bound as miao_bound
from native_dungeon_huawuque_final import STUN_LABEL as WUQUE_FINAL_BIND
from native_dungeon_huawuque_realm import RealmHit, BIND_LABEL as WUQUE_BIND, TIMERS as WUQUE_MAPS

MAPS=frozenset((10940,10906,10924,10894,10896,10898))
SHOCK=frozenset((62341,62342,62343,62311,62312,62313,62315,62316,62317))
KNEE=frozenset((62805,62806))
WATER=66611
ZHU_MIRROR_PRESSURE='六镜压制'
ESCAPES=frozenset((18106001,16112001,15310001,15311001,13106001,13121001,14111001,17103001,
    11005000,11010000,12111001,19190001,19290001,20004001,11127001,11114000,11141076,11150901,11160801,11160701))


class AwaitGround(Exception):pass


def ordinary_npc_control(map_id,boss_id,skill):
    # LOCAL：只把既有普通膝撞禁跳/击水僵直列为普通控制；机关压制不由此推断。
    return map_id in MAPS and(boss_id==1 and skill in KNEE or boss_id==3 and skill==WATER)


def incoming_control_prevented(runtime, entry, incoming, at):
    from native_career_incoming import Controller
    state = entry.state if entry is not None else None
    for stage in (() if incoming is None else incoming.stages):
        modifiers = getattr(stage.transition, 'modifiers', {})
        if modifiers.get('immune_control') or modifiers.get('immune_all'):
            return True
        if type(stage.controller) is Controller:
            state = stage.transition.effects.state
            if any(a['kind'] in ('cancel_incoming_control', 'prevent_control') for a in stage.transition.batch.actions):
                return True
    if entry is not None:
        from native_career_sequence_immunity import active as sequence_active
        scope = (runtime.mall.actor, runtime.context['map_id'], runtime.scene, runtime.instance)
        for lease in (state or {}).get('status', {}).get('career_effect_leases', {}).values():
            if (lease['target'] == runtime.mall.actor and tuple(lease['scope']) == scope
                    and lease.get('modifiers', {}).get('immune_control')
                    and (sequence_active(entry, lease, at) if lease.get('sequence_owner') else at < lease['until'])):
                return True
    return False


@dataclass(frozen=True)
class HitControl:
    owner:object
    key:tuple
    no_jump:float
    stagger:float
    path:tuple=()
    direction:float=0.
    label:str='击水僵直'

    def feedback(self,packets):
        if not self.path:return packets
        out=[];done=False
        for packet in packets:
            if not done and packet[4:8]==b'\0\0\x01\x5f':
                targets,count_at,end,_=_cast_layout(packet)
                actor=self.owner.r.mall.actor
                if actor not in targets:
                    # 护盾吸收HP伤害后仍可能被控制；在原15F目标表追加真实受击者，不造正伤害。
                    count=len(targets);at=33+8*count
                    raw=bytearray(packet[:at]+struct.pack('>Q',actor)+packet[at:]);raw[32]=count+1
                    struct.pack_into('>I',raw,0,len(raw));packet=bytes(raw)
                    targets,count_at,end,_=_cast_layout(packet)
                event=build_move_event([MovePoint(*p)for p in self.path],self.direction,target_index=targets.index(actor)+2)
                raw=bytearray(packet[:end]+event+packet[end:]);raw[count_at]+=1
                struct.pack_into('>I',raw,0,len(raw));packet=bytes(raw);_cast_layout(packet);done=True
            out.append(packet)
        if not done:raise ValueError('击退缺少本次首领命中报文')
        return out


class DungeonControl:
    def __init__(self,runtime):
        self.r=runtime;self.no_jump_until=0;self.stagger_until=0;self.ground=None
        self.actor=None;self.stop_at=0
        self.label='击水僵直'
        self.seen={}

    def active(self):
        r=self.r
        from native_dungeon_heart_sword_control import current as heart_bind
        from native_dungeon_xingliujian import BOSSES as XING_BOSSES
        from native_dungeon_xingliujian_final import CONTROL as XING_SUPPRESSION
        binding=heart_bind(r)
        if binding is not None:return binding.bound()
        b=self._source()
        if r.active() and r.context['map_id'] in XING_BOSSES and self.label == XING_SUPPRESSION:
            return b is not None and b['actor'] == self.actor and b['hp'][0] > 0
        return r.active()and (r.context['map_id'] in WUQUE_MAPS and self.label in (WUQUE_BIND, WUQUE_FINAL_BIND) or r.context['map_id']in MAPS|{11622,11623,11628,11629,11305,11321,11496,10352,10353,10530,10531,11561,11562,16001,16002,16004,11600,11601,11602,11603,11604,11605,11606,11607,11608,11609,11611,11612,11613,11614}) and b is not None and b['actor']==self.actor and b['hp'][0]>0

    def _source(self):
        member=getattr(self.r,'shared_npc',None)
        if member is None:return self.r.boss
        if member.closed or not member.ready:return None
        from native_longshou_party_incoming import source_for,validate_source
        source=source_for(member)
        if source is not None:
            npc=validate_source(source,check_snapshots=not source.attack['target_committed'])
            return dict(npc.before,physical=npc.physical,wire=npc.wire)
        with member.manager.registry.lock:
            if member.delivered!=member.encounter.generation:return None
            npc=copy.deepcopy(member.encounter.npc)
        if npc is None:return None
        from native_dungeon_units import position
        npc['physical'],npc['wire']=position(npc,self.r.clock())
        return npc

    def cancel_ground(self):
        if self.ground is not None and self.ground['answer']is None:
            self.r.terrain.cancel_height(self.ground['ticket'])
        self.ground=None

    def clear(self):
        self.cancel_ground()
        self.no_jump_until=0;self.stagger_until=0;self.actor=None
        self.seen={key:id(cast)for key,cast in self.r.casts.items()if cast['charged']and cast['accepted']}

    def jumping(self,skill):
        from native_first_jump import STAGES,PRODUCERS
        from native_career_flight import HOP,roots
        from native_jump import JUMP_IDS
        return skill in {*STAGES,*PRODUCERS,*JUMP_IDS,HOP,1101700,1101800,1103200,*roots(self.r.c.profile['id'])}

    def _bloodtower_rooted(self):
        from native_dungeon_bloodtower_yuhudie import BloodTowerButterfly
        from native_dungeon_bloodtower_zhan import ZhanMengHun
        m=self.r.document_mechanics
        return type(m) in (BloodTowerButterfly,ZhanMengHun) and m.rooted()

    def reject_cast(self,skill):
        from native_dungeon_heiwugong import Heiwugong
        if type(self.r.document_mechanics) is Heiwugong and self.r.document_mechanics.deadline is not None:
            return '蜈蚣锁喉，按 F 呼叫未中毒同伴解救。'
        from native_dungeon_heart_sword_control import current as heart_bind
        binding=heart_bind(self.r)
        if binding is not None:return binding.reject_cast(skill)
        from native_dungeon_gaolaoda import GaoLaoda
        from native_dungeon_xingliujian import current as xing_current
        xing = xing_current(self.r)
        if xing is not None and xing.meteor.raining:
            from native_roll_completion import ROLLS
            if skill in ROLLS:
                return '星如雨期间无法翻滚，请走出陨石落点。'
        if xing is not None:
            reason = xing.traces.reject_cast(skill)
            if reason:return reason
        if type(self.r.document_mechanics) is GaoLaoda:
            bloom = self.r.document_mechanics.bloom
            if bloom.bound() and not bloom.escape_skill(skill):return '舞女魅惑，暂时无法施法。'
        from native_dungeon_yaoyue import current as yaoyue_current
        yaoyue=yaoyue_current(self.r)
        if yaoyue is not None and yaoyue.cold.frozen():return '寒冰冻结，等待救援或按 F 耗血解冻。'
        if yaoyue is not None and yaoyue.frost.bound():
            if self.r.clock()>=yaoyue.frost.blast.deadline:return '烬梦引爆炸正在结算。'
            if not yaoyue.frost.escape_skill(skill):return '烬梦引定身，使用解控。'
        from native_dungeon_conglongxuan import current as clx_current
        clx = clx_current(self.r)
        if clx is not None:
            reason = clx.reject_cast(skill)
            if reason is not None:return reason
        from native_dungeon_huamanlou import current as hua_current
        hua = hua_current(self.r)
        if hua is not None:
            reason = hua.reject_cast(skill)
            if reason is not None:return reason
        from native_dungeon_ximen import current as ximen_current
        ximen = ximen_current(self.r)
        if ximen is not None:
            reason = ximen.reject_cast(skill)
            if reason is not None:return reason
        from native_dungeon_luxiaofeng import current as lu_current
        lu = lu_current(self.r)
        if lu is not None:
            reason = lu.reject_cast(skill)
            if reason is not None:return reason
        from native_dungeon_xuanjia import current as xuanjia_current
        xuan = xuanjia_current(self.r)
        if xuan is not None:
            reason = xuan.reject_cast(skill)
            if reason is not None:return reason
        from native_dungeon_xuezi import current as xuezi_current
        xuezi=xuezi_current(self.r)
        if xuezi is not None:
            reason=xuezi.reject_cast(skill)
            if reason is not None:return reason
        from native_dungeon_peidaoshi import current as pei_current
        pei=pei_current(self.r)
        if pei is not None:
            reason=pei.reject_cast(skill)
            if reason is not None:return reason
        from native_dungeon_juezhi_combo import current
        from native_dungeon_xuewumei import current as xue_current
        from native_dungeon_rongsuwen import current as rong_current
        from native_dungeon_suyelai import current as su_current
        from native_dungeon_liqinglian import current as li_current
        from native_dungeon_zhuque import current as zhu_current
        from native_dungeon_gongsunling import current as gsl_current
        from native_dungeon_wanchunliu import current as wan_current
        from native_dungeon_tujiaojiao import current as tu_current
        from native_dungeon_yannantian import current as yan_current
        from native_dungeon_jiangxiaoyu import current as jiang_current
        from native_dungeon_zhangjing import current as zhang_current
        combo=current(self.r) or xue_current(self.r) or rong_current(self.r) or su_current(self.r) or li_current(self.r) or wan_current(self.r) or yan_current(self.r) or jiang_current(self.r) or zhang_current(self.r) or tu_current(self.r) or zhu_current(self.r) or gsl_current(self.r)
        if combo is not None:
            reason=combo.reject_cast(skill)
            if reason is not None:return reason
        if miao_bound(self.r):
            return '缠影待援：等待同实例队友近身救援'
        if type(self.r.document_mechanics) is Leizang and self.r.document_mechanics.paralyzed():
            return '藏之缚麻痹：等待同实例队友近身救援'
        if self._bloodtower_rooted() and skill not in ESCAPES:
            from native_roll_completion import ROLLS
            from native_career_motion_owner import _catalog
            motion=_catalog()['rows'].get(skill)
            if (skill in ROLLS or self.jumping(skill) or
                motion is not None and motion.get('kind') in ('signed_segment_group','native_rush','static_planar_curve')):
                return self.r.boss['row']['name']+'定身期间暂时无法移动。'
        if not self.active():return None
        now=self.r.clock()
        from native_dungeon_puppet_xiaosiwu import PuppetXiaosiwu
        from native_roll_completion import ROLLS
        m=self.r.document_mechanics
        if type(m)is PuppetXiaosiwu and m.mode=='soul'and not self.jumping(skill)and skill not in ROLLS:return '阴阳大悲赋：技能被封，请走位解开五眼'
        if now<self.no_jump_until and self.jumping(skill):return '真气紊乱：暂时无法起跳'
        from native_zhenpai_recast import input_owned as town_input
        entry=self.r.c.active[0].entry_skills
        if now<self.stagger_until and skill not in ESCAPES and not town_input(entry,skill):return self.label+'：等待恢复或使用解控'
        return None

    def stage_anuan_escape(self,proposed,entry,skill):
        from native_zhenpai_recast import input_owned as town_input
        progress=proposed.travel['instance']['anuan']
        if not progress['locked'] or not (skill in ESCAPES or town_input(entry,skill)):return False
        progress['locked']=False
        return True

    def accepted(self,key,cast):
        from native_dungeon_heart_sword_control import current as heart_bind
        binding=heart_bind(self.r)
        if binding is not None:return binding.m.launch.accepted(key,cast)
        from native_dungeon_gaolaoda import GaoLaoda
        if type(self.r.document_mechanics) is GaoLaoda and cast['charged'] and cast['accepted']:
            return self.r.document_mechanics.bloom.accepted(key, cast)
        from native_dungeon_juezhi_combo import current
        from native_dungeon_xuewumei import current as xue_current
        from native_dungeon_rongsuwen import current as rong_current
        from native_dungeon_suyelai import current as su_current
        from native_dungeon_liqinglian import current as li_current
        from native_dungeon_wanchunliu import current as wan_current
        from native_dungeon_tujiaojiao import current as tu_current
        from native_dungeon_yannantian import current as yan_current
        from native_dungeon_jiangxiaoyu import current as jiang_current
        from native_dungeon_zhangjing import current as zhang_current
        combo=current(self.r) or xue_current(self.r) or rong_current(self.r) or su_current(self.r) or li_current(self.r) or wan_current(self.r) or yan_current(self.r) or jiang_current(self.r) or zhang_current(self.r) or tu_current(self.r)
        if combo is not None:return combo.accepted(key,cast)
        from native_dungeon_shewang import Shewang
        if type(self.r.document_mechanics) is Shewang and key[0] in ESCAPES and cast['charged'] and cast['accepted']:
            return self.r.document_mechanics.escape_pull(cast)
        if (self._bloodtower_rooted() and key[0] in ESCAPES and cast['charged'] and cast['accepted']
            and self.r.document_mechanics.escape_root(cast['created'])):
            return self.r._notice('已解除'+self.r.boss['row']['name']+'定身。')
        if not self.active()or not cast['charged']or not cast['accepted']:return []
        if self.seen.get(key)==id(cast):return []
        self.seen[key]=id(cast)
        while len(self.seen)>256:del self.seen[next(iter(self.seen))]
        now=self.r.clock();skill=key[0];packets=[]
        from native_zhenpai_recast import input_owned as town_input
        entry=self.r.c.active[0].entry_skills
        if (skill in ESCAPES or town_input(entry,skill)) and now<self.stagger_until:
            self.stagger_until=0;packets.extend(self.r._notice('已解除'+self.label+'。'))
        # 本版本12121001已改作突进；依用户旧话本文档，仅在本场另补驱散功能。
        if self.r.c.profile['id']==7 and skill==12121001 and now<self.no_jump_until:
            self.no_jump_until=0;packets.extend(self.r._notice('解意孤霜已驱散真气紊乱。'))
        b=self._source()
        if self.r.c.profile['id']==1 and skill==16102001 and b['row']['boss_id']==1:
            job=b.get('battle_sequence')
            if job and job['root']in KNEE and self.r._sample():
                point=self.r._sample()[0]
                if point[3]==b['physical'][3]and math.dist(point[:3],b['physical'][:3])<=500:
                    member=getattr(self.r,'shared_npc',None)
                    if member is not None:
                        from native_longshou_party_incoming import interrupt_knee
                        interrupt_knee(member,key,job,point)
                    else:
                        packets.extend(self.r._interrupt_boss_stage(self.r.boss,now))
                        self.r.boss['skill_ready'][job['root']]=now+15
                        packets.extend(self.r._notice('无痕剑意打断了谢晋膝撞。'))
        return packets

    def movement_request(self,mid,inner):
        from native_dungeon_tangxuanling_motion import movement_request
        constrained=movement_request(self.r,mid,inner)
        if constrained is not None:return constrained
        from native_dungeon_jiuchi_motion import movement_request as jiuchi_movement_request
        constrained=jiuchi_movement_request(self.r,mid,inner)
        if constrained is not None:return constrained
        leizang = type(self.r.document_mechanics) is Leizang and self.r.document_mechanics.paralyzed()
        miao = miao_bound(self.r)
        from native_dungeon_juezhi_combo import current
        from native_dungeon_xuewumei import current as xue_current
        from native_dungeon_rongsuwen import current as rong_current
        from native_dungeon_suyelai import current as su_current
        from native_dungeon_liqinglian import current as li_current
        from native_dungeon_zhuque import current as zhu_current
        from native_dungeon_wanchunliu import current as wan_current
        from native_dungeon_tujiaojiao import current as tu_current
        from native_dungeon_yannantian import current as yan_current
        from native_dungeon_jiangxiaoyu import current as jiang_current
        from native_dungeon_zhangjing import current as zhang_current
        combo=current(self.r) or xue_current(self.r) or rong_current(self.r) or su_current(self.r) or li_current(self.r) or wan_current(self.r) or yan_current(self.r) or jiang_current(self.r) or zhang_current(self.r) or tu_current(self.r) or zhu_current(self.r)
        from native_dungeon_peidaoshi import current as pei_current
        from native_career_action_read import now as action_now
        pei=pei_current(self.r)
        from native_dungeon_ximen import current as ximen_current
        ximen = ximen_current(self.r)
        from native_dungeon_heart_sword_control import current as heart_bind
        binding=heart_bind(self.r)
        from native_dungeon_yaoyue import current as yaoyue_current
        yaoyue=yaoyue_current(self.r)
        from native_dungeon_gaolaoda import GaoLaoda
        from native_dungeon_heiwugong import Heiwugong
        rooted=mid in (4,12) and (self._bloodtower_rooted() or leizang or miao
            or type(self.r.document_mechanics) is Heiwugong and self.r.document_mechanics.deadline is not None
            or type(self.r.document_mechanics) is GaoLaoda and self.r.document_mechanics.bloom.bound()
            or yaoyue is not None and (yaoyue.frost.bound() or yaoyue.cold.frozen())
            or binding is not None and binding.bound()
            or ximen is not None and ximen.bound()
            or combo is not None and combo.bound()
            or pei is not None and pei.p2.rooted(action_now(self.r)))
        if not rooted and (mid!=4 or not self.active()or self.r.clock()>=self.stagger_until):return None
        movement=self.r.c.movement;probe=copy.copy(movement);probe.observe(mid,inner)
        sample=self.r._sample()
        if sample is None:return []
        if rooted and (mid==4 and not struct.unpack_from('>i',inner,28)[0] or
                       mid==12 and probe.position==tuple(round(v)for v in sample[1])):return None
        if not rooted and self.r.clock()<self.stop_at:return []
        if not rooted:self.stop_at=self.r.clock()+.2
        return [build_stop(self.r.mall.actor,tuple(round(v)for v in sample[1]),0.)]

    def avoid(self,skill,position):
        r=self.r
        b=self._source()
        if r.context['map_id']not in MAPS or b is None or b['row']['boss_id']!=1 or skill not in SHOCK:return
        sample=r.entry_sample(r.scene,r.mall.actor,r.context['map_id'])
        if sample is None:return
        from native_air_fact import project
        scope=(r.mall.actor,r.context['map_id'],r.scene,r.instance)
        facts=project(dict(scope=scope),sample)
        if facts.get('original_native_is_air')is True:raise DamageRejected('document_shockwave_airborne_dodge')

    def knee(self,skill):
        b=self._source()
        return self.r.context['map_id']in MAPS and b is not None and b['row']['boss_id']==1 and skill in KNEE

    def quote_knee(self,skill,caster,defender,**kwargs):
        from native_dungeon_damage import quote_npc_attack
        data=self.r._npc_data();node=copy.deepcopy(data['nodes'][str(skill)])
        node['selection'].update(distanceMin=0,distanceMax=500,range=500)
        catalog=dict(data,nodes=dict(data['nodes'],**{str(skill):node}))
        plan=quote_npc_attack(skill,caster,defender,catalog_data=catalog,aggregate_combo=False,**kwargs)
        plan['adapter_notes'].append('LOCAL document knee uses original62805/62806 visual and coefficients within5m;original resource reach retained in source')
        return plan

    def prepare(self,skill,plan,incoming,position,*,environment=None):
        r=self.r;b=self._source()
        from native_dungeon_hazard import HazardHit
        from native_dungeon_weiwuya import WeiHit
        if type(environment) is WeiHit and environment.kind == 'transfer':
            return environment.controller.trial.transfer(self, environment)
        from native_dungeon_heart_sword import HeartSword
        from heart_sword_content import GUARD_CONTROLS
        if type(environment)is HazardHit and type(environment.controller)is HeartSword and environment.ordinary_skill in GUARD_CONTROLS:
            return environment.controller.launch.prepare_control(environment,plan,incoming)
        entry=getattr(r.c.active[0],'entry_skills',None)
        if entry is not None:
            from native_career_incoming import Controller
            from native_career_target_conditions import values as target_conditions
            for stage in incoming.stages:
                controller=stage.controller
                if(type(controller)is Controller and target_conditions(entry,controller.attacker.actor,
                    registry=controller.registry,context=controller.context if '_juezhi_event_read' in controller.context else None).get('disable_control_output')):return None
        if type(environment) is RealmHit:
            return environment.control(self,plan,incoming,entry)
        from native_dungeon_zhangjing import ZhangHit
        if type(environment) is ZhangHit:
            return environment.controller.prepare_control(environment,plan,incoming)
        from native_dungeon_jiangxiaoyu import JiangHit
        if type(environment) is JiangHit:
            return environment.controller.prepare_control(environment,plan,incoming)
        from native_dungeon_yannantian import YanHit
        if type(environment) is YanHit:
            return environment.controller.prepare_control(environment,plan,incoming)
        from native_dungeon_tujiaojiao import TuHit
        if type(environment) is TuHit:
            return environment.controller.prepare_control(environment,plan,incoming)
        from native_dungeon_wanchunliu import WanHit
        if type(environment) is WanHit:
            return environment.controller.prepare_control(environment,plan,incoming)
        from native_dungeon_liqinglian import LiHit
        if type(environment) is LiHit:
            return environment.controller.prepare_control(environment,plan,incoming)
        from native_dungeon_zhuque import ZhuHit, rules as zhu_rules
        mirror = type(environment) is ZhuHit and environment.kind == 'mirror_pressure'
        from native_dungeon_suyelai import SuHit
        if type(environment) is SuHit:
            return environment.controller.prepare_control(environment,plan,incoming)
        from native_dungeon_rongsuwen import RongHit
        if type(environment) is RongHit:
            return environment.controller.prepare_control(environment,plan,incoming)
        from native_dungeon_xuewumei import XueHit
        if type(environment) is XueHit:
            return environment.controller.prepare_control(environment,plan,incoming)
        from native_dungeon_juezhi_combo import ComboHit
        if type(environment)is ComboHit:
            return environment.controller.combo.prepare_control(environment,plan,incoming)
        from native_dungeon_jiaowang import JiaowangHit
        if type(environment)is JiaowangHit:return environment.controller.control_proposal(environment,plan,incoming,position)
        from native_dungeon_situyin import SituyinHit
        if type(environment)is SituyinHit:return environment.controller.control_proposal(environment,plan,incoming,position)
        from native_dungeon_shenguhong import ShenguhongHit
        if type(environment)is ShenguhongHit:return environment.controller.control_proposal(environment,plan,incoming,position)
        from native_dungeon_guibuyin import GuibuyinHit
        if type(environment)is GuibuyinHit:return environment.controller.control_proposal(environment,plan,incoming,position)
        from native_dungeon_duyunsong import DuyunsongHit
        from native_dungeon_mafangling import MaHit
        from native_dungeon_murongying import MurongHit
        from native_dungeon_xiaosiwu import XiaoHit
        from native_dungeon_jiangshan import JiangshanHit
        from native_dungeon_bailuzhou import BaiHit
        from native_dungeon_tangqingrong import TangHit
        from native_dungeon_xiaodaoren import DaoHit
        from native_dungeon_gongsunjian import GongsunHit
        from native_dungeon_yaoshi import YaoshiHit
        from native_dungeon_shilouyun import ShilouyunHit
        from native_dungeon_jumorenou import JumorenouHit
        from native_dungeon_qinmo import QinmoHit
        from native_dungeon_lanfengyue import LanfengyueHit
        from native_dungeon_anuan import AnuanHit
        from native_dungeon_chunyumodi import ChunyumodiHit
        from native_dungeon_yeer import YeerHit
        from native_dungeon_puppet_xiaosiwu import PuppetXiaoHit
        from native_dungeon_mingyuexin import MingyuexinHit
        from native_dungeon_liyutang import LiyutangHit
        from native_dungeon_yezhiqiu import YezhiqiuHit
        from native_dungeon_quwuyi import QuwuyiHit
        from native_dungeon_guibuyang import GuibuyangHit
        from native_dungeon_xuezi import XueZiHit, rules as xuezi_rules
        xuezi = type(environment) is XueZiHit and environment.kind in ('charge','pair_break') and environment.connected
        broken = xuezi and environment.kind=='pair_break'
        miao = type(environment) in (MiaoHit, MiaoSharedHit) and environment.kind in ('bind', 'slash')
        leizang=type(environment)is LeizangHit and environment.binding
        gui=type(environment)is GuibuyangHit and environment.kind=="pounce"
        qu=type(environment)is QuwuyiHit and environment.kind=='white'
        yq=type(environment)is YezhiqiuHit and environment.kind=='root'
        li=type(environment)is LiyutangHit and environment.kind=='teleport'
        ming=type(environment)is MingyuexinHit and environment.kind=='root'
        puppet=type(environment)is PuppetXiaoHit and environment.kind in('teleport','acupoint')
        yeer=type(environment)is YeerHit and environment.kind=='wood'
        chun=type(environment)is ChunyumodiHit and environment.kind=='pull'
        an=type(environment)is AnuanHit and environment.kind=='acupoint'
        lan=type(environment)is LanfengyueHit and environment.kind in('fan','soul')
        qm=type(environment)is QinmoHit and environment.kind=='relay'
        du=type(environment)is DuyunsongHit and environment.kind in('pull','freeze')
        ma=type(environment)is MaHit and environment.kind=='pull'
        murong=type(environment)is MurongHit
        xiao=(type(environment)is XiaoHit and environment.mode=='poison'and environment.controller.phase==2
            and(environment.controller.phase3_ticks+1)%5==0)
        jiang=type(environment)is JiangshanHit and(environment.kind in('force','technique')or environment.kind=='frost'and environment.after_frost>=20)
        bai=type(environment)is BaiHit and environment.kind=='pull'
        yao=type(environment)is YaoshiHit and environment.kind=='pull'
        shil=type(environment)is ShilouyunHit and environment.kind=='pull'
        jumo=type(environment)is JumorenouHit and environment.kind in('link','charge','rage')
        tang=type(environment)is TangHit and environment.kind=='silk'
        dao=type(environment)is DaoHit and environment.kind=='liyuan'
        gs=type(environment)is GongsunHit and environment.kind in('charge','cloud','five')and not any(h.get('blocked')for h in plan['hits'])
        if not any(h['hit']for h in plan['hits'])or plan['killed']:return None
        ordinary=environment is None and ordinary_npc_control(r.context['map_id'],b['row']['boss_id'],skill)
        knee=ordinary and skill in KNEE
        water=ordinary and skill==WATER
        if not(mirror or xuezi or miao or leizang or knee or water or du or ma or murong or xiao or jiang or bai or tang or dao or gs or yao or shil or jumo or qm or lan or an or chun or yeer or puppet or ming or li or yq or qu or gui):return None
        entry=getattr(r.c.active[0],'entry_skills',None)
        at=environment.at if xuezi or mirror else r.clock()
        if incoming_control_prevented(r,entry,incoming,at):return None
        member=getattr(r,'shared_npc',None)
        if member is not None:
            from native_longshou_party_incoming import source_for
            source=source_for(member)
            if source is None:raise ValueError('共享话本控制缺少本次实际来袭')
            key=(r.instance,source.attack['generation'],skill,source.flow)
        else:key=(r.instance,id(b),skill,r.flow)
        if mirror:return HitControl(self,key,0,zhu_rules()['mirror_stagger_ms']/1000,label=ZHU_MIRROR_PRESSURE)
        if miao and environment.kind == 'bind':return HitControl(self,key,0,0,label=MIAO_BIND_LABEL)
        if leizang:return HitControl(self,key,0,0,label=LEIZANG_LABEL)
        if li:
            m=environment.controller;a=m.teleport_origin;b=m.teleport_target
            return HitControl(self,key,0,.8,m.teleport_path,math.atan2(b[1]-a[1],b[0]-a[0]),'勘破传中')
        if gui:return HitControl(self,key,0,6,label='华英犬扑咬束缚')
        if yq:return HitControl(self,key,0,5,label='叶知秋魔傀定身')
        if ming:return HitControl(self,key,0,1,label='明月心七叶束缚')
        if puppet:
            m=environment.controller
            if environment.kind=='teleport':
                a=m.acu_origin;b=m.eyes['anchor']['physical']
                return HitControl(self,key,0,.8,m.acu_path,math.atan2(b[1]-a[1],b[0]-a[0]),'移穴传送')
            return HitControl(self,key,0,m.acu_duration,label='封穴待援')
        if yeer:return HitControl(self,key,0,3,label='冶儿木桩定身')
        if an:return HitControl(self,key,0,max(0,environment.controller.final_due-r.clock()),label='阿暖解穴误序')
        if qm:return HitControl(self,key,0,environment.controller.rules['p3_stun_seconds'],label='琴魔接力晕眩')
        if knee:return HitControl(self,key,8,0)
        if murong:return HitControl(self,key,0,3,label='拔剑紊乱'if environment.kind=='confusion'else'悬剑定身')
        if gs:return HitControl(self,key,0,3 if environment.kind=='cloud'else 1.5,label='云台冰冻'if environment.kind=='cloud'else'风雷冰冻'if environment.kind=='charge'else'五云剑锁定')
        if dao:return HitControl(self,key,0,1.2,label='离渊定身')
        if tang:return HitControl(self,key,0,1.2,label='儡丝定身')
        if jumo and environment.kind=='link':return HitControl(self,key,0,max(0,environment.controller.due-r.clock()),label='巨魔连线')
        if xiao:return HitControl(self,key,0,1.5,label='黑魂紊乱')
        if jiang:return HitControl(self,key,0,3,label='极寒冻伤'if environment.kind=='frost'else'龙吟三破束缚'if environment.kind=='force'else'怒扫乾坤压制')
        if du and environment.kind=='freeze':return HitControl(self,key,0,4,label='凝血成冰')
        stagger=.8 if du or ma or bai or yao or lan or chun else 1.2;label='淳于末迪吸附'if chun else'蓝奉月吸附'if lan else'巨魔冲击'if jumo else'释楼云锁链吸附'if shil else'药师摄毒拉拽'if yao else'伞舞旋吸附'if bai else'乾坤倒转吸力'if ma else'星辰坠吸力'if du else'击水僵直'
        if qu:stagger=3.;label='曲无忆白虎束缚'
        if miao:stagger=environment.controller.rules['slash']['stagger_seconds'];label='脑残劈击退'
        if xuezi:stagger=1.2;label='雪子断线弹开' if broken else '雪子冲锋击退'
        now=r.clock();sample=r._sample()
        if sample is None:return HitControl(self,key,0,stagger,label=label)
        begin=sample[0];wire=sample[1]
        pending=self.ground
        if pending is not None and pending['key']!=key:self.cancel_ground();pending=None
        if (yao or shil or lan or chun)and pending is not None and pending['source_physical']!=b['physical']:self.cancel_ground();pending=None
        if pending is None:
            angle=math.atan2(begin[1]-b['physical'][1],begin[0]-b['physical'][0])
            distance=-max(0,math.dist(begin[:2],b['physical'][:2])-300)if du or ma or bai or yao or shil or lan or chun else 300 if qu else 600
            if miao:distance=environment.controller.rules['slash']['knockback_distance']
            if broken:
                from native_dungeon_solo_link import PUSH
                angle=math.atan2(begin[1]-environment.origin[1],begin[0]-environment.origin[0])
                distance=PUSH
            elif xuezi:distance=xuezi_rules()['charge_knockback_cm']
            points=[dict(key=f'话本控制:{r.instance}:{r.flow}:{i}',x=round(begin[0]+math.cos(angle)*distance*i/3),
                y=round(begin[1]+math.sin(angle)*distance*i/3),layer=begin[3])for i in range(4)]
            ticket=r.terrain.request(r.scene,r.mall.actor,r.context['map_id'],points,wire[2])
            if not ticket:return HitControl(self,key,0,stagger,label=label)
            self.ground=pending=dict(key=key,ticket=ticket,begin=begin,wire=wire,points=points,angle=angle,deadline=now+1.5,answer=None,source_physical=b['physical']if yao or shil or lan or chun else None)
            raise AwaitGround()
        if pending['answer']is None:pending['answer']=r.terrain.take(pending['ticket'])
        if pending['answer']is None:
            if now<pending['deadline']:raise AwaitGround()
            return HitControl(self,key,0,stagger,label=label)
        answer=pending['answer']
        if (jumo or lan or chun or qu)and now>pending['deadline']:return HitControl(self,key,0,stagger,label=label)
        if chun and answer.get('scene')!=r.scene:return HitControl(self,key,0,stagger,label=label)
        if answer.get('scene',r.scene)!=r.scene or begin[3]!=pending['begin'][3]or math.dist(begin[:3],pending['begin'][:3])>60:
            return HitControl(self,key,0,stagger,label=label)
        rows={p['key']:p for p in answer.get('points',())if p.get('ok')};path=[];height=begin[2]
        for q in pending['points']:
            p=rows.get(q['key'])
            if p is None or(p['x'],p['y'],p.get('layer',q['layer']))!=(q['x'],q['y'],q['layer']):return HitControl(self,key,0,stagger,label=label)
            if not all(type(p.get(k))in(int,float)and math.isfinite(p[k])for k in('physical_z','wire_z'))or abs(p['physical_z']-height)>80:return HitControl(self,key,0,stagger,label=label)
            height=p['physical_z'];path.append((q['x'],q['y'],round(p['wire_z']),q['layer']))
        path[0]=tuple(round(v)for v in wire)
        return HitControl(self,key,0,stagger,tuple(path),pending['angle'],label)

    def installed(self,proposal):
        if proposal is None:return []
        from native_dungeon_zhangjing_earthquake import EarthquakeBind
        if type(proposal) is EarthquakeBind:return proposal.owner.install_control(proposal)
        from native_dungeon_heart_sword_launch import LaunchControl
        if type(proposal)is LaunchControl:return proposal.owner.install_control(proposal)
        from native_dungeon_liqinglian import LiControl
        if type(proposal) is LiControl:return proposal.owner.install_control(proposal)
        from native_dungeon_suyelai import SuControl
        if type(proposal) is SuControl:return proposal.owner.install_control(proposal)
        from native_dungeon_rongsuwen import RongControl
        if type(proposal) is RongControl:return proposal.owner.install_control(proposal)
        from native_dungeon_xuewumei import XueControl
        if type(proposal) is XueControl:return proposal.owner.install_control(proposal)
        from native_dungeon_juezhi_combo import Control
        if type(proposal)is Control:return proposal.combo.install_control(proposal)
        r=self.r;now=r.clock()
        b=self._source();member=getattr(r,'shared_npc',None)
        if member is not None:
            from native_longshou_party_incoming import source_for
            source=source_for(member)
            key=(r.instance,source.attack['generation'],proposal.key[2],source.flow)if source is not None else None
        else:key=(r.instance,id(r.boss),proposal.key[2],r.flow)
        if proposal.owner is not self or proposal.key!=key:raise ValueError('话本控制来源已变化')
        if proposal.label == MIAO_BIND_LABEL:
            if not miao_bound(r):return []
            entry=getattr(r.c.active[0],'entry_skills',None)
            if entry is not None:entry.cancel('document_miaotianwang_bind')
            r.emit('miaotianwang_bind_installed',instance=r.instance,actor=r.mall.actor)
            return r._notice('缠影命中，等待同实例队友救援。')
        if type(r.document_mechanics) is Leizang and proposal.label == LEIZANG_LABEL:
            if not r.document_mechanics.paralyzed():
                return []
            entry=getattr(r.c.active[0],'entry_skills',None)
            if entry is not None:entry.cancel('document_leizang_paralysis')
            r.emit('dungeon_leizang_control_installed',instance=r.instance,actor=r.mall.actor)
            return r._notice('藏之缚麻痹：等待同实例队友近身救援。')
        stagger=proposal.stagger
        if proposal.label==ZHU_MIRROR_PRESSURE:
            mechanic=r.document_mechanics;mirror=mechanic.saved['mirror']
            if mirror is None:return []
            stagger=min(stagger,(mirror['end_ms']-mechanic.at_ms(now))/1000)
            if stagger<=0:return []
        self.actor=b['actor'];self.no_jump_until=max(self.no_jump_until,now+proposal.no_jump)if proposal.no_jump else self.no_jump_until
        self.stagger_until=max(self.stagger_until,now+stagger)if stagger else self.stagger_until
        self.cancel_ground()
        if stagger:
            self.label=proposal.label
            entry=getattr(r.c.active[0],'entry_skills',None)
            if entry is not None:entry.cancel('document_hit_stagger')
        r.emit('dungeon_control_installed',instance=r.instance,spell=proposal.key[2],no_jump_until=self.no_jump_until,
            stagger_until=self.stagger_until,knockback_path_sent=bool(proposal.path),physical_arrival_verified=False)
        if proposal.no_jump:return r._notice('真气紊乱：8秒内无法起跳，可走位躲避；天香解意孤霜可驱散。')
        return r._notice(proposal.label+'：可用解控脱离。')

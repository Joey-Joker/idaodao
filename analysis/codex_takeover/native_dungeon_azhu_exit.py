"""阿筑死亡退出的复起草稿，与原场景退出共用一次 Store。"""
import uuid
from native_dungeon_azhu_state import initial
from native_dungeon_packets import build_same_scene_revive
from native_item_effects import build_power_sync
from native_skill_cooldowns import build_skill_cooldown


class ExitRecovery:
    def __init__(self,runtime):
        self.r=runtime;self.before=runtime.store.state
        self.dingli=max(0,runtime.c.profile['fight'][62])
        self.old_sync=runtime.effect.sync()
        self.powers=dict(runtime.effect.powers)
        for index in(0,1):
            maximum=self.before.powers[index][1];self.powers[index]=(maximum,maximum)
        self.powers[3]=(self.dingli,self.dingli)
        self.new_sync=build_power_sync(runtime.mall.actor,self.powers)
        self.packets=list(build_same_scene_revive(runtime.mall.actor,hp=self.powers[0],mp=self.powers[1],
            dingli=self.powers[3],position=runtime.checkpoint))
        self.packets.extend(build_skill_cooldown(row,remaining_ms=0,total_ms=0)
            for row in runtime.active_cd_bindings.values())

    def prepare(self,proposed):
        if self.r.store.state is not self.before:raise ValueError('阿筑死亡退出的原Store已变化')
        pending=proposed.travel['pending'];previous=pending['previous_instance']
        if pending['scope']!='instance_exit'or previous['id']!=self.r.instance:
            raise ValueError('阿筑死亡复起必须属于原话本退出事务')
        for index in(0,1):proposed.powers[index]=self.powers[index]
        if previous['mechanics']['kind']=='langke_azhu_member':
            # 成员复起沿原_retry清除本人旧机关，回退重新建立实际位置首锚。
            previous.pop('mechanics')
            return
        prior=previous['mechanics']['state']
        if prior['reason']=='player-death':
            # 原退出超时/重登回退复用 previous_instance，恢复合法的已复起场。
            fresh=initial(prior['ground'],self.r.checkpoint,generation=uuid.uuid4().hex)
            fresh['state'].update(epoch=prior['epoch']+1,serial=prior['serial']+1,paused=True)
            previous['mechanics']=fresh
            from native_dungeon_runtime import actor_id
            hp=previous['hp'][str(actor_id(previous['id'],1))];hp[0]=hp[1]

    def scene_packets(self,packets):
        # 场景包仍在提交前纯生成；替换原完整资源同步包，避免随后再发死者HP。
        return [self.new_sync if packet==self.old_sync else packet for packet in packets]

    def installed(self):
        r=self.r;r.effect.powers[3]=self.powers[3]
        r.dead_at=None;r.casts.clear();r.cooldowns.clear();r.active_cd_bindings.clear()
        return [*self.packets,*r._clear_casts()]

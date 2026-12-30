"""已生成话本机关的接触伤害提案；复用原职业防御与Store事务。"""
from dataclasses import dataclass,replace

POLICY='offline-document-hazard-v1'


@dataclass(frozen=True)
class HazardHit:
    controller:object
    serial:int
    actors:tuple
    position:tuple
    damage:int
    skill_id:int=66613
    source_actor:int=0
    ordinary_skill:int=0
    interval:float=1.
    routine:int=0x101
    environment_note:str='原龙卷AI引用66613；当前技能伤害参数未取回，按离线最大气血比例结算接触伤害。'
    damage_ratio:float=1.

    @property
    def source(self):
        r=self.controller.r
        if not self.source_actor:return r.boss
        from native_dungeon_units import target
        return target(r,self.source_actor)

    @property
    def receipt(self):
        r=self.controller.r
        return f'document-hazard:{r.instance}:{r.boss["actor"]}:{self.serial}'

    def validate(self):
        c=self.controller;r=c.r
        if r.document_mechanics is not c or r.boss is not c.boss or c.serial!=self.serial:
            raise ValueError('话本机关伤害来源已变化')
        if not r.active()or r.boss['hp'][0]<=0 or r.store.state.powers[0][0]<=0:
            raise ValueError('话本机关战斗已结束')
        if tuple(c.contacts(self.position))!=self.actors:raise ValueError('话本伤害参与者状态已变化')
        if self.source is None or self.source['hp'][0]<=0:raise ValueError('话本伤害单位已失效')

    def quote(self,defender,*,incoming,incoming_modifiers=None):
        self.validate();r=self.controller.r
        if self.ordinary_skill:
            from native_dungeon_damage import quote_npc_attack,POLICY as DAMAGE_POLICY
            caster=r._npc(self.source)
            if self.damage_ratio!=1.:
                caster=replace(caster,outgoing_hp_multiplier=caster.outgoing_hp_multiplier*self.damage_ratio)
            plan=quote_npc_attack(self.ordinary_skill,caster,defender,policy=DAMAGE_POLICY,
                rng=r.rng,catalog_data=r._npc_data(),aggregate_combo=False,incoming=incoming,incoming_modifiers=incoming_modifiers)
            plan.update(environmental=False,document_receipt=self.receipt,hazard_actors=self.actors,
                document_attack_fallback='已确认附属NPC使用本地既有62105普攻载体与自身原攻防；原技能条件未解'
                    if self.ordinary_skill==62105 else '附属NPC使用已捕获原AI直接攻击与自身原攻防；出招排程为离线规则')
            return plan
        hp=(defender.hp,defender.max_hp);dp=(defender.dingli,defender.max_dingli)
        damage=min(hp[0],self.damage);after=(hp[0]-damage,hp[1])
        return dict(policy=POLICY,environmental=True,original_server_formula=False,
            caster=self.source['actor'],target=defender.actor_id,skill_id=self.skill_id,
            expected_hp=hp,new_hp=after,expected_dingli=dp,new_dingli=dp,
            damage=damage,incoming_damage=self.damage,incoming_complete=True,incoming_quote_mode=incoming,
            dingli_damage=0,killed=after[0]==0,non_damaging=False,
            hits=[dict(skill_id=self.skill_id,hit=True,blocked=False,critical=False,
                hit_chance=1.,block_chance=0.,incoming_damage=self.damage,damage=damage,new_hp=after[0],
                new_dingli=dp[0],dingli_damage=0)],
            document_receipt=self.receipt,hazard_actors=self.actors,
            notes=[self.environment_note])

    def committed(self):
        c=self.controller;r=c.r
        if self.receipt not in r.context['casts']:raise ValueError('机关伤害尚未提交')
        c.serial+=1;c.next_damage=r.clock()+self.interval
        from native_dungeon_heart_sword import HeartSword
        if type(c)is HeartSword:c.guard_attack_committed(self)

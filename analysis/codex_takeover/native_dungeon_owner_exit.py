"""首领退出草稿：死亡复起及机制单位退休与离场共用一次Store。"""
from native_dungeon_packets import build_same_scene_revive
from native_item_effects import build_power_sync
from native_skill_cooldowns import build_skill_cooldown


def owns_dynamic_exit(mechanic):
    from native_dungeon_murongying import Murongying
    from native_dungeon_jiangshan import Jiangshan
    from native_dungeon_qinmo import Qinmo
    from native_dungeon_puppet_xiaosiwu import PuppetXiaosiwu
    from native_dungeon_yekai import Yekai
    from native_dungeon_luxiaojia import Luxiaojia
    from native_dungeon_chunyumodi import Chunyumodi
    from native_dungeon_liyutang import Liyutang
    from native_dungeon_quwuyi import Quwuyi
    from native_dungeon_tangqingfeng import Tangqingfeng
    from native_dungeon_shenguhong import Shenguhong
    from native_dungeon_situyin import Situyin
    from native_dungeon_heloumingyue import Heloumingyue
    from native_dungeon_sisters import Sisters
    from native_dungeon_shichenzhou import Shichenzhou
    from native_dungeon_tangxuanling import Tangxuanling
    from native_dungeon_jiaowang import Jiaowang
    from native_dungeon_jiuchi import Jiuchi
    from native_dungeon_yezhiqiu import Yezhiqiu
    from native_dungeon_tengyuan import Tengyuan
    from native_dungeon_jianfeng import Jianfeng
    from native_dungeon_zongjing import Zongjing
    from native_dungeon_zhaoyunbi import Zhaoyunbi
    from native_dungeon_cangwu import Chenfeng
    from native_dungeon_duyunsong import Duyunsong
    from native_dungeon_mafangling import Mafangling
    from native_dungeon_xiaosiwu import Xiaosiwu
    from native_dungeon_bailuzhou import Bailuzhou
    from native_dungeon_guibuyang import Guibuyang
    from native_dungeon_conglonghuang import Conglonghuang
    from native_dungeon_guibuyin import Guibuyin
    from native_dungeon_bloodtower_yuhudie import BloodTowerButterfly
    from native_dungeon_bloodtower_yeer import BloodTowerYeer
    from native_dungeon_bloodtower_zhan import ZhanMengHun
    from native_dungeon_longshou import Longshou
    from native_dungeon_tornado import Tornadoes
    from native_dungeon_xinniang import Xinniang
    from native_dungeon_dingqiu import Dingqiu
    from native_dungeon_heiwugong import Heiwugong
    from native_dungeon_kuilei import KuileiArena
    from native_dungeon_nightpalace import NightPalace
    return type(mechanic) in (NightPalace, KuileiArena, Guibuyang, Conglonghuang, Murongying, Jiangshan, Qinmo, PuppetXiaosiwu, Chunyumodi, Luxiaojia, Yekai, Liyutang, Quwuyi, Tangqingfeng, Shenguhong, Situyin, Heloumingyue, Sisters, Shichenzhou, Tangxuanling, Jiaowang, Jiuchi, Yezhiqiu, Tengyuan,
        Jianfeng, Zongjing, Zhaoyunbi, Chenfeng, Duyunsong, Mafangling, Xiaosiwu, Bailuzhou, Guibuyin, BloodTowerButterfly, BloodTowerYeer, ZhanMengHun, Longshou, Tornadoes, Xinniang, Dingqiu, Heiwugong)


class OwnerExitRecovery:
    def __init__(self,runtime):
        self.r=runtime;self.before=runtime.store.state
        self.revive=self.before.powers[0][0]<=0 and runtime.checkpoint is not None
        self.packets=[]
        if not self.revive:return
        self.old_sync=runtime.effect.sync();self.powers=dict(runtime.effect.powers)
        for index in (0,1):
            maximum=self.before.powers[index][1];self.powers[index]=(maximum,maximum)
        dingli=max(0,runtime.c.profile['fight'][62]);self.powers[3]=(dingli,dingli)
        self.new_sync=build_power_sync(runtime.mall.actor,self.powers)
        self.packets=list(build_same_scene_revive(runtime.mall.actor,hp=self.powers[0],mp=self.powers[1],
            dingli=self.powers[3],position=runtime.checkpoint))
        self.packets.extend(build_skill_cooldown(row,remaining_ms=0,total_ms=0)
            for row in runtime.active_cd_bindings.values())

    def prepare(self,proposed):
        r=self.r
        if r.store.state is not self.before:raise ValueError('首领死亡退出的原Store已变化')
        pending=proposed.travel['pending'];previous=pending['previous_instance']
        if pending['scope']!='instance_exit' or previous['id']!=r.instance:
            raise ValueError('首领死亡复起必须属于原话本退出事务')
        if self.revive:
            for index in (0,1):proposed.powers[index]=self.powers[index]
            b=r.boss
            if b is not None and b['hp'][0]>0 and r.shared_npc is None:
                previous['hp'][str(b['actor'])]=[b['hp'][1],b['hp'][1]]
        if owns_dynamic_exit(r.document_mechanics):
            actors=set(r.dungeon_units)-{r.boss['actor']}
            if 'chunyumodi'in previous:actors.add(previous.pop('chunyumodi')['eagle'])
            if 'yezhiqiu'in previous:
                from native_dungeon_yezhiqiu import saved_actors
                actors.update(saved_actors(previous.pop('yezhiqiu')))
            if 'liyutang'in previous:
                from native_dungeon_liyutang import saved_actors
                actors.update(saved_actors(previous.pop('liyutang')))
            if 'puppet_xiaosiwu'in previous:
                from native_dungeon_puppet_xiaosiwu import saved_actors
                actors.update(saved_actors(previous.pop('puppet_xiaosiwu')))
            previous['hp']={key:value for key,value in previous['hp'].items()if int(key)not in actors}
            previous['dead']=[actor for actor in previous['dead']if actor not in actors]
        from native_dungeon_zhaoyunbi import Zhaoyunbi
        from native_dungeon_dingqiu import Dingqiu
        mechanic=r.document_mechanics
        if type(mechanic)is Zhaoyunbi:mechanic.clear_saved(previous)
        if type(mechanic)is Dingqiu:previous.pop('dingqiu',None)
        if self.revive:
            previous.pop('kuilei_errors',None)
            previous.pop('qinmo',None)
            previous.pop('anuan',None)
            previous.pop('luxiaojia_weak',None)
            previous.pop('yeer',None)
        from native_dungeon_conglongyu import Conglongyu
        if type(mechanic)is Conglongyu:
            for actor in mechanic.nodes:previous['hp'].pop(str(actor))
            previous['dead']=[actor for actor in previous['dead']if actor not in mechanic.nodes]
        from native_dungeon_yeer import Yeer
        if type(mechanic)is Yeer:
            actors={n['actor']for n in mechanic.peacocks.values()}
            previous['hp']={key:value for key,value in previous['hp'].items()if int(key)not in actors}
            previous['dead']=[actor for actor in previous['dead']if actor not in actors]
        from native_dungeon_mingyuexin import Mingyuexin
        if type(mechanic)is Mingyuexin:
            actors=set(r.dungeon_units)-{mechanic.boss['actor']}
            if 'mingyuexin'in previous:
                from native_dungeon_mingyuexin import saved_actors
                actors.update(saved_actors(previous.pop('mingyuexin')))
            previous['hp']={key:value for key,value in previous['hp'].items()if int(key)not in actors}
            previous['dead']=[actor for actor in previous['dead']if actor not in actors]
        from native_dungeon_hanyingying import Hanyingying
        if type(mechanic)is Hanyingying:
            actors=set(mechanic.units)
            previous['hp']={key:value for key,value in previous['hp'].items()if int(key)not in actors}
            previous['dead']=[actor for actor in previous['dead']if actor not in actors]
        from native_dungeon_heart_sword import HeartSword
        if type(mechanic)is HeartSword:
            actors=set(mechanic.nodes)
            previous['hp']={key:value for key,value in previous['hp'].items()if int(key)not in actors}
            previous['dead']=[actor for actor in previous['dead']if actor not in actors]
        from native_dungeon_shilouyun import Shilouyun
        from native_dungeon_lanfengyue import Lanfengyue
        if type(mechanic)in(Shilouyun,Lanfengyue):
            actors=set(r.dungeon_units)-{mechanic.boss['actor']}
            previous['hp']={key:value for key,value in previous['hp'].items()if int(key)not in actors}
            previous['dead']=[actor for actor in previous['dead']if actor not in actors]

    def scene_packets(self,packets):
        if not self.revive:return packets
        return [self.new_sync if packet==self.old_sync else packet for packet in packets]

    def installed(self):
        if not self.revive:return []
        r=self.r;r.effect.powers[3]=self.powers[3]
        r.dead_at=None;r.casts.clear();r.cooldowns.clear();r.active_cd_bindings.clear()
        return [*self.packets,*r._clear_casts()]

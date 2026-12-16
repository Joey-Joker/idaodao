"""杭州主线战斗的原对白、战斗点和结算。"""
import copy

from intro_protocol import build_generic_event
from jingmai_protocol import build_xiuwei_sync
from native_system_chat import build_system_chat
from npc_protocol import build_npc_function_response, build_npc_leave_talk
from story_places import SWORD,ESCORT,LAND_TEMPLE,FENGHE_BRIDGE,FENGHUANG_SIEGE
from story_dialogue import SceneDialogue,SceneWalk,ScenePath,approach


def sword_function(inst,req):
    store=inst.mall.store
    state=store.state
    row=state.story_opening
    npc=req['npc']
    function=req['function_id']
    rejected=[build_npc_function_response(npc,function,error=-1)]
    if (not inst.gameplay or req['params'] or row.get('quest')!=SWORD.quest
            or state.travel['pending'] or state.powers[0][0]<=0 or inst.npcs.talking!=npc):
        return rejected
    point=inst.npcs.interaction_point(npc)
    if not point:return rejected
    where=(inst.npcs.map_id,point['template_id'],point['instance_id'])
    ack=[build_npc_function_response(npc,function,error=0),build_npc_leave_talk(npc)]
    if function==1010450403:
        if where!=(10010,10104504,9848) or inst.context or row['bits']==SWORD.done:return rejected
        packets=inst.enter_story_scene(npc_function=function)
        return [*ack,*packets] if packets else rejected
    if (where!=(10755,20104550,9752) or row['bits']!=30 or not inst.context
            or inst.context['plane_id']!=SWORD.plane or inst.context['phase']!='active'):
        return rejected
    # 客户端末级功能83(1)，事件奖励槽1为原奖励28。
    proposed=copy.deepcopy(state)
    proposed.story_opening['bits']=SWORD.done
    proposed.travel['instance']['phase']='complete'
    for wallet,amount in (('bound_silver',2600),('xiuwei',1000)):
        proposed.wallets[wallet]=proposed.wallets.get(wallet,0)+amount
    try:
        store._commit(proposed)
    except OSError:
        return rejected
    inst.npcs.talking=None
    return [*ack,inst.mall.money(),build_xiuwei_sync(proposed.wallets['xiuwei'])]


class HangzhouBattle:
    def __init__(self,dungeon):
        from story_opening import HANGZHOU
        self.d=dungeon
        from story_dungeon import battle_rows
        dungeon.rows=battle_rows(HANGZHOU[str(self.spec.quest)]['combat_points'])
        dungeon.index=min(self.step,len(dungeon.rows))
        self.shown=None
        self.until=0

    @property
    def step(self):
        return self.d.store.state.story_opening['bits']

    def cue(self,number):
        return build_generic_event(0,self.spec.event,number)


class SwordSeller(HangzhouBattle):
    spec=SWORD
    stop=23228

    def poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:return []
        step=self.step
        if step==SWORD.done:
            return d.c.instances._leave(b'sword-seller:'+str(d.instance).encode())
        if d.store.state.powers[0][0]<=0:return combat()
        world=d.c.npcs
        # 原脚本的多行对白按各句时长依次播放。首幕等两个说话人可见才起镜。
        if self.shown!=step and step in (0,10,17,29):
            if step==0 and any(world.points[k]['actor'] not in world.visible for k in ('9752','9761')):
                return []
            cues,delay={0:((22270,22198,23057),36),10:((23073,),12),
                        17:((23079,),12),29:((23085,),12)}[step]
            self.shown=step
            self.until=d.clock()+delay
            return [self.cue(i) for i in cues]
        if d.clock()<self.until:return []
        if step==29:
            proposed=copy.deepcopy(d.store.state)
            proposed.story_opening['bits']=30
            d.store._commit(proposed)
            return [self.cue(23228),build_system_chat('【宝剑赠英雄】与金十八交谈，接受赠剑。',
                                                    server_time=int(d.store.wall_clock()))]
        if step==0 and self.until:
            self.until=0
            return [self.cue(22222),*combat()]
        return combat()


class ForestEscort(HangzhouBattle):
    spec=ESCORT
    stop=29971

    def __init__(self,dungeon):
        super().__init__(dungeon)
        from story_opening import HANGZHOU
        self.routes=HANGZHOU[str(self.spec.quest)]['approaches']
        self.lines=[]
        self.farewell_prompted=False

    def poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:return []
        step=self.step
        if step==self.spec.done:return d.c.instances._leave(b'forest-escort:'+str(d.instance).encode())
        if d.store.state.powers[0][0]<=0:return combat()
        world=d.c.npcs
        if self.shown!=step and step in (0,9,31,38):
            if step==0 and any(world.points[k]['actor'] not in world.visible for k in ('9802','9839')):return []
            if step==38:
                captain=world.points['9802']['actor']
                if world.talking!=captain or not world.interaction_point(captain):
                    packets=combat()
                    if not self.farewell_prompted:
                        packets.append(build_system_chat('【护镖慈云林】回到镖车旁，与镖头道别。',
                                                         server_time=int(d.store.wall_clock())))
                        self.farewell_prompted=True
                    return packets
            self.shown=step
            self.lines=list({0:((9,(29525,)),(15,(28305,28311,28269)),(14,(29971,6469))),
                             9:((4,(3545,)),(6,(5760,))),
                             31:((19,(29929,30059)),(0,(29971,))),
                             38:((31,(29553,)),(3,(21926,)))}[step])
        if d.clock()<self.until:return []
        if self.lines:
            duration,cues=self.lines.pop(0)
            self.until=d.clock()+duration
            return [self.cue(n) for n in cues]
        if step==38:
            state=copy.deepcopy(d.store.state)
            state.story_opening['bits']=self.spec.done
            state.travel['instance']['phase']='complete'
            d.store._commit(state)
            return d.c.instances._leave(b'forest-escort:'+str(d.instance).encode())
        packets=combat()
        packets.extend(approach(self,self.routes))
        return packets


class HangzhouEncounter(SceneDialogue):
    def __init__(self,dungeon):
        from bisect import bisect_left
        from story_opening import SHARED_STAGES
        from story_dungeon import battle_rows
        super().__init__(dungeon,self.spec)
        self.stage=SHARED_STAGES[str(self.spec.quest)]
        dungeon.rows=battle_rows(self.stage['combat_points'])
        dungeon.index=bisect_left(self.combat_steps,self.step)
        self.last_panel=None
        self.shown=None

    def fight(self,combat):
        d=self.d
        step=self.step
        packets=combat()
        if self.step!=step:return packets
        packets.extend(approach(self,self.stage['approaches']))
        if self.shown!=self.step:
            self.shown=self.step
            if self.panels:
                panel=next(cue for end,cue in self.panels if self.step<=end)
                if panel!=self.last_panel:
                    packets.append(self.cue(panel))
                    self.last_panel=panel
            row=d.rows[self.combat_steps.index(self.step)]
            p=row['position']
            route=self.stage['approaches'].get(str(row['boss_id']))
            x,y=route[-1][:2] if route else (p['x'],p['y'])
            packets.append(build_system_chat(f"【{self.stage['name']}】前往（{round(x/100)}，{round(y/100)}）击败{row['name']}。",
                                             server_time=int(d.store.wall_clock())))
        return packets


class LandTemple(HangzhouEncounter):
    spec=LAND_TEMPLE
    panels=((15,13037),(22,13038),(32,13102),(34,13156))
    stop=20514
    combat_steps=(*range(1,16),*range(17,23),*range(24,33),34)
    speeches={
        0:((2,186958),(3,15295),(4,27889),(0,13037)),
        16:((2,23805),(2,27892),(5,23812),(0,13038)),
        23:((2,27984),(5,26734),(3,24157),(0,13102)),
        33:((3,24188),(2,24195),(3,27952),(5,24200),(0,13156)),
        35:((3,25924),(0,20537),(4,27846),(6,27859),(0,27996),
            (4,27866),(8,27871),(0,20514),(4,27884)),
    }

    def __init__(self,dungeon):
        super().__init__(dungeon)
        self.merchants=[SceneWalk(dungeon,slot,(start,end),speed)
                        for slot,(start,end,speed) in self.stage['escape_routes'].items()]

    def poll(self,combat):
        d=self.d
        step=self.step
        if d.store.state.travel['pending']:return []
        if step==self.spec.done:return d.c.instances._leave(b'land-temple:'+str(d.instance).encode())
        if d.store.state.powers[0][0]<=0:return combat()
        if step in self.combat_steps:return self.fight(combat)
        world=d.c.npcs
        if self.next_line:
            packets=[]
            if step==23:
                for walk in self.merchants:packets.extend(walk.poll())
            due=self.play_due()
            if due is not None:return packets+due
            if step==23 and not all(walk.arrived for walk in self.merchants):return packets
            self.advance()
            self.next_line=0
            self.last_panel=self.speeches[step][-1][1]
            return packets
        hint={0:'到庙门前拦住流杀门众。',16:'进庙寻找被关押的行商（1864，1693）。',
              23:'回到行商身边，护送他们逃出土地庙。',33:'到庙中迎战流杀门总领贾刑。',
              35:'走近庙内的慕情（1852，1693），听她说明来历。'}[step]
        packets=[]
        if self.shown!=step:
            self.shown=step
            packets.append(build_system_chat('【流杀盘踞】'+hint,server_time=int(d.store.wall_clock())))
        slot={0:'65',16:'54',23:'54',35:'9916'}.get(step)
        if slot:
            actor=world.points[slot]
            sample=world._refresh_native_position()
            if not sample or world.position[3]!=0 or actor['actor'] not in world.visible:return packets
            x,y=sample['physical_position'][:2]
            radius=3000 if step==0 else 650
            if (x-actor['x'])**2+(y-actor['y'])**2>radius**2:return packets
        lines=[]
        for duration,cue in self.speeches[step]:
            actor_id=world.points['9916']['actor'] if cue in (27859,27996,27871) else world.owner if cue==26734 else 0
            lines.append((duration,[self.cue(cue,actor_id)]))
        return packets+self.dialogue(lines)


class FengheBridge(HangzhouEncounter):
    spec=FENGHE_BRIDGE
    stop=183034
    combat_steps=(*range(1,26),*range(27,32))
    panels=((25,757),(31,763))
    speeches={
        0:((3,3857),(0,3861),(4,3860),(0,757)),
        26:((5,556),(3,3850),(4,568),(0,3727),(2,3724),(0,763)),
        33:((3,4237),(3,4306),(0,4308),(3,4313),(5,4316),(3,4318),(6,4320),
            (3,4322),(2,4324),(3,4329),(6,4335),(0,1913),(4,4339),(2,4343)),
    }
    li_lines=(4316,4320,4324,4335,4339)

    def __init__(self,dungeon):
        super().__init__(dungeon)
        self.path=ScenePath(self,'9759')
        if self.step>=33:
            x,y,_,layer,*_=self.stage['li_paths'][0][-1]
            dungeon.c.npcs.points['9759'].update(x=x,y=y,layer=layer)

    def poll(self,combat):
        d=self.d
        step=self.step
        if d.store.state.travel['pending']:return []
        if step==self.spec.done:
            if self.next_line==0:
                self.next_line=d.clock()+5
                return [self.cue(4428)]
            if d.clock()<self.next_line:return []
            return d.c.instances._leave(b'fenghe-bridge:'+str(d.instance).encode())
        if d.store.state.powers[0][0]<=0:return combat()
        if step in self.combat_steps:return self.fight(combat)
        world=d.c.npcs
        if step in (32,34):
            packets=[]
            if self.shown!=step:
                self.shown=step
                msg='到桥头（2010，1889）与李红渠会合。' if step==32 else '目送李红渠离开枫荷桥。'
                packets.append(build_system_chat('【取道凤凰】'+msg,server_time=int(d.store.wall_clock())))
            return packets+self.path.poll(self.stage['li_paths'][int(step==34)])
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            self.last_panel=self.speeches[step][-1][1]
            return []
        if step==33:
            li=world.points['9759']
            sample=world._refresh_native_position()
            if not sample or world.position[3]!=0 or li['actor'] not in world.visible:return []
            x,y=sample['physical_position'][:2]
            if (x-li['x'])**2+(y-li['y'])**2>650**2:return []
        lines=[]
        for duration,cue in self.speeches[step]:
            actor=0
            if cue in self.li_lines:actor=world.points['9759']['actor']
            elif cue==3861:
                actor=world.points['9752']['actor']
                if actor not in world.visible:return []
            elif cue==3727:
                # 此处的剑手已被击倒，在本人位置播放第二波喊杀声。
                actor=world.owner
            lines.append((duration,[self.cue(cue,actor)]))
        return self.dialogue(lines)



class FenghuangSiege(HangzhouEncounter):
    spec=FENGHUANG_SIEGE
    stop=44064
    combat_steps=(*range(1,5),*range(6,16),*range(17,25),*range(26,40),41)
    panels=((4,388),(15,20404),(24,404),(39,543),(41,46517))
    speeches={
        0:((4,20226,0),(0,388,0)),
        5:((7,20404,0),),
        16:((8,404,0),),
        25:((6,543,0),),
        40:((6,46517,0),),
        42:((4,33525,0),(4,33537,0)),
        43:((2,45964,0),(5,45984,9802),(8,45994,9995),(7,46000,9802),
            (9,46006,9995),(5,71329,9818),(5,46032,0)),
    }

    def poll(self,combat):
        d=self.d
        step=self.step
        if d.store.state.travel['pending']:return []
        if step==self.spec.done:return d.c.instances._leave(b'fenghuang-siege:'+str(d.instance).encode())
        if d.store.state.powers[0][0]<=0:return combat()
        if step in self.combat_steps:return self.fight(combat)
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            self.last_panel=self.speeches[step][-1][1]
            return []
        world=d.c.npcs
        packets=[]
        if step in (40,43):
            slot,cue=(300074,42616) if step==40 else (300075,42617)
            if self.shown!=step:
                self.shown=step
                packets.append(self.cue(cue))
            x,y,layer,radius=self.stage['areas'][str(slot)]
            sample=world._refresh_native_position()
            if not sample or world.position[3]!=layer:return packets
            px,py=sample['physical_position'][:2]
            if (px-x)**2+(py-y)**2>radius**2:return packets
        lines=[]
        for duration,cue,slot in self.speeches[step]:
            actor=world.points[str(slot)]['actor'] if slot else 0
            if actor and actor not in world.visible:return packets
            lines.append((duration,[self.cue(cue,actor)]))
        return packets+self.dialogue(lines)

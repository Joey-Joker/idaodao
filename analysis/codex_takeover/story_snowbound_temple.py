"""少林大雪封山。脚本 Common_7801393 的镜头、喊话、冰封及五秒退场。"""
from native_system_chat import build_system_chat
from story_dialogue import SceneDialogue


class SnowboundTemple(SceneDialogue):
    # 原聊天表的显示时长。第三项为原图中承担该句对白的人物实例。
    approach=((3,651475,0),(0,652079,0),(5,652084,0),(4,652090,0),
              (0,652099,0),(2,652106,78),(0,652109,0),(3,652114,0))
    assembly=((7,652130,2),(6,652133,2),(0,652136,0),(6,652143,16),
              (7,652148,17),(0,652140,0),(8,652153,2),(8,652156,2),
              (3,652161,0),(5,652169,2),(0,652174,0),(3,652180,45),
              (5,652183,45),(12,652186,2),(7,652189,45),(10,652192,2),
              (5,652195,45),(4,652198,45),(8,652201,2),(9,652209,0),
              (6,652217,0),(4,652220,0),(11,652223,45),(3,652230,45),
              (0,652236,0),(4,652241,0),(4,652244,0),(4,652247,0),
              (4,652250,0),(0,652253,0),(4,652259,0),(4,652262,0),(5,652267,0))

    def hint(self):
        text=('离寺看看状况，提防薛无泪出现。','赶赴山门，阻止薛无泪聚众。')
        return build_system_chat('【大雪封山】'+text[self.step],server_time=int(self.d.store.wall_clock()))

    def start(self):
        self.intro_until=self.d.clock()+6
        return [self.cue(651430),self.cue(651435),self.hint()]

    def poll(self):
        d=self.d
        if d.store.state.travel['pending'] or d.store.state.powers[0][0]<=0:return []
        if self.step==self.spec.done:
            return d.c.instances._leave(b'snowbound:'+str(d.instance).encode())
        if d.clock()<self.intro_until:return []
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            return [] if self.step==self.spec.done else [self.hint()]
        world=d.c.npcs
        sample=world._refresh_native_position()
        if not sample:return []
        x,y=sample['physical_position'][:2]
        cx,cy=(105009,118641) if self.step==0 else (63007,94081)
        if (x-cx)**2+(y-cy)**2>=300**2:return []
        lines=self.approach if self.step==0 else self.assembly
        speakers={slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(speakers.values())<=world.visible:return []
        return self.dialogue([(seconds,[self.cue(cue,speakers.get(slot,0))]) for seconds,cue,slot in lines])

    def leave(self):
        return [self.cue(648909)]

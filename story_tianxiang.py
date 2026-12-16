"""天香《不明骚动》。原事件18020的四项目标与跟随路线。"""
from story_dialogue import SceneDialogue,SceneWalk
from native_system_chat import build_system_chat


class TianxiangValley(SceneDialogue):
    speeches={
        0:((0,856,0),(7.892,1444,2430),(2,1450,2436),(3.283,1456,2429),(8.05,1462,2430),
           (2.933,1468,2437),(5,1479,0),(0,1621,0),(4.303,1483,2430),(2,1491,0),(0,1913,0)),
        3:((3.099,1790,2430),(2,1817,2429),(6,2587,0),(10,2590,0),(2,2593,0),(4,2596,2430),
           (2,2601,0),(3,2604,2429),(2,2618,0),(5,2621,0),(4,2627,0),(2,2630,0),(0,2636,0),
           (10,2641,2438),(2,2646,0),(3,2649,2438),(2,2654,0),(0,2658,0),(3,2671,2438)),
        4:((5,632,2438),(4,153,2438),(2,158,2439),(2,172,0),(3,169,2438),(2,176,2440)),
        5:((5,528,2438),(2,534,0),(4,540,2438),(5,2294,2438),(2,2298,0),(5,2456,0)),
    }
    # SeqPathPoint 90421–90427。师姐和两只猫各自保持自己的步点。
    routes={
        3:{2438:((62491,123297,2577),(62064,126019,2602))},
        4:{2438:((62043,126010,2602),(62152,125303,2601),(62429,123033,2574),
                 (65758,119180,2547),(69108,117684,2496),(69388,117710,2516)),
           2439:((70080,118846,2617),(69627,117602,2515),(69487,117672,2516)),
           2440:((69555,116061,2467),(69649,117477,2506),(69518,117573,2508))},
        5:{2438:((69416,117677,2514),(69716,117489,2508),(74746,115426,2548),
                 (78690,115077,2585),(85958,117367,2633),(86710,115818,2554),(86884,115460,2531)),
           2439:((69525,117695,2521),(69757,117545,2514),(74697,115504,2549),
                 (78601,115141,2585),(85987,117433,2634),(86806,115810,2554),(86882,115599,2540)),
           2440:((69513,117554,2506),(69663,117435,2503),(74695,115367,2546),
                 (78612,115026,2585),(85827,117299,2632),(86663,115718,2547),(86760,115521,2534))},
    }
    hints=('观察谷口两名恶人与天香弟子的争执。','教训田矛光与武德厚。','教训武德厚。',
           '听两人告饶，与左梁雨师姐会合。','跟随左梁雨到（695，1176）。','继续跟随师姐至谷口（867，1158）。')

    def __init__(self,dungeon,scene):
        super().__init__(dungeon,scene)
        from story_dungeon import battle_rows
        dungeon.rows=battle_rows(((2430,20119006,61682,126459,0),(2429,20119005,61774,126296,0)))
        dungeon.index=min(2,max(self.step-1,0))
        self.announced=None
        self.walkers={}
        for slot,path in self.routes.get(self.step,{}).items():
            p=dungeon.c.npcs.points[str(slot)]
            p['x'],p['y']=path[0][:2]

    def directions(self):
        if self.step==self.spec.done or self.announced==self.step:return []
        self.announced=self.step
        return [build_system_chat('【不明骚动】'+self.hints[self.step],server_time=int(self.d.store.wall_clock()))]

    def poll(self,combat):
        d=self.d
        if d.store.state.travel['pending']:return []
        step=self.step
        if step==self.spec.done:return d.c.instances._leave(b'tianxiang-valley:'+str(d.instance).encode())
        if step in (1,2):return [*self.directions(),*combat()]
        if d.store.state.powers[0][0]<=0:return []
        if self.next_line:
            packets=self.play_due()
            if packets is not None:return packets
            self.advance()
            self.next_line=0
            self.walkers.clear()
            return self.directions()
        world=d.c.npcs
        packets=self.directions()
        arrived=True
        for slot,route in self.routes.get(step,{}).items():
            if slot not in self.walkers:
                self.walkers[slot]=SceneWalk(d,slot,route,650)
            walker=self.walkers[slot]
            packets.extend(walker.poll())
            if not walker.arrived:arrived=False
        if not arrived:return packets
        if step in (4,5):
            sample=world._refresh_native_position()
            if not sample or sample['position'][3]!=0:return packets
            x,y=sample['physical_position'][:2]
            cx,cy=(69546,117588) if step==4 else (86691,115780)
            if (x-cx)**2+(y-cy)**2>=500**2:return packets
        lines=self.speeches[step]
        actors={slot:world.points[str(slot)]['actor'] for _,_,slot in lines if slot}
        if not set(actors.values())<=world.visible:return packets
        return [*packets,*self.dialogue([(delay,[self.cue(cue,actors.get(slot,0))]) for delay,cue,slot in lines])]

    def leave(self):
        return [self.cue(183034)]

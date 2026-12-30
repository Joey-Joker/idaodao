"""原双连接/经脉/172蝙蝠在唯一谢晋上的取消与原AI破盾。"""
import unittest
from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase,content,MAP,skill_request,op
from static.skill_semantics.test_longshou_party_combat import ThreatProtocol


class SharedBianfuTests(ThreatProtocol,LongshouPartyCase):
    career_pair=(0,5)

    def open_shield(self):
        self.select_knack(19005100)
        self.enter_pair()
        actor=self.a.call(lambda:self.a.c.dungeon.boss['actor'])
        self.record(self.b,self.b.dispatch(skill_request(17103001,948,actor,
            actor=self.b.role['actor_id'],direction=3.141592653589793)))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),
            self.b.call(lambda:self.b.e.last_result))
        self.flush(6)
        self.assertGreater(self.b.call(lambda:self.b.e.bianfu_controller.state.instance),0)
        self.assertTrue(any(op(p)==0x161 for p in self.sent[self.b.role['actor_id']]))
        return actor

    def test_original_ai_breaks_actual_wuqu_shield_and_controls_unique_npc(self):
        actor=self.open_shield()
        before_hp=self.b.call(lambda:tuple(self.b.store.state.powers[0]))
        before_npc=self.a.call(lambda:tuple(self.a.c.dungeon.boss['hp']))
        pool=self.b.call(lambda:tuple(self.b.effect.powers[9]))
        self.assertEqual(pool[0],20) # 原连接fixture的合法初始资源；未注入盾或伤害。
        row=content(MAP)['bosses'][0]['position']
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        self.flush(6)
        deadline=self.now+12
        while self.b.call(lambda:self.b.e.bianfu_controller.state.instance)and self.now<deadline:
            self.advance(.2)
        self.flush(3) # 受方提交破盾后，由唯一NPC owner下一轮消费控制回执。
        hits=[data for event,data in self.b.events if event=='shared_xiejin_incoming_committed']
        self.assertTrue(hits,self.b.events[-12:])
        self.assertEqual(hits[0]['skill'],62105)
        self.assertEqual(self.b.call(lambda:self.b.e.bianfu_controller.state.instance),0)
        self.assertTrue(any(op(p)==0x162 for p in self.sent[self.b.role['actor_id']]))
        self.assertEqual(self.b.call(lambda:self.b.effect.powers[9]),(0,pool[1]))
        self.assertEqual(self.b.call(lambda:tuple(self.b.store.state.powers[0])),
            (before_hp[0]-sum(hit['damage']for hit in hits),before_hp[1]))
        boss=self.a.dungeon_state()['boss']
        self.assertEqual(boss['hp'],before_npc)
        self.assertEqual(boss['bianfu_control']['kind'],'knockup')
        self.assertEqual(boss['bianfu_control']['scope'][0],self.b.role['actor_id'])
        self.assertGreaterEqual(boss['next_attack'],boss['bianfu_control_until'])
        self.assertTrue(self.b.call(lambda:self.b.e.controlled(actor)))
        self.assertIsNone(self.b.call(lambda:self.b.c.dungeon.boss))
        self.assertEqual(self.b.call(lambda:self.b.store.state.travel['instance']['hp']),{})

    def test_original_second_press_cancels_wuqu_and_controls_unique_npc(self):
        actor=self.open_shield()
        before_hp=self.b.call(lambda:tuple(self.b.store.state.powers[0]))
        before_npc=self.a.call(lambda:tuple(self.a.c.dungeon.boss['hp']))
        pool=self.b.call(lambda:tuple(self.b.effect.powers[9]))
        row=content(MAP)['bosses'][0]['position']
        self.record(self.b,self.b.at(row['x']+400,row['y'],row['layer']))
        self.record(self.b,self.b.dispatch(skill_request(17103001,949,actor,
            actor=self.b.role['actor_id'],direction=3.141592653589793)))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),
            self.b.call(lambda:self.b.e.last_result))
        self.flush(12)
        self.assertEqual(self.b.call(lambda:self.b.e.bianfu_controller.state.instance),0)
        self.assertTrue(any(op(p)==0x15f and int.from_bytes(p[12:16],'big')==17103101
            for p in self.sent[self.b.role['actor_id']]))
        self.assertTrue(any(op(p)==0x162 for p in self.sent[self.b.role['actor_id']]))
        self.assertEqual(self.b.call(lambda:self.b.effect.powers[9]),
            (min(pool[1],pool[0]+pool[1]*35//100),pool[1]))
        self.assertEqual(self.b.call(lambda:tuple(self.b.store.state.powers[0])),before_hp)
        boss=self.a.dungeon_state()['boss']
        self.assertEqual(boss['hp'],before_npc)
        self.assertEqual(boss['bianfu_control']['kind'],'knockdown')
        self.assertEqual(boss['bianfu_control']['scope'][0],self.b.role['actor_id'])
        self.assertGreaterEqual(boss['next_attack'],boss['bianfu_control_until'])
        self.assertTrue(self.b.call(lambda:self.b.e.controlled(actor)))
        self.assertIsNone(self.b.call(lambda:self.b.c.dungeon.boss))
        self.assertEqual(self.b.call(lambda:self.b.store.state.travel['instance']['hp']),{})


if __name__=='__main__':unittest.main(verbosity=2)

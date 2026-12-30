"""临时角色通过真实技能书、请求、Entry 事务验证天地世相。"""
from pathlib import Path
import copy,math,struct,sys,unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/learning')]
import test_fashion_spatial_cast as spatial
from fashion_weather_skills import SPECS,definitions,KEY
from literal_skill_books import material
from native_items import NormalItem
from cooldown_protocol import decode_cooldown,CooldownRow
from native_skill_cooldowns import binding
from skill_protocol import build_cast_visual_probe

op=spatial.fixture.op


def skies(packets):
    return [struct.unpack_from('>iiQi',p,12)for p in packets if op(p)==0x404]


class WeatherTests(unittest.TestCase):
    start=spatial.SpatialTests.start
    sample=spatial.SpatialTests.sample

    def learn(self,spell):
        state=copy.deepcopy(self.store.state)
        book=next(tid for tid,row in material()['books'].items()if spell in row['learns'])
        used={i.position for i in state.items};pos=next(p for p in range(state.bag_slots)if p not in used)
        state.items.append(NormalItem(book,state.next_guid,1,pos,flags=1));state.next_guid+=1
        self.store._commit(state);self.mall._restore()
        out=self.c.handle_request(0x3e80,spatial.books.use(position=pos,flow=41,actor=self.owner))
        self.assertEqual(struct.unpack_from('>i',next(p for p in out if op(p)==0x3e81),13)[0],0)

    def cast(self,spell,flow=1):
        return self.c.handle_request(0x172,spatial.request(spell,flow,actor=self.owner))

    def test_six_learned_roots_preserve_original_behavior_and_four_hour_cooldown(self):
        original,table=definitions()
        for spell,sky in SPECS.items():
            with self.subTest(spell=spell):
                self.start(spell);disk=self.store.path.read_bytes();out=self.cast(spell)
                self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
                self.assertEqual(skies(out),[(sky,0,self.owner,table[sky]['duration'])])
                plan=self.e.pending['plan']
                self.assertEqual(plan['stages'][0]['behavior'],original[spell]['behavior_id'])
                self.assertAlmostEqual(plan['direction'],math.radians(276))
                self.assertIn(build_cast_visual_probe(spell,self.owner,1,routine=1,caster_direction=math.radians(276)),out)
                cooldown=binding(spell)
                rows=[r for p in out if op(p)==0x4269 for r in decode_cooldown(p)[1]]
                self.assertIn(CooldownRow(1,cooldown['cd_id'],14400000,14400000),rows)
                self.assertAlmostEqual(self.c.world_mobs.cooldowns[cooldown['cd_id']]-self.now,14400)
                self.assertEqual(self.store.path.read_bytes(),disk)
                self.assertEqual(self.e.state['status'][KEY]['sky'],sky)
                if sky==5:
                    buff=self.e.state['buffs'][str(self.owner)]['402565']
                    self.assertAlmostEqual(buff['until']-self.now,25)
                phase=self.c.accepted_combat(self.c.active[0].poll_replies())
                self.assertIn(build_cast_visual_probe(spell,self.owner,1,routine=0x101,caster_direction=math.radians(276)),phase)
                self.doCleanups()

    def test_same_flow_cannot_repeat_weather_or_cooldown(self):
        self.start(20201707);self.cast(20201707);state=copy.deepcopy(self.e.state)
        self.assertEqual(self.cast(20201707),[])
        self.assertEqual(self.e.state,state)

    def test_original_battle_and_unknown_status_reject_without_install(self):
        for known in(True,False):
            with self.subTest(known=known):
                self.start(20201707);self.sample(battle=known,known=known)
                before=copy.deepcopy(self.e.state);disk=self.store.path.read_bytes();out=self.cast(20201707)
                self.assertFalse(self.e.last_result['accepted'],self.e.last_result)
                self.assertTrue(any(op(p)==0x17d for p in out));self.assertEqual(skies(out),[])
                self.assertEqual(self.e.state,before);self.assertEqual(self.store.path.read_bytes(),disk)
                self.assertEqual(self.c.world_mobs.cooldowns,{})
                self.doCleanups()

    def test_original_map_whitelist_rejects_unknown_map(self):
        self.start(20201707);authority=self.e.authority
        def outside_map(action,proposal):
            result=authority(action,proposal)
            if action=='snapshot':
                actor,_,scene,instance=result['scope'];result['scope']=(actor,999999,scene,instance)
            return result
        with patch.object(self.e,'authority',side_effect=outside_map):out=self.cast(20201707)
        self.assertFalse(self.e.last_result['accepted'],self.e.last_result)
        self.assertTrue(any(op(p)==0x17d for p in out));self.assertEqual(skies(out),[])
        self.assertEqual(self.c.world_mobs.cooldowns,{})

    def test_map_occupation_blocks_another_root_until_original_protection_expires(self):
        self.start(20201707);self.learn(20201834);self.cast(20201707)
        before=copy.deepcopy(self.e.state);out=self.cast(20201834,2)
        self.assertFalse(self.e.last_result['accepted'],self.e.last_result)
        self.assertEqual(skies(out),[]);self.assertEqual(self.e.state,before)
        self.now=292.5;self.sample();self.e.poll()
        self.assertTrue(self.e.state['status'][KEY]['cleared'])
        out=self.cast(20201834,3);self.assertFalse(self.e.last_result['accepted']);self.assertEqual(skies(out),[])
        self.now=293.;self.sample();self.e.poll();out=self.cast(20201834,4)
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertEqual(skies(out),[(2,0,self.owner,180)])

    def test_commit_failure_cannot_install_weather_or_consume_cooldown(self):
        self.start(20201970);authority=self.e.authority
        before=copy.deepcopy(self.e.state);disk=self.store.path.read_bytes();serial=self.e.serial
        def unavailable_commit(action,proposal):
            if action=='commit':raise OSError('controlled authority failure')
            return authority(action,proposal)
        with patch.object(self.e,'authority',side_effect=unavailable_commit):out=self.cast(20201970)
        self.assertFalse(self.e.last_result['accepted']);self.assertEqual(skies(out),[])
        self.assertEqual(self.e.state,before);self.assertEqual(self.e.serial,serial)
        self.assertEqual(self.store.path.read_bytes(),disk);self.assertEqual(self.c.world_mobs.cooldowns,{})
        out=self.cast(20201970,2)
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result);self.assertEqual(len(skies(out)),1)

    def test_latest_battle_is_rechecked_at_commit(self):
        self.start(20201707);authority=self.e.authority;disk=self.store.path.read_bytes()
        def battle_at_commit(action,proposal):
            if action=='commit':self.sample(battle=True)
            return authority(action,proposal)
        with patch.object(self.e,'authority',side_effect=battle_at_commit):out=self.cast(20201707)
        self.assertFalse(self.e.last_result['accepted']);self.assertEqual(skies(out),[])
        self.assertEqual(self.store.path.read_bytes(),disk);self.assertEqual(self.c.world_mobs.cooldowns,{})

    def test_duration_starts_from_successful_install(self):
        self.start(20201707);authority=self.e.authority
        def delayed_commit(action,proposal):
            if action=='commit':self.now+=.2;self.sample()
            return authority(action,proposal)
        with patch.object(self.e,'authority',side_effect=delayed_commit):self.cast(20201707)
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        current=self.e.state['status'][KEY]
        self.assertAlmostEqual(current['until']-self.now,192.5)
        self.assertAlmostEqual(current['occupied_until']-self.now,193.)

    def test_phoenix_second_phase_and_expiry_run_even_if_another_poll_owner_returns(self):
        self.start(20201970);self.cast(20201970)
        self.now=125.01;self.sample()
        with patch('native_career_image_transfer.poll',return_value=[]):out=self.e.poll()
        self.assertEqual(skies(out),[(6,0,self.owner,155)])
        current=self.e.state['status'][KEY];self.assertAlmostEqual(current['until'],280.02)
        self.assertEqual(skies(self.e.poll()),[])
        self.now=280.02;self.sample();out=self.e.poll()
        self.assertEqual(skies(out),[(0,0,self.owner,0)])
        self.assertEqual(skies(self.e.poll()),[])
        self.now=281.01;self.sample();self.e.poll();self.assertNotIn(KEY,self.e.state['status'])

    def test_delayed_poll_does_not_replay_an_already_expired_second_phase(self):
        self.start(20201970);self.cast(20201970);self.now=400.;self.sample()
        self.assertEqual(skies(self.e.poll()),[(0,0,self.owner,0)])
        self.assertNotIn(KEY,self.e.state['status'])

    def test_scene_transfer_clears_weather_and_reset_keeps_cleanup_packet(self):
        self.start(20201707);self.cast(20201707)
        self.c.transfer_scene(dict(self.c.travel.location),prepare=False)
        self.assertEqual(skies(self.c.scene_cleanup),[(0,0,self.owner,0)])
        self.assertIsNone(self.e.state)
        self.doCleanups()
        self.start(20201707);self.cast(20201707);self.e.reset()
        self.assertEqual(skies(self.e.poll()),[(0,0,self.owner,0)])
        self.assertEqual(skies(self.e.poll()),[])


if __name__=='__main__':unittest.main()

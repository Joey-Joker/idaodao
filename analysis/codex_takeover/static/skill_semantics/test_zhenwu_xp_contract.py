"""天地不仁实际六段范围伤害与一次杀意扣费；使用临时存档。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_career_driver_parent as fixture
from static.skill_semantics import test_zhenwu_attack_contract as attack_fixture


class ZhenwuXpContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.DriverParentTests.setUpClass()
        cls.profile=fixture.DriverParentTests.profile

    settle=attack_fixture.ZhenwuAttackContractTests.settle

    def ready(self,public=False,xp=1000):
        f,w,e=(fixture.DriverParentTests.public(self)if public else fixture.DriverParentTests.ready(self))
        if public:
            w.scene=w.c.npcs.scene='a'*32;w.state['scene']=w.scene
            origin=f.f.terrain.pos
            for index,node in enumerate(w.state['mobs'].values()):
                node['scene']=w.scene
                node['physical_position']=(origin[0]+100,origin[1]+index*50,*origin[2:])
                node['hp']=(100000,100000);w.entries[node['point_id']]['hp']=node['hp']
                node['original_definition']=copy.deepcopy(node['original_definition'])
                node['original_definition']['attributes']['nMAX_HP']=100000
        draft=copy.deepcopy(w.store.state);draft.powers[4]=(xp,1000)
        w.store._commit(draft);f.effect.powers[4]=(xp,1000)
        return f,w,e

    def test_six_actual_phases_pay_once_and_duplicate_request_cannot_hit_again(self):
        f,w,e=self.ready();f.route(18117001,101)
        self.assertTrue(e.last_result['accepted'],e.last_result)
        self.assertEqual(f.effect.powers[4],(500,1000));self.settle(f,w,e)
        hits=[v for k,v in f.events if k=='dungeon_player_hit']
        self.assertEqual([v['resolved']for v in hits],[18117301,18117401,18117501,18117601,18117701,18117801])
        self.assertTrue(all(v['damage']>0 for v in hits))
        before=copy.deepcopy((w.boss,w.store.state,f.effect.powers))
        f.route(18117001,101);self.settle(f,w,e)
        self.assertEqual((w.boss,w.store.state,f.effect.powers),before)

    def test_each_phase_hits_both_actual_nearby_targets(self):
        f,w,e=self.ready(public=True);f.route(18117001,101);self.settle(f,w,e)
        hits=[v for k,v in f.events if k=='world_mob_hit']
        self.assertEqual(len(hits),12)
        for leaf in range(18117301,18117802,100):
            self.assertEqual({v['actor']for v in hits if v['resolved']==leaf},set(w.state['mobs']))
        self.assertEqual(w.store.state.powers[4],(500,1000))

    def test_area_excludes_outside_radius_and_other_layer(self):
        for mode in ('outside','layer'):
            with self.subTest(mode=mode):
                f,w,e=self.ready(public=True);actors=sorted(w.state['mobs']);origin=f.f.terrain.pos
                node=w.state['mobs'][actors[-1]]
                node['physical_position']=((origin[0]+1001,*origin[1:])if mode=='outside'
                                           else(*node['physical_position'][:3],origin[3]+1))
                f.route(18117001,101);self.settle(f,w,e)
                hits=[v for k,v in f.events if k=='world_mob_hit']
                self.assertEqual(len(hits),6);self.assertEqual({v['actor']for v in hits},{actors[0]})
                self.assertEqual(node['hp'],(100000,100000))
                self.doCleanups()

    def test_later_phases_keep_their_original_larger_reach(self):
        f,w,e=self.ready(public=True);actors=sorted(w.state['mobs']);origin=f.f.terrain.pos
        w.state['mobs'][actors[-1]]['physical_position']=(origin[0]+601,*origin[1:])
        f.route(18117001,101);self.settle(f,w,e)
        hits=[v for k,v in f.events if k=='world_mob_hit'and v['actor']==actors[-1]]
        self.assertEqual([v['resolved']for v in hits],[18117701,18117801])

    def test_insufficient_xp_and_failed_save_do_not_grant_phases_or_debit_resources(self):
        for mode in ('insufficient','save_failure'):
            with self.subTest(mode=mode):
                f,w,e=self.ready(xp=499 if mode=='insufficient'else 1000)
                before=copy.deepcopy((w.boss,w.store.state,f.effect.powers));disk=w.store.path.read_bytes()
                if mode=='save_failure':
                    with patch.object(w.store,'_commit',side_effect=OSError('isolated XP cast save failure')):
                        f.route(18117001,101)
                else:f.route(18117001,101)
                self.assertFalse(e.last_result['accepted']);self.assertIsNone(e.pending)
                self.assertEqual((w.boss,w.store.state,f.effect.powers),before)
                self.assertEqual(w.store.path.read_bytes(),disk)
                self.doCleanups()


if __name__=='__main__':unittest.main()

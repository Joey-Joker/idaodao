"""当前门派珑铸文字的离线规则：真实命中、范围控制与临时 Store。"""
import copy,unittest
from unittest.mock import patch

from static.skill_semantics import test_career_driver_parent as driver_fixture
from static.skill_semantics import test_zhenwu_attack_contract as attack_fixture
from static.skill_semantics import test_zhenwu_control_channel as control_fixture
import native_career_phase_bridge as phase
import native_career_tick_owner as tick


class LongzhuContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        driver_fixture.DriverParentTests.setUpClass()
        cls.profile=driver_fixture.DriverParentTests.profile

    ready=driver_fixture.DriverParentTests.ready
    prime=driver_fixture.DriverParentTests.prime
    drain=driver_fixture.DriverParentTests.drain
    settle=attack_fixture.ZhenwuAttackContractTests.settle
    arm=attack_fixture.ZhenwuAttackContractTests.arm

    def cast(self,f,r,e,root,flow):
        observations=[];original=phase.quote_player
        def quote(*args,**kwargs):
            result=original(*args,**kwargs)
            observations.append((args[3].stats,args[4].stats,result,f.clock()))
            return result
        with patch.object(phase,'quote_player',side_effect=quote):
            f.route(root,flow);self.assertTrue(e.last_result['accepted'],e.last_result)
            self.settle(f,r,e)
        return observations

    def debuffs(self,e):
        return {k:v for k,v in e.state['status']['career_effect_leases'].items()
                if k.endswith(':zhenwu.longzhu.external_defense')}

    def test_current_hearts_only_project_appearance_and_never_legacy_nine_stats(self):
        from native_longzhu import catalog,normalize
        from native_longzhu_catalog import LongzhuError
        from native_growth_profile import compose_profile
        f,r,e=self.ready();c=catalog();state=copy.deepcopy(f.store.state)
        empty=compose_profile(copy.deepcopy(self.profile),state)
        self.assertEqual(empty['_longzhu_effects'],[])
        current=normalize({},0)
        for row in current['slots']:
            if row['teji_id']:row['teji_id']+=1
        state.cultivation=dict(state.cultivation,longzhu=current)
        full=compose_profile(copy.deepcopy(self.profile),state)
        self.assertEqual(len(full['_longzhu_effects']),8)
        self.assertTrue(all(not row['attr_ids']and not row['deco_ids']and row['behavior_decorators']
                            for row in full['_longzhu_effects']))
        self.assertEqual(empty['fight'],full['fight']);self.assertEqual(empty['deco_ids'],full['deco_ids'])
        old=c.defaults(0);next(row for row in old if row['position']==6)['current']=3609
        with self.assertRaises(LongzhuError):c.normalize(old,0)

    def test_daofa_actual_hit_reduces_only_later_external_defense_for_six_seconds(self):
        f,r,e=self.ready();base=r._npc().stats
        first=self.cast(f,r,e,18101001,101)[0]
        self.assertEqual(first[1].external_defense,base.external_defense)
        self.assertEqual(r._npc().stats.external_defense,base.external_defense*.91)
        self.assertEqual(r._npc().stats.internal_defense,base.internal_defense)
        lease=next(iter(self.debuffs(e).values()))
        self.assertAlmostEqual(lease['until']-first[3],6)
        later=self.cast(f,r,e,18108001,102)[0]
        self.assertEqual(later[1].external_defense,base.external_defense*.91)
        f.clock.advance(lease['until']-f.clock())
        self.assertEqual(r._npc().stats.external_defense,base.external_defense)

    def test_guixuan_actual_ticks_refresh_shared_debuff_without_cross_skill_stacking(self):
        f,r,e=self.ready();base=r._npc().stats.external_defense
        self.cast(f,r,e,18101001,101)
        rows=self.cast(f,r,e,18112101,102)
        self.assertEqual(len(rows),4);self.assertTrue(all(row[2]['hits'][0]['hit']for row in rows))
        leases=self.debuffs(e);self.assertEqual(len(leases),1)
        lease=next(iter(leases.values()))
        self.assertEqual(lease['source'],18112101)
        self.assertAlmostEqual(lease['until']-rows[-1][3],6)
        self.assertEqual(r._npc().stats.external_defense,base*.91)

    def test_weiming_hit_rate_refreshes_two_seconds_and_changes_actual_quote_stat(self):
        f,r,e=self.ready()
        first=self.cast(f,r,e,18103001,101)[0]
        second=self.cast(f,r,e,18103001,102)[0]
        self.assertAlmostEqual(second[0].hit_rate-first[0].hit_rate,.09)
        leases=[v for k,v in e.state['status']['career_effect_leases'].items()if k.endswith(':longzhu.hit_rate')]
        self.assertEqual(len(leases),1)
        self.assertAlmostEqual(leases[0]['until']-second[3],2)
        f.clock.advance(2.01)
        after=self.cast(f,r,e,18108001,103)[0]
        self.assertEqual(after[0].hit_rate,first[0].hit_rate)

    def test_heguang_each_real_empowered_wave_restores_five_and_normal_hit_clamps(self):
        f,r,e=self.ready();self.arm(f,r,e);f.effect.powers[3]=(40,100)
        rows=self.cast(f,r,e,18108001,101)
        self.assertEqual(len(rows),3);self.assertTrue(all(row[2]['hits'][0]['hit']for row in rows))
        self.assertEqual(f.effect.powers[3],(55,100))
        f.clock.advance(10);f.effect.powers[3]=(98,100)
        self.cast(f,r,e,18108001,102)
        self.assertEqual(f.effect.powers[3],(100,100))

    def test_actual_misses_never_grant_dingli_hit_rate_or_defense_effects(self):
        self.profile=copy.deepcopy(self.profile);self.profile['level']=73;self.profile['fight'][37]=1000
        for root in(18101001,18103001,18108001):
            with self.subTest(root=root):
                f,r,e=self.ready();r.rng.seed(2);f.effect.powers[3]=(40,100)
                rows=self.cast(f,r,e,root,101)
                self.assertTrue(rows);self.assertTrue(all(not row[2]['hits'][0]['hit']for row in rows))
                committed=[v for k,v in f.events if k=='dungeon_player_hit'and v['spell']==root]
                self.assertEqual(len(committed),1);self.assertEqual(committed[0]['damage'],0)
                self.assertFalse(self.debuffs(e));self.assertEqual(f.effect.powers[3],(40,100))
                self.assertFalse(any(k.endswith(':longzhu.hit_rate')for k in e.state['status']['career_effect_leases']))
                self.doCleanups()

    def test_drivers_do_not_inherit_or_refresh_parent_longzhu_effects(self):
        longzhu_suffixes=(':zhenwu.longzhu.external_defense',':longzhu.hit_rate')
        for root in sorted(driver_fixture.driver.PARENTS):
            with self.subTest(parent=root):
                f,r,e=self.ready();f.effect.powers[3]=(40,100);self.prime(f,r,e,root)
                leases=e.state['status']['career_effect_leases']
                parent_longzhu={k:copy.deepcopy(v)for k,v in leases.items()if k.endswith(longzhu_suffixes)}
                dingli=f.effect.powers[3]
                defense=r._npc().stats.external_defense
                def assert_parent_lease_not_refreshed():
                    current=e.state['status']['career_effect_leases']
                    current_longzhu={k:v for k,v in current.items()if k.endswith(longzhu_suffixes)}
                    self.assertLessEqual(current_longzhu.keys(),parent_longzhu.keys())
                    for key,lease in parent_longzhu.items():
                        if key in current_longzhu:self.assertEqual(current_longzhu[key],lease)
                        else:self.assertGreaterEqual(f.clock(),lease['until'])
                f.route(18102001,902);assert_parent_lease_not_refreshed()
                for _ in range(40):
                    service=driver_fixture.driver._service(e)
                    if not service.active:break
                    active=service.active
                    due=active['pending']['retry_at']if active['pending']else active['next_at']
                    f.clock.advance(max(.001,due-f.clock()+.00001))
                    r.accepted(f.skills.poll_replies())
                    assert_parent_lease_not_refreshed()
                self.assertFalse(driver_fixture.driver._service(e).active)
                self.assertEqual(r._npc().stats.external_defense,defense)
                expected=(min(dingli[1],dingli[0]+30),dingli[1])if root==18108001 else dingli
                self.assertEqual(f.effect.powers[3],expected)
                commits=[v for k,v in f.events if k=='career_driver_parent_phase_committed'and v['flow']==902]
                self.assertTrue(commits)
                self.doCleanups()

    def test_failed_real_hit_save_rolls_back_each_reward_and_retry_grants_once(self):
        for root in(18101001,18103001,18108001):
            with self.subTest(root=root):
                f,r,e=self.ready();f.effect.powers[3]=(40,100);f.route(root,101)
                self.assertTrue(e.last_result['accepted'])
                f.clock.advance(max(.001,e.pending['next_at']-f.clock()+.00001));raw=f.skills.poll_replies()
                before=copy.deepcopy((e.state,r.boss,f.effect.powers,r.rng.getstate()));disk=f.store.path.read_bytes()
                with patch.object(f.store,'_commit',side_effect=OSError('isolated Longzhu hit Store failure')):r.accepted(raw)
                self.assertEqual((e.state,r.boss,f.effect.powers,r.rng.getstate()),before)
                self.assertEqual(f.store.path.read_bytes(),disk)
                f.clock.advance(.3);r.accepted(f.skills.poll_replies());self.settle(f,r,e)
                after=copy.deepcopy((e.state,r.boss,f.effect.powers));r.accepted(raw)
                self.assertEqual((e.state,r.boss,f.effect.powers),after)
                if root==18101001:self.assertEqual(len(self.debuffs(e)),1)
                elif root==18103001:self.assertTrue(any(k.endswith(':longzhu.hit_rate')for k in e.state['status']['career_effect_leases']))
                else:self.assertEqual(f.effect.powers[3],(45,100))
                self.doCleanups()


class LiyuanLongzhuContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        control_fixture.ControlChannelTests.setUpClass()
        cls.profiles=control_fixture.ControlChannelTests.profiles
    ready=control_fixture.ControlChannelTests.ready
    cast=control_fixture.ControlChannelTests.cast
    debuffs=LongzhuContractTests.debuffs

    def test_only_actual_range_control_hits_gain_debuff_and_later_entry_refreshes(self):
        for mode in('outside','layer','immune','armor'):
            with self.subTest(mode=mode):
                f,w,e=self.ready();origin=tuple(f.f.terrain.pos);actors=sorted(w.state['mobs'])
                for actor in actors:w.state['mobs'][actor]['physical_position']=(origin[0]+100,*origin[1:])
                node=w.state['mobs'][actors[1]]
                if mode=='outside':node['physical_position']=(origin[0]+401,*origin[1:])
                elif mode=='layer':node['physical_position']=(*node['physical_position'][:3],origin[3]+1)
                elif mode=='immune':node['control_immune']=True
                else:node['super_armor_until']=f.f.clock.now+20
                self.cast(f,w,e,18106001)
                self.assertEqual({v['target']for v in self.debuffs(e).values()},{actors[0]})
                node=w.state['mobs'][actors[1]]
                node['physical_position']=(origin[0]+100,*origin[1:]);node['control_immune']=False;node['super_armor_until']=0
                f.f.clock.now+=1.1;tick.poll(e)
                self.assertEqual({v['target']for v in self.debuffs(e).values()},set(actors))
                self.assertTrue(all(v['until']==f.f.clock.now+6 for v in self.debuffs(e).values()))
                f.f.clock.now+=3;tick.poll(e)
                self.assertTrue(all(v['until']==f.f.clock.now+6 for v in self.debuffs(e).values()))
                self.doCleanups()

    def test_private_liyuan_debuff_changes_original_npc_defense_and_expires(self):
        f,w,e=self.ready(private=True);base=w._npc().stats.external_defense
        self.cast(f,w,e,18106001)
        self.assertEqual(w._npc().stats.external_defense,base*.91)
        f.clock.advance(4.01);tick.poll(e)
        self.assertEqual(w._npc().stats.external_defense,base*.91)
        f.clock.advance(6)
        self.assertEqual(w._npc().stats.external_defense,base)

    def test_failed_liyuan_save_has_no_control_or_debuff(self):
        from static.combat.test_entry_world import fixture as public
        f,w,e=self.ready();before=copy.deepcopy((e.state,w.state));disk=w.store.path.read_bytes()
        raw=public.request(18106001,1,0);self.assertIsNone(w.preflight(0x172,raw))
        with patch.object(w.store,'_commit',side_effect=OSError('isolated Longzhu Liyuan Store failure')):
            w.accepted(e.handle_entry(18106001,1,0,0)or[])
        self.assertFalse(e.last_result['accepted']);self.assertEqual((e.state,w.state),before)
        self.assertEqual(w.store.path.read_bytes(),disk)


if __name__=='__main__':unittest.main()

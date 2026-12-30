"""真实双Coordinator原172攻击唯一谢晋Store。"""
import copy,unittest,struct,threading,concurrent.futures
from unittest.mock import patch
from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase,skill_request,op
from native_dungeon_content import content


class SharedAttackTests(LongshouPartyCase):
    def test_idle_career_tick_uses_only_prepare_and_commit_snapshots(self):
        import native_career_tick_owner as tick

        self.enter_pair()
        self.now += 1.05

        def poll():
            self.a.sample()
            entry = self.a.e
            with patch.object(tick, '_snapshot', wraps=tick._snapshot) as snapshot:
                packets = tick.poll(entry)
            return packets, snapshot.call_count, entry._career_tick_cursor['at']

        packets, snapshots, tick_at = self.a.call(poll)
        self.assertEqual(tick_at, self.now)
        self.assertEqual(packets, [])
        self.assertEqual(snapshots, 2)

    def test_both_roles_stay_in_combat_until_shared_boss_resets_outside_leash(self):
        from battle_state_protocol import build_battle_state_sync

        self.enter_pair()
        self.prepare_member_hit()
        self.flush(6)
        boss = self.a.dungeon_state()['boss']
        self.assertLess(boss['hp'][0], boss['hp'][1])
        x, y, _, layer = boss['spawn_physical']
        chase = boss['row']['original_definition']['attributes']['nChaseRange']
        for owner in (self.b, self.a):
            self.record(owner, owner.at(x + max(10000, int(chase)) + 3000, y, layer))

        def states(owner):
            actor = owner.role['actor_id']
            packets = {build_battle_state_sync(actor, state): state for state in (0, 1, 2)}
            return [packets[p] for p in self.sent[actor] if p in packets]

        self.advance(2)
        for owner in (self.a, self.b):
            self.assertEqual(states(owner), [2])
        self.advance(5)
        boss = self.a.dungeon_state()['boss']
        self.assertEqual(boss['hp'][0], boss['hp'][1])
        for owner in (self.a, self.b):
            self.assertEqual(states(owner), [2, 0])

    def prepare_member_hit(self,flow=78):
        actor=self.a.dungeon_state()['boss']['actor']
        raw=skill_request(18108001,flow,actor,actor=self.b.role['actor_id'],direction=0.)
        self.record(self.b,self.b.dispatch(raw))
        for _ in range(30):
            self.now+=.1
            self.b.call(self.b.sample)
            self.record(self.b,self.b.pump())
            pending=self.b.call(lambda:self.b.c.shared_npc.combat.pending)
            if pending is not None:break
        self.record(self.a,self.a.pump())
        self.record(self.b,self.b.pump())
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active['status']),'prepared')
        return raw

    def test_target_store_failure_retries_exact_phase_without_early_source_gain(self):
        self.enter_pair();self.prepare_member_hit()
        before_a=self.a.dungeon_state();before_b=self.b.dungeon_state()
        with patch.object(self.a.store,'_commit',side_effect=OSError('NPC temporary write failure')):
            self.record(self.a,self.a.pump())
        self.assertEqual(self.a.dungeon_state()['file'],before_a['file'])
        self.assertEqual(self.b.dungeon_state()['powers'],before_b['powers'])
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active['status']),'prepared')
        self.flush(5)
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],before_a['boss']['hp'][0])
        self.assertFalse(self.b.call(lambda:self.b.c.shared_npc.blocked))

    def test_source_store_failure_keeps_committed_npc_result_without_second_hit(self):
        self.enter_pair();raw=self.prepare_member_hit()
        self.record(self.a,self.a.pump());committed=self.a.dungeon_state()
        before_b=self.b.dungeon_state()
        with patch.object(self.b.store,'_commit',side_effect=OSError('source temporary write failure')):
            self.record(self.b,self.b.pump())
        self.assertEqual(self.a.dungeon_state()['file'],committed['file'])
        self.assertEqual(self.b.dungeon_state()['file'],before_b['file'])
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active['status']),'committed')
        self.flush(4)
        self.assertFalse(self.b.call(lambda:self.b.c.shared_npc.blocked))
        self.record(self.b,self.b.dispatch(raw));self.flush(2)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],committed['boss']['hp'])

    def test_two_original_phases_serialize_one_npc_and_own_receipts(self):
        self.enter_pair();before=self.a.dungeon_state();actor=before['boss']['actor']
        for owner in(self.a,self.b):
            self.record(owner,owner.dispatch(skill_request(18108001,79,actor,actor=owner.role['actor_id'],direction=0.)))
        self.advance(1.5);self.flush(8)
        after=self.a.dungeon_state()
        self.assertLess(after['boss']['hp'][0],before['boss']['hp'][0])
        history=self.a.call(lambda:copy.deepcopy(self.a.c.shared_npc.encounter.combat_history))
        self.assertEqual(list(history.values()).count('settled'),2,history)
        for owner in(self.a,self.b):
            self.assertFalse(owner.call(lambda:owner.c.shared_npc.blocked))
            self.assertTrue(any(receipt.startswith('entry:')for receipt in owner.dungeon_state()['context']['casts']))

    def test_member_original_heguang_commits_only_owner_npc(self):
        self.enter_pair()
        before=self.a.dungeon_state();actor=before['boss']['actor']
        raw=skill_request(18108001,77,actor,actor=self.b.role['actor_id'],direction=0.)
        self.record(self.b,self.b.dispatch(raw))
        self.advance(1.5);self.flush(8)
        a=self.a.dungeon_state();b=self.b.dungeon_state()
        self.assertLess(a['boss']['hp'][0],before['boss']['hp'][0],self.b.events[-15:])
        self.assertEqual(a['context']['hp'][str(actor)],list(a['boss']['hp']))
        self.assertEqual(b['context']['hp'],{})
        self.assertIsNone(b['boss'])
        self.assertFalse(self.b.call(lambda:self.b.c.shared_npc.blocked))
        threat=self.a.call(lambda:copy.deepcopy(self.a.c.shared_npc.encounter.threat))
        self.assertEqual(threat[self.b.call(lambda:self.b.c.team.lease.token)],
            (before['boss']['hp'][0]-a['boss']['hp'][0])*100)

    def test_owner_lethal_phase_keeps_one_reward_and_continued_rng(self):
        self.lethal_phase(self.a)

    def test_remote_lethal_phase_owns_no_reward_or_duplicate_npc(self):
        self.lethal_phase(self.b)

    def lethal_phase(self,killer):
        self.enter_pair()
        def low_hp():
            r=self.a.c.dungeon;actor=r.boss['actor'];draft=copy.deepcopy(r.store.state)
            draft.travel['instance']['hp'][str(actor)]=[1,r.boss['hp'][1]]
            r._commit(draft);r.boss['hp']=(1,r.boss['hp'][1]);r.shared_npc.publish()
        self.a.call(low_hp)
        actor=self.a.dungeon_state()['boss']['actor']
        raw=skill_request(18108001,80,actor,actor=killer.role['actor_id'],direction=0.)
        self.record(killer,killer.dispatch(raw));self.advance(1.5);self.flush(8)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'][0],0)
        self.assertFalse(self.a.call(lambda:self.a.c.shared_npc.blocked))
        journal=self.a.call(lambda:copy.deepcopy(self.a.store.state.travel['dungeons']))
        self.assertEqual(journal['records']['10906']['kills']['1'],1)
        self.assertEqual(len(journal['pending'])+len(journal['delivered']),1)
        self.assertNotIn('dungeons',self.b.call(lambda:copy.deepcopy(self.b.store.state.travel)))
        before=self.a.call(lambda:self.a.c.dungeon.rng.getstate())
        self.record(killer,killer.dispatch(raw));self.flush(3)
        self.assertEqual(self.a.call(lambda:self.a.c.dungeon.rng.getstate()),before)
        self.assertEqual(self.a.call(lambda:self.a.store.state.travel['dungeons']),journal)
        self.assertEqual(self.a.call(lambda:self.a.c.dungeon.index),0)

    def test_source_post_store_fault_never_replays_committed_target(self):
        self.enter_pair();self.prepare_member_hit()
        self.record(self.a,self.a.pump());committed=self.a.dungeon_state()
        import native_career_phase_bridge
        with patch.object(native_career_phase_bridge,'installed',side_effect=ValueError('source install injected failure')):
            with self.assertRaisesRegex(RuntimeError,'已提交后安装失败'):self.b.pump()
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active['status']),'source_fault')
        def retire_injected_fault_fixture():
            # 故障已验证后，只销毁本测试的临时战斗，再按正常次序关闭 socket。
            # 生产 poll/preclose 继续保留已提交故障及禁止重放保护。
            self.a.call(lambda:self.a.c.shared_npc.close('injected_source_fault_fixture_complete'))
            for owner in (self.a,self.b):
                owner.call(lambda owner=owner:setattr(owner.c,'shared_npc',None))
        self.addCleanup(retire_injected_fault_fixture)
        with self.assertRaisesRegex(RuntimeError,'禁止重放'):self.b.pump()
        from native_longshou_party_combat import preclose
        with self.assertRaisesRegex(RuntimeError,'禁止重放'):
            self.b.call(lambda:preclose(self.b.c.shared_npc))
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],committed['boss']['hp'])

    def test_committed_remote_phase_finishes_before_member_original_leave(self):
        self.enter_pair();self.prepare_member_hit();self.record(self.a,self.a.pump())
        member=self.b.call(lambda:self.b.c.shared_npc)
        hp=self.a.dungeon_state()['boss']['hp']
        self.record(self.b,self.b.request(0x2338,struct.pack('>Q',self.b.role['actor_id']),flow=690))
        self.flush(5)
        self.assertIsNone(self.b.call(lambda:member.combat.pending))
        self.assertFalse(self.b.call(lambda:member.blocked))
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],hp)
        self.assertEqual(list(member.encounter.combat_history.values()),['settled'])
        self.complete_return(self.b)

    def test_committed_remote_phase_finishes_before_owner_original_exit(self):
        self.enter_pair();self.prepare_member_hit();self.record(self.a,self.a.pump())
        member=self.b.call(lambda:self.b.c.shared_npc)
        hp=self.a.dungeon_state()['boss']['hp']
        self.record(self.a,self.a.request(0x4e2f,struct.pack('>i',0),flow=691))
        self.flush(5)
        self.assertIsNone(self.b.call(lambda:member.combat.pending))
        self.assertFalse(self.b.call(lambda:member.blocked))
        self.assertEqual(member.encounter.npc['hp'],hp)
        self.assertEqual(list(member.encounter.combat_history.values()),['settled'])
        for owner in(self.a,self.b):self.complete_return(owner)

    def test_member_leave_during_target_store_preserves_phase_until_commit(self):
        self.enter_pair();self.prepare_member_hit()
        entered=threading.Event();release=threading.Event();original=self.a.store._commit
        def paused(draft):
            entered.set()
            if not release.wait(20):raise RuntimeError('test target Store release missing')
            return original(draft)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1)as pool:
            with patch.object(self.a.store,'_commit',side_effect=paused):
                waiting=pool.submit(self.a.pump)
                self.assertTrue(entered.wait(10))
                try:
                    member=self.b.call(lambda:self.b.c.shared_npc)
                    self.record(self.b,self.b.request(0x2338,struct.pack('>Q',self.b.role['actor_id']),flow=692))
                    self.assertIsNotNone(self.b.call(lambda:member.combat.pending))
                    self.assertEqual(self.b.call(lambda:member.encounter.combat_active['status']),'target_committing')
                finally:release.set()
                self.record(self.a,waiting.result(timeout=20))
        self.flush(5)
        self.assertIsNone(self.b.call(lambda:member.combat.pending))
        self.assertEqual(list(member.encounter.combat_history.values()),['settled'])
        self.assertEqual(len([r for r in self.b.events if r[0]=='career_entry_phase_committed']),1)
        self.complete_return(self.b)

    def test_disconnect_during_target_store_waits_for_own_source_finish(self):
        self.enter_pair();self.prepare_member_hit()
        member=self.b.call(lambda:self.b.c.shared_npc)
        entered=threading.Event();release=threading.Event();closing=threading.Event();original=self.a.store._commit
        def paused(draft):
            entered.set()
            if not release.wait(20):raise RuntimeError('test target Store release missing')
            return original(draft)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2)as pool:
            with patch.object(self.a.store,'_commit',side_effect=paused):
                hit=pool.submit(self.a.pump);self.assertTrue(entered.wait(10))
                with self.registry.lock:finished=member.encounter.combat_active['target_finished']
                wait=finished.wait
                def observed_wait(timeout):closing.set();return wait(timeout)
                with patch.object(finished,'wait',side_effect=observed_wait):
                    close=pool.submit(self.b.close)
                    try:
                        self.assertTrue(closing.wait(10))
                        self.assertFalse(close.done())
                        with self.registry.lock:
                            self.assertIsNotNone(member.combat.pending)
                            self.assertEqual(member.encounter.combat_active['status'],'target_committing')
                    finally:release.set()
                    self.record(self.a,hit.result(timeout=20));close.result(timeout=20)
        self.assertEqual(list(member.encounter.combat_history.values()),['settled'])
        self.assertIsNone(member.combat.pending)
        self.assertEqual(len([r for r in self.b.events if r[0]=='career_entry_phase_committed']),1)
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],60387)


class ThreatProtocol:
    def setUp(self):
        super().setUp()
        # 通用连接fixture原为真武；太白剑意上限只有5，保留实际职业上限。
        def clamp_resources():
            for index in(3,9):
                current,maximum=self.b.effect.powers[index]
                self.b.effect.powers[index]=(min(current,maximum),maximum)
        self.b.call(clamp_resources)

    def select_knack(self,group,*,owner=None):
        from knack_state import catalog
        owner=self.b if owner is None else owner
        career=owner.role['career']
        name=b'shared-threat\0'
        created=owner.request(0x196f,struct.pack('>BI',0,len(name))+name,flow=599)
        acknowledgement=next(p for p in created if op(p)==0x1970)
        self.assertEqual(int.from_bytes(acknowledgement[12:16],'big',signed=True),0,owner.events[-5:])
        slot,row=next((slot,row)for slot in range(6)for row in catalog().options(career,slot)if row['iSkillDecoID']==group)
        packets=owner.request(0x196d,struct.pack('>Bi',slot,row['iKnackID']),flow=600+slot)
        reply=next(p for p in packets if op(p)==0x196e)
        self.assertEqual(int.from_bytes(reply[12:16],'big',signed=True),0)
        self.assertIn(group,owner.call(lambda:owner.c.profile['_knack_deco_groups']))

    def cast_skill(self,root,flow,seconds=1.):
        actor=self.a.dungeon_state()['boss']['actor']
        self.record(self.b,self.b.dispatch(skill_request(root,flow,actor,actor=self.b.role['actor_id'],direction=3.141592653589793)))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),self.b.events[-10:])
        self.advance(seconds);self.flush(5)

    def prepare_skill_hit(self,root,flow):
        actor=self.a.dungeon_state()['boss']['actor']
        raw=skill_request(root,flow,actor,actor=self.b.role['actor_id'],direction=3.141592653589793)
        self.record(self.b,self.b.dispatch(raw))
        for _ in range(30):
            self.now+=.1
            self.b.call(self.b.sample)
            self.record(self.b,self.b.pump())
            if self.b.call(lambda:self.b.c.shared_npc.combat.pending)is not None:break
        self.record(self.a,self.a.pump())
        self.record(self.b,self.b.pump())
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active['status']),'prepared')
        return raw

    def score(self,owner):
        token=owner.call(lambda:owner.c.team.lease.token)
        return self.a.call(lambda:self.a.c.shared_npc.encounter.threat.get(token,0))

    def competing_threat(self):
        from math import atan2
        from native_basic_attacks import ROOTS
        from native_dungeon_units import position
        row=content(10906)['bosses'][0]['position']
        for owner,distance in((self.a,100),(self.b,150)):
            self.record(owner,owner.at(row['x']+distance,row['y'],row['layer']))
        actor=self.a.dungeon_state()['boss']['actor']
        for index in range(12):
            a,b=self.score(self.a),self.score(self.b)
            if 0<a<b<2*a:break
            owner=self.a if a*2<=b else self.b
            root=ROOTS[owner.role['career']]
            target=self.a.call(lambda:position(self.a.c.dungeon.boss,self.now)[0])
            origin=owner.call(lambda:owner.c.dungeon._sample()[0])
            direction=atan2(target[1]-origin[1],target[0]-origin[0])
            self.record(owner,owner.dispatch(skill_request(root,650+index,actor,actor=owner.role['actor_id'],direction=direction)))
            self.advance(1.);self.flush(5)
        self.assertTrue(0<self.score(self.a)<self.score(self.b)<2*self.score(self.a),
            (self.score(self.a),self.score(self.b),self.a.events[-8:],self.b.events[-8:]))
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.choose()['actor']),self.b.role['actor_id'])
        self.assert_actual_ai_target(self.b)

    def assert_actual_ai_target(self,owner):
        from native_dungeon_packets import _cast_layout
        actor=self.a.dungeon_state()['boss']['actor']
        hp=owner.call(lambda:owner.store.state.powers[0][0])
        start=len(self.sent[owner.role['actor_id']])
        self.advance(5);self.flush(6)
        self.assertLess(owner.call(lambda:owner.store.state.powers[0][0]),hp,owner.events[-15:])
        casts=[p for p in self.sent[owner.role['actor_id']][start:]if op(p)==0x15f and int.from_bytes(p[16:24],'big')==actor]
        self.assertTrue(any(owner.role['actor_id']in _cast_layout(p)[0]and 37 in _cast_layout(p)[3]for p in casts),[p.hex()for p in casts])

    def assert_remote_threat_consumed(self):
        row=content(10906)['bosses'][0]['position']
        for owner,distance in((self.a,100),(self.b,150)):
            self.record(owner,owner.at(row['x']+distance,row['y'],row['layer']))
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.choose()['actor']),self.b.role['actor_id'])
        self.assert_actual_ai_target(self.b)


class SharedDriverTests(ThreatProtocol,LongshouPartyCase):
    def steady_boss(self):
        def prepare():
            r=self.a.c.dungeon;boss=r.boss;actor=boss['actor']
            boss['row']=copy.deepcopy(boss['row']);hp=(2_000_000,2_000_000)
            boss['row']['original_definition']['attributes'].update(nMAX_HP=str(hp[1]),nMAX_DINGLI='100000')
            draft=copy.deepcopy(r.store.state);draft.travel['instance']['hp'][str(actor)]=list(hp)
            r._commit(draft);boss.update(hp=hp,dingli=(100000,100000),next_move=float('inf'),next_attack=float('inf'))
            r.shared_npc.publish()
            return actor,boss['physical']
        actor,(x,y,_,layer)=self.a.call(prepare)
        for owner in (self.a,self.b):self.record(owner,owner.at(x+150,y,layer))
        return actor

    def arm_driver(self,owner):
        def arm():
            r=owner.c.dungeon
            owner.effect.powers[9]=(70,100);owner.effect.powers[10]=(0,3)
            r.cooldowns.pop(r._cd_key(18102001),None)
        owner.call(arm)

    def driver(self,owner,flow,actor):
        raw=skill_request(18102001,flow,actor,actor=owner.role['actor_id'],direction=3.141592653589793)
        out=owner.dispatch(raw);self.record(owner,out)
        self.assertFalse(any(op(p)==0x17d for p in out),owner.events[-10:])
        self.assertTrue(owner.call(lambda:owner.c.dungeon.casts[(18102001,flow)]['description_driver']))
        return raw

    def stages(self,owner,flow):
        return [v for k,v in owner.events if k=='career_driver_parent_phase_committed' and v['flow']==flow]

    def receipts(self,owner,flow):
        prefix=f'shared:phase:18102001:{flow}:'
        return owner.call(lambda:[v for v in owner.store.state.travel['instance']['casts'] if v.startswith(prefix)])

    def finish_driver(self,owner,flow,count):
        for _ in range(32):
            self.advance(.45);self.flush(4)
            if len(self.stages(owner,flow))==count:break
        stages=self.stages(owner,flow)
        self.assertEqual([s['ordinal']for s in stages],list(range(1,count+1)))
        return stages

    def test_four_parent_drivers_commit_shared_hp_once_with_the_existing_stage_counts(self):
        self.enter_pair();actor=self.steady_boss()
        for step,(root,count) in enumerate(((18101001,1),(18103001,4),(18105001,1),(18108001,6))):
            with self.subTest(root=root):
                flow=732+step*2
                if step:self.advance(1.2)
                self.arm_driver(self.b);self.cast_skill(root,flow,seconds=.65)
                before=self.a.dungeon_state()['boss']['hp'];yin=self.b.call(lambda:self.b.effect.powers[9])
                self.b.call(lambda:self.b.effect.powers.update({3:(40,100)}))
                raw=self.driver(self.b,flow+1,actor)
                stages=self.finish_driver(self.b,flow+1,count)
                damage=sum(s['damage']for s in stages)
                self.assertGreater(damage,0)
                after=self.a.dungeon_state()['boss']['hp'];self.assertEqual(before[0]-after[0],damage)
                self.assertEqual(len(self.receipts(self.a,flow+1)),count)
                self.assertEqual(self.receipts(self.b,flow+1),[])
                self.assertEqual(self.b.call(lambda:self.b.effect.powers[9]),(yin[0]-50,yin[1]))
                self.assertEqual(self.b.call(lambda:self.b.effect.powers[10]),(1,3))
                if root==18108001:self.assertTrue(all(s['damage']>0 for s in stages))
                dingli=(70,100)if root==18108001 else(40,100)
                self.assertEqual(self.b.call(lambda:self.b.effect.powers[3]),dingli)
                self.record(self.b,self.b.dispatch(raw));self.flush(4)
                self.assertEqual(self.a.dungeon_state()['boss']['hp'],after)
                self.assertEqual(self.b.call(lambda:self.b.effect.powers[3]),dingli)


    def test_guixuan_qisha_weiming_automatically_commits_five_shared_npc_hits(self):
        self.enter_pair();actor=self.steady_boss();self.select_knack(18112200)
        self.b.call(lambda:self.b.effect.powers.update({9:(0,100),10:(0,3)}))
        hp=self.a.dungeon_state()['boss']['hp'][0]
        self.cast_skill(18103001,784,seconds=.65)
        stages=self.finish_driver(self.b,784,5)
        self.assertTrue(all(row['damage']>0 and row['targets']==[actor] for row in stages))
        self.assertEqual(hp-self.a.dungeon_state()['boss']['hp'][0],sum(row['damage'] for row in stages))
        self.assertEqual(len(self.receipts(self.a,784)),5)
        self.assertEqual(self.receipts(self.b,784),[])
        self.assertEqual(self.b.dungeon_state()['powers'][9],(0,100))
        self.assertEqual(self.b.dungeon_state()['powers'][10],(1,3))

    def test_dafa_driver_hits_raised_shared_npc_at_horizontal_edge(self):
        self.enter_pair();actor=self.steady_boss();self.arm_driver(self.b)
        self.cast_skill(18101001,734,seconds=.65)
        def raise_boss():
            r=self.a.c.dungeon
            x,y,z,layer=self.b.x-400,self.b.y,self.b.physical_z+300,self.b.layer
            r.boss.update(physical=(x,y,z,layer),wire=(x,y,z//2,layer),step=None,
                next_move=float('inf'),next_attack=float('inf'))
            r.shared_npc.broadcast([])
        self.a.call(raise_boss)
        self.flush(3)
        before=self.a.dungeon_state()['boss']
        self.driver(self.b,735,actor)
        origin=self.b.call(lambda:self.b.e._career_driver_parent.active['shadow_position'])
        self.assertEqual(before['physical'],(origin[0]-400,origin[1],origin[2]+300,origin[3]))
        stage,=self.finish_driver(self.b,735,1)
        self.assertGreater(stage['damage'],0)
        after=self.a.dungeon_state()['boss']
        self.assertEqual(before['hp'][0]-after['hp'][0],stage['damage'])
        self.assertGreater(after['career_control_until'],self.now)
        self.assertEqual(self.b.call(lambda:self.b.effect.powers[10]),(1,3))

    def test_driver_target_and_source_store_retries_install_control_and_yang_once(self):
        self.enter_pair();actor=self.steady_boss();self.arm_driver(self.b)
        self.cast_skill(18105001,740,seconds=.65);raw=self.driver(self.b,741,actor)
        self.now+=.2;self.b.call(self.b.sample);self.record(self.b,self.b.pump())
        self.record(self.a,self.a.pump());self.record(self.b,self.b.pump())
        def status():return self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active['status'])
        self.assertEqual(status(),'prepared')
        before=self.a.dungeon_state()
        with patch.object(self.a.store,'_commit',side_effect=OSError('driver target Store failed')):
            self.record(self.a,self.a.pump())
        self.assertEqual(status(),'prepared')
        self.assertEqual(self.a.dungeon_state()['file'],before['file'])
        self.assertEqual(self.a.dungeon_state()['boss'],before['boss'])
        self.assertEqual(self.b.call(lambda:self.b.effect.powers[10]),(0,3))
        self.record(self.a,self.a.pump());committed=self.a.dungeon_state()
        self.assertEqual(status(),'committed')
        self.assertLess(committed['boss']['hp'][0],before['boss']['hp'][0])
        self.assertGreater(committed['boss']['career_control_until'],self.now)
        self.assertFalse(self.a.call(lambda:self.a.e.controlled(actor)))
        with patch.object(self.b.store,'_commit',side_effect=OSError('driver source Store failed')):
            self.record(self.b,self.b.pump())
        self.assertEqual(status(),'committed')
        self.assertEqual(self.b.call(lambda:self.b.effect.powers[10]),(0,3))
        self.assertFalse(self.stages(self.b,741))
        self.flush(5)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],committed['boss']['hp'])
        self.assertEqual(self.b.call(lambda:self.b.effect.powers[10]),(1,3))
        self.assertEqual(len(self.receipts(self.a,741)),1)
        self.assertEqual(len(self.stages(self.b,741)),1)
        self.assertTrue(self.b.call(lambda:self.b.e.controlled(actor)))
        def attack_during_control():
            r=self.a.c.dungeon
            return r._attack(r._sample()[0])
        self.assertEqual(self.a.call(attack_during_control),[])
        self.record(self.b,self.b.dispatch(raw));self.flush(4)
        self.assertEqual(len(self.receipts(self.a,741)),1)
        self.assertEqual(self.b.call(lambda:self.b.effect.powers[10]),(1,3))
        yin=self.b.call(lambda:self.b.effect.powers[9][0])
        until=self.b.call(lambda:self.b.c.dungeon.casts[(18105001,740)]['created']+1.2)
        self.advance(max(0.,until-self.now))
        self.cast_skill(18114001,742,seconds=.45)
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],committed['boss']['hp'][0])
        self.assertEqual(self.b.call(lambda:self.b.effect.powers[9][0]),yin+10)

    def test_leader_driver_merges_own_receipt_after_the_shared_hp_write(self):
        self.enter_pair();actor=self.steady_boss();self.arm_driver(self.a)
        self.record(self.a,self.a.dispatch(skill_request(18105001,745,actor,actor=self.a.role['actor_id'],direction=3.14)))
        self.advance(.65);self.flush(6)
        before=self.a.dungeon_state()['boss']['hp'];self.driver(self.a,746,actor)
        stage,=self.finish_driver(self.a,746,1)
        final=self.a.dungeon_state()
        self.assertEqual(final['boss']['hp'][0],before[0]-stage['damage'])
        self.assertEqual(final['context']['hp'][str(actor)],list(final['boss']['hp']))
        self.assertEqual(len(self.receipts(self.a,746)),1)
        self.assertTrue(any(s.startswith('driver-phase:')for s in final['context']['casts']))
        self.assertEqual(self.a.call(lambda:self.a.effect.powers[10]),(1,3))

    def test_paid_daosheng_driver_can_whiff_without_stranding_the_shared_reservation(self):
        self.enter_pair();actor=self.steady_boss();self.arm_driver(self.b)
        self.cast_skill(18105001,748,seconds=.65)
        boss=self.a.dungeon_state()['boss'];self.driver(self.b,749,actor)
        x,y,_,layer=boss['physical'];self.record(self.b,self.b.at(x+3500,y,layer))
        stage,=self.finish_driver(self.b,749,1)
        self.assertEqual((stage['targets'],stage['damage']),([],0))
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],boss['hp'])
        self.assertEqual(self.b.call(lambda:self.b.effect.powers[10]),(0,3))
        self.assertEqual(len(self.receipts(self.a,749)),1)
        self.assertIsNone(self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active))

    def test_daosheng_qisha_allows_wuji_against_the_actual_armored_shared_target(self):
        self.select_knack(18105200);self.enter_pair();actor=self.steady_boss();self.arm_driver(self.b)
        def armor():
            r=self.a.c.dungeon;r.boss['super_armor']=True;r.shared_npc.publish()
        self.a.call(armor)
        self.cast_skill(18105001,755,seconds=.65);self.driver(self.b,756,actor);self.finish_driver(self.b,756,1)
        before=self.a.dungeon_state()['boss']
        self.assertNotIn('career_control_until',before)
        self.assertFalse(self.b.call(lambda:self.b.e.controlled(actor)))
        until=self.b.call(lambda:self.b.c.dungeon.casts[(18105001,755)]['created']+1.2)
        self.advance(max(0.,until-self.now))
        self.cast_skill(18114001,757,seconds=.45)
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],before['hp'][0])

    def test_wuji_pojun_credits_full_hp_shared_elite_finisher_only_to_the_caster(self):
        self.select_knack(18114300);self.enter_pair();actor=self.steady_boss();self.arm_driver(self.b)
        self.cast_skill(18105001,794,seconds=.65)
        self.driver(self.b,795,actor);self.finish_driver(self.b,795,1)

        def set_elite():
            r=self.a.c.dungeon;boss=r.boss;boss['row']=copy.deepcopy(boss['row'])
            boss['row']['original_definition']['attributes'].update(enumNpcType='ET_ELITE',nMAX_HP='1')
            draft=copy.deepcopy(r.store.state);draft.travel['instance']['hp'][str(actor)]=[1,1]
            r._commit(draft);boss['hp']=(1,1);r.shared_npc.publish()
        self.a.call(set_elite)
        def set_meters(owner):
            r=owner.c.dungeon;draft=copy.deepcopy(r.store.state);maximum=draft.powers[0][1]
            draft.powers[0]=(maximum//2,maximum);draft.powers[4]=(0,draft.powers[4][1])
            r._commit(draft);owner.effect.powers.update(draft.powers)
            return maximum
        leader_max=self.a.call(lambda:set_meters(self.a))
        caster_max=self.b.call(lambda:set_meters(self.b))
        ticker_start={owner:len(owner.events)for owner in(self.a,self.b)}
        self.flush(3)
        until=self.b.call(lambda:self.b.c.dungeon.casts[(18105001,794)]['created']+1.2)
        self.advance(max(0.,until-self.now))
        self.cast_skill(18114001,796,seconds=.85)
        for _ in range(8):
            if self.b.dungeon_state()['powers'][4][0]>=50:break
            self.advance(.2);self.flush(3)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],(0,1))
        self.assertEqual(self.a.dungeon_state()['powers'][0],(leader_max//2,leader_max))
        self.assertEqual(self.b.dungeon_state()['powers'][0],(caster_max//2+caster_max//10,caster_max))
        for owner,reward in((self.a,0),(self.b,50)):
            ticking=sum(event['after'][0]-event['before'][0]for key,event in owner.events[ticker_start[owner]:]
                if key=='offline_xp4_changed')
            self.assertEqual(owner.dungeon_state()['powers'][4][0],ticking+reward)
        self.assertGreater(self.b.call(lambda:self.b.c.dungeon.cooldowns[18114001]),self.now)

    def test_wuji_wuqu_extends_actual_shared_weiming_damage_to_450cm(self):
        from native_zhenwu_mechanics import WUJI_WEIMING_RANGE_STATUS
        self.select_knack(18114100);self.enter_pair();actor=self.steady_boss();self.arm_driver(self.b)
        self.cast_skill(18105001,790,seconds=.65)
        self.driver(self.b,791,actor);self.finish_driver(self.b,791,1)
        until=self.b.call(lambda:self.b.c.dungeon.casts[(18105001,790)]['created']+1.2)
        self.advance(max(0.,until-self.now))
        self.cast_skill(18114001,792,seconds=.8)
        boss=self.a.dungeon_state()['boss'];x,y,_,layer=boss['physical']
        self.record(self.b,self.b.at(x+450,y,layer));self.flush(3)
        lease=self.b.dungeon_state()['entry']['career_semantics']['0']['statuses'][WUJI_WEIMING_RANGE_STATUS]
        self.assertLess(self.now,lease['until'])
        self.cast_skill(18103001,793,seconds=.85)
        for _ in range(8):
            if self.a.dungeon_state()['boss']['hp'][0]<boss['hp'][0]:break
            self.advance(.2);self.flush(3)
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],boss['hp'][0])
        self.assertTrue(self.a.call(lambda:any(k.startswith('shared:phase:18103001:793:') for k in
            self.a.store.state.travel['instance']['casts'])))

    def heguang_knack(self,group,count):
        from native_dungeon_damage import quote_attack
        self.select_knack(group);self.enter_pair();actor=self.steady_boss();self.arm_driver(self.b)
        self.cast_skill(18108001,751,seconds=.65)
        before=self.a.dungeon_state()['boss'];seen=[]
        def observe(skill,caster,target,**kwargs):
            plan=quote_attack(skill,caster,target,**kwargs)
            if caster.actor_id==self.b.role['actor_id'] and target.actor_id==actor:
                self.assertEqual(kwargs['career_modifiers'].hp_damage_factor,2. if group==18108200 else 1.)
                seen.append(plan)
            return plan
        with patch('native_dungeon_damage.quote_attack',side_effect=observe):
            self.driver(self.b,752,actor);self.finish_driver(self.b,752,count)
        self.assertEqual(len(seen),count)
        self.assertTrue(all(p['hits'][0]['hit'] for p in seen))
        self.assertEqual(self.b.call(lambda:self.b.effect.powers[10]),(int(count>=5),3))
        self.assertEqual(len(self.receipts(self.a,752)),count)
        boss=self.a.dungeon_state()['boss']
        self.assertEqual(before['dingli'][0]-boss['dingli'][0],sum(p['dingli_damage'] for p in seen))
        self.assertEqual(before['hp'][0]-boss['hp'][0],sum(p['damage'] for p in seen))

    def test_heguang_wuqu_commits_nine_shared_hits(self):
        self.heguang_knack(18108100,9)

    def test_heguang_qisha_doubles_each_shared_npc_hp_quote(self):
        self.heguang_knack(18108200,6)

    def test_unselected_heguang_pojun_shadow_follows_input_facing_in_shared_dungeon(self):
        import math
        self.select_knack(18108300)
        self.enter_pair()
        actor = self.steady_boss()
        for flow, direction, hits in ((754, 0., False), (756, math.pi, True)):
            with self.subTest(direction=direction):
                self.arm_driver(self.b)
                before = self.a.dungeon_state()['boss']['hp']
                for spell, serial in ((18108001, flow), (18102001, flow + 1)):
                    raw = skill_request(spell, serial, 0, actor=self.b.role['actor_id'], direction=direction)
                    self.record(self.b, self.b.dispatch(raw))
                    if spell == 18108001:
                        self.assertTrue(self.b.call(lambda: self.b.e.last_result['accepted']), self.b.events[-8:])
                        self.advance(.65)
                        self.flush(5)
                        after_body = self.a.dungeon_state()['boss']['hp']
                        self.assertEqual(after_body[0] < before[0], hits)
                stage, = self.finish_driver(self.b, flow + 1, 1)
                self.assertEqual(stage['targets'], [actor] if hits else [])
                self.assertEqual(stage['damage'] > 0, hits)
                self.assertEqual(after_body[0] - self.a.dungeon_state()['boss']['hp'][0], stage['damage'])
                if not hits:
                    self.advance(16)
                    self.flush(4)

    def test_unselected_pojun_resolves_at_rectangle_corner_beyond_targeted_cast_range(self):
        self.select_knack(18108300)
        self.enter_pair()
        actor = self.steady_boss()
        boss = self.a.dungeon_state()['boss']
        x, y, _, layer = boss['physical']
        import math
        # 输入包以单精度传 π；首领位于朝西的矩形最远角上。
        self.record(self.b, self.b.at(x + 2000, y + 300, layer))
        self.flush(3)
        self.arm_driver(self.b)
        self.record(self.b, self.b.dispatch(skill_request(18108001, 758, actor,
                    actor=self.b.role['actor_id'], direction=math.pi)))
        self.assertEqual(self.b.call(lambda:self.b.e.last_result['reason']), 'target_out_of_range')
        self.record(self.b, self.b.dispatch(skill_request(18108001, 758, 0,
                    actor=self.b.role['actor_id'], direction=math.pi)))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']), self.b.events[-8:])
        self.advance(.65)
        self.flush(5)
        after_body = self.a.dungeon_state()['boss']['hp'][0]
        self.assertLess(after_body,boss['hp'][0])
        raw = skill_request(18102001, 759, 0, actor=self.b.role['actor_id'], direction=math.pi)
        self.record(self.b, self.b.dispatch(raw))
        stage, = self.finish_driver(self.b,759,1)
        self.assertEqual(stage['targets'], [actor])
        self.assertGreater(stage['damage'], 0)
        self.assertEqual(after_body - self.a.dungeon_state()['boss']['hp'][0],stage['damage'])

    def test_heguang_ordinary_pojun_settles_one_shared_wave(self):
        self.heguang_knack(18108300,1)


class SharedGuixuanTests(ThreatProtocol,LongshouPartyCase):
    steady_boss=SharedDriverTests.steady_boss

    def guixuan(self,flow,*,offset=-150,knack=None,immune=False,selected=True):
        import math
        self.enter_pair();actor=self.steady_boss()
        if knack:self.select_knack(knack)
        if immune:self.a.call(lambda:self.a.c.dungeon.boss.update(control_immune=True))
        self.a.call(lambda:setattr(self.a.c.dungeon,'retry_height',float('inf')))
        before=self.a.dungeon_state()['boss']
        x,y,_,layer=before['physical']
        # The trusted native sample points +Y. Keep the original 172 aligned.
        self.record(self.b,self.b.at(x,y+offset,layer))
        raw=skill_request(18112101,flow,actor if selected else 0,actor=self.b.role['actor_id'],direction=math.pi/2)
        self.record(self.b,self.b.dispatch(raw))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),self.b.events[-8:])
        return before,raw

    def waves(self,flow,count=4):
        rows=[v for k,v in self.b.events if k=='career_entry_phase_committed'
            and v['flow']==flow and v['skill']==18112201]
        self.assertEqual([(v['ordinal'],v['reason'])for v in rows],[(i,None)for i in range(2,count+2)])
        prefix=f'shared:phase:18112101:{flow}:'
        for owner,expected in ((self.a,count),(self.b,0)):
            receipts=owner.dungeon_state()['context']['casts']
            self.assertEqual(sum(r.startswith(prefix)and r.endswith(':18112201')for r in receipts),expected)

    def moves(self,owner,actor):
        return [p for p in self.sent[owner.role['actor_id']]if op(p)==7 and
            int.from_bytes(p[12:20],'big')==actor and p[30]==4]

    def test_selected_npc_behind_energy_circle_does_not_take_damage_or_control(self):
        before,raw=self.guixuan(781,offset=150)
        self.advance(5.5);self.flush(5);self.waves(781)
        after=self.a.dungeon_state()['boss']
        self.assertEqual(after['hp'],before['hp'])
        self.assertEqual(after.get('career_control_until'),before.get('career_control_until'))
        self.assertEqual(self.score(self.b),0)

    def test_one_actual_npc_uses_base_area_damage_and_control(self):
        before,raw=self.guixuan(782,selected=False)
        self.advance(5.5);self.flush(5);self.waves(782)
        after=self.a.dungeon_state()['boss']
        self.assertGreater(before['hp'][0],after['hp'][0])
        self.assertGreater(after['career_control_until'],0)
        self.assertEqual(self.score(self.b),(before['hp'][0]-after['hp'][0])*100)
        self.record(self.b,self.b.dispatch(raw));self.flush(5)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],after['hp'])

    def test_pojun_moves_past_shared_npc_with_five_phases_and_no_control(self):
        before,_=self.guixuan(783,knack=18112300)
        self.advance(6.5);self.flush(5);self.waves(783,5)
        after=self.a.dungeon_state()['boss']
        self.assertGreater(before['hp'][0],after['hp'][0])
        self.assertEqual(after.get('career_control_until'),before.get('career_control_until'))
        self.assertFalse(self.moves(self.a,before['actor']))

    def test_wuqu_first_energy_applies_suppression_to_the_shared_npc(self):
        before,_=self.guixuan(787,knack=18112100);actor=before['actor']
        self.advance(2.2);self.flush(5)
        control=self.b.call(lambda:self.b.e.state['status']['career_controls'][str(actor)])
        boss=self.a.dungeon_state()['boss']
        self.assertEqual(control['control'],'suppression')
        self.assertEqual(control['until'],boss['career_control_until'])
        self.advance(3.3);self.flush(5);self.waves(787)
        self.assertEqual(self.a.dungeon_state()['boss']['career_control_until'],control['until'])

    def test_qisha_broadcasts_five_grounded_paths_only_after_owner_store(self):
        before,raw=self.guixuan(784,knack=18112200);actor=before['actor']
        for _ in range(25):
            self.advance(.2)
            job=self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active)
            if job and job['status']=='prepared'and 'target_motion'in job['payload']:break
        else:self.fail('归玄七杀未抵达共享谢晋提交阶段')
        with patch.object(self.a.store,'_commit',side_effect=OSError('共享归玄测试写入失败')):
            self.record(self.a,self.a.pump())
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],before['hp'])
        self.assertFalse(self.moves(self.a,actor));self.assertFalse(self.moves(self.b,actor))
        self.flush(4)
        for _ in range(26):
            self.advance(.2);self.flush(3)
        self.waves(784,5)
        after=self.a.dungeon_state()['boss']['hp']
        self.assertGreater(before['hp'][0],after[0])
        messages=[m['payload']for m in self.b.terrain_messages if m['type']=='npc_height_query'
            and m['payload']['points'][0]['key'].startswith('career-npc:')]
        self.assertEqual(len(messages),5)
        x,y,_,layer=before['physical']
        for i,m in enumerate(messages):
            self.assertEqual(len(m['points']),4)
            end=m['points'][-1]
            self.assertEqual((end['x'],end['y'],end['layer']),(x,y+250+499*i,layer))
        motions=[v for k,v in self.a.events if k=='career_target_motion_committed'and v['target']==actor]
        self.assertEqual([v['handled']for v in motions],[['pull_to_effect_center']]*5)
        a,b=self.moves(self.a,actor),self.moves(self.b,actor)
        self.assertEqual(len(a),5);self.assertEqual(a,b)
        self.record(self.b,self.b.dispatch(raw));self.flush(5)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],after)
        self.assertEqual(self.moves(self.b,actor),b)

    def test_qisha_respects_explicit_immunity_without_losing_first_hit(self):
        before,_=self.guixuan(785,knack=18112200,immune=True);actor=before['actor']
        self.advance(6.5);self.flush(5);self.waves(785,5)
        self.assertGreater(before['hp'][0],self.a.dungeon_state()['boss']['hp'][0])
        motions=[v for k,v in self.a.events if k=='career_target_motion_committed'and v['target']==actor]
        self.assertEqual([v['skipped']for v in motions],[['explicit_existing_NPC_control_immunity']])
        self.assertFalse(self.moves(self.b,actor))


    def test_qisha_tracks_the_actual_armored_shared_npc_and_returns_fifty_yin(self):
        before,_=self.guixuan(786,knack=18112200)
        def armor():
            r=self.a.c.dungeon
            r.boss['super_armor']=True
            r.shared_npc.broadcast([])
        self.a.call(armor)
        self.b.call(lambda:self.b.effect.powers.update({9:(0,100)}))
        self.advance(1.5);self.flush(5)
        self.assertEqual(self.b.dungeon_state()['powers'][9],(10,100))
        def move():
            r=self.a.c.dungeon;x,y,z,layer=r.boss['physical']
            r.boss.update(physical=(x+1200,y,z,layer),wire=(x+1200,y,z/2,layer),step=None)
            r.shared_npc.broadcast([])
        self.a.call(move)
        self.advance(5);self.flush(5);self.waves(786,5)
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],before['hp'][0])
        self.assertEqual(self.b.dungeon_state()['powers'][9],(50,100))
        self.assertFalse(self.moves(self.b,before['actor']))


class SharedZhenwuXpTests(ThreatProtocol,LongshouPartyCase):
    steady_boss=SharedDriverTests.steady_boss

    def xp_cast(self,flow,offset,expected,*,selected=True):
        import math
        from native_longshou_party_combat import Service
        self.enter_pair();actor=self.steady_boss()
        before=self.a.dungeon_state();x,y,_,layer=before['boss']['physical']
        self.a.call(lambda:setattr(self.a.c.dungeon,'retry_height',float('inf')))
        self.record(self.b,self.b.at(x,y+offset,layer))
        def prepare_xp():
            draft=copy.deepcopy(self.b.store.state);draft.powers[4]=(1000,1000)
            self.b.c.dungeon._commit(draft);self.b.effect.powers[4]=(1000,1000)
        self.b.call(prepare_xp)
        staged={};commit=Service.stage
        def stage(owner,payload,proposed,finish,*,source_speed=None):
            commit(owner,payload,proposed,finish,source_speed=source_speed)
            phase=owner.pending['phase']
            if phase['root']==18117001:
                self.assertNotIn(phase['skill'],staged)
                staged[phase['skill']]=sum(q['damage_plan']['damage']for q in payload['quotes'])
        raw=skill_request(18117001,flow,actor if selected else 0,actor=self.b.role['actor_id'],direction=math.pi/2)
        with patch.object(Service,'stage',stage):
            self.record(self.b,self.b.dispatch(raw))
            self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
            self.assertEqual(self.b.dungeon_state()['powers'][4],(500,1000))
            self.advance(7);self.flush(5)
        self.assertEqual(list(staged),list(range(18117301,18117802,100)))
        self.assertEqual([skill for skill,damage in staged.items()if damage>0],expected)
        after=self.a.dungeon_state()
        self.assertEqual(before['boss']['hp'][0]-after['boss']['hp'][0],sum(staged.values()))
        self.record(self.b,self.b.dispatch(raw));self.flush(5)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],after['boss']['hp'])
        for owner,expected_costs in ((self.a,[]),(self.b,[(500,1000)])):
            costs=[v['changes'][4] for k,v in owner.events if k=='career_entry_cost_committed'
                and (v['spell'],v['flow'])==(18117001,flow)]
            self.assertEqual(costs,expected_costs)

    def test_shared_npc_in_front_takes_all_six_without_selection(self):
        self.xp_cast(791,-150,list(range(18117301,18117802,100)),selected=False)

    def test_shared_npc_601cm_in_front_only_takes_last_two(self):
        self.xp_cast(792,-601,[18117701,18117801])

    def test_selected_npc_behind_cast_misses_original_offset_circle_and_final_rectangle(self):
        self.xp_cast(793,450,[18117301,18117501,18117601,18117701])


class SharedDaquyingTests(ThreatProtocol,LongshouPartyCase):
    role_level=200
    steady_boss=SharedDriverTests.steady_boss
    moves=SharedGuixuanTests.moves

    def cast_field(self,root,source,flow,*,distance=150,immune=False):
        from math import pi
        from native_zhenwu_fusion import QISHA,FIELD
        serial=1 if root==QISHA else 14
        ack=next(p for p in source.request(0x1b3b,struct.pack('>ii',serial,0))if op(p)==0x1b3c)
        self.assertEqual(struct.unpack_from('>i',ack,20)[0],0)
        self.enter_pair()
        self.steady_boss()
        self.a.call(lambda:setattr(self.a.c.dungeon,'retry_height',float('inf')))
        if immune:self.a.call(lambda:self.a.c.dungeon.boss.update(control_immune=True))
        before=self.a.dungeon_state()['boss']
        x,y,_,layer=before['physical']
        self.record(source,source.at(x,y-distance,layer))
        raw=skill_request(root,flow,0,actor=source.role['actor_id'],direction=pi/2)
        self.record(source,source.dispatch(raw))
        self.assertTrue(source.call(lambda:source.e.last_result['accepted']),source.events[-8:])
        self.assertEqual(source.call(lambda:source.e.state['career_semantics']['0']['statuses'][FIELD]['source']),root)
        return before,raw

    def field_steps(self,steps):
        for _ in range(steps):
            self.advance(.2);self.flush(3)

    def receipts(self,owner,root,flow):
        prefix=f'shared:tick:daquying:{root}:'
        return [r for r in owner.dungeon_state()['context']['casts']if r.startswith(prefix)and f':{flow}:' in r]

    def qisha_shadow_pulses(self,source):
        from native_zhenwu_fusion import QISHA_PULSE_SKILL
        return [p for p in self.sent[source.role['actor_id']]if op(p)==0x15f
                and int.from_bytes(p[12:16],'big')==QISHA_PULSE_SKILL]

    def assert_shadow_pulses(self,pulses,flow,before,after):
        from native_dungeon_packets import _cast_layout
        self.assertEqual(len(pulses),4)
        hp=before['hp'][0]
        for packet in pulses:
            targets,count_at,_,tags=_cast_layout(packet)
            self.assertEqual(targets,[before['actor']])
            self.assertEqual(tags,[57,37])
            self.assertEqual(packet[count_at+1:count_at+4],bytes((57,1,4)))
            self.assertEqual(struct.unpack_from('>HH',packet,41),(flow,0x101))
            damage,_,_,_,current=struct.unpack_from('>iiiBi',packet,count_at+8)
            self.assertGreater(damage,0)
            self.assertEqual(hp-damage,current)
            hp=current
        self.assertEqual(hp,after['hp'][0])

    def assert_second_default(self,source,flow,skill):
        from native_dungeon_packets import _cast_layout
        from static.mall.emulate_empty_actor import CPU,OUTPUT
        actor=source.role['actor_id']
        defaults=[]
        for p in self.sent[actor]:
            if op(p)==0x15f and int.from_bytes(p[16:24],'big')==actor:
                at=33+8*p[32]
                if struct.unpack_from('>HH',p,at)==(flow,0x101):
                    defaults.append(p)
        self.assertEqual(len(defaults),1)
        p,=defaults
        self.assertEqual(int.from_bytes(p[12:16],'big'),skill)
        self.assertEqual(_cast_layout(p)[3].count(31),1)
        cpu=CPU(p[12:])
        self.assertEqual(cpu.run(0x3BEFEF0),(0,len(p)-12))
        self.assertEqual(cpu.read(OUTPUT,4),skill)

    def test_qisha_shared_second_preserves_its_window_above_original_height(self):
        from math import pi
        from native_zhenwu_fusion import QISHA,QISHA_SECOND_SKILL,SECOND

        owner=self.b
        self.cast_field(QISHA,owner,801)
        self.field_steps(25)
        boss=self.a.dungeon_state()['boss'];x,y,_,layer=boss['physical']
        self.record(owner,owner.at(x,y-1000,layer));self.flush(3)

        def raise_target(height):
            def place():
                r=self.a.c.dungeon
                old=r.boss['physical'];z=height+self.a.physical_z
                r.boss.update(physical=(*old[:2],z,old[3]),wire=(*old[:2],z/2,old[3]),step=None)
                r.shared_npc.broadcast([])
            self.a.call(place);self.flush(3)

        raise_target(301)
        before=owner.dungeon_state()
        self.assertIn(SECOND,before['entry']['career_semantics']['0']['statuses'])
        raw=skill_request(QISHA_SECOND_SKILL,802,boss['actor'],actor=owner.e.actor,direction=pi/2)
        packets=owner.dispatch(raw)
        self.assertTrue(any(op(p)==0x17d and int.from_bytes(p[12:16],'big')==QISHA_SECOND_SKILL for p in packets))
        self.assertEqual(owner.call(lambda:owner.e.last_result),
            dict(accepted=False,reason='target_out_of_height',spell=QISHA,flow=802))
        after=owner.dungeon_state()
        for key in ('file','powers','entry'):
            self.assertEqual(after[key],before[key],key)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],boss['hp'])

        raise_target(300)
        self.record(owner,owner.dispatch(raw))
        self.assertTrue(owner.call(lambda:owner.e.last_result['accepted']),owner.events[-8:])
        self.field_steps(8)
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],boss['hp'][0])
        self.assert_second_default(owner,802,QISHA_SECOND_SKILL)

    def recast(self,root,source,flow,*,lateral=0,distance=750,skill=None):
        from math import pi
        from native_zhenwu_fusion import SECOND
        before=self.a.dungeon_state()['boss']
        x,y,_,layer=before['physical']
        self.record(source,source.at(x+lateral,y-distance,layer))
        raw=skill_request(root if skill is None else skill,flow,before['actor'],actor=source.role['actor_id'],direction=pi/2)
        self.record(source,source.dispatch(raw))
        self.assertTrue(source.call(lambda:source.e.last_result['accepted']),source.events[-8:])
        self.field_steps(8)
        phases=[v for k,v in source.events if k=='career_entry_phase_committed'and v['flow']==flow]
        self.assertEqual([v['reason']for v in phases],[None])
        self.assertNotIn(SECOND,source.call(lambda:source.e.state['career_semantics']['0']['statuses']))
        return before['hp'][0]-self.a.dungeon_state()['boss']['hp'][0]

    def test_leader_qisha_owns_four_pulses_and_second_approach_hits(self):
        from native_zhenwu_fusion import QISHA
        before,raw=self.cast_field(QISHA,self.a,801);actor=before['actor']
        self.field_steps(25)
        after=self.a.dungeon_state()['boss']
        self.assertGreater(before['hp'][0],after['hp'][0])
        self.assertEqual(len(self.receipts(self.a,QISHA,801)),4)
        self.assertEqual(self.receipts(self.b,QISHA,801),[])
        self.assertEqual(len(self.moves(self.a,actor)),1)
        self.assertEqual(self.moves(self.a,actor),self.moves(self.b,actor))
        self.assertGreater(self.recast(QISHA,self.a,802),0)

    def test_qisha_second_shared_rejects_2501_and_retries_same_request_at_2500(self):
        from math import pi
        from native_zhenwu_fusion import QISHA,QISHA_SECOND_SKILL,SECOND
        member=self.b
        self.cast_field(QISHA,member,801)
        self.field_steps(25)
        boss=self.a.dungeon_state()['boss'];x,y,_,layer=boss['physical']
        self.record(member,member.at(x,y-2501,layer));self.flush(3)
        before=member.dungeon_state()
        self.assertIn(SECOND,before['entry']['career_semantics']['0']['statuses'])
        cd=member.call(lambda:dict(member.c.dungeon.cooldowns))
        raw=skill_request(QISHA_SECOND_SKILL,802,boss['actor'],actor=member.e.actor,direction=pi/2)
        packets=member.dispatch(raw);self.record(member,packets)
        self.assertTrue(any(op(p)==0x17d and int.from_bytes(p[12:16],'big')==QISHA_SECOND_SKILL for p in packets))
        self.assertEqual(member.call(lambda:member.e.last_result),
            dict(accepted=False,reason='target_out_of_range',spell=QISHA,flow=802))
        after=member.dungeon_state()
        self.assertEqual((after['file'],after['powers'],after['entry']),
            (before['file'],before['powers'],before['entry']))
        self.assertEqual(member.call(lambda:dict(member.c.dungeon.cooldowns)),cd)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],boss['hp'])
        self.record(member,member.at(x,y-2500,layer));self.flush(3)
        packets=member.dispatch(raw);self.record(member,packets)
        self.assertTrue(any(op(p)==0x15f and int.from_bytes(p[12:16],'big')==QISHA_SECOND_SKILL for p in packets))
        self.assertTrue(member.call(lambda:member.e.last_result['accepted']))
        self.field_steps(8)
        target=self.a.dungeon_state()['boss']
        self.assertLess(target['hp'][0],boss['hp'][0])
        self.assertGreater(target['shangshan_suppression'][str(member.e.actor)],self.now)
        for owner in (self.a,member):
            self.assertEqual(sum(op(p)==0x161 and int.from_bytes(p[12:20],'big')==boss['actor']
                and int.from_bytes(p[24:28],'big')==1005 for p in self.sent[owner.role['actor_id']]),1)
        self.assert_second_default(member,802,QISHA_SECOND_SKILL)
        committed=member.dungeon_state()['entry']
        self.assertNotIn(SECOND,committed['career_semantics']['0']['statuses'])
        self.assertEqual(committed['status']['career_motion_issued']['endpoint'][:2],(round(x),round(y)-100))
        self.assertEqual(member.call(lambda:dict(member.c.dungeon.cooldowns)),cd)

    def test_member_pojun_suppresses_then_launches_and_second_can_miss(self):
        from native_zhenwu_fusion import POJUN
        before,raw=self.cast_field(POJUN,self.b,803);actor=before['actor']
        self.field_steps(4)
        control=lambda:self.b.call(lambda:self.b.e.state['status']['career_controls'][str(actor)])
        self.assertEqual(control()['control'],'suppression')
        self.assertEqual(control()['until'],self.a.dungeon_state()['boss']['career_control_until'])
        self.field_steps(21)
        self.assertEqual(control()['control'],'knockup')
        self.assertEqual(control()['until'],self.a.dungeon_state()['boss']['career_control_until'])
        receipts=self.receipts(self.a,POJUN,803)
        self.assertEqual(len(receipts),5);self.assertTrue(receipts[-1].endswith(':end'))
        for owner in (self.a,self.b):
            buffs=[p for p in self.sent[owner.role['actor_id']]if op(p)==0x161 and int.from_bytes(p[12:20],'big')==actor]
            self.assertEqual([int.from_bytes(p[24:28],'big')for p in buffs],[1004])
        after=self.a.dungeon_state()['boss']['hp'];self.assertLess(after[0],before['hp'][0])
        self.record(self.b,self.b.dispatch(raw));self.flush(4)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],after)
        self.assertEqual(self.recast(POJUN,self.b,804,lateral=350),0)

    def test_member_pojun_second_hits_in_confirmed_corridor(self):
        from native_zhenwu_fusion import POJUN,POJUN_SECOND_SKILL
        self.cast_field(POJUN,self.b,805)
        self.field_steps(25)
        y=self.a.dungeon_state()['boss']['physical'][1]
        self.assertGreater(self.recast(POJUN,self.b,806,distance=1600,skill=POJUN_SECOND_SKILL),0)
        self.assert_second_default(self.b,806,POJUN_SECOND_SKILL)
        result=self.b.dungeon_state()['entry']['status']['career_motion_issued']
        self.assertEqual(result['endpoint'][1],round(y)+100)

    def test_member_pojun_pulse_reaches_shared_boss_without_extending_pull(self):
        from native_zhenwu_fusion import POJUN,POJUN_PULSE_SKILL
        before,_=self.cast_field(POJUN,self.b,820,distance=1000)
        self.field_steps(25)
        after=self.a.dungeon_state()['boss']
        self.assertLess(after['hp'][0],before['hp'][0])
        self.assertEqual(after['physical'],before['physical'])
        self.assertEqual(len([key for key in self.receipts(self.a,POJUN,820) if not key.endswith(':end')]),4)
        self.assertFalse(self.moves(self.b,before['actor']))
        pulses=[p for p in self.sent[self.b.role['actor_id']]if op(p)==0x15f
                and int.from_bytes(p[12:16],'big')==POJUN_PULSE_SKILL]
        self.assert_shadow_pulses(pulses,820,before,after)

    def test_member_pojun_pulse_reaches_raised_shared_boss_at_horizontal_edge(self):
        from native_zhenwu_fusion import POJUN,POJUN_PULSE_SKILL
        self.cast_field(POJUN,self.b,822,distance=1000)
        def raise_boss():
            r=self.a.c.dungeon
            x,y,_,layer=r.boss['physical']
            z=self.b.physical_z+1200
            r.boss.update(physical=(x,y,z,layer),wire=(x,y,z/2,layer),step=None)
            r.shared_npc.broadcast([])
        self.a.call(raise_boss)
        before=self.a.dungeon_state()['boss']
        self.field_steps(25)
        after=self.a.dungeon_state()['boss']
        self.assertLess(after['hp'][0],before['hp'][0])
        self.assertEqual(after['physical'],before['physical'])
        self.assertFalse(self.moves(self.b,before['actor']))
        pulses=[p for p in self.sent[self.b.role['actor_id']]if op(p)==0x15f
                and int.from_bytes(p[12:16],'big')==POJUN_PULSE_SKILL]
        self.assert_shadow_pulses(pulses,822,before,after)

    def test_member_qisha_pulse_reaches_shared_boss_without_extending_pull(self):
        from native_zhenwu_fusion import QISHA
        before,_=self.cast_field(QISHA,self.b,821,distance=1000)
        self.field_steps(25)
        after=self.a.dungeon_state()['boss']
        self.assertLess(after['hp'][0],before['hp'][0])
        self.assertEqual(after['physical'],before['physical'])
        self.assertEqual(len(self.receipts(self.a,QISHA,821)),4)
        self.assertFalse(self.moves(self.b,before['actor']))
        self.assert_shadow_pulses(self.qisha_shadow_pulses(self.b),821,before,after)

    def test_immunity_preserves_damage_without_gather_or_control(self):
        from native_zhenwu_fusion import POJUN
        before,_=self.cast_field(POJUN,self.b,807,immune=True);actor=before['actor']
        self.field_steps(25)
        after=self.a.dungeon_state()['boss']
        self.assertLess(after['hp'][0],before['hp'][0])
        self.assertEqual(after['physical'],before['physical'])
        self.assertNotIn('career_control_until',after)
        self.assertFalse(self.moves(self.b,actor))
        motions=[v for k,v in self.a.events if k=='career_target_motion_committed'and v['target']==actor]
        self.assertEqual([v['skipped']for v in motions],[['explicit_existing_NPC_control_immunity']]*4)

    def wait_prepared_tick(self):
        for _ in range(25):
            self.advance(.2)
            job=self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active)
            if job and job['status']=='prepared'and job['kind']=='tick':return
        self.fail('共享大驱影阵未准备实际周期事务')

    def test_target_and_source_write_failures_retry_one_pulse_and_path(self):
        from native_zhenwu_fusion import QISHA
        before,_=self.cast_field(QISHA,self.b,808);actor=before['actor']
        self.wait_prepared_tick()
        with patch.object(self.a.store,'_commit',side_effect=OSError('阵伤写入失败')):
            self.record(self.a,self.a.pump())
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],before['hp'])
        self.assertFalse(self.moves(self.a,actor));self.assertFalse(self.moves(self.b,actor))
        self.record(self.a,self.a.pump())
        mid=self.a.dungeon_state()['boss']['hp'];self.assertLess(mid[0],before['hp'][0])
        with patch.object(self.b.store,'_commit',side_effect=OSError('周期源状态写入失败')):
            self.record(self.b,self.b.pump())
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],mid)
        self.assertFalse(self.qisha_shadow_pulses(self.b))
        self.flush(4)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],mid)
        self.assertEqual(len(self.receipts(self.a,QISHA,808)),1)
        self.assertEqual(len(self.qisha_shadow_pulses(self.b)),1)
        self.assertEqual(len(self.moves(self.a,actor)),1)
        self.assertEqual(self.moves(self.a,actor),self.moves(self.b,actor))

    def test_expired_pending_field_cannot_apply_late_damage(self):
        from native_zhenwu_fusion import QISHA,FIELD,SECOND
        before,_=self.cast_field(QISHA,self.b,809)
        self.wait_prepared_tick()
        with patch.object(self.a.store,'_commit',side_effect=OSError('阵伤写入失败')):
            self.record(self.a,self.a.pump())
        self.now+=5
        for owner in (self.a,self.b):owner.call(owner.sample)
        self.flush(8)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],before['hp'])
        self.assertFalse(self.receipts(self.a,QISHA,809))
        self.assertFalse(self.qisha_shadow_pulses(self.b))
        statuses=self.b.call(lambda:self.b.e.state['career_semantics']['0']['statuses'])
        self.assertNotIn(FIELD,statuses);self.assertIn(SECOND,statuses)

    def check_interrupted_field(self,mode,flow):
        from math import pi
        from native_zhenwu_fusion import POJUN,FIELD,SECOND
        before,_=self.cast_field(POJUN,self.b,flow);actor=before['actor']
        self.field_steps(4)
        if mode=='move':
            x,y,_,layer=before['physical']
            self.record(self.b,self.b.at(x+25,y-150,layer))
        else:
            raw=skill_request(1107005,flow+1,0,actor=self.b.role['actor_id'],direction=pi/2)
            self.record(self.b,self.b.dispatch(raw))
            self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        self.field_steps(10)
        statuses,control=self.b.call(lambda:(self.b.e.state['career_semantics']['0']['statuses'],
            self.b.e.state['status']['career_controls'][str(actor)]))
        self.assertNotIn(FIELD,statuses);self.assertIn(SECOND,statuses)
        self.assertEqual(control['control'],'knockup')
        self.assertEqual(len([r for r in self.receipts(self.a,POJUN,flow)if not r.endswith(':end')]),1)
        for owner in (self.a,self.b):
            buffs=[p for p in self.sent[owner.role['actor_id']]if op(p)==0x161 and int.from_bytes(p[12:20],'big')==actor]
            self.assertEqual([int.from_bytes(p[24:28],'big')for p in buffs],[1004])

    def test_moving_early_ends_pojun_and_broadcasts_launch_once(self):
        self.check_interrupted_field('move',810)

    def test_paid_roll_ends_pojun_and_broadcasts_launch_once(self):
        self.check_interrupted_field('roll',816)

    def test_ordinary_cast_is_blocked_while_shared_pojun_keeps_pulsing(self):
        from native_zhenwu_fusion import POJUN,FIELD,SECOND
        self.cast_field(POJUN,self.b,812)
        self.field_steps(4)
        field=self.b.call(lambda:copy.deepcopy(self.b.e.state['career_semantics']['0']['statuses'][FIELD]))
        raw=skill_request(18109501,813,0,actor=self.b.role['actor_id'])
        self.record(self.b,self.b.dispatch(raw))
        self.assertEqual(self.b.call(lambda:self.b.e.last_result.get('reason')),'original_daquying_SkillOut_blocked')
        statuses=self.b.call(lambda:self.b.e.state['career_semantics']['0']['statuses'])
        self.assertEqual(statuses[FIELD],field)
        self.assertNotIn(SECOND,statuses)
        self.field_steps(19)
        statuses=self.b.call(lambda:self.b.e.state['career_semantics']['0']['statuses'])
        self.assertNotIn(FIELD,statuses)
        self.assertEqual(statuses[SECOND]['cast_key'],field['cast_key'])
        receipts=self.receipts(self.a,POJUN,812)
        self.assertEqual(len([r for r in receipts if not r.endswith(':end')]),4)
        self.assertEqual(len([r for r in receipts if r.endswith(':end')]),1)

    def test_lethal_pulse_awards_only_npc_owner_and_does_not_move_corpse(self):
        from native_zhenwu_fusion import QISHA
        before,_=self.cast_field(QISHA,self.b,814);actor=before['actor']
        def low_hp():
            r=self.a.c.dungeon;draft=copy.deepcopy(r.store.state)
            draft.travel['instance']['hp'][str(actor)]=[1,r.boss['hp'][1]]
            r._commit(draft);r.boss['hp']=(1,r.boss['hp'][1])
        self.a.call(low_hp)
        self.field_steps(25)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'][0],0)
        self.assertEqual(len(self.receipts(self.a,QISHA,814)),1)
        self.assertFalse(self.moves(self.b,actor))
        journal=self.a.call(lambda:self.a.store.state.travel['dungeons'])
        self.assertEqual(journal['records']['10906']['kills']['1'],1)
        self.assertNotIn('dungeons',self.b.call(lambda:self.b.store.state.travel))
        self.assertFalse(self.b.call(lambda:self.b.c.shared_npc.blocked))


class SharedLiyuanTests(ThreatProtocol,LongshouPartyCase):
    steady_boss=SharedDriverTests.steady_boss
    steps=SharedDaquyingTests.field_steps

    def cast_liyuan(self,flow,*,distance=100,immune=False):
        from math import pi
        self.enter_pair();actor=self.steady_boss()
        self.a.call(lambda:setattr(self.a.c.dungeon,'retry_height',float('inf')))
        if immune:self.a.call(lambda:self.a.c.dungeon.boss.update(control_immune=True))
        x,y,_,layer=self.a.dungeon_state()['boss']['physical']
        self.record(self.b,self.b.at(x,y-distance,layer))
        if immune:self.flush(3)
        self.record(self.b,self.b.dispatch(skill_request(18106001,flow,0,actor=self.b.role['actor_id'],direction=pi/2)))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),self.b.events[-8:])
        return actor

    def defenses(self,actor):
        from native_longshou_party_combat import entry_target
        def values(owner):
            runtime=owner.c.dungeon
            stats=runtime._npc(entry_target(runtime,actor).before).stats
            return stats.external_defense,stats.internal_defense
        return [owner.call(lambda:values(owner))for owner in (self.a,self.b)]

    def launches(self,actor):
        return [[p for p in self.sent[owner.role['actor_id']]if op(p)==0x161 and int.from_bytes(p[12:20],'big')==actor
            and int.from_bytes(p[24:28],'big')==1004]for owner in (self.a,self.b)]

    def test_cast_and_expiry_install_shared_control_and_enable_teammate_wuji(self):
        from math import pi
        actor=self.cast_liyuan(821)
        area=self.b.call(lambda:copy.deepcopy(self.b.e.state['career_semantics']['0']['statuses']['liyuan_area']))
        self.steps(4)
        npc=self.a.dungeon_state()['boss']
        self.assertEqual(npc['career_control_until'],area['until'])
        self.assertEqual(npc['next_attack'],float('inf'))
        self.assertEqual(self.launches(actor),[[],[]])
        self.assertEqual(self.defenses(actor),[(728.,800.)]*2)
        self.steps(18)
        after=self.a.dungeon_state()['boss']
        self.assertEqual(after['career_control_until'],after['career_airborne_until'])
        self.assertGreater(after['career_airborne_until'],self.now)
        a,b=self.launches(actor)
        self.assertEqual(len(a),1);self.assertEqual(a,b)
        self.assertEqual(self.defenses(actor),[(728.,800.)]*2)
        raw=skill_request(18114001,822,actor,actor=self.a.role['actor_id'],direction=pi)
        self.record(self.a,self.a.dispatch(raw))
        self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']),self.a.events[-10:])
        self.steps(4)
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],after['hp'][0])

    def test_late_expiry_write_retry_does_not_publish_launch_before_store(self):
        actor=self.cast_liyuan(823)
        self.steps(17)
        before=self.a.dungeon_state()['boss']['career_control_until']
        for _ in range(12):
            self.advance(.2)
            job=self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active)
            if job and job['status']=='prepared'and job['event'].startswith('tick:liyuan:')and job['event'].endswith(':end'):
                break
        else:self.fail('离渊到期的共享浮空未进入首领写入')
        with patch.object(self.a.store,'_commit',side_effect=OSError('离渊首领写入失败')):
            self.record(self.a,self.a.pump())
        self.assertEqual(self.a.dungeon_state()['boss']['career_control_until'],before)
        self.assertEqual(self.launches(actor),[[],[]])
        self.flush(6)
        a,b=self.launches(actor)
        self.assertEqual(len(a),1);self.assertEqual(a,b)
        self.assertGreater(self.a.dungeon_state()['boss']['career_control_until'],before)

    def test_immunity_prevents_both_liyuan_control_and_its_longzhu(self):
        actor=self.cast_liyuan(824,immune=True)
        self.steps(23)
        npc=self.a.dungeon_state()['boss']
        self.assertNotIn('career_control_until',npc)
        self.assertNotIn('career_longzhu_until',npc)
        self.assertEqual(self.launches(actor),[[],[]])

    def test_outside_liyuan_impact_range_has_no_control_or_longzhu(self):
        actor=self.cast_liyuan(825,distance=401)
        self.steps(23)
        npc=self.a.dungeon_state()['boss']
        self.assertNotIn('career_control_until',npc)
        self.assertNotIn('career_longzhu_until',npc)
        self.assertEqual(self.launches(actor),[[],[]])

    def test_teammate_in_array_keeps_hp_and_dingli_on_actual_shared_npc_hit(self):
        from math import pi
        self.enter_pair();self.steady_boss()
        self.a.call(lambda:setattr(self.a.c.dungeon,'retry_height',float('inf')))
        x,y,_,layer=self.a.dungeon_state()['boss']['physical']
        self.record(self.a,self.a.at(x+401,y,layer))
        self.record(self.b,self.b.at(x+200,y,layer));self.flush(3)
        self.record(self.a,self.a.dispatch(skill_request(18106001,829,0,actor=self.a.role['actor_id'],direction=pi/2)))
        self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']))
        self.steps(3)
        hp=self.b.call(lambda:self.b.store.state.powers[0]);dp=self.b.call(lambda:self.b.effect.powers[3])
        self.a.call(lambda:self.a.c.dungeon.boss.update(aggro=True,next_attack=self.now))
        self.steps(10)
        incoming=[v for k,v in self.b.events if k=='shared_xiejin_incoming_committed']
        self.assertTrue(incoming)
        self.assertTrue(all(v['damage']==0 for v in incoming))
        self.assertEqual(self.b.call(lambda:self.b.store.state.powers[0]),hp)
        self.assertEqual(self.b.call(lambda:self.b.effect.powers[3]),dp)
        self.steps(36)
        self.assertLess(self.b.call(lambda:self.b.store.state.powers[0][0]),hp[0])

    def lower_liyuan_mana(self):
        def low_mana():
            r=self.b.c.dungeon;draft=copy.deepcopy(r.store.state)
            maximum=draft.powers[1][1]
            draft.powers[1]=(maximum//2,maximum)
            r._commit(draft);self.b.effect.powers[1]=draft.powers[1]
            return maximum//2
        return self.b.call(low_mana)

    def test_liyuan_inner_breath_restores_once_inside_stops_after_leaving(self):
        self.cast_liyuan(830)
        before=self.lower_liyuan_mana()
        self.steps(7)
        mana_ticks=lambda:[v['changes'][1][0]for k,v in self.b.events if k=='career_description_tick_committed'and 1 in v['changes']]
        self.assertEqual(mana_ticks(),[before+10])
        x,y,_,layer=self.b.call(lambda:self.b.e.state['career_semantics']['0']['statuses']['liyuan_area']['position'])
        self.record(self.b,self.b.at(x+401,y,layer))
        self.steps(16)
        self.assertEqual(mana_ticks(),[before+10])

    def test_liyuan_inner_breath_is_due_each_cast_second_after_a_late_poll(self):
        self.cast_liyuan(834)
        self.steps(4)
        self.lower_liyuan_mana()
        area = self.b.call(lambda: copy.deepcopy(self.b.e.state['career_semantics']['0']['statuses']['liyuan_area']))
        observations = [area['next_tick'] + offset for offset in (.55, 1.10, 2.10)]
        for at in observations:
            self.now = at
            for owner in (self.a, self.b):
                owner.call(owner.sample)
            self.flush(6)
        self.advance(area['until'] - self.now + .03)
        self.flush(4)
        mana_ticks = [v['at'] for k, v in self.b.events
                      if k == 'career_description_tick_committed' and 1 in v['changes']]
        self.assertEqual(mana_ticks, observations)

    def test_guixuan_and_daofa_refresh_shared_liyuan_defense_once(self):
        from math import pi
        from native_dungeon_damage import quote_attack
        actor=self.cast_liyuan(826)
        self.steps(23)
        old=self.a.dungeon_state()['boss']['career_longzhu_until']
        defenses=[]
        def observe(skill,caster,target,**kwargs):
            if caster.actor_id==self.a.role['actor_id'] and target.actor_id==actor:
                defenses.append((target.stats.external_defense,target.stats.internal_defense))
            return quote_attack(skill,caster,target,**kwargs)
        with patch('native_dungeon_damage.quote_attack',side_effect=observe):
            self.record(self.a,self.a.dispatch(skill_request(18101001,827,actor,actor=self.a.role['actor_id'],direction=pi)))
            self.steps(5)
        self.assertTrue(defenses)
        self.assertEqual(set(defenses),{(728.,800.)})
        first=self.a.dungeon_state()['boss']['career_longzhu_until']
        self.assertGreater(first,old)
        x,y,_,layer=self.a.dungeon_state()['boss']['physical']
        self.record(self.b,self.b.at(x,y-150,layer))
        self.record(self.b,self.b.dispatch(skill_request(18112101,828,actor,actor=self.b.role['actor_id'],direction=pi/2)))
        self.steps(24)
        final=self.a.dungeon_state()['boss']['career_longzhu_until']
        self.assertGreater(final,first)
        self.assertEqual(self.defenses(actor),[(728.,800.)]*2)
        self.advance(final-self.now+.05);self.flush(5)
        self.assertEqual(self.defenses(actor),[(800.,800.)]*2)


class SharedShouzhongTests(ThreatProtocol,LongshouPartyCase):
    steady_boss=SharedDriverTests.steady_boss
    steps=SharedDaquyingTests.field_steps

    def cast_array(self,source,flow,*,distance=100):
        from math import pi
        self.enter_pair();self.steady_boss()
        self.select_knack(18109601,owner=source)
        self.a.call(lambda:setattr(self.a.c.dungeon,'retry_height',float('inf')))
        boss=self.a.dungeon_state()['boss']
        x,y,_,layer=boss['physical']
        self.record(source,source.at(x,y-distance,layer))
        def drain():
            for pool,value in ((3,20),(9,0),(10,0)):
                source.effect.powers[pool]=(value,source.effect.powers[pool][1])
        source.call(drain)
        raw=skill_request(18109501,flow,0,actor=source.role['actor_id'],direction=pi/2)
        self.record(source,source.dispatch(raw))
        self.assertTrue(source.call(lambda:source.e.last_result['accepted']),source.events[-8:])
        return boss,raw

    def array(self,source):
        return source.call(lambda:copy.deepcopy(source.e.state['career_semantics']['0']['statuses'].get('shouzhong_array')))

    def pulses(self,owner,flow):
        prefix='shared:tick:shouzhong:18109501:'
        return [r for r in owner.dungeon_state()['context']['casts']if r.startswith(prefix)and f':{flow}:' in r]

    def pulse_packets(self,owner):
        from native_zhenwu_array_damage import PULSE_SKILL
        return [packet for packet in self.sent[owner.e.actor] if op(packet)==0x15f
                and struct.unpack_from('>I',packet,12)[0]==PULSE_SKILL]

    def test_paid_array_shangshan_installs_shared_suppression_against_current_attack_clock(self):
        self.enter_pair();actor=self.steady_boss()
        caster=self.b;leader=self.a
        boss=leader.dungeon_state()['boss']
        self.record(caster,caster.dispatch(skill_request(18109501,875,0,actor=caster.e.actor)))
        self.assertTrue(caster.call(lambda:caster.e.last_result['accepted']))
        self.advance(caster.call(lambda:caster.c.fashion_summons.cooldowns[(caster.e.actor,0)])-self.now)
        # Use the existing self-suppression fixture to exercise the original shared cast.
        caster.call(lambda:caster.e.state['status'].update(control_actor=caster.e.actor,control_until=self.now+2))
        self.assertTrue(caster.call(lambda:caster.e.controlled(caster.e.actor)))
        raw=skill_request(18110001,876,0,actor=caster.e.actor)
        self.record(caster,caster.dispatch(raw))
        self.assertTrue(caster.call(lambda:caster.e.last_result['accepted']))
        self.assertFalse(caster.call(lambda:caster.e.controlled(caster.e.actor)))
        self.assertNotIn('shangshan_pursuit',caster.call(lambda:caster.e.state['career_semantics']['0']['statuses']))
        # The leader can advance its scheduler between dispatch and shared commit.
        leader.call(lambda:leader.c.dungeon.boss.update(next_attack=self.now+.1))
        with patch.object(leader.store,'_commit',side_effect=OSError('shared Shouzhong counter write failed')):
            self.record(leader,leader.pump())
        self.assertNotIn('career_control_until',leader.dungeon_state()['boss'])
        self.flush(5)
        after=leader.dungeon_state()['boss']
        self.assertEqual(after['career_control_until'],self.now+2)
        self.assertEqual(after['next_attack'],after['career_control_until'])
        self.assertEqual(after['hp'],boss['hp'])
        self.assertEqual(after['dingli'],boss['dingli'])
        self.assertNotIn('career_longzhu_until',after)
        receipt='shared:cast:18110001:876:2'
        self.assertEqual(leader.dungeon_state()['context']['casts'].count(receipt),1)
        self.record(caster,caster.dispatch(raw))
        self.flush(3)
        self.assertEqual(leader.dungeon_state()['boss']['career_control_until'],after['career_control_until'])
        self.assertEqual(leader.dungeon_state()['context']['casts'].count(receipt),1)

    def test_member_array_hits_npc_at_800_each_charging_second_without_dingli(self):
        from native_dungeon_packets import _cast_layout
        _,raw=self.cast_array(self.b,831,distance=800);array=self.array(self.b)
        def raise_boss():
            r=self.a.c.dungeon
            x,y,_,layer=r.boss['physical']
            z=array['position'][2]+300
            r.boss.update(physical=(x,y,z,layer),wire=(x,y,z/2,layer),step=None)
            r.shared_npc.broadcast([])
        self.a.call(raise_boss)
        before=self.a.dungeon_state()['boss']
        player_hp=[o.dungeon_state()['powers'][0]for o in (self.a,self.b)]
        self.steps(52)
        after=self.a.dungeon_state()['boss']
        self.assertLess(after['hp'][0],before['hp'][0])
        self.assertEqual(after['dingli'],before['dingli'])
        self.assertEqual(self.b.dungeon_state()['powers'][3][0],20)
        self.assertEqual([float(r.rsplit(':',1)[1])for r in self.pulses(self.a,831)],
            [array['next_tick']+i for i in range(9)])
        self.assertEqual(self.pulses(self.b,831),[])
        packets=self.pulse_packets(self.b);self.assertEqual(len(packets),9)
        hp=before['hp'][0]
        for packet in packets:
            targets,count_at,_,tags=_cast_layout(packet)
            self.assertEqual((targets,tags),([before['actor']],[37]))
            self.assertEqual(struct.unpack_from('>HH',packet,count_at-4),(831,0x101))
            damage,current=struct.unpack_from('>i9xi',packet,count_at+5)
            self.assertGreater(damage,0);self.assertEqual(hp-damage,current);hp=current
        self.assertEqual(hp,after['hp'][0])
        self.assertEqual([o.dungeon_state()['powers'][0]for o in (self.a,self.b)],player_hp)
        self.assertIsNone(self.array(self.b))
        self.assertTrue(self.b.call(lambda:all(self.b.effect.powers[i][0]==self.b.effect.powers[i][1]for i in (9,10))))
        self.record(self.b,self.b.dispatch(raw));self.steps(5)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],after['hp'])

    def test_member_mark_refresh_broadcasts_one_layer_and_leader_daosheng_uses_mark(self):
        from math import pi
        from native_zhenwu_array_damage import MARK_BUFF,MARK_FIELD,MARK_MS
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
        boss,_=self.cast_array(self.b,839)
        actor=boss['actor'];x,y,_,layer=boss['physical']
        self.record(self.a,self.a.at(x,y-100,layer))
        self.steps(17)
        self.assertGreaterEqual(len(self.pulses(self.a,839)),2)
        mark=self.a.dungeon_state()['boss'][MARK_FIELD]
        self.assertLessEqual(mark['until'],self.now+MARK_MS/1000)
        self.assertGreater(mark['until'],self.now+4)
        for viewer in (self.a,self.b):
            packets=self.sent[viewer.e.actor]
            add,=[p for p in packets if op(p)==0x161 and struct.unpack_from('>I',p,24)[0]==MARK_BUFF]
            updates=[p for p in packets if op(p)==0x168 and struct.unpack_from('>I',p,28)[0]==MARK_BUFF]
            self.assertEqual(len(updates),len(self.pulses(self.a,839))-1)
            self.assertEqual(struct.unpack_from('>QiIQIBIH',add,12),
                (actor,1,MARK_BUFF,self.b.e.actor,mark['serial'],0,MARK_MS,1))
            for update in updates:
                self.assertEqual(struct.unpack_from('>QiIIIH',update,12),
                    (actor,1,mark['serial'],MARK_BUFF,MARK_MS,1))

        self.record(self.b,self.b.dispatch(skill_request(18109901,840,0,actor=self.b.e.actor)))
        self.assertNotIn(18109601,self.a.e.profile.get('_knack_deco_groups',()))
        damage=[];dingli=[]
        for flow in (841,843):
            self.a.call(lambda:self.a.effect.powers.update({9:(0,100),10:(3,3)}))
            self.record(self.a,self.a.dispatch(arm_request(flow,actor,self.a.e.actor)))
            self.advance(1.1);self.flush(3)
            self.assertIn('chongying_armed',self.a.dungeon_state()['entry']['career_semantics']['0']['statuses'])
            self.a.call(lambda:self.a.c.dungeon.rng.seed(7))
            before=self.a.dungeon_state()['boss']
            self.record(self.a,self.a.dispatch(skill_request(18105001,flow+1,actor,actor=self.a.e.actor,direction=pi/2)))
            self.advance(.7);self.flush(4)
            after=self.a.dungeon_state()['boss']
            self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']))
            self.assertEqual(after[MARK_FIELD],mark)
            damage.append(before['hp'][0]-after['hp'][0])
            dingli.append(before['dingli'][0]-after['dingli'][0])
            if flow==841:self.advance(40);self.flush(3)
        self.assertGreater(damage[1],0)
        self.assertEqual(damage[0],damage[1]*3)
        self.assertEqual(*dingli)

    def test_leader_early_charge_stops_fixed_area_damage_and_can_be_claimed_later(self):
        from math import pi
        before,_=self.cast_array(self.a,832);x,y,_,layer=self.array(self.a)['position']
        self.record(self.a,self.a.at(x,y-700,layer))
        self.steps(15)
        hp=self.a.dungeon_state()['boss']['hp']
        self.assertLess(hp[0],before['hp'][0])
        self.assertEqual(len(self.pulses(self.a,832)),3)
        raw=skill_request(18109501,833,0,actor=self.a.role['actor_id'],direction=pi/2)
        self.record(self.a,self.a.dispatch(raw))
        self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']),self.a.events[-8:])
        self.steps(15)
        from native_dungeon_packets import _cast_layout
        frames=[p for p in self.sent[self.a.e.actor] if op(p)==0x15f]
        phases=[(struct.unpack_from('>I',p,12)[0],routine)for p in frames
                for flow,routine in (struct.unpack_from('>HH',p,_cast_layout(p)[1]-4),) if flow==833]
        self.assertEqual(phases,[(18109501,1),(18109901,0x101)])
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],hp)
        self.assertTrue(self.array(self.a)['visual_ready'])
        self.record(self.a,self.a.at(x,y,layer))
        self.steps(7)
        self.assertIsNone(self.array(self.a))
        self.assertTrue(self.a.call(lambda:all(self.a.effect.powers[i][0]==self.a.effect.powers[i][1]for i in (9,10))))

    def test_member_original_second_stops_the_paid_array(self):
        from native_dungeon_packets import _cast_layout
        self.cast_array(self.b,837)
        x,y,_,layer=self.array(self.b)['position']
        self.record(self.b,self.b.at(x,y-700,layer))
        self.steps(15)
        hp=self.a.dungeon_state()['boss']['hp']
        paid=self.array(self.b)['cast_key']
        raw=skill_request(18109901,838,0,actor=self.b.e.actor)
        self.record(self.b,self.b.dispatch(raw));self.steps(8)
        ready=self.array(self.b)
        self.assertEqual(ready['cast_key'],paid)
        self.assertTrue(ready['visual_ready'])
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],hp)
        frames=[p for p in self.sent[self.b.e.actor] if op(p)==0x15f and struct.unpack_from('>I',p,12)[0]==18109901]
        self.assertEqual([struct.unpack_from('>HH',p,_cast_layout(p)[1]-4)for p in frames],[(838,1),(838,0x101)])
        self.assertEqual(self.b.dispatch(raw),[])

    def test_npc_at_801_outside_array_takes_no_damage(self):
        before,_=self.cast_array(self.b,834,distance=801)
        self.steps(17)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],before['hp'])
        self.assertEqual(self.pulses(self.a,834),[])
        self.assertEqual(self.pulse_packets(self.b),[])
        self.assertGreater(self.array(self.b)['next_tick'],self.now)

    def wait_prepared_pulse(self):
        for _ in range(25):
            self.advance(.2)
            job=self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active)
            if job and job['status']=='prepared'and job['event'].startswith('tick:shouzhong:'):return
        self.fail('动愈守中未准备实际共享阵伤')

    def test_failed_write_retries_one_pulse_and_preserves_dingli(self):
        before,_=self.cast_array(self.b,835);self.wait_prepared_pulse()
        with patch.object(self.a.store,'_commit',side_effect=OSError('阵伤写入失败')):
            self.record(self.a,self.a.pump())
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],before['hp'])
        self.assertEqual(self.pulses(self.a,835),[])
        self.assertEqual(self.pulse_packets(self.b),[])
        self.flush(6)
        after=self.a.dungeon_state()['boss']
        self.assertLess(after['hp'][0],before['hp'][0])
        self.assertEqual(after['dingli'],before['dingli'])
        self.assertEqual(len(self.pulses(self.a,835)),1)
        self.assertEqual(len(self.pulse_packets(self.b)),1)

    def test_prepared_pulse_cannot_commit_at_natural_ready_boundary(self):
        before,_=self.cast_array(self.b,836);ready=self.array(self.b)['ready_at']
        self.wait_prepared_pulse()
        self.now=ready
        for owner in (self.a,self.b):owner.call(owner.sample)
        self.flush(8)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],before['hp'])
        self.assertEqual(self.pulses(self.a,836),[])
        self.assertEqual(self.pulse_packets(self.b),[])
        self.assertIsNone(self.array(self.b))


class SharedDafaAreaTests(ThreatProtocol,LongshouPartyCase):
    steady_boss=SharedDriverTests.steady_boss
    steps=SharedDaquyingTests.field_steps

    def dafa_phases(self,offset,expected,*,selected,lateral=0):
        from math import pi
        self.enter_pair();actor=self.steady_boss()
        self.a.call(lambda:setattr(self.a.c.dungeon,'retry_height',float('inf')))
        x,y,_,layer=self.a.dungeon_state()['boss']['physical']
        self.record(self.b,self.b.at(x-lateral,y+offset,layer));self.flush(3)
        self.b.call(lambda:self.b.effect.powers.update({9:(0,self.b.effect.powers[9][1])}))
        total=0
        for flow,leaf,hit in zip((840,841,842),(18101101,18101301,18101401),expected):
            before=self.a.dungeon_state()['boss']
            raw=skill_request(18101001,flow,actor if selected else 0,actor=self.b.role['actor_id'],direction=pi/2)
            self.record(self.b,self.b.dispatch(raw))
            self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
            self.steps(4)
            after=self.a.dungeon_state()['boss']
            self.assertEqual(after['hp'][0]<before['hp'][0],hit)
            self.assertEqual(after.get('career_longzhu_until',0)>before.get('career_longzhu_until',0),hit)
            total+=int(hit)*10
            self.assertEqual(self.b.dungeon_state()['powers'][9][0],total)
            phases=[v for k,v in self.b.events if k=='career_entry_phase_committed'and v['flow']==flow]
            self.assertEqual([(v['skill'],v['reason'])for v in phases],[(leaf,None)])
        self.record(self.b,self.b.dispatch(raw));self.steps(4)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],after['hp'])
        self.assertEqual(self.b.dungeon_state()['powers'][9][0],total)

    def test_behind_200_only_final_original_circle_hits_selected_boss(self):
        self.dafa_phases(200,(False,False,True),selected=True)

    def test_packed_north_first_circle_keeps_its_eastern_arc(self):
        self.dafa_phases(38,(True,True,True),selected=False,lateral=264)

    def test_one_cm_outside_first_arc_only_later_stages_hit(self):
        self.dafa_phases(38,(False,True,True),selected=False,lateral=265)

    def test_all_three_front_circles_hit_unselected_boss(self):
        self.dafa_phases(-150,(True,True,True),selected=False)


class SharedChongyingHeguangTests(ThreatProtocol,LongshouPartyCase):
    steady_boss=SharedDriverTests.steady_boss
    steps=SharedDaquyingTests.field_steps
    launches=SharedLiyuanTests.launches

    def heguang(self,*,distance=150,armor=False,prepare_only=False,spell=18108001):
        from math import pi
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
        self.enter_pair();actor=self.steady_boss()
        self.a.call(lambda:setattr(self.a.c.dungeon,'retry_height',float('inf')))
        if armor:self.a.call(lambda:self.a.c.dungeon.boss.update(super_armor=True))
        x,y,_,layer=self.a.dungeon_state()['boss']['physical']
        self.record(self.b,self.b.at(x+distance,y,layer));self.flush(3)
        self.b.call(lambda:self.b.effect.powers.update({3:(20,110),9:(0,100),10:(3,3)}))
        self.record(self.b,self.b.dispatch(arm_request(851,actor,self.b.role['actor_id'])))
        self.steps(3)
        self.assertEqual(self.b.dungeon_state()['powers'][10],(3,3))
        before=self.a.dungeon_state()['boss']
        raw=skill_request(spell,852,actor,actor=self.b.role['actor_id'],direction=pi)
        if prepare_only:return before,raw
        self.record(self.b,self.b.dispatch(raw))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        self.assertEqual(self.b.dungeon_state()['powers'][10],(0,3))
        return before,raw

    def test_first_empowered_heguang_slows_shared_npc_once(self):
        before,_=self.heguang(spell=18111001);actor=before['actor']
        for _ in range(12):
            self.advance(.2)
            job=self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active)
            if (job and job['status']=='prepared'
                and any(op(packet)==0x161 and int.from_bytes(packet[24:28],'big')==180115
                        for packet in job['payload']['control_feedback'])):
                break
        else:self.fail('首道和光迟缓没有进入共享首领写入')
        with patch.object(self.a.store,'_commit',side_effect=OSError('首道写入失败')):
            self.record(self.a,self.a.pump())
        pending=self.a.dungeon_state()['boss']
        self.assertEqual(pending['hp'],before['hp'])
        self.assertNotIn('heguang_slow_until',pending)
        self.advance(.15);self.flush(4)
        npc=self.a.dungeon_state()['boss']
        self.assertLess(npc['hp'][0],before['hp'][0])
        until=npc['heguang_slow_until']
        self.assertGreater(until,self.now)
        for member in (self.a,self.b):
            slow,=(p for p in self.sent[member.role['actor_id']]
                   if op(p)==0x161 and int.from_bytes(p[12:20],'big')==actor
                   and int.from_bytes(p[24:28],'big')==180115)
            self.assertEqual(int.from_bytes(slow[41:45],'big'),2500)
        def steps_at_speed():
            r=self.a.c.dungeon;b=r.boss
            x,y,z,layer=b['physical'];destination=(x+1500,y,z,layer)
            with patch.object(r,'retry_height',0.),patch.object(r,'pending_height',None),patch.object(r,'_height') as take:
                r._walk(b,destination,self.a.e,r.clock())
                slowed=take.call_args.kwargs['speed']
                r._walk(b,destination,self.a.e,until+.01)
                restored=take.call_args.kwargs['speed']
            return slowed,restored
        slowed,restored=self.a.call(steps_at_speed)
        self.assertEqual(slowed,max(1,int(restored*.4)))
        self.steps(10)
        self.assertEqual(self.a.dungeon_state()['boss']['heguang_slow_until'],until)

    def test_heguang_checks_original_range_before_payment_and_accepts_boundary_retry(self):
        self.check_heguang_ranges(18108001)

    def test_native_heguang_checks_original_range_before_payment_and_accepts_boundary_retry(self):
        self.check_heguang_ranges(18111001)
        boss=self.a.dungeon_state()['boss'];actor=boss['actor']
        self.assertAlmostEqual(boss.get('shangshan_bound_until',0)-boss['career_airborne_until'],1.23)
        for packets in self.launches(actor):
            packet,=packets
            self.assertEqual(int.from_bytes(packet[41:45],'big'),1200)
        for member in (self.a,self.b):
            down,=(p for p in self.sent[member.role['actor_id']]
                   if op(p)==0x161 and int.from_bytes(p[12:20],'big')==actor
                   and int.from_bytes(p[24:28],'big')==1001)
            self.assertEqual(int.from_bytes(down[41:45],'big'),2430)

    def check_heguang_ranges(self,spell):
        before,raw=self.heguang(distance=2001,prepare_only=True,spell=spell)
        member=self.b;root=18108001
        source=member.dungeon_state()
        replies=member.dispatch(raw)
        self.record(member,replies)
        self.assertIn((0x17d,spell),[(int.from_bytes(p[4:8],'big'),int.from_bytes(p[12:16],'big'))
            for p in replies])
        self.assertEqual(member.call(lambda:member.e.last_result),
            dict(accepted=False,reason='target_out_of_range',spell=root,flow=852))
        rejected=member.dungeon_state()
        self.assertEqual((rejected['file'],rejected['powers'],rejected['entry']),
            (source['file'],source['powers'],source['entry']))
        self.assertIsNone(member.call(lambda:member.c.dungeon.cooldowns.get(member.c.dungeon._cd_key(root))))
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],before['hp'])
        x,y,_,layer=before['physical']
        self.record(member,member.at(x+2000,y,layer));self.flush(3)
        replies=member.dispatch(raw)
        self.record(member,replies)
        self.assertIn((0x15f,spell),[(int.from_bytes(p[4:8],'big'),int.from_bytes(p[12:16],'big'))
            for p in replies])
        self.assertTrue(member.call(lambda:member.e.last_result['accepted']))
        self.steps(1)
        self.assertEqual(member.dungeon_state()['powers'][9],(10,100))
        self.record(member,member.at(x+3000,y,layer));self.flush(3)
        self.steps(11)
        boss=self.a.dungeon_state()['boss']
        self.assertLess(boss['hp'][0],before['hp'][0])
        self.assertGreater(boss['career_airborne_until'],self.now)
        self.assertEqual(member.dungeon_state()['powers'][10],(0,3))
        self.assertEqual(member.dungeon_state()['powers'][9],(30,100))

    def wuji(self,actor):
        from math import pi
        raw=skill_request(18114001,853,actor,actor=self.a.role['actor_id'],direction=pi)
        self.record(self.a,self.a.dispatch(raw))
        return self.a.call(lambda:self.a.e.last_result)

    def test_three_waves_and_final_airborne_enable_actual_teammate_wuji(self):
        from native_longshou_party_combat import Service
        from native_player_combat_heguang import damage_fields
        before,raw=self.heguang(distance=900);actor=before['actor']
        quotes=[];stage=Service.stage
        def observe(owner,payload,proposed,finish,*,source_speed=None):
            stage(owner,payload,proposed,finish,source_speed=source_speed)
            if owner.pending['event'].startswith('phase:18108001:852:'):
                quotes.extend(q['damage_plan']for q in payload['quotes'])
        with patch.object(Service,'stage',observe):self.steps(12)
        after=self.a.dungeon_state()['boss']
        self.assertEqual(len(quotes),3)
        self.assertTrue(all(q['damage']>0 for q in quotes))
        self.assertEqual(before['hp'][0]-after['hp'][0],sum(q['damage']for q in quotes))
        self.assertEqual([q['hits'][0]['original_fields'] for q in quotes],
                         [damage_fields(ordinal) for ordinal in (1,2,3)])
        first,second,third=[q['dingli_damage']for q in quotes]
        self.assertEqual(second,first)
        self.assertGreater(third,2*first)
        self.assertEqual(self.b.dungeon_state()['powers'][3][0],35)
        self.assertEqual(self.b.dungeon_state()['powers'][9],(30,100))
        self.assertGreater(after['career_airborne_until'],self.now)
        a,b=self.launches(actor)
        self.assertEqual(len(a),1);self.assertEqual(a,b)
        self.assertTrue(self.wuji(actor)['accepted'])
        self.steps(4)
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],after['hp'][0])

    def test_armor_keeps_damage_but_unqualified_teammate_cannot_wuji(self):
        before,_=self.heguang(armor=True);actor=before['actor']
        self.steps(12)
        after=self.a.dungeon_state()['boss']
        self.assertLess(after['hp'][0],before['hp'][0])
        self.assertNotIn('career_airborne_until',after)
        self.assertEqual(self.launches(actor),[[],[]])
        self.assertFalse(self.wuji(actor)['accepted'])

    def test_expired_shared_airborne_no_longer_allows_wuji(self):
        before,_=self.heguang();actor=before['actor']
        self.steps(12)
        deadline=self.a.dungeon_state()['boss']['career_airborne_until']
        self.advance(deadline-self.now+.01);self.flush(4)
        self.assertFalse(self.wuji(actor)['accepted'])

    def test_failed_final_write_has_no_early_airborne_or_duplicate_on_retry(self):
        before,raw=self.heguang();actor=before['actor']
        for _ in range(25):
            self.advance(.2)
            job=self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active)
            if (job and job['status']=='prepared' and job['event'].startswith('phase:18108001:852:')
                and any(op(packet)==0x161 and int.from_bytes(packet[24:28],'big')==1004
                        for packet in job['payload']['control_feedback'])):
                break
        else:self.fail('冲盈和光末道未进入共享首领写入')
        before=self.a.dungeon_state()['boss']
        self.assertEqual(self.launches(actor),[[],[]])
        with patch.object(self.a.store,'_commit',side_effect=OSError('末道写入失败')):
            self.record(self.a,self.a.pump())
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],before['hp'])
        self.assertNotIn('career_airborne_until',self.a.dungeon_state()['boss'])
        self.assertEqual(self.launches(actor),[[],[]])
        self.flush(6)
        committed=self.a.dungeon_state()['boss']
        a,b=self.launches(actor)
        self.assertEqual(len(a),1);self.assertEqual(a,b)
        self.assertLess(committed['hp'][0],before['hp'][0])
        self.record(self.b,self.b.dispatch(raw));self.steps(4)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],committed['hp'])
        self.assertEqual(self.launches(actor),[a,b])


class SharedWeimingTargetTests(ThreatProtocol,LongshouPartyCase):
    steady_boss=SharedDriverTests.steady_boss

    def test_walk_position_is_shared_by_admission_motion_and_quotes_across_recast(self):
        from math import pi
        from native_career_sequence import allows_recast
        self.enter_pair();actor=self.steady_boss();root=18103001
        x,y,z,layer=self.a.dungeon_state()['boss']['physical']
        self.record(self.b,self.b.at(x,y,layer));self.flush(4)

        def walk(start,end):
            def publish():
                r=self.a.c.dungeon;b=r.boss
                a=(x+start,y,z,layer);d=(x+end,y,z,layer)
                b.update(physical=a,wire=(x+start,y,500,layer),step=dict(start=a,end=d,
                    wire_end=(x+end,y,500,layer),begin=self.now,end_at=self.now+2))
                r.shared_npc.broadcast([])
            self.a.call(publish)
            self.now+=.8
            self.b.call(self.b.sample)

        def cast(flow):
            raw=skill_request(root,flow,actor,actor=self.b.role['actor_id'],direction=0.)
            self.record(self.b,self.b.dispatch(raw))
            return self.b.call(lambda:self.b.e.last_result)

        def phase(flow,leaf):
            hp=self.a.dungeon_state()['boss']['hp'][0]
            for _ in range(12):
                self.advance(.2);self.flush(3)
                hits=[v for k,v in self.b.events if k=='career_entry_phase_committed'and v['flow']==flow]
                if hits and self.b.call(lambda:allows_recast(self.b.e,self.b.e.scope,root)):break
            self.assertEqual([(v['skill'],v['reason'])for v in hits],[(leaf,None)])
            self.assertLess(self.a.dungeon_state()['boss']['hp'][0],hp)
            motions=[v for k,v in self.b.events if k=='career_description_phase_committed'and v['flow']==flow]
            self.assertTrue(any(v['motion_issued']for v in motions))

        walk(200,400);before=self.b.dungeon_state()
        self.assertEqual(cast(874)['reason'],'target_out_of_range')
        self.assertEqual(self.b.dungeon_state()['file'],before['file'])
        walk(300,100);self.assertTrue(cast(874)['accepted']);phase(874,18103101)
        deadline=self.b.call(lambda:self.b.c.dungeon.cooldowns[self.b.c.dungeon._cd_key(root)])
        walk(300,100);self.assertTrue(cast(875)['accepted']);phase(875,18103201)
        self.assertEqual(self.b.call(lambda:self.b.c.dungeon.cooldowns[self.b.c.dungeon._cd_key(root)]),deadline)

    def test_requires_selected_target_and_checks_reach_before_spending_empowerment(self):
        self.check_paid_weiming(18103001)

    def test_original_weiming_shares_paid_range_and_does_not_recharge(self):
        self.check_paid_weiming(18104001)

    def test_original_weiming_keeps_native_phase_after_shared_air_proof(self):
        from math import pi
        from native_air_fact import POLICY
        from native_player_combat_weiming import ORIGINAL_ROOT,WIRE_STAGES
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request

        self.enter_pair();target=self.steady_boss();owner=self.b;actor=owner.e.actor
        owner.call(lambda:owner.effect.powers.update({10:(3,3)}))
        self.record(owner,owner.dispatch(arm_request(878,target,actor)))
        self.advance(1.1);self.flush(4)
        before=owner.dungeon_state();hp=self.a.dungeon_state()['boss']['hp']
        self.assertIn('181091',before['entry']['buffs'][str(actor)])

        def sample_air():
            owner.sequence+=1
            c=owner.c
            sample=dict(kind='npc_player_sample',scene=c.npcs.scene,actor=str(actor),map_id=c.npcs.map_id,
                        position=[owner.x,owner.y,owner.wire_z+50,owner.layer],
                        physical_position=[owner.x,owner.y,owner.physical_z+100],
                        z_factor=2,placement_sequence=owner.sequence,
                        native_air=dict(policy=POLICY,known=True,value=True,flags=0x40000,forced=0,extra=0))
            self.assertTrue(owner.terrain.receive(sample))

        flow=879;raw=skill_request(ORIGINAL_ROOT,flow,target,actor=actor,direction=pi)
        with patch.object(owner,'sample',sample_air):
            owner.call(owner.sample)
            self.assertEqual(owner.dispatch(raw),[])
            self.assertEqual(owner.dispatch(raw),[])
            waiting=owner.dungeon_state()
            for key in ('file','powers','entry'):
                self.assertEqual(waiting[key],before[key],key)
            self.assertEqual(self.a.dungeon_state()['boss']['hp'],hp)
            for _ in range(14):
                self.advance(.11);self.flush(3)
                if self.a.dungeon_state()['boss']['hp'][0]<hp[0]:break
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],hp[0])
        self.assertEqual(owner.dungeon_state()['powers'][10],(0,3))
        casts=[int.from_bytes(p[12:16],'big') for p in self.sent[actor] if op(p)==0x15f]
        self.assertEqual(casts.count(ORIGINAL_ROOT),1)
        self.assertEqual(casts.count(WIRE_STAGES[0]),1)

    def test_original_weiming_terminal_shadow_controls_solo_npc(self):
        from math import pi
        from native_changsheng_five_source import _rows
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
        owner=self.a;actor=owner.role['actor_id'];self.enter(owner);self.flush(4)
        def prepare():
            r=owner.c.dungeon;self.assertIsNone(r.shared_npc)
            boss=r.boss;target=boss['actor'];hp=(2_000_000,2_000_000)
            boss['row']=copy.deepcopy(boss['row'])
            boss['row']['original_definition']['attributes'].update(nMAX_HP=str(hp[0]),nMAX_DINGLI='100000')
            draft=copy.deepcopy(r.store.state);draft.travel['instance']['hp'][str(target)]=list(hp)
            r._commit(draft)
            boss.update(hp=hp,dingli=(100000,100000),next_move=float('inf'),next_attack=float('inf'))
            owner.effect.powers.update({10:(3,3)})
            return target,boss['physical']
        target,(x,y,_,layer)=owner.call(prepare)
        self.record(owner,owner.at(x+150,y,layer));self.flush(3)
        self.record(owner,owner.dispatch(arm_request(899,target,actor)))
        self.advance(1.1);self.flush(4)
        for flow in range(900,905):
            raw=skill_request(18104001,flow,target,actor=actor,direction=pi)
            self.record(owner,owner.dispatch(raw))
            self.assertTrue(owner.call(lambda:owner.e.last_result['accepted']),owner.events[-8:])
            for _ in range(8):
                self.advance(.15);self.flush(4)
                hits=[v for k,v in owner.events if k=='career_entry_phase_committed' and v['flow']==flow]
                if hits:break
            self.assertEqual([v['reason'] for v in hits],[None])
            if flow<904:
                eligible=owner.call(lambda:max(_rows(owner.e)[18103001].eligible_at,(owner.e.pending or {}).get('next_at',0)))
                self.advance(max(0,eligible+.01-self.now));self.flush(4)
        before=owner.dungeon_state()['boss']
        self.assertFalse({'1051','1005','1006'}.intersection(before.get('weiming_shadow_control',{})))
        control=owner.call(lambda:copy.deepcopy(owner.e.state['status']['career_controls'][str(target)]))
        self.assertEqual(control['control'],'knockup')
        self.advance(1.2);self.flush(5)
        after=owner.dungeon_state()['boss'];self.assertLess(after['hp'][0],before['hp'][0])
        self.assertEqual(set(after['weiming_shadow_control']),{'1051','1005','1006'})
        self.assertLess(control['until'],self.now)
        self.assertEqual(after['shangshan_bound_until'],before['shangshan_bound_until'])
        self.assertGreater(after['shangshan_bound_until'],self.now)
        markers=[p for p in self.sent[actor] if op(p)==0x161 and int.from_bytes(p[12:20],'big')==target
                 and int.from_bytes(p[24:28],'big') in (1051,1005,1006)]
        self.assertEqual([(int.from_bytes(p[24:28],'big'),int.from_bytes(p[41:45],'big')) for p in markers],
                         [(1051,813),(1005,2500),(1006,1069)])
        self.assertEqual(owner.dungeon_state()['powers'][10],(0,3))

    def test_plain_weiming_fifth_body_uses_decorated_float_and_down(self):
        from math import pi
        from native_changsheng_five_source import _rows
        from native_zhenwu_visual_resources import npc_shangshan_skill_out
        self.enter_pair();target=self.steady_boss();owner=self.b;actor=owner.role['actor_id']
        root=18103001
        for index,flow in enumerate(range(890,895)):
            self.assertNotIn('career_airborne_until',self.a.dungeon_state()['boss'])
            raw=skill_request(root,flow,target,actor=actor,direction=pi)
            self.record(owner,owner.dispatch(raw))
            self.assertTrue(owner.call(lambda:owner.e.last_result['accepted']))
            for _ in range(8):
                self.advance(.15);self.flush(4)
                hits=[v for k,v in owner.events if k=='career_entry_phase_committed' and v['flow']==flow]
                if hits:break
            self.assertEqual([(v['skill'],v['reason']) for v in hits],[(18103101+100*index,None)])
            if index<4:
                eligible=owner.call(lambda:max(_rows(owner.e)[root].eligible_at,(owner.e.pending or {}).get('next_at',0)))
                self.advance(max(0,eligible+.01-self.now));self.flush(4)
        a,b=SharedLiyuanTests.launches(self,target)
        self.assertEqual(a,b)
        self.assertEqual([int.from_bytes(p[41:45],'big') for p in a],[1100])
        down_packets=[p for p in self.sent[actor] if op(p)==0x161 and int.from_bytes(p[12:20],'big')==target
                      and int.from_bytes(p[24:28],'big')==1001]
        self.assertEqual([int.from_bytes(p[41:45],'big') for p in down_packets],[2400])
        boss=self.a.dungeon_state()['boss']
        self.assertGreater(boss['career_airborne_until'],self.now)
        self.assertAlmostEqual(boss['shangshan_bound_until']-boss['career_airborne_until'],1.3)
        ordinary=dict(id=1,fixed_categories=(0,0,0,0))
        self.assertEqual(npc_shangshan_skill_out(boss,ordinary,boss['career_airborne_until']+.01),
                         ('All',boss['shangshan_bound_until']))

    def test_original_weiming_coattacks_own_target_and_survives_next_input(self):
        self.check_original_weiming_coattacks(armor=False)

    def test_original_weiming_armor_resists_final_body_launch_but_keeps_damage(self):
        self.check_original_weiming_coattacks(armor=True)

    def test_original_weiming_control_immunity_keeps_self_hit_lease(self):
        self.check_original_weiming_coattacks(armor=True,armor_field='control_immune')

    def test_original_weiming_third_shadow_allows_actual_teammate_wuji(self):
        self.check_original_weiming_coattacks(armor=False,third_followup=True)

    def check_original_weiming_coattacks(self,*,armor,third_followup=False,armor_field='super_armor'):
        from math import pi
        from native_longshou_party_combat import Service
        from native_dungeon_packets import _cast_layout
        from native_zhenwu_visual_resources import npc_shangshan_move_until,npc_shangshan_skill_out
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
        self.enter_pair();target=self.steady_boss();owner=self.b;actor=owner.role['actor_id']
        if armor:
            def set_armor():
                self.a.c.dungeon.boss[armor_field]=True
                self.a.c.shared_npc.publish()
            self.a.call(set_armor)
        owner.call(lambda:owner.effect.powers.update({10:(3,3)}))
        self.record(owner,owner.dispatch(arm_request(879,target,actor)))
        self.advance(1.1);self.flush(4)
        seen=[];quotes=[];hit_leases=[]
        lease_key=f'{actor}:18103001:longzhu.hit_rate'
        def hit_lease():
            return owner.call(lambda:copy.deepcopy(owner.e.state['status']['career_effect_leases'][lease_key]))
        stage=Service.stage
        def track(service,payload,proposed,finish,**kwargs):
            def committed(*args,**values):
                result=finish(*args,**values)
                if service.member.runtime is owner.c.dungeon:
                    for quote in payload['quotes']:
                        plan=quote['damage_plan']
                        if 'weiming_coattack' in plan:
                            hit_leases.append((plan['original_numeric_leaf'],plan['quoted_at'],
                                copy.deepcopy(owner.e.state['status']['career_effect_leases'][lease_key])))
                return result
            stage(service,payload,proposed,committed,**kwargs)
            if service.member.runtime is owner.c.dungeon:
                for quote in payload['quotes']:
                    plan=quote['damage_plan']
                    quotes.append(plan)
                    if 'weiming_coattack' in plan:seen.append((self.now,plan))
        def ready():
            def current():
                source=__import__('native_changsheng_five_source')._rows(owner.e)[18103001]
                return max(source.eligible_at,(owner.e.pending or {}).get('next_at',0))
            return owner.call(current)
        def send(flow):
            raw=skill_request(18104001,flow,target,actor=actor,direction=pi)
            replies=owner.dispatch(raw);self.record(owner,replies)
            self.assertIn(18104001,[int.from_bytes(p[12:16],'big') for p in replies if op(p)==0x15f],owner.events[-7:])
            self.assertEqual(owner.dispatch(raw),[])
            self.advance(.1);self.flush(5)
        def defender_packets(client):
            return [p for p in self.sent[client.role['actor_id']]
                    if op(p)==0x161 and int.from_bytes(p[12:20],'big')==target
                    and int.from_bytes(p[24:28],'big') in (1051,1005,1006)]

        initial=self.a.dungeon_state()['boss']['hp'][0]
        with patch.object(Service,'stage',track):
            send(880)
            due=owner.call(lambda:next(iter(owner.e.state['status']['zhenwu_weiming_coattacks'].values())))
            self.advance(max(0,ready()+.01-self.now));self.flush(3)
            self.assertLess(self.now,due)
            self.assertEqual(seen,[])
            send(881)
            hp=self.a.dungeon_state()['boss']['hp']
            lease_before=hit_lease()
            original_commit=self.a.store._commit
            failed=[]
            def fail_shadow(draft):
                if any(k.startswith('shared:tick:weiming-coattack:') for k in draft.travel['instance']['casts']):
                    failed.append(1)
                    raise OSError('coattack target Store temporarily unavailable')
                return original_commit(draft)
            with patch.object(self.a.store,'_commit',side_effect=fail_shadow):
                self.advance(max(0,due+.02-self.now));self.flush(4)
                self.assertTrue(failed)
                self.assertEqual(self.a.dungeon_state()['boss']['hp'],hp)
                self.assertEqual(hit_lease(),lease_before)
                self.assertTrue(owner.call(lambda:owner.e.state['status']['zhenwu_weiming_coattacks']))
                self.assertFalse(any(op(p)==0x15f and int.from_bytes(p[12:16],'big')==18114101
                                     for p in self.sent[actor]))
            self.flush(6)
            self.assertEqual([p['original_numeric_leaf'] for _,p in seen],[18114201,18114101])
            self.advance(max(0,ready()+.01-self.now));self.flush(4)
            self.assertNotIn('career_airborne_until',self.a.dungeon_state()['boss'])
            failed.clear()
            def fail_third_shadow(draft):
                if any(k.startswith('shared:tick:weiming-coattack:') and k.endswith(':18114301')
                       for k in draft.travel['instance']['casts']):
                    failed.append(1)
                    raise OSError('微明第三段影击受方写盘失败')
                return original_commit(draft)
            with patch.object(self.a.store,'_commit',side_effect=fail_third_shadow):
                send(882)
                self.assertTrue(failed)
                self.assertNotIn('career_airborne_until',self.a.dungeon_state()['boss'])
                self.assertEqual(SharedLiyuanTests.launches(self,target),[[],[]])
            hp_after_body=self.a.dungeon_state()['boss']['hp'][0]
            self.flush(6)
            at,third=seen[-1]
            self.assertEqual(third['original_numeric_leaf'],18114301)
            controlled=self.a.dungeon_state()['boss']
            self.assertEqual(hp_after_body-controlled['hp'][0],third['damage'])
            if armor:
                self.assertNotIn('career_airborne_until',controlled)
                self.assertNotIn('shangshan_bound_until',controlled)
            else:
                float_until=controlled.get('career_airborne_until',0)
                down_until=controlled['shangshan_bound_until']
                self.assertAlmostEqual(float_until-at,1.3)
                self.assertAlmostEqual(down_until-at,2.115)
                ordinary=dict(id=1,fixed_categories=(0,0,0,0))
                self.assertEqual(npc_shangshan_skill_out(controlled,ordinary,float_until+.01),('All',down_until))
                self.assertEqual(npc_shangshan_skill_out(controlled,ordinary,down_until),(None,0))
            if third_followup:
                self.assertTrue(SharedChongyingHeguangTests.wuji(self,target)['accepted'])
                self.advance(.4);self.flush(4)
                self.assertLess(self.a.dungeon_state()['boss']['hp'][0],controlled['hp'][0])
                self.assertNotIn(18114501,[plan['original_numeric_leaf'] for _,plan in seen])
                return
            for flow in (883,884):
                self.advance(max(0,ready()+.01-self.now));self.flush(4)
                send(flow)
            deadline=self.a.dungeon_state()['boss'].get('career_airborne_until',0)
            self.assertEqual(deadline>self.now,not armor)
            self.assertNotIn(18114501,[plan['original_numeric_leaf'] for _,plan in seen])
            self.assertEqual(defender_packets(owner),[])
            final_due=owner.call(lambda:next(at for key,at in owner.e.state['status']['zhenwu_weiming_coattacks'].items()
                                             if key.endswith(':18114501')))
            hp=self.a.dungeon_state()['boss']['hp']
            lease_before=hit_lease()
            self.assertLess(self.now,final_due)
            failed.clear()
            def fail_final(draft):
                if any(k.startswith('shared:tick:weiming-coattack:') and k.endswith(':18114501')
                       for k in draft.travel['instance']['casts']):
                    failed.append(1)
                    raise OSError('微明末段影击受方写盘失败')
                return original_commit(draft)
            with patch.object(self.a.store,'_commit',side_effect=fail_final):
                self.advance(max(0,final_due+.02-self.now));self.flush(4)
                self.assertTrue(failed)
                self.assertEqual(self.a.dungeon_state()['boss']['hp'],hp)
                self.assertEqual(hit_lease(),lease_before)
                controls=self.a.dungeon_state()['boss'].get('weiming_shadow_control',{})
                self.assertFalse({'1051','1005','1006'}.intersection(controls))
                self.assertEqual(defender_packets(owner),[])
            source_failed=[]
            def fail_final_source(draft):
                source_failed.append(1)
                raise OSError('微明末段影击源方写盘失败')
            with patch.object(owner.store,'_commit',side_effect=fail_final_source):
                self.flush(4)
                self.assertTrue(source_failed)
                self.assertLess(self.a.dungeon_state()['boss']['hp'][0],hp[0])
                self.assertEqual(hit_lease(),lease_before)
                self.assertEqual(len(hit_leases),4)
            committed_hp=self.a.dungeon_state()['boss']['hp']
            self.flush(6)
            self.assertEqual(self.a.dungeon_state()['boss']['hp'],committed_hp)
        self.assertEqual([p['original_numeric_leaf'] for _,p in seen],
                         [18114201,18114101,18114301,18114401,18114501])
        self.assertEqual([leaf for leaf,_,_ in hit_leases],
                         [18114201,18114101,18114301,18114401,18114501])
        for _,at,lease in hit_leases:
            self.assertAlmostEqual(lease['until'],at+2)
            self.assertEqual(lease['modifiers'],{'hit_rate_add':.09})
            self.assertEqual((lease['target'],lease['source']),(actor,18103001))
        final_lease=hit_lease()
        self.assertGreater(final_lease['until'],lease_before['until'])
        self.assertAlmostEqual(final_lease['until'],hit_leases[-1][1]+2)
        self.advance(.05);self.flush(4)
        self.assertEqual(hit_lease(),final_lease)
        self.assertEqual(len(hit_leases),5)
        self.assertTrue(all(p['target']==target and p['damage']>0 and not p['resources_consumed'] for _,p in seen))
        shadow=owner.call(lambda:owner.c.shadow.actor)
        self.assertEqual({p['damage_source_actor'] for _,p in seen},{shadow})
        self.assertEqual(self.a.dungeon_state()['boss']['hp'][0],initial-sum(p['damage'] for p in quotes))
        self.assertEqual(owner.dungeon_state()['powers'][10],(0,3))
        wire=[(int.from_bytes(p[12:16],'big'),p) for p in self.sent[actor] if op(p)==0x15f]
        children=[(skill,p) for skill,p in wire if 18114101<=skill<=18114501]
        self.assertEqual([skill for skill,_ in children],[18114201,18114101,18114301,18114401,18114501])
        for _,packet in children:
            targets,count_at,_,tags=_cast_layout(packet)
            self.assertEqual(targets,[target])
            self.assertEqual(tags,[36,57,37])
            self.assertEqual(packet[count_at+8:count_at+11],bytes((57,1,0)))
        a,b=SharedLiyuanTests.launches(self,target)
        self.assertEqual([int.from_bytes(p[41:45],'big') for p in a],[] if armor else [1300,1000])
        self.assertEqual(a,b)
        def downs(client):
            return [p for p in self.sent[client.role['actor_id']] if op(p)==0x161
                    and int.from_bytes(p[12:20],'big')==target and int.from_bytes(p[24:28],'big')==1001]
        self.assertEqual(downs(self.a),downs(self.b))
        self.assertEqual([int.from_bytes(p[41:45],'big') for p in downs(self.a)],[] if armor else [2115,2000])
        markers=defender_packets(self.a)
        self.assertEqual(markers,defender_packets(self.b))
        self.assertEqual([(int.from_bytes(p[24:28],'big'),int.from_bytes(p[41:45],'big')) for p in markers],
                         [] if armor else [(1051,813),(1005,2500),(1006,1069)])
        boss=self.a.dungeon_state()['boss']
        if armor:self.assertNotIn('weiming_shadow_control',boss)
        else:
            ends=boss['weiming_shadow_control']
            self.assertAlmostEqual(ends['1005']-ends['1051'],1.687)
            self.assertAlmostEqual(ends['1005']-ends['1006'],1.431)
            self.assertEqual(npc_shangshan_move_until(boss),ends['1005'])
            ordinary=dict(id=1,fixed_categories=(0,0,0,0))
            allowed=dict(id=1,fixed_categories=(9,0,0,0))
            self.assertEqual(npc_shangshan_skill_out(boss,ordinary,self.now),('All',ends['1005']))
            self.assertEqual(npc_shangshan_skill_out(boss,allowed,self.now),(None,0))
            self.assertEqual(npc_shangshan_skill_out(boss,ordinary,ends['1005']),(None,0))
            self.assertLessEqual(boss['career_airborne_until'],self.now)
            self.assertGreater(boss['shangshan_bound_until'],self.now)
        self.assertFalse(SharedChongyingHeguangTests.wuji(self,target)['accepted'])

    def check_paid_weiming(self,spell):
        from math import pi
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
        self.enter_pair();actor=self.steady_boss();root=18103001;flow=870
        self.a.call(lambda:setattr(self.a.c.dungeon,'retry_height',float('inf')))
        self.b.call(lambda:self.b.effect.powers.update({10:(3,3)}))
        self.record(self.b,self.b.dispatch(arm_request(869,actor,self.b.role['actor_id'])))
        self.advance(1.1);self.flush(3)
        self.assertIn('chongying_armed',self.b.dungeon_state()['entry']['career_semantics']['0']['statuses'])
        x,y,_,layer=self.a.dungeon_state()['boss']['physical']
        hp=self.a.dungeon_state()['boss']['hp']
        def attempt(distance,target):
            self.record(self.b,self.b.at(x+distance,y,layer));self.flush(3)
            before=self.b.dungeon_state()
            replies=self.b.dispatch(skill_request(spell,flow,target,actor=self.b.role['actor_id'],direction=pi))
            self.record(self.b,replies)
            result=self.b.call(lambda:self.b.e.last_result)
            opcode=0x15f if result['accepted'] else 0x17d
            self.assertIn((opcode,spell),[(int.from_bytes(p[4:8],'big'),int.from_bytes(p[12:16],'big'))
                for p in replies],result)
            return before,result
        for distance,target,reason in ((150,0,'target_required'),(251,actor,'target_out_of_range')):
            before,result=attempt(distance,target)
            self.assertEqual(result,dict(accepted=False,reason=reason,spell=root,flow=flow))
            after=self.b.dungeon_state()
            self.assertEqual((after['powers'],after['entry'],after['file']),
                             (before['powers'],before['entry'],before['file']))
            self.assertIsNone(self.b.call(lambda:self.b.c.dungeon.cooldowns.get(self.b.c.dungeon._cd_key(root))))
            self.assertEqual(self.a.dungeon_state()['boss']['hp'],hp)
        _,result=attempt(250,actor)
        self.assertTrue(result['accepted'])
        self.assertEqual(self.b.dungeon_state()['powers'][10],(0,3))
        self.advance(.45);self.flush(4)
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],hp[0])
        self.assertEqual([v['skill']for k,v in self.b.events if k=='career_entry_phase_committed'and v['flow']==flow],
                         [18103101])

        from native_career_sequence import allows_recast
        for _ in range(9):
            if self.b.call(lambda:allows_recast(self.b.e,self.b.e.scope,root)):break
            self.advance(.2);self.flush(2)
        self.assertTrue(self.b.call(lambda:allows_recast(self.b.e,self.b.e.scope,root)))
        start_hp=self.a.dungeon_state()['boss']['hp'][0]
        deadline=self.b.call(lambda:self.b.c.dungeon.cooldowns[self.b.c.dungeon._cd_key(root)])
        flow=871
        before,result=attempt(451,actor)
        self.assertEqual(result['reason'],'target_out_of_range')
        after=self.b.dungeon_state()
        self.assertEqual((after['powers'],after['entry'],after['file']),
                         (before['powers'],before['entry'],before['file']))
        self.assertEqual(self.a.dungeon_state()['boss']['hp'][0],start_hp)

        _,result=attempt(450,actor)
        self.assertTrue(result['accepted'],result)
        for _ in range(10):
            self.advance(.2);self.flush(3)
            hits=[v for k,v in self.b.events if k=='career_entry_phase_committed'and v['flow']==flow]
            if hits:break
        self.assertEqual([(v['skill'],v['reason'])for v in hits],[(18103201,None)])
        self.assertLess(self.a.dungeon_state()['boss']['hp'][0],start_hp)
        self.assertEqual(self.b.dungeon_state()['powers'][10][0],0)
        self.assertEqual(self.b.call(lambda:self.b.c.dungeon.cooldowns[self.b.c.dungeon._cd_key(root)]),deadline)


class SharedChongyingDaoshengTests(ThreatProtocol,LongshouPartyCase):
    steady_boss=SharedDriverTests.steady_boss

    def test_range_is_checked_before_payment_and_exact_bound_still_hits(self):
        from math import pi
        from static.skill_semantics.player_chongying_20261117.test_player_chongying import arm_request
        self.enter_pair();actor=self.steady_boss();root=18105001
        self.a.call(lambda:setattr(self.a.c.dungeon,'retry_height',float('inf')))
        self.b.call(lambda:self.b.effect.powers.update({9:(0,100),10:(3,3)}))
        x,y,_,layer=self.a.dungeon_state()['boss']['physical']

        def position(distance):
            self.record(self.b,self.b.at(x+distance,y,layer));self.flush(3)

        def request(flow):
            return skill_request(root,flow,actor,actor=self.b.role['actor_id'],direction=pi)

        def rejected(raw,flow):
            before=self.b.dungeon_state();boss=self.a.dungeon_state()['boss']
            self.record(self.b,self.b.dispatch(raw))
            immediate=self.b.dungeon_state()
            self.assertEqual((immediate['file'],immediate['powers'],immediate['entry']),
                             (before['file'],before['powers'],before['entry']))
            self.advance(.4);self.flush(3)
            self.assertEqual(self.b.call(lambda:self.b.e.last_result),dict(
                accepted=False,reason='target_out_of_range',spell=root,flow=flow))
            after=self.b.dungeon_state()
            self.assertEqual((after['file'],after['powers']),(before['file'],before['powers']))
            # 地面证明轮询可独立授予通用轻功11007；拒绝仍不得改变门派状态。
            self.assertEqual(after['entry']['career_semantics'],before['entry']['career_semantics'])
            self.assertIsNone(self.b.call(lambda:self.b.c.dungeon.cooldowns.get(self.b.c.dungeon._cd_key(root))))
            self.assertEqual(self.a.dungeon_state()['boss']['hp'],boss['hp'])

        position(2001);rejected(request(871),871)
        self.record(self.b,self.b.dispatch(arm_request(872,actor,self.b.role['actor_id'])))
        self.advance(1.1);self.flush(3)
        self.assertIn('chongying_armed',self.b.dungeon_state()['entry']['career_semantics']['0']['statuses'])
        position(2501);raw=request(873);rejected(raw,873)
        position(2500);before=self.a.dungeon_state()['boss']
        self.record(self.b,self.b.dispatch(raw));self.advance(.7);self.flush(4)
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        after=self.a.dungeon_state()['boss'];powers=self.b.dungeon_state()['powers']
        self.assertLess(after['hp'][0],before['hp'][0])
        self.assertGreater(after['dingli'][0],0)
        self.assertGreater(after['career_control_until'],self.now)
        self.assertEqual((powers[9],powers[10]),((10,100),(0,3)))


class SharedDaoshengWuquTests(ThreatProtocol,LongshouPartyCase):
    def test_original_hit_prevents_shared_npc_blocking_a_different_attacker_for_three_seconds(self):
        from native_dungeon_damage import quote_attack
        self.select_knack(18105100);self.enter_pair()
        def defend():
            runtime=self.a.c.dungeon;boss=runtime.boss
            boss['row']=copy.deepcopy(boss['row'])
            boss['row']['original_definition']['attributes']['fDodgeRate']='20'
            boss['next_move']=boss['next_attack']=float('inf')
            runtime.shared_npc.publish()
            return boss['physical']
        x,y,_,layer=self.a.call(defend)
        self.record(self.a,self.a.at(x+100,y,layer))
        self.record(self.b,self.b.at(x+350,y,layer))
        actor=self.a.dungeon_state()['boss']['actor']
        seen=[]
        def observe(skill,caster,target,**kwargs):
            plan=quote_attack(skill,caster,target,**kwargs)
            if target.actor_id==actor and plan['hits']:
                seen.append((caster.actor_id,skill,plan['hits'][0],self.now))
            return plan
        def ally_attack(flow):
            def arm():
                runtime=self.a.c.dungeon
                runtime.rng.seed(4)
                # 控制同招调息变量，三次均实际请求同一原攻击。
                runtime.cooldowns.pop(runtime._cd_key(18108001),None)
                key=(self.a.e.actor,44)
                summons=runtime.c.fashion_summons
                if summons.shared_group_sources.get(key,(None,))[0]==18108001:
                    summons.cooldowns.pop(key,None)
            self.a.call(arm)
            start=len(seen)
            self.record(self.a,self.a.dispatch(skill_request(18108001,flow,actor,actor=self.a.role['actor_id'],direction=3.14)))
            self.advance(.65);self.flush(6)
            hit,=[h for who,_,h,_ in seen[start:] if who==self.a.role['actor_id']]
            return hit
        with patch('native_dungeon_damage.quote_attack',side_effect=observe):
            hit=ally_attack(683)
            self.assertGreater(hit['block_chance'],0);self.assertTrue(hit['blocked'])
            self.b.call(lambda:self.b.c.dungeon.rng.seed(4))
            before=self.a.dungeon_state()['boss']['hp']
            with patch.object(self.a.store,'_commit',side_effect=OSError('NPC temporary write failure')):
                self.cast_skill(18105001,684,seconds=.65)
                uncommitted=self.a.dungeon_state()['boss']
                self.assertEqual(uncommitted['hp'],before)
                self.assertNotIn('cannot_block_until',uncommitted)
                self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active['status']),'prepared')
            installed_at=self.now
            self.flush(5)
            first,at=next((h,at) for who,_,h,at in seen if who==self.b.role['actor_id'])
            self.assertTrue(first['hit']);self.assertGreater(installed_at,at)
            self.assertAlmostEqual(self.a.dungeon_state()['boss']['cannot_block_until']-installed_at,3.)
            motion=self.b.dungeon_state()['entry']['status']['career_motion_issued']
            self.assertEqual(motion['root'],18105001)
            self.assertTrue(motion['motion_issued'])
            hit=ally_attack(685)
            self.assertEqual(hit['block_chance'],0)
            self.assertFalse(hit['blocked'])
            self.advance(3.1)
            hit=ally_attack(686)
            self.assertGreater(hit['block_chance'],0)
            self.assertTrue(hit['blocked'])


class ShenweiThreatTests(ThreatProtocol,LongshouPartyCase):
    career_pair=(0,2)

    def test_qisha_threat_waits_for_owner_store_and_replay_is_deduplicated(self):
        self.select_knack(15305200);self.enter_pair()
        row=content(10906)['bosses'][0]['position']
        self.record(self.b,self.b.at(row['x']+450,row['y'],row['layer']))
        raw=self.prepare_skill_hit(15305001,615)
        before=self.a.dungeon_state()['boss']['hp'][0]
        with patch.object(self.a.store,'_commit',side_effect=OSError('NPC temporary write failure')):
            self.record(self.a,self.a.pump())
        self.assertEqual(self.a.dungeon_state()['boss']['hp'][0],before)
        self.assertEqual(self.score(self.b),0)
        self.flush(5)
        committed=self.a.dungeon_state()['boss']['hp'][0]
        score=self.score(self.b)
        self.assertLess(committed,before)
        self.assertEqual(score,(before-committed)*500)
        self.record(self.b,self.b.dispatch(raw));self.flush(3)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'][0],committed)
        self.assertEqual(self.score(self.b),score)

    def test_original_arrow_repeat_multiplies_real_committed_threat_five_times(self):
        self.select_knack(15308200);self.enter_pair()
        before=self.a.dungeon_state()['boss']['hp'][0]
        self.cast_skill(15308001,610)
        first=self.a.dungeon_state()['boss']['hp'][0]
        token=self.b.call(lambda:self.b.c.team.lease.token)
        threat1=self.a.call(lambda:self.a.c.shared_npc.encounter.threat.get(token,0))
        self.assertGreater(before-first,0,self.b.events[-12:])
        self.assertEqual(threat1,(before-first)*100)
        self.cast_skill(15308001,611)
        second=self.a.dungeon_state()['boss']['hp'][0]
        threat2=self.a.call(lambda:self.a.c.shared_npc.encounter.threat[token])
        self.assertGreater(first-second,0)
        self.assertEqual(threat2-threat1,(first-second)*500)
        self.assert_remote_threat_consumed()

    def test_original_backwater_boosts_threat_by_twenty_percent(self):
        self.select_knack(15311101);self.enter_pair()
        self.cast_skill(15311001,612)
        before=self.a.dungeon_state()['boss']['hp'][0]
        self.cast_skill(15308001,613)
        after=self.a.dungeon_state()['boss']['hp'][0]
        token=self.b.call(lambda:self.b.c.team.lease.token)
        self.assertGreater(before-after,0,self.b.events[-12:])
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.threat[token]),(before-after)*120)
        self.assert_remote_threat_consumed()

    def test_tiger_qisha_commits_five_threat_and_self_war_intent(self):
        self.select_knack(15305200);self.enter_pair()
        row=content(10906)['bosses'][0]['position']
        self.record(self.b,self.b.at(row['x']+450,row['y'],row['layer']))
        before=self.a.dungeon_state()['boss']['hp'][0]
        self.cast_skill(15305001,614,seconds=1.5)
        after=self.a.dungeon_state()['boss']
        token=self.b.call(lambda:self.b.c.team.lease.token)
        self.assertGreater(before-after['hp'][0],0,self.b.events[-15:])
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.threat[token]),(before-after['hp'][0])*500)
        self.assertNotIn('weaken:'+str(after['actor']),after.get('shared_conditions',{}))
        local=self.b.call(lambda:copy.deepcopy(self.b.e.state['career_semantics']['2']['statuses']))
        self.assertEqual(local['tiger_qisha_instant_sky']['source'],15305001)
        self.assertNotIn('weaken:'+str(after['actor']),local)
        self.assert_remote_threat_consumed()


class TaibaiThreatTests(ThreatProtocol,LongshouPartyCase):
    career_pair=(0,1)

    def test_huifeng_does_not_hit_locked_shared_boss_behind_caster(self):
        self.enter_pair()
        actor=SharedDriverTests.steady_boss(self)
        self.flush(2)
        before=self.a.dungeon_state()['boss']
        raw=skill_request(16108001,622,actor,actor=self.b.role['actor_id'],direction=0.)
        self.record(self.b,self.b.dispatch(raw))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),self.b.events[-8:])
        self.advance(1.5)
        self.flush(4)
        after=self.a.dungeon_state()['boss']
        self.assertEqual((after['hp'],after['dingli']),(before['hp'],before['dingli']))
        self.assertEqual(tuple(self.b.call(lambda:self.b.c.shared_npc.target(None,actor).before['hp'])),tuple(before['hp']))

    def test_original_yanhui_halves_actual_committed_threat(self):
        self.select_knack(16112200);self.enter_pair()
        row=content(10906)['bosses'][0]['position']
        self.record(self.b,self.b.at(row['x']+650,row['y'],row['layer']))
        self.cast_skill(16108001,620,seconds=1.5)
        self.competing_threat()
        token=self.b.call(lambda:self.b.c.team.lease.token)
        before=self.a.call(lambda:self.a.c.shared_npc.encounter.threat.get(token,0))
        self.assertGreater(before,0,self.b.events[-15:])
        self.cast_skill(16112001,621,seconds=0)
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.threat[token]),before//2)
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.choose()['actor']),self.a.role['actor_id'])
        self.assert_actual_ai_target(self.a)


class ChangshengThreatTests(ThreatProtocol,LongshouPartyCase):
    career_pair=(0,12)

    def test_original_yinqionglu_halves_actual_committed_threat(self):
        self.select_knack(11315200);self.enter_pair()
        row=content(10906)['bosses'][0]['position']
        self.record(self.b,self.b.at(row['x']+100,row['y'],row['layer']))
        self.cast_skill(11150001,630,seconds=1.5)
        self.competing_threat()
        token=self.b.call(lambda:self.b.c.team.lease.token)
        before=self.a.call(lambda:self.a.c.shared_npc.encounter.threat.get(token,0))
        self.assertGreater(before,0,self.b.events[-15:])
        self.cast_skill(11150901,631,seconds=0)
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.threat[token]),before//2)
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.choose()['actor']),self.a.role['actor_id'])
        self.assert_actual_ai_target(self.a)


if __name__=='__main__':unittest.main()

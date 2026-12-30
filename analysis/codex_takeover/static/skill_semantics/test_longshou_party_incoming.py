"""两真实Coordinator的共享谢晋原AI来袭；不复制boss或直接调用伤害。"""
import concurrent.futures,copy,threading,unittest
from unittest.mock import patch
from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase,content,MAP,op,skill_request


class SharedIncomingTests(LongshouPartyCase):
    def approach(self):
        self.enter_pair();row=content(MAP)['bosses'][0]['position']
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        self.flush(6)

    def test_original_ai_hits_actual_remote_member_only(self):
        self.approach()
        a_before=self.a.call(lambda:tuple(self.a.store.state.powers[0]))
        b_before=self.b.call(lambda:tuple(self.b.store.state.powers[0]))
        self.advance(5)
        a_after=self.a.call(lambda:tuple(self.a.store.state.powers[0]))
        b_after=self.b.call(lambda:tuple(self.b.store.state.powers[0]))
        self.assertEqual(a_after,a_before)
        self.assertLess(b_after[0],b_before[0])
        self.assertIsNone(self.b.call(lambda:self.b.c.dungeon.boss))
        self.assertEqual(self.b.call(lambda:self.b.store.state.travel['instance']['hp']),{})
        hits=[data for event,data in self.b.events if event=='shared_xiejin_incoming_committed']
        self.assertTrue(hits,self.b.events[-20:])
        self.assertTrue(all(e['actor']==self.b.role['actor_id']for e in hits))
        self.assertGreater(self.a.call(lambda:self.a.c.dungeon.flow),0)
        self.assertEqual(self.b.call(lambda:self.b.c.dungeon.flow),0)

    def test_remote_store_failure_retries_same_attack_without_owner_damage(self):
        self.enter_pair();row=content(MAP)['bosses'][0]['position']
        initial_a=self.a.call(lambda:tuple(self.a.store.state.powers[0]))
        initial_b=self.b.call(lambda:tuple(self.b.store.state.powers[0]))
        self.b.call(lambda:setattr(self.b,'original_commit',self.b.store._commit))
        def fail(draft):raise OSError('test shared incoming uncommitted Store')
        self.b.call(lambda:setattr(self.b.store,'_commit',fail))
        try:
            self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
            self.advance(2)
            self.assertEqual(self.a.call(lambda:tuple(self.a.store.state.powers[0])),initial_a)
            self.assertEqual(self.b.call(lambda:tuple(self.b.store.state.powers[0])),initial_b)
            pending=self.b.call(lambda:self.b.c.shared_npc.incoming)
            self.assertIsNotNone(pending)
            event=pending.attack['event']
            self.assertFalse(pending.attack['target_committed'])
            self.assertEqual(self.a.call(lambda:self.a.c.dungeon.flow),0)
        finally:self.b.call(lambda:setattr(self.b.store,'_commit',self.b.original_commit))
        self.flush(5)
        hits=[data for event,data in self.b.events if event=='shared_xiejin_incoming_committed']
        self.assertEqual(len(hits),1,self.b.events[-10:])
        self.assertLess(self.b.call(lambda:self.b.store.state.powers[0][0]),initial_b[0])
        self.assertEqual(self.a.call(lambda:tuple(self.a.store.state.powers[0])),initial_a)
        self.assertEqual(self.a.call(lambda:self.a.c.dungeon.flow),1)

    def test_paid_remote_shangshan_blocks_and_counter_damages_unique_npc(self):
        self.enter_pair();row=content(MAP)['bosses'][0]['position']
        actor=self.a.call(lambda:self.a.c.dungeon.boss['actor'])
        before=self.a.call(lambda:tuple(self.a.c.dungeon.boss['hp']))
        hp=self.b.call(lambda:tuple(self.b.store.state.powers[0]))
        raw=skill_request(18110001,910,actor)
        self.record(self.b,self.b.request(0x172,raw[28:],flow=910))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        self.flush(6)
        self.assertEqual(self.b.call(lambda:tuple(self.b.store.state.powers[0])),hp)
        self.assertLess(self.a.call(lambda:self.a.c.dungeon.boss['hp'][0]),before[0])
        self.assertEqual(self.b.call(lambda:self.b.store.state.travel['instance']['hp']),{})
        self.assertIsNone(self.b.call(lambda:self.b.c.dungeon.boss))
        self.assertTrue(self.b.call(lambda:bool(self.b.e._career_incoming_receipts)))
        boss=self.a.dungeon_state()['boss']
        self.assertAlmostEqual(boss['shangshan_suppression'][str(self.b.e.actor)],self.now+.65)
        self.assertAlmostEqual(boss['shangshan_bound_until'],self.now+1.5)
        from native_buff_protocol import build_buff_add
        from native_dungeon_packets import _cast_layout
        armor=self.b.call(lambda:self.b.e.state['buffs'][str(self.b.e.actor)]['1023'])
        self.assertEqual(armor['until'],self.now+2.)
        self.assertEqual(self.sent[self.b.e.actor].count(
            build_buff_add(self.b.e.actor,1023,self.b.e.actor,armor['serial'],2000)),1)
        visuals=[[packet for packet in self.sent[member.e.actor]
                  if op(packet)==0x15f and int.from_bytes(packet[12:16],'big')==18110501]
                 for member in (self.a,self.b)]
        self.assertEqual(len(visuals[0]),1)
        self.assertEqual(visuals[1],visuals[0])
        targets,_,_,events=_cast_layout(visuals[0][0])
        self.assertEqual((targets,events),([actor],[36,37]))
        buffs=self.b.call(lambda:self.b.e.state['buffs'][str(actor)])
        for buff,duration in ((1005,650),(1001,1500),(1049,1500),(1006,2000)):
            frame=build_buff_add(actor,buff,self.b.e.actor,buffs[str(buff)]['serial'],duration,statuses=((12,1),))
            for member in (self.a,self.b):
                self.assertEqual(self.sent[member.e.actor].count(frame),1)

    def test_paid_remote_jingangsui_uses_owner_timed_armor_and_only_moves_its_caster(self):
        from native_dungeon_packets import _cast_layout
        self.enter_pair()
        row=content(MAP)['bosses'][0]['position']
        runtime=self.a.c.dungeon
        actor,before=self.a.call(lambda:(runtime.boss['actor'],runtime.boss['hp'][0]))
        self.a.call(lambda:runtime.boss.update(super_armor_until=self.now+2))
        hp=self.b.call(lambda:self.b.store.state.powers[0])
        raw=skill_request(18110001,910,actor)
        self.record(self.b,self.b.request(0x172,raw[28:],flow=910))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        self.flush(6)

        self.assertEqual(self.b.call(lambda:self.b.store.state.powers[0]),hp)
        self.assertLess(self.a.call(lambda:runtime.boss['hp'][0]),before)
        self.assertEqual(self.b.call(lambda:self.b.store.state.travel['instance']['hp']),{})
        mover=self.b.call(lambda:self.b.e.state['status']['career_counter_motion_issued'])
        self.assertEqual((mover['flow'],mover['generation']),(910,self.b.e.generation))
        frames=[[p for p in self.sent[m.e.actor] if op(p)==0x15f and int.from_bytes(p[12:16],'big')==18110001
                 and 31 in _cast_layout(p)[3]] for m in (self.a,self.b)]
        self.assertEqual([len(f) for f in frames],[1,1])
        self.assertEqual(frames[0],frames[1])
        self.assertEqual(int.from_bytes(frames[1][0][16:24],'big'),self.b.e.actor)
        self.assertNotIn('career_counter_motion_issued',self.a.call(lambda:self.a.e.state['status']))
        self.assertNotIn(str(actor),self.b.call(lambda:self.b.e.state.get('buffs',{})))

    def test_downed_shared_xiejin_basic_broadcasts_visual_without_player_effect(self):
        from native_dungeon_packets import _cast_layout

        self.test_paid_remote_shangshan_blocks_and_counter_damages_unique_npc()
        self.advance(1.51)
        boss=self.a.dungeon_state()['boss']
        self.assertLess(boss['shangshan_suppression'][str(self.b.e.actor)],self.now)
        self.assertLess(boss['shangshan_bound_until'],self.now)
        self.assertGreater(boss['shangshan_brace_until']['1006'],self.now)
        first={member.e.actor:len(self.sent[member.e.actor]) for member in (self.a,self.b)}
        before=[member.call(lambda m=member:(m.store.state,copy.deepcopy(m.effect.powers)))
                for member in (self.a,self.b)]
        before_flow=self.a.dungeon_state()['flow']

        def ready_basic():
            runtime=self.a.c.dungeon
            runtime.boss['next_attack']=self.now
            runtime.boss['skill_index']=0
            runtime.boss['skill_ready'][62105]=self.now
        self.a.call(ready_basic)
        self.flush(5)
        packets=[[p for p in self.sent[member.e.actor][first[member.e.actor]:] if op(p)==0x15f
                 and int.from_bytes(p[12:16],'big')==62105]for member in (self.a,self.b)]
        self.assertEqual(len(packets[0]),1)
        self.assertEqual(packets[1],packets[0])
        targets,_,_,tags=_cast_layout(packets[0][0])
        self.assertEqual((targets,tags),([],[36]))
        self.assertEqual(self.a.dungeon_state()['flow'],before_flow+1)
        for member,(store,powers)in zip((self.a,self.b),before):
            self.assertIs(member.call(lambda:member.store.state),store)
            self.assertEqual(member.call(lambda:member.effect.powers),powers)
            self.assertIsNone(member.call(lambda:member.c.shared_npc.incoming))

    def test_remote_shangshan_counter_threat_drives_actual_next_ai_target(self):
        self.test_paid_remote_shangshan_blocks_and_counter_damages_unique_npc()
        token=self.b.call(lambda:self.b.c.team.lease.token)
        encounter=self.a.call(lambda:self.a.c.shared_npc.encounter)
        current=self.a.call(lambda:tuple(self.a.c.dungeon.boss['hp']));loss=current[1]-current[0]
        self.assertGreater(loss,0)
        self.assertEqual(encounter.threat.get(token,0),loss*100)
        self.assertEqual(len([key for key in encounter.threat_receipts if key[0]==token and key[1].startswith('counter:')]),1)
        row=content(MAP)['bosses'][0]['position']
        # A更近；B只有实际已提交反击仇恨才能继续成为首领攻击目标。
        self.record(self.a,self.a.at(row['x']+100,row['y'],row['layer']))
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.choose()['actor']),self.b.role['actor_id'])
        self.advance(.66)
        ThreatProtocol.assert_actual_ai_target(self,self.b)

    def test_remote_shangshan_pursuit_uses_original_range_and_stop(self):
        from skill_support import build_cast_failure
        import struct
        from native_dungeon_packets import _cast_layout
        self.test_paid_remote_shangshan_blocks_and_counter_damages_unique_npc()
        boss=self.a.dungeon_state()['boss'];x,y,_,layer=boss['physical']
        caster=self.b;actor=caster.e.actor
        raw=skill_request(18110201,911,boss['actor'],actor=actor)
        self.a.call(lambda:setattr(self.a.c.dungeon,'retry_height',float('inf')))
        self.advance(1.75)
        self.record(caster,caster.at(x+2501,y,layer));self.flush(2)
        before=caster.dungeon_state()
        self.assertIn(build_cast_failure(18110201,911),self.record(caster,caster.dispatch(raw)))
        after=caster.dungeon_state()
        for key in ('entry','powers','file'):self.assertEqual(after[key],before[key])
        self.record(caster,caster.at(x+2500,y,layer));self.flush(2)
        self.record(caster,caster.dispatch(raw))
        self.assertTrue(caster.call(lambda:caster.e.last_result['accepted']),caster.events[-8:])
        self.advance(1);self.flush(5)
        current=caster.dungeon_state()
        motion=current['entry']['status']['career_motion_issued']
        self.assertEqual((motion['root'],motion['flow']),(18110001,911))
        self.assertEqual(tuple(motion['endpoint'][:2]),(x+100,y))
        self.assertEqual(current['powers'][3][0],current['powers'][3][1])
        shared_boss=self.a.dungeon_state()['boss']
        shared_hp=shared_boss['hp']
        self.assertLess(shared_hp[0],boss['hp'][0])
        self.assertGreater(shared_boss['shangshan_suppression'][str(caster.e.actor)],self.now)
        self.assertIsNone(shared_boss['step'])
        for owner in (self.a,caster):
            self.assertEqual(sum(op(packet)==0x161 and int.from_bytes(packet[12:20],'big')==boss['actor']
                and int.from_bytes(packet[24:28],'big')==1005 for packet in self.sent[owner.e.actor]),2)
        saved=self.a.call(lambda:tuple(self.a.store.state.travel['instance']['hp'][str(boss['actor'])]))
        self.assertEqual(saved,shared_hp)
        self.assertEqual(self.b.call(lambda:self.b.store.state.travel['instance']['hp']),{})
        self.record(caster,caster.dispatch(raw));self.flush(2)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],shared_hp)
        phases=[]
        for packet in self.sent[actor]:
            if op(packet)!=0x15f or int.from_bytes(packet[12:16],'big')!=18110201:continue
            targets,count_at,_,tags=_cast_layout(packet)
            flow,routine=struct.unpack_from('>HH',packet,count_at-4)
            if flow!=911:continue
            phases.append(routine)
            if routine==0x101:
                self.assertEqual(targets,[boss['actor']])
                self.assertIn(37,tags)
        self.assertEqual(phases,[1,0x101])

        # The grounded pursuit is the remaining 1005 source after the counter's 1001 expired.
        self.assertLessEqual(shared_boss['shangshan_bound_until'],self.now)
        self.record(caster,caster.at(*motion['endpoint'][:2],layer));self.flush(3)
        chosen=self.a.call(lambda:self.a.c.shared_npc.choose())
        self.assertEqual(chosen['position'][:2],tuple(motion['endpoint'][:2]))
        frames={member.e.actor:len(self.sent[member.e.actor]) for member in (self.a,self.b)}
        powers=[member.call(lambda m=member:copy.deepcopy(m.effect.powers)) for member in (self.a,self.b)]
        def ready_basic():
            runtime=self.a.c.dungeon
            runtime.boss['next_attack']=self.now
            runtime.boss['skill_index']=0
            runtime.boss['skill_ready'][62105]=self.now
        self.a.call(ready_basic)
        self.flush(4)
        for member,expected in zip((self.a,self.b),powers):
            visual,=[p for p in self.sent[member.e.actor][frames[member.e.actor]:]
                     if op(p)==0x15f and int.from_bytes(p[12:16],'big')==62105]
            self.assertEqual(_cast_layout(visual)[0],[])
            self.assertEqual(_cast_layout(visual)[3],[36])
            self.assertEqual(member.call(lambda:member.effect.powers),expected)

    def test_after_store_install_fault_is_visible_and_never_replays_hp(self):
        self.enter_pair();row=content(MAP)['bosses'][0]['position']
        before=self.b.call(lambda:self.b.store.state.powers[0][0])
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        self.record(self.b,self.b.pump())
        self.record(self.a,self.a.pump())
        self.assertIsNotNone(self.b.call(lambda:self.b.c.shared_npc.incoming))
        import native_career_incoming
        with patch.object(native_career_incoming.Controller,'install_after_store',side_effect=RuntimeError('after Store injected failure')):
            with self.assertRaisesRegex(RuntimeError,'已提交后安装失败'):self.b.pump()
        after=self.b.call(lambda:self.b.store.state.powers[0][0])
        self.assertLess(after,before)
        self.assertEqual(self.b.call(lambda:self.b.c.shared_npc.incoming.attack['status']),'target_fault')
        with self.assertRaisesRegex(RuntimeError,'禁止重放'):self.b.pump()
        self.assertEqual(self.b.call(lambda:self.b.store.state.powers[0][0]),after)
        self.assertEqual(self.a.call(lambda:self.a.c.dungeon.flow),0)

    def test_original_knee_installs_control_on_actual_remote_target(self):
        self.approach();self.advance(12)
        hits=[data for event,data in self.b.events if event=='shared_xiejin_incoming_committed']
        self.assertTrue(any(row['skill']==62805 for row in hits),hits)
        installed=[data for event,data in self.b.events if event=='dungeon_control_installed']
        self.assertTrue(any(row['spell']==62805 for row in installed),installed)
        self.assertFalse(any(event=='dungeon_control_installed'for event,_ in self.a.events))

    def test_owner_disconnect_finishes_received_counter_once_before_detach(self):
        self.enter_pair();row=content(MAP)['bosses'][0]['position']
        actor=self.a.call(lambda:self.a.c.dungeon.boss['actor'])
        before=self.a.call(lambda:tuple(self.a.c.dungeon.boss['hp']))
        raw=skill_request(18110001,911,actor)
        self.record(self.b,self.b.request(0x172,raw[28:],flow=911))
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        for _ in range(6):
            self.record(self.a,self.a.pump());self.record(self.b,self.b.pump())
            pending=self.a.call(lambda:self.a.c.shared_npc.incoming)
            if pending is not None and pending.attack['status']=='received':break
        self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.incoming.attack['status']),'received')
        self.assertEqual(self.a.call(lambda:tuple(self.a.c.dungeon.boss['hp'])),before)
        def disconnect():
            r=self.a.c.dungeon
            with patch.object(r,'_commit',wraps=r._commit)as saves:
                self.a.c.close(release_connection=False)
                count=saves.call_count
            return count,tuple(r.boss['hp']),list(self.a.store.state.travel['instance']['hp'][str(actor)])
        count,after,saved=self.a.call(disconnect)
        self.assertEqual(count,1);self.assertLess(after[0],before[0]);self.assertEqual(list(after),saved)
        self.record(self.b,self.b.pump())
        self.assertIsNone(self.b.call(lambda:self.b.c.instances.context))

    def test_owner_disconnect_during_receiver_store_retains_actual_commit_fault(self):
        self.enter_pair();row=content(MAP)['bosses'][0]['position']
        before=self.b.call(lambda:self.b.store.state.powers[0][0])
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        self.record(self.b,self.b.pump());self.record(self.a,self.a.pump())
        pending=self.b.call(lambda:self.b.c.shared_npc.incoming)
        encounter=pending.member.encounter;entered=threading.Event();release=threading.Event()
        original=self.b.call(lambda:self.b.c.dungeon._commit)
        def delayed(proposed):
            entered.set()
            if not release.wait(15):raise AssertionError('receiver Store boundary release timed out')
            return original(proposed)
        self.b.call(lambda:setattr(self.b.c.dungeon,'_commit',delayed))
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=1)as pool:
                receiving=pool.submit(self.b.pump)
                self.assertTrue(entered.wait(15))
                self.a.call(lambda:self.a.c.close(release_connection=False))
                self.assertEqual(encounter.incoming_history[pending.attack['event']]['status'],'retired_commit_pending')
                release.set()
                with self.assertRaisesRegex(RuntimeError,'已提交后安装失败'):receiving.result(timeout=20)
        finally:
            release.set();self.b.call(lambda:setattr(self.b.c.dungeon,'_commit',original))
        after=self.b.call(lambda:self.b.store.state.powers[0][0])
        self.assertLess(after,before)
        history=encounter.incoming_history[pending.attack['event']]
        self.assertEqual(history['status'],'retired_committed_fault')
        self.assertTrue(history['target_committed']);self.assertEqual(history['hp'][0],after)
        with self.assertRaisesRegex(RuntimeError,'禁止重放'):self.b.pump()
        self.assertEqual(self.b.call(lambda:self.b.store.state.powers[0][0]),after)

    def test_counter_store_failure_retries_owner_only_once(self):
        self.enter_pair();row=content(MAP)['bosses'][0]['position']
        actor=self.a.call(lambda:self.a.c.dungeon.boss['actor'])
        before=self.a.call(lambda:tuple(self.a.c.dungeon.boss['hp']))
        hp=self.b.call(lambda:tuple(self.b.store.state.powers[0]))
        raw=skill_request(18110001,912,actor)
        self.record(self.b,self.b.request(0x172,raw[28:],flow=912))
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        for _ in range(6):
            self.record(self.a,self.a.pump());self.record(self.b,self.b.pump())
            pending=self.a.call(lambda:self.a.c.shared_npc.incoming)
            if pending is not None and pending.attack['status']=='received':break
        self.assertEqual(pending.attack['status'],'received')
        runtime=self.a.call(lambda:self.a.c.dungeon)
        encounter=pending.member.encounter;token=self.b.call(lambda:self.b.c.team.lease.token)
        threat_before=encounter.threat.get(token,0)
        with patch.object(runtime,'_commit',side_effect=OSError('counter Store unavailable')):
            self.record(self.a,self.a.pump())
        self.assertEqual(pending.attack['status'],'received')
        self.assertEqual(self.a.call(lambda:tuple(self.a.c.dungeon.boss['hp'])),before)
        self.assertEqual(self.b.call(lambda:tuple(self.b.store.state.powers[0])),hp)
        self.assertEqual(encounter.threat.get(token,0),threat_before)
        self.assertFalse(any(op(p)==0x15f and int.from_bytes(p[12:16],'big')==18110501
            for member in (self.a,self.b)for p in self.sent[member.e.actor]))
        self.assertNotIn('shangshan_brace_until',self.a.dungeon_state()['boss'])
        self.assertFalse(any(op(p)==0x161 and int.from_bytes(p[12:20],'big')==actor
            and int.from_bytes(p[24:28],'big')in(1049,1006)
            for member in (self.a,self.b)for p in self.sent[member.e.actor]))
        self.now+=.7
        with patch.object(runtime,'_commit',wraps=runtime._commit)as commits:self.flush(4)
        self.assertEqual(commits.call_count,1)
        boss=self.a.dungeon_state()['boss']
        self.assertLessEqual(boss.get('career_control_until',0),self.now)
        self.assertAlmostEqual(boss['shangshan_bound_until'],self.now+.8)
        self.assertAlmostEqual(boss['shangshan_brace_until']['1049'],self.now+.8)
        self.assertAlmostEqual(boss['shangshan_brace_until']['1006'],self.now+1.3)
        for member in (self.a,self.b):
            buffs=[(int.from_bytes(p[24:28],'big'),int.from_bytes(p[41:45],'big'))
                  for p in self.sent[member.e.actor] if op(p)==0x161
                  and int.from_bytes(p[12:20],'big')==actor and int.from_bytes(p[24:28],'big')in(1001,1005,1049,1006)]
            self.assertEqual(buffs,[(1001,800),(1049,800),(1006,1300)])
            self.assertFalse(any(op(p)==0x15f and int.from_bytes(p[12:16],'big')==18110501
                for p in self.sent[member.e.actor]))

        self.assertLess(self.a.call(lambda:self.a.c.dungeon.boss['hp'][0]),before[0])
        self.assertEqual(sum(event=='shared_xiejin_incoming_committed'for event,_ in self.b.events),1)
        loss=before[0]-self.a.call(lambda:self.a.c.dungeon.boss['hp'][0])
        self.assertEqual(encounter.threat[token]-threat_before,loss*100)
        threat=copy.deepcopy(encounter.threat);self.flush(3)
        self.assertEqual(encounter.threat,threat)

    def test_counter_post_store_io_fault_is_visible_and_never_replays_npc_damage(self):
        self.enter_pair();row=content(MAP)['bosses'][0]['position']
        actor=self.a.call(lambda:self.a.c.dungeon.boss['actor'])
        before=self.a.call(lambda:tuple(self.a.c.dungeon.boss['hp']))
        raw=skill_request(18110001,913,actor)
        self.record(self.b,self.b.request(0x172,raw[28:],flow=913))
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        for _ in range(6):
            self.record(self.a,self.a.pump());self.record(self.b,self.b.pump())
            pending=self.a.call(lambda:self.a.c.shared_npc.incoming)
            if pending is not None and pending.attack['status']=='received':break
        self.assertEqual(pending.attack['status'],'received')
        import native_dungeon_units
        with patch.object(native_dungeon_units,'install_hits',side_effect=OSError('counter after Store IO')):
            with self.assertRaisesRegex(RuntimeError,'已提交后安装失败'):self.a.pump()
        saved=self.a.call(lambda:self.a.store.state.travel['instance']['hp'][str(actor)])
        self.assertLess(saved[0],before[0]);self.assertTrue(pending.attack['counter_committed'])
        self.assertEqual(pending.attack['status'],'owner_fault')
        with self.assertRaisesRegex(RuntimeError,'禁止重放'):self.a.pump()
        self.assertEqual(self.a.call(lambda:self.a.store.state.travel['instance']['hp'][str(actor)]),saved)


from static.skill_semantics.test_longshou_party_combat import ThreatProtocol


class SharedTigerQishaTests(ThreatProtocol,LongshouPartyCase):
    career_pair=(0,2)

    def test_paid_tiger_qisha_projects_defense_to_casting_member_only(self):
        self.select_knack(15305200);self.enter_pair()
        row=content(MAP)['bosses'][0]['position']
        base_rating=self.b.call(lambda:self.b.c.profile['fight'][97])
        self.assertGreater(base_rating,0)
        self.record(self.a,self.a.at(row['x']+30000,row['y'],row['layer']))
        self.record(self.b,self.b.at(row['x']+450,row['y'],row['layer']))
        self.cast_skill(15305001,931,seconds=1.5)
        self.assertFalse(self.a.call(lambda:self.a.c.dungeon.boss.get('shared_conditions')))
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        import native_career_incoming
        ratings={self.a.role['actor_id']:[],self.b.role['actor_id']:[]}
        observed=[]
        project=native_career_incoming.Controller.pre_quote_stats
        original=native_career_incoming.Controller.quote_damage
        def capture_rating(controller,combatant):
            result=project(controller,combatant)
            if controller.shared_npc_source is not None:
                ratings[controller.entry.actor].append((combatant.stats.internal_avoid_level,
                    result.stats.internal_avoid_level))
            return result
        def capture(controller,*args,**kwargs):
            result=original(controller,*args,**kwargs)
            if controller.shared_npc_source is not None and controller.entry.actor==self.a.role['actor_id']:
                observed.append(result)
            return result
        controller=native_career_incoming.Controller
        with patch.object(controller,'pre_quote_stats',capture_rating),patch.object(controller,'quote_damage',capture):
            for _ in range(20):
                self.advance(.2)
                if ratings[self.b.role['actor_id']]:break
            self.assertEqual(set(ratings[self.b.role['actor_id']]),{(base_rating,base_rating*1.45)},self.b.events[-20:])
            self.record(self.b,self.b.at(row['x']+30000,row['y'],row['layer']))
            hp=self.a.call(lambda:self.a.store.state.powers[0][0])
            self.record(self.a,self.a.at(row['x']+150,row['y'],row['layer']))
            for _ in range(20):
                self.advance(.2)
                if observed:break
        self.assertTrue(observed,self.a.events[-20:])
        self.assertTrue(ratings[self.a.role['actor_id']])
        self.assertTrue(all(before==after for before,after in ratings[self.a.role['actor_id']]))
        self.assertTrue(all(t.damage_remaining==t.original_damage for t in observed))
        self.assertEqual(hp-self.a.call(lambda:self.a.store.state.powers[0][0]),sum(t.damage_remaining for t in observed))
        self.assertTrue(any(t.damage_remaining>0 for t in observed))
        self.assertIsNone(self.b.call(lambda:self.b.c.dungeon.boss))


class SharedExpandedWuhenTests(ThreatProtocol,LongshouPartyCase):
    career_pair=(0,1)
    expanded_config=True

    def test_original_expanded_knee_windup_is_interrupted_by_remote_paid_wuhen(self):
        self.enter_pair();row=content(MAP)['bosses'][0]['position']
        actor=self.a.call(lambda:self.a.c.dungeon.boss['actor'])
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        for _ in range(40):
            self.advance(.2)
            job=self.a.call(lambda:copy.deepcopy(self.a.c.dungeon.boss.get('battle_sequence')))
            if job and job['root']==62805 and job['open']:break
        self.assertTrue(job and job['root']==62805 and job['open'],self.a.events[-20:])
        self.record(self.b,self.b.dispatch(skill_request(16102001,941,actor,actor=self.b.role['actor_id'])))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),self.b.events[-15:])
        self.flush(5)
        self.assertIsNone(self.a.call(lambda:self.a.c.dungeon.boss.get('battle_sequence')))
        self.assertEqual(self.a.call(lambda:self.a.c.dungeon.boss['skill_ready'][62805]),self.now+15)
        self.assertFalse(any(event=='shared_xiejin_incoming_committed'and row['skill']==62805 for event,row in self.b.events))
        self.assertIsNone(self.b.call(lambda:self.b.c.dungeon.boss))


class SharedExpandedShangshanTests(LongshouPartyCase):
    expanded_config=True

    def test_paid_shangshan_deflects_knee_damage_and_jump_lock(self):
        self.enter_pair();row=content(MAP)['bosses'][0]['position']
        actor=self.a.call(lambda:self.a.c.dungeon.boss['actor'])
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        for _ in range(90):
            self.advance(.2)
            job=self.a.call(lambda:copy.deepcopy(self.a.c.dungeon.boss.get('battle_sequence')))
            if job and job['root']==62805 and job['open']:break
        self.assertTrue(job and job['root']==62805 and job['open'],self.a.events[-20:])
        self.advance(.21)
        hp=self.b.call(lambda:tuple(self.b.store.state.powers[0]))
        raw=skill_request(18110001,975,actor)
        self.record(self.b,self.b.request(0x172,raw[28:],flow=975))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))
        for _ in range(7):self.advance(.1)
        hits=[row for event,row in self.b.events if event=='shared_xiejin_incoming_committed' and row['skill']==62805]
        self.assertEqual(len(hits),1,self.b.events[-20:])
        self.assertEqual(hits[0]['damage'],0)
        self.assertEqual(self.b.call(lambda:tuple(self.b.store.state.powers[0])),hp)
        statuses=self.b.call(lambda:copy.deepcopy(self.b.e.state['career_semantics']['0']['statuses']))
        self.assertTrue(statuses['shangshan_guard']['triggered'])
        self.assertEqual(statuses['shangshan_pursuit']['target'],actor)
        self.assertFalse(any(event=='dungeon_control_installed' and row['spell']==62805 for event,row in self.b.events))

        self.flush(6)
        boss=self.a.dungeon_state()['boss']
        down_until=boss['shangshan_bound_until']
        until=boss['shangshan_brace_until']['1006']
        self.advance(down_until-.4-self.now)
        self.assertGreater(down_until,self.now)
        self.assertLess(self.a.dungeon_state()['boss']['shangshan_suppression'][str(self.b.e.actor)],self.now)
        first=len(self.sent[self.b.e.actor])
        flow=self.a.dungeon_state()['flow']

        def schedule_knee():
            runtime=self.a.c.dungeon
            runtime.boss['next_attack']=self.now
            runtime.boss['skill_ready'].update({
                option['skill_id']:self.now+(0 if option['skill_id']==62805 else 10)
                for option in runtime._phase_attack_choices()})
        self.a.call(schedule_knee)
        self.flush(5)
        self.assertIsNone(self.a.dungeon_state()['boss'].get('battle_sequence'))
        self.assertEqual(self.a.dungeon_state()['flow'],flow)
        self.assertFalse(any(op(p)==0x15f and int.from_bytes(p[12:16],'big')==62805
                             for p in self.sent[self.b.e.actor][first:]))
        self.assertAlmostEqual(self.a.dungeon_state()['boss']['next_attack'],until)
        self.advance(down_until+.01-self.now)
        self.assertIsNone(self.a.dungeon_state()['boss'].get('battle_sequence'))
        self.advance(until+.01-self.now)
        self.flush(3)
        job=self.a.dungeon_state()['boss']['battle_sequence']
        self.assertEqual(job['root'],62805)
        self.assertTrue(job['open'])


class SharedTaibaiControlSuppressionTests(LongshouPartyCase):
    career_pair=(0,1)
    expanded_config=True

    def test_poxue_disables_real_npc_control_output_without_preventing_damage(self):
        self.enter_pair();row=content(MAP)['bosses'][0]['position']
        actor=self.a.call(lambda:self.a.c.dungeon.boss['actor'])
        self.b.call(lambda:self.b.e.profile.__setitem__('_description_semantics_enabled',True))
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        raw=skill_request(16109001,982,actor,actor=self.b.role['actor_id'],direction=3.141592653589793)
        self.record(self.b,self.b.dispatch(raw))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']),self.b.events[-15:])
        self.advance(.8);self.flush(3)
        conditions=self.b.call(lambda:copy.deepcopy(self.b.e.state['status']['career_target_conditions']))
        self.assertTrue(any(row['target']==actor and row['fields'].get('disable_control_output')
            for row in conditions.values()),conditions)

        def ready_knee():
            runtime=self.a.c.dungeon
            choices=runtime._phase_attack_choices()
            skills=[option['skill_id'] for option in choices]
            self.assertIn(62805,skills)
            runtime.boss['next_attack']=self.now
            runtime.boss['skill_index']=skills.index(62805)
            runtime.boss['skill_ready'].update({sid:self.now+(0 if sid==62805 else 10)for sid in skills})
        self.a.call(ready_knee)
        hp=self.b.call(lambda:self.b.store.state.powers[0][0])
        self.advance(1.5);self.flush(5)
        hits=[data for event,data in self.b.events if event=='shared_xiejin_incoming_committed' and data['skill']==62805]
        self.assertTrue(hits,self.b.events[-20:])
        self.assertGreater(hits[-1]['damage'],0)
        self.assertLess(self.b.call(lambda:self.b.store.state.powers[0][0]),hp)
        self.assertFalse(any(event=='dungeon_control_installed' and data['spell']==62805 for event,data in self.b.events))


class SharedConglongWuchenTests(LongshouPartyCase):
    career_pair=(10,10)

    def test_owner_feihong_source_write_retry_installs_only_once_after_exact_store(self):
        from native_career_speed_owner import KEY
        self.enter_pair()
        self.a.call(lambda:self.a.e.profile.update(_description_semantics_enabled=True))
        original=self.a.store._commit;writes=[]
        def fail_source(draft):
            member=self.a.c.shared_npc;job=member.encounter.combat_active
            if job is not None and job['kind']=='phase'and job['source']==member.lease.token:
                writes.append(job['status'])
                if job['status']=='committed':raise OSError('shared Feihong source write failure')
            return original(draft)
        with patch.object(self.a.store,'_commit',side_effect=fail_source):
            self.record(self.a,self.a.dispatch(skill_request(11128001,1951,0,actor=self.a.e.actor)))
            self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']))
            cast_receipts=self.a.call(lambda:len(self.a.e._career_speed_receipts))
            self.flush(2)
            self.assertEqual(self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active['status']),'committed')
            committed=self.a.dungeon_state()
            phase_receipt=self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active['payload']['receipt'])
            self.assertEqual(committed['context']['casts'].count(phase_receipt),1)
            self.assertEqual(self.a.call(lambda:len(self.a.e._career_speed_receipts)),cast_receipts)
            self.assertFalse([v for k,v in self.a.events if k=='career_description_phase_committed'and v['flow']==1951])
            self.assertTrue(any(k=='shared_xiejin_source_write_retry'for k,v in self.a.events))
            self.flush(2)
            self.assertEqual(self.a.dungeon_state()['file'],committed['file'])
            self.assertEqual(self.a.call(lambda:len(self.a.e._career_speed_receipts)),cast_receipts)
        self.flush(4)
        self.assertFalse(self.a.call(lambda:self.a.c.shared_npc.blocked))
        self.assertEqual(writes.count('target_committing'),1)
        self.assertGreaterEqual(writes.count('committed'),2)
        self.assertEqual(self.a.call(lambda:len(self.a.e._career_speed_receipts)),cast_receipts+1)
        self.assertEqual(len([v for k,v in self.a.events if k=='career_description_phase_committed'and v['flow']==1951]),1)
        self.assertEqual(self.a.dungeon_state()['context']['casts'].count(phase_receipt),1)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],committed['boss']['hp'])
        self.assertEqual(self.a.call(lambda:self.a.e.state['status'][KEY]['effective']),(600,360))
        self.assertNotIn(KEY,self.b.call(lambda:(self.b.e.state or{}).get('status',{})))

    def test_owner_feihong_rejects_modified_final_draft_before_source_write(self):
        self.enter_pair()
        self.a.call(lambda:self.a.e.profile.update(_description_semantics_enabled=True))
        original=self.a.store._commit
        def fail_source(draft):
            job=self.a.c.shared_npc.encounter.combat_active
            if job is not None and job['kind']=='phase'and job['status']=='committed':
                raise OSError('hold shared Feihong source write')
            return original(draft)
        with patch.object(self.a.store,'_commit',side_effect=fail_source):
            self.record(self.a,self.a.dispatch(skill_request(11128001,1952,0,actor=self.a.e.actor)))
            self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']))
            self.flush(2)
        committed=self.a.dungeon_state();receipts=self.a.call(lambda:len(self.a.e._career_speed_receipts))
        def reject_modified():
            service=self.a.c.shared_npc.combat;draft=service.proposed
            original_hp=draft.powers[0];draft.powers[0]=(original_hp[0]-1,original_hp[1])
            try:
                with self.assertRaisesRegex(ValueError,'Exact merged shared source draft'):
                    service.poll()
            finally:draft.powers[0]=original_hp
        self.a.call(reject_modified)
        self.assertEqual(self.a.dungeon_state()['file'],committed['file'])
        self.assertEqual(self.a.call(lambda:len(self.a.e._career_speed_receipts)),receipts)
        self.flush(4)
        self.assertFalse(self.a.call(lambda:self.a.c.shared_npc.blocked))

    def test_owner_wuchen_excludes_only_owner_and_other_member_still_takes_npc_hit(self):
        self.enter_pair()
        self.a.call(lambda:self.a.e.profile.update(_description_semantics_enabled=True))
        self.record(self.a,self.a.dispatch(skill_request(11128001,1950,0,actor=self.a.e.actor)))
        self.assertTrue(self.a.call(lambda:self.a.e.last_result['accepted']))
        self.flush(2)
        from native_career_speed_owner import KEY,decode
        self.assertEqual(self.a.call(lambda:self.a.e.state['status'][KEY]['effective']),(600,360))
        self.assertNotIn(KEY,self.b.call(lambda:(self.b.e.state or{}).get('status',{})))
        speed_packets=[decode(p) for p in self.sent[self.a.e.actor]
            if len(p)==32 and op(p)==0xda3 and p[22]==11]
        self.assertTrue(any((p['actor'],p['walk'],p['back'])==(self.a.e.actor,600,360)for p in speed_packets))
        selected=self.a.call(lambda:self.a.c.shared_npc.choose())
        self.assertEqual(selected['actor'],self.b.e.actor)
        a_before=self.a.call(lambda:self.a.store.state.powers[0])
        b_before=self.b.call(lambda:self.b.store.state.powers[0])
        row=content(MAP)['bosses'][0]['position']
        self.record(self.b,self.b.at(row['x']+150,row['y'],row['layer']))
        self.advance(3)
        self.assertEqual(self.a.call(lambda:self.a.store.state.powers[0]),a_before)
        self.assertLess(self.b.call(lambda:self.b.store.state.powers[0][0]),b_before[0])


if __name__=='__main__':unittest.main()

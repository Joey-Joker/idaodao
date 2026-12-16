"""现有易魄→夺笋路由断言副本，仅等待竹悠悠原1000ms GCD；新增精确边界检查。"""
from pathlib import Path
import copy,json,struct,sys,unittest
from unittest.mock import patch
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static/learning'),str(CORE/'static/combat')]
import test_fashion_panda_summons as existing
from fashion_panda_resources import ROOT,LEASE_MS,material
from cooldown_protocol import CooldownRow,decode_cooldown


class SupportedBambooTests(unittest.TestCase):
    queue=existing.PandaSummonTests.queue
    height=existing.PandaSummonTests.height
    space=existing.PandaSummonTests.space

    def test_yipo_bamboo_uses_live_panda_and_original_gender_actions(self):
        from fashion_panda_bamboo import ACTION, ACTION_LOCK, ANIMATION_LOCK_MS
        from fashion_protocol import build_set_wire
        from fashion_skill_protocol import build_skill_change
        from fashion_wear_skills import YIPO_ROOT
        from native_buff_protocol import build_buff_add, build_buff_remove
        from skill_behavior_protocol import with_behavior
        from skill_protocol import build_cast_visual_probe
        import test_fashion_spatial_cast as original

        for gender, lock_ms in enumerate((16670, 13000, 13000)):
            with self.subTest(gender=gender):
                session = original.SpatialTests()
                self.addCleanup(session.doCleanups)
                session.start(YIPO_ROOT, gender=gender, additional_spells=(ROOT,))
                self.c, self.e, self.store = session.c, session.e, session.store
                self.terrain, self.sent = session.terrain, session.sent
                self.m = self.c.fashion_summons
                self.m.clock = lambda: session.now
                actor = self.e.actor
                self.queue(flow=70, actor=actor, x=10120, y=20208)
                self.height()
                self.assertEqual(self.m.poll(), [])
                self.space()
                self.m.poll()
                group = self.m.groups[ROOT]
                panda = group['bamboo_panda']['actor']
                self.assertEqual(group['bamboo_panda']['position'], (10000, 20000, 3000))

                def cast(spell, flow, target=0):
                    return self.c.handle_request(0x172, original.request(spell, flow, actor=actor, selected=target))

                def rejected(packets):
                    self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in packets])

                rejected(cast(ACTION, 71, panda))
                draft = copy.deepcopy(self.store.state)
                draft.fashion_owned[3643] = 0
                ids = [0] * 35
                ids[0] = 3643
                draft.fashion_sets[1] = build_set_wire(ids).hex()
                self.store._commit(draft)
                session.mall._restore()
                body = b'\3\1' + bytes(4)
                self.c.handle_request(0x48a, struct.pack('>IIIIQI', 28+len(body), 0x48a, 0, 72, actor, 0x48a)+body)
                opened = cast(YIPO_ROOT, 73)
                session.now += .71
                session.sample()
                opened += self.c.poll_replies()
                session.now = group['created_at'] + 1.0
                session.sample()
                self.assertIn(build_skill_change(ACTION, forget=False, source_type=1), opened)
                self.assertTrue(self.e.handles(ACTION))
                rejected(cast(ACTION, 74, group['actors'][1]))
                session.sample(x=10101)
                rejected(cast(ACTION, 75, panda))
                session.sample(battle=True)
                rejected(cast(ACTION, 76, panda))
                session.sample()
                with patch.object(self.store, '_commit', side_effect=OSError('panda cast was not saved')):
                    rejected(cast(ACTION, 77, panda))
                self.assertNotIn(str(ACTION_LOCK), self.e.state['buffs'][str(actor)])
                self.assertNotIn((actor, ACTION), self.m.cooldowns)

                packets = cast(ACTION, 77, panda)
                behavior = ACTION + gender
                visual = build_cast_visual_probe(ACTION, actor, 77, routine=0x101, caster_direction=0, target=panda)
                self.assertIn(with_behavior(visual, behavior), packets)
                own = self.e.state['buffs'][str(actor)]
                for bid, ms in ((ACTION_LOCK, lock_ms), (1002, ANIMATION_LOCK_MS[behavior])):
                    self.assertIn(build_buff_add(actor, bid, actor, own[str(bid)]['serial'], ms,
                                                 statuses=((12, 1),) if bid == 1002 else ()), packets)
                rows = [r for p in packets if int.from_bytes(p[4:8], 'big') == 0x4269 for r in decode_cooldown(p)[1]]
                self.assertEqual(rows, [CooldownRow(1, ACTION, 20000, 20000), CooldownRow(0, 0, 7000, 7000)])
                self.assertEqual(cast(ACTION, 77, panda), [])
                rejected(cast(ACTION, 78, panda))
                serials = {bid: own[str(bid)]['serial'] for bid in (ACTION_LOCK, 1002)}
                session.now += 17
                session.sample()
                expired = self.c.poll_replies()
                for bid, serial in serials.items():
                    self.assertIn(build_buff_remove(actor, bid, serial), expired)
                rejected(cast(ACTION, 79, panda))
                session.now += 4
                session.sample()
                self.assertIn(0x15f, [int.from_bytes(p[4:8], 'big') for p in cast(ACTION, 80, panda)])
                own = self.e.state['buffs'][str(actor)]
                serials = {bid: own[str(bid)]['serial'] for bid in (ACTION_LOCK, 1002)}
                removed = self.m.clear_group(ROOT)
                for bid, serial in serials.items():
                    self.assertIn(build_buff_remove(actor, bid, serial), removed)
                rejected(cast(ACTION, 81, panda))

    def test_yipo_bamboo_does_not_reuse_another_actors_authorization(self):
        from fashion_panda_bamboo import ACTION, ACTION_LOCK
        from fashion_protocol import build_set_wire
        from fashion_skill_protocol import build_skill_change
        from fashion_temporary_skills import grants
        from fashion_wear_skills import YIPO_PANEL, YIPO_ROOT
        import test_fashion_spatial_cast as original

        session = original.SpatialTests()
        self.addCleanup(session.doCleanups)
        session.start(YIPO_ROOT, additional_spells=(ROOT,))
        self.c, self.e, self.store = session.c, session.e, session.store
        self.terrain, self.sent = session.terrain, session.sent
        self.m = self.c.fashion_summons
        self.m.clock = lambda: session.now
        actor = self.e.actor
        self.queue(flow=70, actor=actor, x=10120, y=20208)
        self.height()
        self.assertEqual(self.m.poll(), [])
        self.space()
        self.m.poll()
        group = self.m.groups[ROOT]
        panda = group['bamboo_panda']['actor']

        def cast(spell, flow, target=0):
            return self.c.handle_request(0x172, original.request(spell, flow, actor=actor, selected=target))

        draft = copy.deepcopy(self.store.state)
        draft.fashion_owned[3643] = 0
        ids = [0] * 35
        ids[0] = 3643
        draft.fashion_sets[1] = build_set_wire(ids).hex()
        self.store._commit(draft)
        session.mall._restore()
        body = b'\3\1' + bytes(4)
        self.c.handle_request(0x48a, struct.pack('>IIIIQI', 28+len(body), 0x48a, 0, 72, actor, 0x48a)+body)
        opened = cast(YIPO_ROOT, 73)
        session.now += .71
        session.sample()
        opened += self.c.poll_replies()
        session.now = group['created_at'] + 1.0
        session.sample()
        self.assertIn(build_skill_change(ACTION, forget=False, source_type=1), opened)
        self.assertTrue(self.e.handles(ACTION))

        other_actor = actor + 1
        own = self.e.state['buffs'][str(actor)]
        permit = copy.deepcopy(own.pop(str(YIPO_PANEL)))
        permit['source'] = other_actor
        other_buffs = self.e.state['buffs'].setdefault(str(other_actor), {})
        self.assertNotIn(str(YIPO_PANEL), other_buffs)
        other_buffs[str(YIPO_PANEL)] = permit
        other_entry = copy.copy(self.e)
        other_entry.actor = other_actor
        self.assertEqual(grants(other_entry, self.e.state).get(ACTION), {YIPO_ROOT})
        self.assertNotIn(YIPO_ROOT, grants(self.e, self.e.state).get(ACTION, ()))

        own_before = copy.deepcopy(own)
        other_before = copy.deepcopy(other_buffs)
        cooldowns_before = copy.deepcopy(self.m.cooldowns)
        performance_gcd_before = self.m.performance_gcd
        self.assertNotIn(str(ACTION_LOCK), own_before)
        self.assertNotIn((actor, ACTION), cooldowns_before)
        packets = cast(ACTION, 74, panda)
        self.assertIn(0x17d, [int.from_bytes(p[4:8], 'big') for p in packets])
        self.assertEqual(self.e.state['buffs'][str(actor)], own_before)
        self.assertEqual(self.e.state['buffs'][str(other_actor)], other_before)
        self.assertEqual(self.m.cooldowns, cooldowns_before)
        self.assertEqual(self.m.performance_gcd, performance_gcd_before)
        self.assertNotIn(str(ACTION_LOCK), self.e.state['buffs'][str(actor)])
        self.assertNotIn((actor, ACTION), self.m.cooldowns)

    def test_group0_1000ms_distance_100_mark_and_20s_boundaries(self):
        from fashion_panda_bamboo import ACTION,ACTION_LOCK,MARK,NPC
        from fashion_protocol import build_set_wire
        from fashion_skill_protocol import build_skill_change
        from fashion_wear_skills import YIPO_ROOT
        from literal_skill_books import material as skill_material
        from native_buff_protocol import build_buff_add
        from native_skill_cooldowns import binding
        import test_fashion_spatial_cast as original

        session=original.SpatialTests()
        self.addCleanup(session.doCleanups)
        session.start(YIPO_ROOT,additional_spells=(ROOT,))
        self.c,self.e,self.store=session.c,session.e,session.store
        self.terrain,self.sent=session.terrain,session.sent
        self.m=self.c.fashion_summons
        self.m.clock=lambda:session.now
        actor=self.e.actor
        self.queue(flow=170,actor=actor,x=10120,y=20208)
        self.height()
        self.assertEqual(self.m.poll(),[])
        self.space()
        spawned=self.m.poll()
        group=self.m.groups[ROOT]
        created=group['created_at']
        panda=group['bamboo_panda']['actor']
        self.assertEqual(binding(ROOT)['groups'],[dict(id=0,duration_ms=1000.,factor=1.)])
        self.assertEqual(self.m.cooldowns[(actor,0)],created+1.)
        spawn_rows=[r for p in spawned if int.from_bytes(p[4:8],'big')==0x4269 for r in decode_cooldown(p)[1]]
        self.assertIn(CooldownRow(0,0,1000,1000),spawn_rows)
        self.assertEqual(MARK,400953)
        index=group['templates'].index(NPC)
        self.assertEqual(group['actors'][index],panda)
        buffs=material()['templates'][NPC]['buffs']
        self.assertIn(build_buff_add(panda,MARK,panda,buffs.index(MARK)+1,LEASE_MS),spawned)
        row=skill_material()['rows'][ACTION]
        self.assertEqual(row['selection']['distanceMax'],100)
        self.assertEqual(row['cdLength'],20000)
        mark=row['functions']['PreCastFunc']['frames'][0]['conditions'][0]
        self.assertEqual(mark['operation_name'],'IsHaveBuff')
        self.assertEqual([a['value'] for a in mark['arguments']][:3],['EventTarget','ID','400953'])

        def cast(spell,flow,target=0):
            return self.c.handle_request(0x172,original.request(spell,flow,actor=actor,selected=target))

        draft=copy.deepcopy(self.store.state)
        draft.fashion_owned[3643]=0
        ids=[0]*35
        ids[0]=3643
        draft.fashion_sets[1]=build_set_wire(ids).hex()
        self.store._commit(draft)
        session.mall._restore()
        body=b'\3\1'+bytes(4)
        self.c.handle_request(0x48a,struct.pack('>IIIIQI',28+len(body),0x48a,0,172,actor,0x48a)+body)
        opened=cast(YIPO_ROOT,173)
        session.now+=.71
        session.sample()
        opened+=self.c.poll_replies()
        self.assertIn(build_skill_change(ACTION,forget=False,source_type=1),opened)
        self.assertTrue(self.e.handles(ACTION))
        session.sample(x=10100)
        early=cast(ACTION,174,panda)
        self.assertIn(0x17d,[int.from_bytes(p[4:8],'big') for p in early])
        self.assertTrue(any('夺笋尚在冷却'.encode() in p for p in early))
        self.assertNotIn((actor,ACTION),self.m.cooldowns)

        session.now=created+1.
        session.sample(x=10101)
        far=cast(ACTION,175,panda)
        self.assertIn(0x17d,[int.from_bytes(p[4:8],'big') for p in far])
        self.assertTrue(any('请靠近夺笋熊猫'.encode() in p for p in far))
        wrong=cast(ACTION,176,group['actors'][1])
        self.assertIn(0x17d,[int.from_bytes(p[4:8],'big') for p in wrong])
        self.assertTrue(any('请选择本次竹悠悠场景中的夺笋熊猫'.encode() in p for p in wrong))
        self.assertNotIn((actor,ACTION),self.m.cooldowns)

        session.sample(x=10100)
        accepted=cast(ACTION,177,panda)
        self.assertIn(0x15f,[int.from_bytes(p[4:8],'big') for p in accepted])
        rows=[r for p in accepted if int.from_bytes(p[4:8],'big')==0x4269 for r in decode_cooldown(p)[1]]
        self.assertEqual(rows,[CooldownRow(1,ACTION,20000,20000),CooldownRow(0,0,7000,7000)])
        self.assertEqual(self.m.cooldowns[(actor,ACTION)],session.now+20.)
        self.assertEqual(self.m.cooldowns[(actor,0)],session.now+7.)
        deadline=self.m.cooldowns[(actor,ACTION)]
        session.now=deadline-.001
        session.sample(x=10100)
        self.c.poll_replies()
        self.assertNotIn(str(ACTION_LOCK),self.e.state['buffs'][str(actor)])
        self.assertNotIn('1002',self.e.state['buffs'][str(actor)])
        self.assertLess(self.m.cooldowns[(actor,0)],session.now)
        cooldown=cast(ACTION,178,panda)
        self.assertIn(0x17d,[int.from_bytes(p[4:8],'big') for p in cooldown])
        self.assertTrue(any('夺笋尚在冷却'.encode() in p for p in cooldown))
        session.now=deadline
        session.sample(x=10100)
        self.c.poll_replies()
        ready=cast(ACTION,179,panda)
        self.assertIn(0x15f,[int.from_bytes(p[4:8],'big') for p in ready])
        print('BAMBOO_SUPPORTED_BOUNDARIES '+json.dumps(dict(
            route='real book -> Coordinator 0x172 -> Entry/Store -> Yipo -> bamboo',
            root_group0_ms=1000,early_710ms='rejected cooldown',
            at_1000ms_distance_101='rejected distance',distance_100='accepted',
            marked_template=NPC,marked_buff=MARK,wrong_group_actor='rejected target',
            action_cd_ms=20000,action_group0_ms=7000,
            after_19999ms='rejected cooldown',after_20000ms='accepted'),ensure_ascii=False),flush=True)


if __name__=='__main__':unittest.main()

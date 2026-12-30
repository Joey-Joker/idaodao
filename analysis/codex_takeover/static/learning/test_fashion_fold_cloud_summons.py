"""折云动作书、五点地面和同一原点的双判定。"""
import copy
import struct
import unittest
from unittest.mock import patch

import test_fashion_panda_summons as fixture
from cooldown_protocol import CooldownRow, decode_cooldown
import fashion_fold_cloud_resources as fold
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_add, build_buff_remove
from npc_protocol import build_npc_leave


def operation(packet):
    return int.from_bytes(packet[4:8], 'big')


def request(flow=1):
    body = struct.pack('>IIHBffQB', fold.ROOT, fold.ROOT, flow, 3, 0., 0., 0, 0)
    return struct.pack('>IIQQI', 28 + len(body), 0x172, 0x172, fixture.ACTOR, 0x172) + body


class FoldCloudTests(unittest.TestCase):
    case = fixture.PandaSummonTests.case
    error = fixture.PandaSummonTests.error
    sample = fixture.PandaSummonTests.sample

    @classmethod
    def setUpClass(cls):
        fixture.PandaSummonTests.setUpClass()
        cls.catalog = fixture.PandaSummonTests.catalog
        cls.profiles = fixture.PandaSummonTests.profiles

    def start(self, paper_books=()):
        learned=fixture.PandaSummonTests.start(self, book=2020051)
        if paper_books:
            from native_items import NormalItem
            from native_entry_skills import EntrySkills
            from test_skill_books import use
            from skill_protocol import decode_learn_all
            state=copy.deepcopy(self.store.state)
            for slot,tid in enumerate(paper_books):
                state.items.append(NormalItem(tid,90+slot,1,slot,flags=1))
            self.store._commit(state);learned.mall._restore()
            for slot,_ in enumerate(paper_books):
                replies=learned.handler.handle_request(0x3e80,use(slot,flow=slot+2))
                self.assertEqual(self.error(replies),0)
                roster=decode_learn_all(next(p for p in replies if operation(p)==0x187))[1]
                self.assertEqual(sum(row.skill_id==fold.RHINO for row in roster),1)
            self.c.profile=learned.current[0]
            self.e=EntrySkills(fixture.ACTOR,self.c.profile,clock=lambda:self.now)
            self.c.active[0].entry_skills=self.e
        return learned

    def height(self, flow=1, *, missing=None, x=10000):
        self.assertEqual(self.c.handle_request(0x172, request(flow)), [])
        payload = next(p['payload'] for p in reversed(self.sent) if p['type'] == 'npc_height_query')
        self.assertEqual([(p['x'], p['y']) for p in payload['points']],
                         [(10000, 20000), (10150, 20000), (10000, 20150), (9850, 20000), (10000, 19850)])
        self.sample(x=x)
        rows = [dict(p, ok=p['key'] != missing, wire_z=1500+i, physical_z=3000+2*i, z_factor=2)
                for i, p in enumerate(payload['points'])]
        self.assertTrue(self.terrain.receive(dict(payload, kind='npc_height_result', points=rows)))
        return self.m.poll()

    def space(self, *, summon=True, sequence=2):
        payload = next(p['payload'] for p in reversed(self.sent) if p['type'] == 'fashion_placement_query')
        self.assertEqual((payload['skill_id'], payload['position']), (fold.ROOT, [10000., 20000., 3000.]))
        point = self.sample()
        self.assertTrue(self.terrain.receive(dict(point, placement_sequence=sequence)))
        self.assertTrue(self.terrain.receive(dict(payload, kind='fashion_placement_result', known=True,
                                                 cylinder_ok=True, summon_ok=summon, sample_sequence=2)))

    def test_actual_book_publishes_five_original_objects_at_their_ground_and_expires_once(self):
        self.start()
        before = copy.deepcopy(self.store.state)
        self.assertEqual(self.height(), [])
        self.space()
        out = self.m.poll()
        actors = self.m.groups[fold.ROOT]['actors']
        marker = self.e.state['buffs'][str(fixture.ACTOR)][str(fold.PLACEMENT_BUFF)]
        self.assertEqual(len(set(actors)), 5)
        spawns = [p[12:] for p in out if operation(p) == 0x58d]
        self.assertEqual(len(spawns), 5)
        for index, (actor, spawn) in enumerate(zip(actors, spawns)):
            delta = struct.unpack_from('>I', spawn, 0x36)[0] - 7
            self.assertEqual(struct.unpack_from('>Q', spawn, 0x2e)[0], actor)
            self.assertEqual(struct.unpack_from('>i', spawn, 0x41 + delta)[0], fold.CRANE_NPC if index else fold.SCENE_NPC)
            self.assertEqual(struct.unpack_from('>i', spawn, 0x21)[0], 1500+index)
            self.assertEqual(struct.unpack_from('>Q', spawn, 0xd5 + delta + 8)[0], fixture.ACTOR)
        self.assertEqual([p for p in out if operation(p) == 0x161], [
            build_buff_add(fixture.ACTOR, fold.PLACEMENT_BUFF, fixture.ACTOR, marker['serial'], 300000),
            build_buff_add(actors[0], fold.HIDE_NAME, actors[0], 1, 0, run_forever=True),
            build_buff_add(actors[0], fold.SCENE_BUFF, actors[0], 2, 0, run_forever=True),
            *(build_buff_add(a, fold.HIDE_NAME, a, 1, 0, run_forever=True) for a in actors[1:]),
        ])
        self.assertEqual(decode_cooldown(next(p for p in out if operation(p) == 0x4269))[1],
                         [CooldownRow(1, fold.ROOT, 300000, 300000)])
        self.assertEqual(self.store.state, before)
        self.assertEqual([p for p in out if operation(p) == 0x10cf], fold.panel((),forget=False))
        self.assertFalse(any(self.e.handles(s) for s in (20201206, 20201208, 20201209, 20201210)))
        self.assertEqual(self.c.handle_request(0x172, request()), [])
        self.now += 300
        self.assertEqual(self.m.poll(), [
            build_buff_remove(fixture.ACTOR, fold.PLACEMENT_BUFF, marker['serial']), *fold.panel((),forget=True),
            build_buff_remove(actors[0], fold.HIDE_NAME, 1), build_buff_remove(actors[0], fold.SCENE_BUFF, 2),
            *(build_buff_remove(a, fold.HIDE_NAME, 1) for a in actors[1:]),
            *(build_npc_leave(a) for a in reversed(actors)),
        ])
        self.assertEqual(self.m.poll(), [])

    def test_missing_crane_ground_or_changed_caster_origin_do_not_queue_placement(self):
        for options in (dict(missing='crane2'), dict(x=10001)):
            with self.subTest(options=options):
                self.start()
                out = self.height(**options)
                self.assertIn(0x17d, list(map(operation, out)))
                self.assertFalse(any(p['type'] == 'fashion_placement_query' for p in self.sent))
                self.assertIsNone(self.m.pending)
                self.assertEqual(self.m.groups, {})

    def test_native_rejection_stale_observation_and_store_rollback_discard_all_five(self):
        self.start()
        options = (dict(summon=False), dict(sequence=1), {})
        disk = self.store.path.read_bytes()
        for flow, options in enumerate(options, 1):
            self.assertEqual(self.height(flow), [])
            self.space(**options)
            with patch.object(self.store, '_commit', side_effect=OSError('disk')) as writer:
                out = self.m.poll()
            self.assertEqual(writer.call_count, int(flow == 3))
            self.assertIn(0x17d, list(map(operation, out)))
            self.assertFalse(any(operation(p) in (0x58d, 0x161, 0x4269) for p in out))
            self.assertEqual(self.store.path.read_bytes(), disk)
            self.assertEqual(self.m.groups, {})
            self.assertEqual(self.m.cooldowns, {})
            self.assertIsNone(self.e.state)
        self.assertEqual(self.height(3), [])
        self.space()
        self.assertEqual(sum(operation(p) == 0x58d for p in self.m.poll()), 5)

    def test_original_battle_map_and_scene_change_revoke_pending_group(self):
        self.start()
        self.sample(battle=2)
        self.assertIn(0x17d, list(map(operation, self.c.handle_request(0x172, request()))))
        self.c.npcs.map_id = 260003
        self.terrain.activate(fixture.SCENE, fixture.ACTOR, 260003)
        self.sample(map_id=260003)
        self.assertIn(0x17d, list(map(operation, self.c.handle_request(0x172, request()))))
        self.c.npcs.map_id = 10001
        self.terrain.activate(fixture.SCENE, fixture.ACTOR, 10001)
        self.sample()
        self.assertEqual(self.height(), [])
        self.space()
        self.c.npcs.scene = 'e' * 32
        self.assertEqual(self.m.poll(), [])
        self.assertIsNone(self.m.pending)
        self.assertEqual(self.m.groups, {})

    def start_scene(self, paper_books=tuple(range(2020052,2020056))):
        self.start(paper_books)
        self.assertEqual(self.height(), [])
        self.space()
        self.m.poll()
        return self.m.groups[fold.ROOT]

    def prop(self, spell, flow, *, x=10200, summon=True, error=False):
        self.assertEqual(self.c.handle_request(0x172, fixture.request(flow, x=x, spell=spell)), [])
        height = next(p['payload'] for p in reversed(self.sent) if p['type'] == 'npc_height_query')
        point, = height['points']
        self.assertEqual((point['x'], point['y']), (x, 20000))
        result = dict(key=point['key'], x=x, y=20000, ok=True, wire_z=1500, physical_z=3000, z_factor=2)
        self.assertTrue(self.terrain.receive(dict(height, kind='npc_height_result', points=[result])))
        self.assertEqual(self.m.poll(), [])
        payload = next(p['payload'] for p in reversed(self.sent) if p['type'] == 'fashion_placement_query')
        self.assertEqual((payload['skill_id'], payload['position']), (spell, [float(x), 20000., 3000.]))
        self.assertTrue(self.terrain.receive(dict(payload, kind='fashion_placement_result', known=True,
                                                 cylinder_ok=True, summon_ok=summon)))
        if error:
            with patch.object(self.store, '_commit', side_effect=OSError('disk')):
                return self.m.poll()
        return self.m.poll()

    def test_four_props_share_ten_stack_limit_and_successful_commit(self):
        parent = self.start_scene()
        skills = tuple(fold.PROPS)
        blocked = self.c.handle_request(0x172, fixture.request(2, spell=skills[0]))
        self.assertIn(0x17d, map(operation, blocked))
        self.now += 1
        self.sample()
        denied = self.c.handle_request(0x172, fixture.request(2, x=10201, spell=skills[0]))
        self.assertIn(0x17d, map(operation, denied))
        for options in (dict(summon=False), dict(error=True)):
            self.assertIn(0x17d, map(operation, self.prop(skills[0], 2, **options)))
            self.assertEqual(fold.placed_props(parent), 0)
            self.assertNotIn(str(fold.COUNT_BUFF), self.e.state['buffs'][str(fixture.ACTOR)])

        for index in range(10):
            spell = skills[index % len(skills)]
            out = self.prop(spell, index+2)
            actor = parent['actors'][-1]
            self.assertEqual(parent['templates'][-1], fold.PROPS[spell][0])
            self.assertIn(build_buff_add(actor, fold.HIDE_NAME, actor, 1, 0, run_forever=True), out)
            count = self.e.state['buffs'][str(fixture.ACTOR)][str(fold.COUNT_BUFF)]
            self.assertEqual((count['layers'], fold.placed_props(parent)), (index+1, index+1))
            self.assertIn(build_buff_add(fixture.ACTOR, fold.COUNT_BUFF, fixture.ACTOR,
                                         count['serial'], 300000, layers=index+1), out)
            cds = [row for packet in self.m.sync_cooldown() for row in decode_cooldown(packet)[1]]
            self.assertIn(CooldownRow(1, spell, 5000, 5000), cds)
            self.now += 5
            self.sample()
        denied = self.c.handle_request(0x172, fixture.request(12, spell=skills[0]))
        self.assertIn(0x17d, map(operation, denied))
        self.assertIsNone(self.m.pending)
        self.assertEqual(fold.placed_props(parent), 10)
        self.now = parent['until']
        cleanup = self.m.poll()
        self.assertIn(build_buff_remove(fixture.ACTOR, fold.COUNT_BUFF, count['serial']), cleanup)
        self.assertEqual([p for p in cleanup if operation(p) == 0x597],
                         [build_npc_leave(actor) for actor in reversed(parent['actors'])])
        self.assertTrue(all(build_skill_change(s, forget=True, source_type=1) in cleanup for s in skills))
        self.assertEqual(self.m.poll(), [])

    def test_cloud_panel_and_ground_placement_only_accept_learned_animals(self):
        self.start((2020053,))
        self.assertEqual(self.height(),[])
        self.space()
        out=self.m.poll()
        self.assertEqual([p for p in out if operation(p)==0x10cf],fold.panel((20201208,),forget=False))
        self.now+=1
        self.sample()
        for unknown in (20201206,20201209,20201210):
            reply=self.c.handle_request(0x172,fixture.request(2,spell=unknown))
            self.assertIn(0x17d,map(operation,reply))
            self.assertIsNone(self.m.pending)
        out=self.prop(20201208,2)
        self.assertIn(0x58d,map(operation,out))
        parent=self.m.groups[fold.ROOT]
        self.assertEqual(parent['templates'][-1],20186074)
        self.now=parent['until']
        self.assertEqual([p for p in self.m.poll() if operation(p)==0x10cf],fold.panel((20201208,),forget=True))

    def test_learning_an_animal_updates_the_open_cloud_panel(self):
        from types import SimpleNamespace
        from native_items import NormalItem
        from test_skill_books import use

        learned = self.start((2020053,))
        self.assertEqual(self.height(), [])
        self.space()
        opened = self.m.poll()
        parent = self.m.groups[fold.ROOT]
        self.assertEqual([p for p in opened if operation(p) == 0x10cf], fold.panel((20201208,), forget=False))

        state = copy.deepcopy(self.store.state)
        state.items.append(NormalItem(2020054, 91, 1, 1, flags=1))
        self.store._commit(state)
        learned.mall._restore()
        self.assertEqual(self.error(learned.handler.handle_request(0x3e80, use(1, flow=3))), 0)
        self.e.bind_power_effect(SimpleNamespace(actor_id=fixture.ACTOR, powers=self.store.state.powers))
        self.e.update_profile(learned.current[0])
        self.c.profile = learned.current[0]

        self.assertEqual(self.m.poll(), fold.panel((20201209,), forget=False))
        self.assertIs(self.m.groups[fold.ROOT], parent)
        self.assertEqual(self.m.poll(), [])
        self.now += 1
        self.sample()
        self.assertIn(0x58d, map(operation, self.prop(20201209, 2)))
        self.assertEqual(parent['templates'][-1], 20186075)
        self.now = parent['until']
        self.assertEqual([p for p in self.m.poll() if operation(p) == 0x10cf],
                         fold.panel((20201208, 20201209), forget=True))

    def test_lost_placement_permit_closes_panel_and_rejects_pending_prop(self):
        parent = self.start_scene((2020053,))
        self.now += 1
        self.sample()
        spell = 20201208
        packet = fixture.request(2, spell=spell)
        self.assertEqual(self.c.handle_request(0x172, packet), [])
        self.assertIsNotNone(self.m.pending)
        del self.e.state['buffs'][str(fixture.ACTOR)][str(fold.PLACEMENT_BUFF)]
        with patch.object(self.store, '_commit', wraps=self.store._commit) as writer:
            cleanup = self.m.poll()
        writer.assert_not_called()
        self.assertIn(0x17d, map(operation, cleanup))
        self.assertIn(build_skill_change(spell, forget=True, source_type=1), cleanup)
        self.assertTrue(all(build_npc_leave(actor) in cleanup for actor in parent['actors']))
        self.assertNotIn(0x58d, map(operation, cleanup))
        self.assertIsNone(self.m.pending)
        self.assertNotIn(fold.ROOT, self.m.groups)
        self.assertEqual(self.m.poll(), [])

    def rhino_queries(self, flow, distance, child, *, landing=True):
        raw=fixture.selected_cast(fold.RHINO,flow)
        self.assertEqual(self.c.handle_request(0x172,raw),[])
        height=next(p['payload'] for p in reversed(self.sent) if p['type']=='npc_height_query')
        point,=height['points']
        self.assertEqual((point['x'],point['y']),(10000+distance,20000))
        self.assertTrue(self.terrain.receive(dict(height,kind='npc_height_result',
            points=[dict(point,ok=True,wire_z=1550,physical_z=3100,z_factor=2)])))
        self.assertEqual(self.m.poll(),[])
        root=next(p['payload'] for p in reversed(self.sent) if p['type']=='fashion_placement_query')
        self.assertEqual((root['skill_id'],root['position']),(fold.RHINO,[10000.,20000.,3000.]))
        pose=self.sample()
        self.assertTrue(self.terrain.receive(dict(pose,placement_sequence=2)))
        self.assertTrue(self.terrain.receive(dict(root,kind='fashion_placement_result',
            known=True,cylinder_ok=True,summon_ok=True,sample_sequence=2)))
        self.assertEqual(self.m.poll(),[])
        branch=next(p['payload'] for p in reversed(self.sent) if p['type']=='fashion_placement_query')
        self.assertEqual((branch['skill_id'],branch['position']),(child,[10000.+distance,20000.,3100.]))
        self.assertTrue(self.terrain.receive(dict(branch,kind='fashion_placement_result',
            known=True,cylinder_ok=True,summon_ok=landing)))
        return raw

    def test_rhino_unlock_old_book_reload_original_branch_and_expiry(self):
        from native_purchase_store import PurchaseStore
        from native_growth_profile import compose_profile
        self.start()
        reply=self.c.handle_request(0x172,fixture.selected_cast(fold.RHINO))
        self.assertIn(0x17d,map(operation,reply))
        self.assertIsNone(self.m.pending)
        for index,(learned_skill,(child,npc,distance,_)) in enumerate(fold.RHINO_BRANCHES.items()):
            with self.subTest(child=child):
                learned=self.start((2020052+index,))
                saved=PurchaseStore(self.store.path,fixture.ACTOR,self.catalog.policies)
                profile=compose_profile(learned.base,saved.state)
                self.assertIn(fold.RHINO,profile['skills'])
                self.assertEqual(fold.owned_props(profile['_literal_book_skills']),(learned_skill,))
                self.assertNotIn(child,profile['skills'])
                self.assertIsNone(self.m.handle(0x172,fixture.selected_cast(child)))
                self.assertIsNone(self.m.pending)

                self.rhino_queries(4,distance,child,landing=False)
                self.assertIn(0x17d,map(operation,self.m.poll()))
                self.assertNotIn(fold.RHINO,self.m.groups)
                self.assertNotIn((fixture.ACTOR,fold.RHINO),self.m.cooldowns)
                raw=self.rhino_queries(4,distance,child)
                out=self.m.poll()
                spawned,=[p[12:] for p in out if operation(p)==0x58d]
                delta=struct.unpack_from('>I',spawned,0x36)[0]-7
                self.assertEqual(struct.unpack_from('>i',spawned,0x41+delta)[0],npc)
                self.assertEqual(struct.unpack_from('>iii',spawned,0x19),(10000+distance,20000,1550))
                self.assertIn(CooldownRow(1,fold.RHINO,60000,60000),
                             decode_cooldown(next(p for p in out if operation(p)==0x4269))[1])
                self.assertEqual(self.c.handle_request(0x172,raw),[])
                group=self.m.groups[fold.RHINO]
                self.assertEqual(group['until']-self.now,240)
                self.now=group['until']
                self.assertEqual(self.m.poll(),[build_npc_leave(group['actors'][0])])

    def test_rhino_random_choice_uses_only_learned_branches_and_original_buckets(self):
        from itertools import combinations
        for size in range(1,len(fold.PROPS)+1):
            for learned in combinations(fold.PROPS,size):
                expected=[(child,npc,distance) for skill in learned
                          for child,npc,distance,weight in (fold.RHINO_BRANCHES[skill],)
                          for _ in range(weight)]
                for ticket,choice in enumerate(expected):
                    self.assertEqual(fold.choose_rhino(learned,lambda total:ticket),choice)

    def test_pending_prop_cannot_survive_the_parent_expiry(self):
        parent = self.start_scene()
        skill = next(iter(fold.PROPS))
        self.now = parent['until']-1
        self.sample()
        self.assertEqual(self.c.handle_request(0x172, fixture.request(2, spell=skill)), [])
        self.now = parent['until']
        self.sample()
        out = self.m.poll()
        self.assertIn(0x17d, map(operation, out))
        self.assertNotIn(0x58d, map(operation, out))
        self.assertEqual(self.m.groups, {})
        self.assertIsNone(self.m.pending)

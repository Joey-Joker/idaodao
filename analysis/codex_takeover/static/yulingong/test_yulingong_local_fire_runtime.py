"""本地离火实际临时会话：动作回执、NPC门禁、状态UI与战斗属性。"""
import copy
import struct
import unittest
from unittest.mock import patch

from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture, opcode
from intro_protocol import build_generic_event
from native_dungeon_damage import DamageRejected
from native_dungeon_runtime import actor_id
from native_yulingong import WOOD_NPC_BIRTH_BUFFS,prepare_death,rows_for_wave
from tianbofu_dungeon import FIRE_EVENTS
from yulingong_catalog import node_at
from yulingong_state import ensure_local
import native_purchase_store as purchase_store
import yulingong_fire as fire
import yulingong_protocol as wire


class YulingongLocalFireRuntimeTests(LocalCoordinatorFixture):
    @property
    def runtime(self):
        return self.c.yulingong_dungeon

    def enter_fire(self,node=1):
        if node>1:
            self.seed_progress(cleared=[int(node_at(1,1,n)['Id']) for n in range(1,node)])
        _,packets=self.game.enter(self.c,node=node)
        return packets

    def npc_request(self,npc,params=()):
        return self.game.req(0x151a,struct.pack('>QiI',npc,269405100,len(params))
                             +struct.pack('>'+str(len(params))+'i',*params))

    def test_scene_initializes_slots_then_original_callbacks_and_real_npc(self):
        packets=self.enter_fire()
        event=FIRE_EVENTS[43001]
        sync=next(p for p in packets if opcode(p)==0x138b)
        self.assertEqual(struct.unpack_from('>2i',sync,24+21*4),(0,0))
        enter=build_generic_event(0,event['logic'],event['enter'])
        panel=build_generic_event(0,event['logic'],event['panel'])
        show=build_generic_event(0,event['logic'],event['show'])
        self.assertLess(packets.index(sync),packets.index(enter))
        self.assertLess(packets.index(enter),packets.index(panel))
        self.assertLess(packets.index(panel),packets.index(show))
        self.assertNotIn(build_generic_event(0,event['logic'],event['start']),packets)
        point=self.c.npcs.points['4']
        self.assertEqual((point['template_id'],point['x'],point['y']),(2694051,210078,294136))
        self.assertEqual(self.c.npcs.functions['npcs']['2694051']['unconditional_roots'],[269405100])

    def test_fire_actions_reconnect_and_persistent_idempotence(self):
        self.enter_fire()
        self.runtime.fire_action('start','a'*32)
        self.runtime.fire_action('heat','b'*32)
        saved=copy.deepcopy(self.runtime.context['yulingong']['fire'])
        self.assertEqual((saved['temp'],saved['iron']),(680,2))
        self.relog()
        packets=self.game.load(self.c,self.runtime.context['map_id'])
        self.assertEqual(self.runtime.context['yulingong']['fire'],saved)
        sync=next(p for p in packets if opcode(p)==0x138b)
        self.assertEqual(struct.unpack_from('>2i',sync,24+21*4),(680,0))
        before=self.snapshot()
        self.runtime.fire_action('heat','b'*32)
        self.assert_unchanged(before)
        with self.assertRaisesRegex(ValueError,'其他操作或实例'):
            self.runtime.fire_action('cool','b'*32)
        self.assert_unchanged(before)

    def test_yulingong_actor_spawn_precedes_authored_and_node_birth_buffs(self):
        self.seed_progress(cleared=[int(node_at(1,5,1)['Id'])])
        context,packets=self.game.enter(self.c,camp=5,node=2)
        row=rows_for_wave(self.runtime.rows,context)[0]
        _,spawned=self.game.spawn_rows(self.c,row,context['map_id'])
        packets.extend(spawned)
        spawns=[(index,struct.unpack_from('>Q',packet,12+0x2e)[0])
                for index,packet in enumerate(packets) if opcode(packet)==0x58d]
        for actor,node in self.runtime.dungeon_units.items():
            with self.subTest(actor=actor,template=node['row']['template_id']):
                self.assertEqual(sum(rid==actor for _,rid in spawns),1)
                spawn_index=next(index for index,rid in spawns if rid==actor)
                buffs=[(index,struct.unpack_from('>IQIBIHB',packet,24))
                       for index,packet in enumerate(packets) if opcode(packet)==0x161
                       and struct.unpack_from('>Q',packet,12)[0]==actor]
                self.assertTrue(node['row']['node_buffs'])
                expected=(*WOOD_NPC_BIRTH_BUFFS[node['row']['template_id']],
                          *((buff,0) for buff in node['row']['node_buffs']))
                self.assertEqual([record for _,record in buffs],
                    [(buff,actor,0x594c4720+index,int(duration==0),duration,1,0)
                     for index,(buff,duration) in enumerate(expected)])
                self.assertTrue(all(spawn_index<index for index,_ in buffs),
                                (spawn_index,[index for index,_ in buffs]))

    def test_rejected_action_and_disk_failure_do_not_commit_or_emit_ui(self):
        self.enter_fire()
        before=self.snapshot()
        with self.assertRaises(ValueError):self.runtime.fire_action('forge','a'*32)
        self.assert_unchanged(before)
        with patch.object(purchase_store,'_replace_purchase_bytes',side_effect=OSError('fire disk')):
            with self.assertRaisesRegex(OSError,'fire disk'):
                self.runtime.fire_action('start','b'*32)
        self.assert_unchanged(before)
        self.assertEqual(self.runtime.yulingong_phase_notice,'waiting')
        self.runtime.fire_action('start','b'*32)
        self.assertEqual(self.runtime.context['yulingong']['fire']['iron'],2)

    def test_native_npc_requires_real_rid_talk_distance_and_phase(self):
        self.enter_fire()
        point=self.c.npcs.points['4'];npc=point['actor']
        raw=self.npc_request(npc)
        before=self.snapshot()
        self.assertEqual(struct.unpack_from('>i',self.c.handle_request(0x151a,raw)[0],12),(-1,))
        self.assert_unchanged(before)
        self.game.sample(self.c,point['x'],point['y'],43001)
        self.c.npcs.poll_replies();self.c.npcs.poll_replies()
        self.assertIn(npc,self.c.npcs.visible)
        self.c.handle_request(0xcdc,self.game.req(0xcdc,struct.pack('>Q',npc)))
        self.c.npcs.poll_replies()
        self.assertEqual(self.c.npcs.talking,npc)
        for invalid in (self.npc_request(npc,(1,)),self.npc_request(npc+1)):
            self.assertEqual(struct.unpack_from('>i',self.c.handle_request(0x151a,invalid)[0],12),(-1,))
            self.assert_unchanged(before)
        self.game.sample(self.c,point['x']+1000,point['y'],43001)
        self.assertEqual(struct.unpack_from('>i',self.c.handle_request(0x151a,raw)[0],12),(-1,))
        self.assert_unchanged(before)
        self.game.sample(self.c,point['x'],point['y'],43001)
        packets=self.c.handle_request(0x151a,raw)
        self.assertEqual(struct.unpack_from('>i',packets[0],12),(0,))
        self.assertIn(0x138b,[opcode(p) for p in packets])
        self.assertIn(build_generic_event(0,44301,802287),packets)
        self.assertEqual(self.runtime.context['yulingong']['fire']['iron'],2)

    def test_timeout_and_commit_guard_reject_delayed_damage(self):
        self.enter_fire()
        self.runtime.fire_action('start')
        self.game.wall_clock.advance(300)
        before=self.snapshot()
        draft=copy.deepcopy(self.store.state)
        draft.travel['instance']['dead'].append(actor_id(self.runtime.instance,self.runtime.rows[0]['boss_id']))
        with self.assertRaisesRegex(DamageRejected,'yulingong_fire_ended'):
            self.runtime._commit(draft)
        self.assert_unchanged(before)
        packets=self.runtime.poll_replies()
        self.assertEqual(self.runtime.context['phase'],'complete')
        self.assertEqual(self.runtime.context['yulingong']['fire']['phase'],'failed')
        self.assertIn(build_generic_event(0,44301,796398),packets)
        self.assertIn(wire.FINISH,[opcode(p) for p in packets])
        self.assertNotIn(wire.FINISH,[opcode(p) for p in self.runtime.poll_replies()])
        self.assertNotIn(1,self.store.state.travel['yulingong']['cleared_nodes'])

    def test_no_false_victory_after_enemy_clear_and_forge_completion_settles_once(self):
        self.enter_fire()
        draft=copy.deepcopy(self.store.state)
        for row in self.runtime.rows:
            prepare_death(draft,self.runtime.rows,actor_id(self.runtime.instance,row['boss_id']),now=self.game.wall_clock())
        self.runtime._commit(draft)
        self.assertEqual(self.runtime.context['phase'],'active')
        self.runtime.fire_action('start')
        packets=[]
        for index in range(5):
            while self.runtime.context['yulingong']['fire']['temp']<830:self.runtime.fire_action('heat')
            packets=self.runtime.fire_action('forge',format(index+1,'032x'))
        self.assertTrue(fire.won(self.runtime.context))
        self.assertEqual(self.runtime.context['phase'],'complete')
        self.assertIn(wire.FINISH,[opcode(p) for p in packets])
        self.assertEqual(self.store.state.travel['yulingong']['cleared_nodes'],[1])
        before=self.snapshot()
        self.runtime.fire_action('forge',format(5,'032x'))
        self.assert_unchanged(before)

    def test_death_before_start_fails_and_hides_bar(self):
        self.enter_fire()
        draft=copy.deepcopy(self.store.state)
        draft.powers[0]=(0,draft.powers[0][1])
        self.runtime._commit(draft)
        self.runtime.checkpoint=(210078,294136,1000,0)
        self.runtime.poll_replies()
        self.game.clock.advance(5);self.game.wall_clock.advance(5)
        packets=self.runtime.poll_replies()
        self.assertEqual(self.runtime.context['yulingong']['fire']['phase'],'failed')
        self.assertIn(build_generic_event(0,44301,796398),packets)
        self.store._validate(self.store.state)

    def test_boss_timeout_uses_own_event(self):
        self.enter_fire(4)
        self.assertEqual(self.runtime.context['yulingong']['fire']['phase'],'forging')
        self.game.wall_clock.advance(600)
        packets=self.runtime.poll_replies()
        self.assertFalse(fire.won(self.runtime.context))
        self.assertEqual(self.runtime.context['yulingong']['fire']['phase'],'failed')
        self.assertTrue(any(opcode(p)==0x1392 and struct.unpack_from('>i',p,20)==(44304,) for p in packets))

    def test_imprint_profile_start_reconnect_damage_and_exit_do_not_stack(self):
        from native_growth_profile import apply_sources
        from yulingong_growth import sources,combat_bonuses
        self.seed_materials({19211:1})
        draft=copy.deepcopy(self.store.state)
        ensure_local(draft.travel)['camps']['1:0']=dict(imprints=[[1,1],[14,2],[6,3]],
            candidates=[],selected=0,spent=300,roll=3)
        self.store._commit(draft)
        baseline=self.c.compose_live_profile(self.store.state)
        self.enter_fire()
        with_growth=apply_sources(baseline,sources(self.store.state,self.runtime.context))
        growth_bonus=combat_bonuses(self.store.state,self.runtime.context)
        maximum=int(with_growth['powers'][0]*1.01*growth_bonus['max_hp_multiplier'])
        self.assertEqual(self.c.profile['powers'][0],maximum)
        self.assertEqual(self.store.state.powers[0][1],maximum)
        player=self.runtime._player((210078,294136,1000,0))
        self.assertAlmostEqual(player.outgoing_hp_multiplier,1.04)
        self.assertAlmostEqual(player.hp_damage_multiplier,1/1.045)
        saved_powers=copy.deepcopy(self.store.state.powers)
        self.relog();self.game.load(self.c,43001)
        self.assertEqual(self.c.profile['powers'][0],maximum)
        self.assertEqual(self.store.state.powers[0][1],maximum)
        self.assertEqual(self.store.state.powers,saved_powers)
        origin=self.runtime.context['origin']['map_id']
        self.send(wire.QUIT,struct.pack('>i',0))
        self.game.load(self.c,origin)
        self.assertNotIn('_yulingong_local',self.c.profile)
        self.assertEqual(self.c.profile['powers'][0],baseline['powers'][0])
        self.assertEqual(self.store.state.powers[0][1],baseline['powers'][0])

    def test_select_reset_profile_and_store_powers_share_commit(self):
        self.seed_materials({19211:1})
        self.enter_fire()
        baseline=self.c.profile['powers'][0]
        hp=self.store.state.powers[0][0]
        self.send(wire.IMPRINT_GET,struct.pack('>2i',1,0))
        raw=self.game.req(wire.IMPRINT_SELECT,struct.pack('>3i',1,0,0))
        before=self.snapshot()
        with patch.object(purchase_store,'_replace_purchase_bytes',side_effect=OSError('profile disk')):
            with self.assertRaisesRegex(OSError,'profile disk'):self.c.handle_request(wire.IMPRINT_SELECT,raw)
        self.assert_unchanged(before)
        self.assertEqual(self.c.profile['powers'][0],baseline)
        self.c.handle_request(wire.IMPRINT_SELECT,raw)
        self.assertEqual(self.c.profile['powers'][0],int(baseline*1.01))
        self.assertEqual(self.store.state.powers[0],(hp,int(baseline*1.01)))
        self.send(wire.IMPRINT_RESET,struct.pack('>2i',1,0))
        self.assertEqual(self.c.profile['powers'][0],baseline)
        self.assertEqual(self.store.state.powers[0],(min(hp,baseline),baseline))

    def test_saved_smelter_card_changes_live_profile_once_and_clears_on_exit(self):
        from native_growth_profile import apply_sources
        from yulingong_smelter import bonus
        item=self.seed_smelter()
        world=copy.deepcopy(self.c.compose_live_profile(self.store.state))
        self.enter_fire()
        baseline=copy.deepcopy(self.c.profile)
        self.send(wire.FORGE_DO,struct.pack('>iiBi',2,item.position,0,0))
        self.assertEqual(self.c.profile,baseline)
        self.send(wire.FORGE_SAVE,struct.pack('>iiB',2,item.position,1))
        source=bonus(self.store.state,self.runtime.context)
        self.assertEqual(source['active_guids'],[item.guid])
        expected=apply_sources(baseline,[source])
        self.assertEqual(self.c.profile['fight'],expected['fight'])
        self.assertEqual(self.c.profile['primary'],expected['primary'])
        self.assertEqual(self.c.compose_live_profile(self.store.state)['fight'],expected['fight'])
        self.assertEqual(self.store.state.powers[0][1],expected['powers'][0])
        saved_powers=copy.deepcopy(self.store.state.powers)
        self.relog();self.game.load(self.c,43001)
        self.assertEqual(self.c.profile['fight'],expected['fight'])
        self.assertEqual(self.store.state.powers[0][1],expected['powers'][0])
        self.assertEqual(self.store.state.powers,saved_powers)
        origin=self.runtime.context['origin']['map_id']
        self.send(wire.QUIT,struct.pack('>i',0))
        self.game.load(self.c,origin)
        self.assertEqual(self.c.profile['fight'],world['fight'])
        self.assertEqual(self.store.state.powers[0][1],world['powers'][0])

    def test_forge_computed_before_deadline_cannot_commit_after_deadline(self):
        self.enter_fire()
        self.runtime.fire_action('start')
        self.game.wall_clock.advance(299)
        draft=copy.deepcopy(self.store.state)
        state=draft.travel['instance']['yulingong']['fire']
        state.update(temp=900,quality=80,iron=1,updated_at=self.game.wall_clock())
        self.runtime._commit(draft)
        before=self.snapshot()
        commit=self.runtime._commit
        def cross_deadline(proposed,**options):
            self.game.wall_clock.advance(1)
            return commit(proposed,**options)
        with patch.object(self.runtime,'_commit',side_effect=cross_deadline):
            with self.assertRaisesRegex(DamageRejected,'yulingong_fire_ended'):
                self.runtime.fire_action('forge','f'*32)
        self.assert_unchanged(before)
        self.runtime.poll_replies()
        self.assertEqual(self.runtime.context['yulingong']['fire']['phase'],'failed')


if __name__=='__main__':unittest.main()

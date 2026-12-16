"""真实临时 Coordinator + LiveGM + SQLite CommandBus 的本地离火链路。"""
import copy
import struct
import unittest
from unittest.mock import patch
from native_dungeon_damage import DamageRejected

from static.yulingong.test_yulingong_local_playthrough import LocalCoordinatorFixture,opcode
import yulingong_protocol as wire


class YulingongLocalGMRuntimeTests(LocalCoordinatorFixture):
    def setUp(self):
        super().setUp()
        self.game.enter(self.c)
        self.c.hunyuan.query()
        self.assertIsNotNone(self.c.gm)
        self.assertIs(self.c.gm.coordinator,self.c)
        self.runtime=self.c.yulingong_dungeon
        self.bus=self.c.gm.bus

    def command(self,operation,request_id):
        command=dict(action='yulingong_fire',operation=operation,
                     instance_id=str(self.runtime.context['id']))
        self.bus.submit(self.actor,command,request_id)
        self.c.gm.next_poll=0
        packets=self.c.gm.poll()
        return self.bus.get(request_id),packets

    def test_four_operations_pass_through_live_bridge_and_single_receipts(self):
        for number,operation in enumerate(('start','heat','cool','heat','heat','forge'),1):
            row,packets=self.command(operation,format(number,'032x'))
            self.assertEqual(row['state'],'applied',row['result'])
            self.assertIn(0x138b,[opcode(p) for p in packets],
                          (operation,row,self.game.fixture.events[-4:]))
        fire=self.runtime.context['yulingong']['fire']
        self.assertEqual((fire['temp'],fire['quality'],fire['iron']),(690,20,1))
        self.assertEqual(len(self.store.state.gm_history),6)
        saved=self.bus.read_snapshot(self.actor)['yulingong_fire']
        self.assertEqual((saved['temp'],saved['quality'],saved['iron']),(690,20,1))
        before=self.snapshot()
        row,_=self.command('forge',format(6,'032x'))
        self.assertEqual(row['state'],'applied')
        self.assert_unchanged(before)

    def test_committed_action_replays_once_after_sqlite_delivery_interruption_and_relogin(self):
        self.command('start','a'*32)
        command=dict(action='yulingong_fire',operation='heat',
                     instance_id=str(self.runtime.context['id']))
        request_id='b'*32
        self.bus.submit(self.actor,command,request_id)
        self.c.gm.next_poll=0
        with patch.object(self.bus,'finish',side_effect=OSError('GM delivery interrupted')):
            self.c.gm.poll()
        self.assertEqual(self.bus.get(request_id)['state'],'pending')
        self.assertEqual(self.runtime.context['yulingong']['fire']['temp'],680)
        self.assertIn(request_id,self.store.state.gm_history)
        self.relog();self.game.load(self.c,43001)
        self.runtime=self.c.yulingong_dungeon;self.bus=self.c.gm.bus
        before=self.snapshot()
        self.c.gm.next_poll=0
        self.c.gm.poll()
        self.assertEqual(self.bus.get(request_id)['state'],'applied')
        self.assert_unchanged(before)
        self.assertEqual(self.runtime.context['yulingong']['fire']['temp'],680)

    def test_committed_pending_request_cannot_replay_in_a_new_instance(self):
        command=dict(action='yulingong_fire',operation='start',
                     instance_id=str(self.runtime.context['id']));request_id='c'*32
        self.bus.submit(self.actor,command,request_id)
        self.c.gm.next_poll=0
        with patch.object(self.bus,'finish',side_effect=OSError('pending old instance')):
            self.c.gm.poll()
        old_instance=self.runtime.context['id']
        origin=self.runtime.context['origin']['map_id']
        self.send(wire.QUIT,struct.pack('>i',0))
        self.game.load(self.c,origin)
        self.game.enter(self.c)
        self.assertNotEqual(self.runtime.context['id'],old_instance)
        before=self.snapshot()
        self.c.gm.next_poll=0
        self.c.gm.poll()
        row=self.bus.get(request_id)
        self.assertEqual(row['state'],'error')
        self.assertIn('离火实例已变更',row['result'])
        self.assert_unchanged(before)
        self.assertEqual(self.runtime.context['yulingong']['fire']['phase'],'waiting')

    def test_first_pending_request_cannot_execute_in_a_new_instance(self):
        old_instance=self.runtime.context['id']
        command=dict(action='yulingong_fire',operation='start',instance_id=str(old_instance))
        request_id='f'*32
        self.bus.submit(self.actor,command,request_id)
        self.assertEqual(self.bus.get(request_id)['state'],'pending')
        self.assertNotIn(request_id,self.store.state.gm_history)
        origin=self.runtime.context['origin']['map_id']
        self.send(wire.QUIT,struct.pack('>i',0))
        self.game.load(self.c,origin)
        self.game.enter(self.c)
        self.assertNotEqual(self.runtime.context['id'],old_instance)
        self.assertEqual(self.bus.get(request_id)['state'],'pending')
        self.assertNotIn(request_id,self.store.state.gm_history)
        before=self.snapshot()
        self.c.gm.next_poll=0
        packets=self.c.gm.poll()
        row=self.bus.get(request_id)
        self.assertEqual(row['state'],'error',row['result'])
        self.assertIn('离火实例已变更',row['result'])
        self.assert_unchanged(before)
        self.assertNotIn(request_id,self.store.state.gm_history)
        self.assertEqual(self.runtime.context['yulingong']['fire']['phase'],'waiting')
        self.assertNotIn(0x138b,[opcode(p) for p in packets])

    def test_bridge_rejects_dead_and_unloaded_roles_without_receipts(self):
        draft=copy.deepcopy(self.store.state)
        draft.powers[0]=(0,draft.powers[0][1])
        self.runtime._commit(draft)
        before=self.snapshot()
        row,_=self.command('start','d'*32)
        self.assertEqual(row['state'],'error')
        self.assertIn('死亡',row['result'])
        self.assert_unchanged(before)
        self.c.scene_ready=False
        row,_=self.command('heat','e'*32)
        self.assertEqual(row['state'],'error')
        self.assertIn('已加载',row['result'])
        self.assert_unchanged(before)
        self.assertNotIn('d'*32,self.store.state.gm_history)
        self.assertNotIn('e'*32,self.store.state.gm_history)

    def test_old_instance_draft_cannot_replace_current_fire_instance(self):
        old_draft=copy.deepcopy(self.store.state)
        old_instance=self.runtime.context['id']
        origin=self.runtime.context['origin']['map_id']
        self.send(wire.QUIT,struct.pack('>i',0))
        self.game.load(self.c,origin)
        before=self.snapshot()
        with self.assertRaisesRegex(DamageRejected,'yulingong_fire_ended'):
            self.runtime._commit(old_draft)
        self.assert_unchanged(before)
        self.game.enter(self.c)
        self.assertNotEqual(self.runtime.context['id'],old_instance)
        before=self.snapshot()
        with self.assertRaisesRegex(DamageRejected,'yulingong_fire_ended'):
            self.runtime._commit(old_draft)
        self.assert_unchanged(before)


if __name__=='__main__':unittest.main()

"""真实TerrainBridge边界的来源隔离、历史消费与Store失败恢复。"""
from pathlib import Path
import copy,math,sys,tempfile,threading,unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from npc_terrain import TerrainBridge
from npc_position_history import HistoryPaused
from native_purchase_store import PurchaseStore


class TerrainHistoryTests(unittest.TestCase):
    def setUp(self):
        self.now=100.;self.sent=[];self.scope=('ab'*16,1,11617)
        self.bridge=TerrainBridge(clock=lambda:self.now);self.bridge.bind(self.sent.append)
        self.bridge.activate(*self.scope);self.history=self.bridge.enable_player_history(*self.scope)

    def payload(self,sequence,x=0):
        return dict(kind='npc_player_sample',scene=self.scope[0],actor='1',map_id=self.scope[2],
            physical_position=[x,0,1000],position=[math.trunc(x),0,500,0],z_factor=2,
            history_nonce=self.sent[-1]['payload']['history_nonce'],source_sequence=sequence)

    def anchor(self):
        self.assertTrue(self.bridge.receive(self.payload(1)))
        batch=self.history.prepare_anchor();self.history.commit(batch,lambda:None)
        return self.history.cursor

    def test_real_bridge_keeps_intermediate_points_and_local_tick_positions(self):
        self.anchor()
        self.now+=.2;self.assertTrue(self.bridge.receive(self.payload(2,200)))
        self.now+=.2;self.assertTrue(self.bridge.receive(self.payload(3,0)))
        batch=self.history.prepare()
        self.assertEqual([s.source_sequence for s in batch.samples],[1,2,3])
        self.assertEqual([s.physical[0]for s in batch.samples],[0,200,0])
        ticks=batch.flower_ticks(origin_ns=batch.samples[0].received_ns,first_index=1)
        self.assertEqual([p['physical'][0]for p in ticks],[100,200,100,0])
        self.assertEqual(ticks[0]['source'],'LOCAL-linear-interpolation')
        self.assertEqual(self.bridge.player_sample(*self.scope),self.payload(3,0))

    def test_replayed_reordered_old_or_invalid_source_is_rejected(self):
        self.anchor();self.now+=.2;good=self.payload(2,200)
        self.assertTrue(self.bridge.receive(good));before=tuple(self.history.rows)
        for bad in(good,self.payload(1),dict(good,history_nonce='c'*32),dict(good,source_sequence=True),
                   dict(good,source_sequence=2**53),dict(good,source_sequence=3.)):
            self.assertFalse(self.bridge.receive(bad))
        missing=dict(good);del missing['history_nonce'];self.assertFalse(self.bridge.receive(missing))
        self.assertEqual(tuple(self.history.rows),before)
        self.assertEqual(self.bridge.player_sample(*self.scope),good)

    def test_source_sequence_gap_is_not_hidden_by_receive_sequence(self):
        self.anchor();self.now+=.2;self.assertTrue(self.bridge.receive(self.payload(3,200)))
        with self.assertRaises(HistoryPaused)as caught:self.history.prepare()
        self.assertEqual(caught.exception.reason,'source-sequence-gap')
        self.assertEqual(caught.exception.facts,dict(left=1,right=3))

    def test_placement_counter_does_not_replace_existing_history_sequence(self):
        self.assertTrue(self.bridge.receive(dict(self.payload(1),placement_sequence=10)))
        batch=self.history.prepare_anchor();self.history.commit(batch,lambda:None)
        self.now+=.001;self.assertTrue(self.bridge.receive(dict(self.payload(2,1),placement_sequence=11)))
        self.assertEqual([s.source_sequence for s in self.history.prepare().samples],[1,2])

    def test_duplicate_activation_preserves_nonce_epoch_and_source_sequence(self):
        a=self.anchor();nonce=self.bridge.history_nonce;epoch=self.history.epoch
        self.bridge.activate(*self.scope)
        self.assertIs(self.bridge.enable_player_history(*self.scope),self.history)
        self.assertEqual((self.bridge.history_nonce,self.history.epoch),(nonce,epoch))
        self.now+=.2;self.assertTrue(self.bridge.receive(self.payload(2,50)))
        self.assertIs(self.history.prepare().samples[0],a)

    def test_same_scope_rebind_revokes_old_source_and_pending_batch(self):
        self.anchor();old=self.payload(2);epoch=self.history.epoch
        self.now+=.2;self.assertTrue(self.bridge.receive(old));batch=self.history.prepare()
        self.bridge.bind(self.sent.append)
        self.assertEqual(self.history.epoch,epoch+1);self.assertNotEqual(self.bridge.history_nonce,old['history_nonce'])
        self.assertFalse(self.bridge.receive(old));self.assertIsNone(self.bridge.player_sample(*self.scope))
        with self.assertRaises(HistoryPaused):self.history.commit(batch,lambda:self.fail('stale Store write'))
        self.assertTrue(self.bridge.receive(self.payload(1,500)));self.assertIsNone(self.history.cursor)

    def test_new_scene_and_disconnect_invalidate_history_and_keep_latest_api(self):
        self.anchor();old=self.payload(2);history=self.history
        self.bridge.activate('cd'*16,1,11618)
        self.assertIsNone(self.bridge.player_history);self.assertIsNone(history.scope)
        self.assertFalse(self.bridge.receive(old));self.assertNotIn('history_nonce',self.sent[-1]['payload'])
        self.scope=('cd'*16,1,11618);self.history=self.bridge.enable_player_history(*self.scope)
        self.assertIsNot(self.history,history);self.anchor();self.bridge.deactivate()
        self.assertIsNone(self.history.scope);self.assertIsNone(self.bridge.player_history)

    def test_gap_restart_requires_original_store_success_then_new_sample(self):
        with tempfile.TemporaryDirectory()as folder:
            store=PurchaseStore(Path(folder)/'role.json',1,{})
            store._commit(copy.deepcopy(store.state));self.anchor()
            self.now+=.6;self.assertTrue(self.bridge.receive(self.payload(2,600)))
            with self.assertRaises(HistoryPaused):self.history.prepare()
            nonce=self.bridge.history_nonce;epoch=self.history.epoch;cursor=self.history.cursor;disk=store.path.read_bytes()
            draft=copy.deepcopy(store.state);draft.powers[0]=(270,280)
            with patch('native_purchase_store.os.replace',side_effect=OSError('restart Store')):
                with self.assertRaises(OSError):self.bridge.restart_player_history(self.history,lambda:store._commit(draft))
            self.assertEqual(store.path.read_bytes(),disk)
            self.assertEqual((self.bridge.history_nonce,self.history.epoch,self.history.cursor),(nonce,epoch,cursor))
            old=self.payload(3,800)
            self.bridge.restart_player_history(self.history,lambda:store._commit(draft))
            self.assertEqual(store.state.powers[0],(270,280));self.assertEqual(self.history.epoch,epoch+1)
            self.assertIsNone(self.history.cursor);self.assertFalse(self.bridge.receive(old))
            with self.assertRaises(HistoryPaused):self.history.prepare_anchor()
            self.now+=.2;self.assertTrue(self.bridge.receive(self.payload(1,800)))
            batch=self.history.prepare_anchor();self.assertEqual(len(batch.samples),1)

    def test_receive_continues_during_store_and_validation_can_read_bridge(self):
        self.anchor();self.now+=.2;self.assertTrue(self.bridge.receive(self.payload(2,200)))
        batch=self.history.prepare();arrived=threading.Event();errors=[]
        def receive():
            try:
                self.now+=.2;self.assertTrue(self.bridge.receive(self.payload(3,400)))
            except Exception as error:errors.append(error)
            finally:arrived.set()
        def write_store():
            self.assertIsNotNone(self.bridge.player_sample(*self.scope))
            worker=threading.Thread(target=receive);worker.start()
            self.assertTrue(arrived.wait(2));worker.join();self.assertEqual(errors,[])
        self.history.commit(batch,write_store)
        self.assertEqual([s.source_sequence for s in self.history.prepare().samples],[2,3])

    def test_rebind_waits_for_store_without_holding_bridge_read_lock(self):
        self.anchor();self.now+=.2;self.assertTrue(self.bridge.receive(self.payload(2)))
        batch=self.history.prepare();entered=threading.Event();finished=threading.Event();worker=None
        def rebind():entered.set();self.bridge.bind(self.sent.append);finished.set()
        def write_store():
            nonlocal worker
            worker=threading.Thread(target=rebind);worker.start();self.assertTrue(entered.wait(2))
            self.assertFalse(finished.is_set());self.assertIsNotNone(self.bridge.player_sample(*self.scope))
        self.history.commit(batch,write_store);worker.join(2);self.assertTrue(finished.is_set())
        self.assertIsNone(self.history.cursor)


if __name__=='__main__':unittest.main(verbosity=2)

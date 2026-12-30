"""位置历史、原TerrainBridge校验与临时PurchaseStore写盘边界。"""
from pathlib import Path
from dataclasses import FrozenInstanceError,replace
from unittest.mock import patch
import copy
import math
import sys
import tempfile
import threading
import unittest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from npc_position_history import PositionHistory,HistoryPaused,SECOND
from npc_terrain import TerrainBridge
from native_purchase_store import PurchaseStore

ACTOR=0x10000034fa033
SCOPE=('ab'*16,str(ACTOR),11617)


class PositionHistoryTests(unittest.TestCase):
    def setUp(self):
        self.now=100*SECOND;self.sent=[]
        self.history=PositionHistory(clock_ns=lambda:self.now)
        self.bridge=TerrainBridge(clock=lambda:self.now/SECOND);self.bridge.bind(self.sent.append)
        self.bridge.activate(*SCOPE);self.epoch=self.history.begin_epoch(SCOPE)

    def payload(self,x=0,y=0,z=1000):
        return dict(kind='npc_player_sample',scene=SCOPE[0],actor=SCOPE[1],map_id=SCOPE[2],
            position=[math.trunc(x),math.trunc(y),math.trunc(z/2),0],physical_position=[x,y,z],z_factor=2)

    def receive(self,at_ns,x=0,y=0,z=1000):
        self.now=at_ns;p=self.payload(x,y,z)
        self.assertTrue(self.bridge.receive(p))
        return self.history.append_validated(p,epoch=self.epoch)

    def anchor(self,x=0):
        sample=self.receive(self.now,x);batch=self.history.prepare_anchor()
        self.assertIsNone(self.history.cursor);self.history.commit(batch,lambda:None)
        self.assertIs(self.history.cursor,sample);return sample

    def paused(self,reason,operation):
        with self.assertRaises(HistoryPaused)as caught:operation()
        self.assertEqual(caught.exception.reason,reason);return caught.exception

    def test_original_latest_payload_copy_freshness_and_validation_unchanged(self):
        self.anchor(1.75);latest=self.bridge.player_sample(*SCOPE)
        self.assertEqual(latest,self.payload(1.75));latest['physical_position'][0]=999
        self.assertEqual(self.bridge.player_sample(*SCOPE)['physical_position'][0],1.75)
        for bad in(dict(actor=str(ACTOR+1)),dict(map_id=11618),dict(scene='old'),dict(z_factor=3),dict(position=[True,0,500,0])):
            self.assertFalse(self.bridge.receive(dict(self.payload(),**bad)))
        self.assertEqual(self.history.sequence,1)
        self.now+=SECOND;self.assertIsNotNone(self.bridge.player_sample(*SCOPE))
        self.now+=1;self.assertIsNone(self.bridge.player_sample(*SCOPE))
        self.assertEqual(self.history.cursor.physical,(1.75,0,1000,0))

    def test_sourced_nonzero_layer_reaches_history_and_layer_change_pauses_interpolation(self):
        history=self.bridge.enable_player_history(*SCOPE)
        payload=dict(self.payload(1.75),history_nonce=self.bridge.history_nonce,source_sequence=1)
        payload['position'][3]=1
        self.assertTrue(self.bridge.receive(payload))
        history.commit(history.prepare_anchor(),lambda:None)
        self.assertEqual(history.cursor.physical,(1.75,0,1000,1))
        self.assertEqual(history.cursor.wire,(1,0,500,1))
        self.now+=200_000_000
        payload['source_sequence']=2;payload['position'][3]=0
        self.assertTrue(self.bridge.receive(payload))
        self.assertEqual(self.bridge.player_sample(*SCOPE)['position'][3],0)
        self.assertEqual(history.rows[-1].physical[3],0)
        with self.assertRaises(HistoryPaused)as caught:history.prepare_until(self.now-100_000_000)
        self.assertEqual(caught.exception.reason,'layer-change')
        self.assertEqual(history.cursor.physical[3],1)

    def test_200ms_samples_sparse_poll_keeps_excursion_and_local_100ms_ticks(self):
        a=self.anchor(-200);self.receive(a.received_ns+200_000_000,200);self.receive(a.received_ns+400_000_000,-200)
        batch=self.history.prepare();self.assertEqual([s.physical[0]for s in batch.samples],[-200,200,-200])
        ticks=batch.flower_ticks(origin_ns=a.received_ns,first_index=1)
        self.assertEqual([t['physical'][0]for t in ticks],[0,200,0,-200])
        self.assertEqual([t['source']for t in ticks],['LOCAL-linear-interpolation','server-received-sample']*2)
        self.assertEqual(sum(abs(t['physical'][0])<=50 for t in ticks),2)
        self.assertEqual([(a.physical[0],b.physical[0])for a,b in batch.segments()],[(-200,200),(200,-200)])
        self.assertEqual(batch.samples[0].physical,batch.after.physical)

    def test_jitter_preserves_all_real_knots_and_tick_grid(self):
        a=self.anchor();times=(180_000_000,410_000_000,640_000_000)
        for i,t in enumerate(times):self.receive(a.received_ns+t,100*(i+1))
        batch=self.history.prepare();ticks=batch.flower_ticks(origin_ns=a.received_ns,first_index=1)
        self.assertEqual(len(batch.segments()),3);self.assertEqual(len(ticks),6)
        self.assertEqual([t['at']-a.received_ns for t in ticks],list(range(100_000_000,700_000_000,100_000_000)))
        self.assertTrue(all(t['source']=='LOCAL-linear-interpolation'for t in ticks))
        self.assertAlmostEqual(ticks[0]['physical'][0],100/1.8)

    def test_gap_exact_limit_passes_but_one_ns_over_pauses_without_skip(self):
        a=self.anchor();self.receive(a.received_ns+500_000_000,100)
        batch=self.history.prepare();self.history.commit(batch,lambda:None);cursor=self.history.cursor
        self.receive(cursor.received_ns+500_000_001,200)
        self.paused('sample-gap',self.history.prepare);self.assertIs(self.history.cursor,cursor)
        self.receive(cursor.received_ns+700_000_001,300)
        self.paused('sample-gap',self.history.prepare);self.assertIsNone(self.history.pending)

    def test_missing_right_endpoint_and_outside_bracket_never_extrapolate(self):
        a=self.anchor();self.now+=10*SECOND
        self.paused('await-next-sample',self.history.prepare)
        self.now=a.received_ns+200_000_000;self.receive(self.now,100);batch=self.history.prepare()
        self.paused('outside-covered-interval',lambda:batch.position_at(self.now+1))
        self.paused('outside-covered-interval',lambda:batch.position_at(a.received_ns-1))

    def test_same_time_identical_receipts_have_distinct_sequence_no_duplicate_time(self):
        a=self.anchor(100);b=self.receive(a.received_ns,100);c=self.receive(a.received_ns+200_000_000,100)
        self.assertEqual((a.sequence,b.sequence,c.sequence),(1,2,3))
        batch=self.history.prepare();self.assertEqual(len(batch.samples),3);self.assertEqual(len(batch.segments()),1)
        self.assertEqual(batch.position_at(a.received_ns)['sequences'],(2,))
        self.assertEqual(len(batch.flower_ticks(origin_ns=a.received_ns,first_index=1)),2)

    def test_same_time_different_positions_pause_instead_of_inventing_speed(self):
        a=self.anchor();self.receive(a.received_ns,1)
        self.paused('same-time-conflicting-position',self.history.prepare)
        self.assertIs(self.history.cursor,a)

    def test_repeated_coordinates_at_later_time_are_stationary_observations(self):
        a=self.anchor(7);self.receive(a.received_ns+200_000_000,7);self.receive(a.received_ns+400_000_000,7)
        batch=self.history.prepare();self.assertEqual(len(batch.samples),3)
        self.assertEqual([t['physical'][0]for t in batch.flower_ticks(origin_ns=a.received_ns,first_index=1)],[7]*4)

    def test_action_cut_waits_for_real_right_endpoint_and_retains_later_motion(self):
        a=self.anchor(-200);cut=a.received_ns+100_000_000
        self.paused('await-next-sample',lambda:self.history.prepare_until(cut))
        self.receive(a.received_ns+200_000_000,200)
        self.receive(a.received_ns+400_000_000,-200)
        batch=self.history.prepare_until(cut)
        self.assertEqual(batch.after.received_ns,cut)
        self.assertEqual(batch.after.physical[0],0)
        self.assertEqual(batch.after.sequence,a.sequence)
        point=batch.position_at(cut)
        self.assertEqual((point['source'],point['sequences']),('LOCAL-linear-interpolation',(1,2)))
        self.assertEqual(batch.position_at(cut-50_000_000)['sequences'],(1,2))
        self.assertEqual(len(batch.flower_ticks(origin_ns=a.received_ns,first_index=1)),1)
        self.history.commit(batch,lambda:None)
        tail=self.history.prepare()
        self.assertEqual([s.received_ns-a.received_ns for s in tail.samples],[100_000_000,200_000_000,400_000_000])
        self.assertEqual([t['physical'][0]for t in tail.flower_ticks(origin_ns=a.received_ns,first_index=2)],[200,0,-200])
        self.assertEqual(tail.position_at(cut)['source'],'LOCAL-linear-interpolation')

    def test_action_cut_at_exact_sample_consumes_same_time_receipts_without_extrapolation(self):
        a=self.anchor();self.receive(a.received_ns+200_000_000,100)
        b=self.receive(a.received_ns+200_000_000,100)
        self.receive(a.received_ns+400_000_000,200)
        batch=self.history.prepare_until(b.received_ns)
        self.assertIs(batch.after,b)
        self.assertEqual(batch.position_at(b.received_ns)['source'],'server-received-sample')
        self.history.commit(batch,lambda:None)
        self.paused('boundary-already-consumed',lambda:self.history.prepare_until(b.received_ns))
        self.paused('await-right-endpoint',lambda:self.history.prepare_until(a.received_ns+500_000_000))
        self.assertEqual([s.sequence for s in self.history.prepare().samples],[3,4])

    def test_repeated_action_cuts_in_one_real_interval_preserve_source_and_tick_grid(self):
        a=self.anchor(-250);self.receive(a.received_ns+500_000_000,250)
        points=[]
        for i in range(1,5):
            batch=self.history.prepare_until(a.received_ns+i*100_000_000)
            self.assertEqual(batch.after.sequence,a.sequence)
            self.assertEqual(batch.after.interpolated_from,(1,2))
            self.assertEqual(batch.position_at(a.received_ns+i*100_000_000-1)['sequences'],(1,2))
            ticks=batch.flower_ticks(origin_ns=a.received_ns,first_index=i)
            self.assertEqual(len(ticks),1);points.append(ticks[0]['physical'][0])
            self.history.commit(batch,lambda:None)
        self.assertEqual(points,[-150,-50,50,150])
        tail=self.history.prepare();self.assertIsNone(tail.after.interpolated_from)
        self.assertEqual(tail.flower_ticks(origin_ns=a.received_ns,first_index=5)[0]['physical'][0],250)
        self.history.commit(tail,lambda:None)
        self.assertEqual(self.history.cursor.sequence,2)

    def test_action_cut_validates_its_bracket_and_does_not_hide_future_source_gap(self):
        a=self.anchor();self.receive(a.received_ns+200_000_000,100)
        self.receive(a.received_ns+900_000_000,200)
        batch=self.history.prepare_until(a.received_ns+100_000_000)
        self.history.commit(batch,lambda:None)
        batch=self.history.prepare_until(a.received_ns+200_000_000)
        self.history.commit(batch,lambda:None)
        self.paused('sample-gap',lambda:self.history.prepare_until(a.received_ns+300_000_000))
        self.assertEqual(self.history.cursor.received_ns,a.received_ns+200_000_000)

    def test_action_cut_store_failure_pins_original_boundary_and_preserves_actual_tail(self):
        with tempfile.TemporaryDirectory()as directory:
            store=PurchaseStore(Path(directory)/'cut.mall.json',ACTOR,{},initial_powers={0:(100,100),1:(100,100)})
            store._commit(copy.deepcopy(store.state));before=store.state;raw=store.path.read_bytes()
            a=self.anchor();self.receive(a.received_ns+200_000_000,200)
            cut=a.received_ns+100_000_000;batch=self.history.prepare_until(cut)
            draft=copy.deepcopy(store.state);draft.powers[0]=(90,100)
            with patch('native_purchase_store.os.replace',side_effect=OSError('action-boundary')):
                with self.assertRaises(OSError):self.history.commit(batch,lambda:store._commit(draft))
            self.assertIs(store.state,before);self.assertEqual(store.path.read_bytes(),raw)
            self.assertIs(self.history.cursor,a)
            self.receive(a.received_ns+400_000_000,400)
            self.assertIs(self.history.prepare_until(cut),batch)
            self.paused('different-pending-boundary',lambda:self.history.prepare_until(cut+1))
            self.history.commit(batch,lambda:store._commit(draft))
            self.assertEqual(PurchaseStore(store.path,ACTOR,{}).state.powers[0],(90,100))
            self.assertEqual([s.sequence for s in self.history.prepare().samples],[1,2,3])

    def test_action_cut_rejects_bad_boundary_and_invalid_source_before_any_commit(self):
        a=self.anchor()
        for invalid in(True,-1,1.5):
            with self.assertRaises(ValueError):self.history.prepare_until(invalid)
        self.paused('boundary-already-consumed',lambda:self.history.prepare_until(a.received_ns))
        self.receive(a.received_ns+500_000_001,100)
        self.paused('sample-gap',lambda:self.history.prepare_until(a.received_ns+1))
        self.assertIsNone(self.history.pending)

    def test_action_cut_checks_all_right_endpoint_receipts_before_interpolating(self):
        a=self.anchor();self.receive(a.received_ns+200_000_000,100)
        self.receive(a.received_ns+200_000_000,100)
        batch=self.history.prepare_until(a.received_ns+100_000_000)
        self.assertEqual(batch.after.physical[0],50)
        self.assertEqual(batch.after.interpolated_from,(1,3))
        self.history.commit(batch,lambda:None)
        self.history.commit(self.history.prepare(),lambda:None)
        self.receive(a.received_ns+400_000_000,200)
        self.receive(a.received_ns+400_000_000,201)
        self.paused('same-time-conflicting-position',lambda:self.history.prepare_until(a.received_ns+300_000_000))
        self.assertIsNone(self.history.pending)

    def test_received_clock_never_uses_payload_time_or_goes_backwards(self):
        a=self.anchor();p=dict(self.payload(2),received_ns=1,sequence=800)
        self.now+=200_000_000;b=self.history.append_validated(p,epoch=self.epoch)
        self.assertEqual((b.received_ns,b.sequence),(self.now,2))
        self.now-=1;self.paused('receive-clock-regressed',lambda:self.history.append_validated(p,epoch=self.epoch))
        self.assertEqual(self.history.sequence,2)

    def test_overwritten_anchor_is_safe_if_every_new_sample_is_retained(self):
        self.history=PositionHistory(capacity=2,clock_ns=lambda:self.now);self.epoch=self.history.begin_epoch(SCOPE)
        a=self.anchor();self.receive(a.received_ns+200_000_000,1);self.receive(a.received_ns+400_000_000,2)
        self.assertEqual([s.sequence for s in self.history.rows],[2,3])
        self.assertEqual([s.sequence for s in self.history.prepare().samples],[1,2,3])

    def test_overwritten_unconsumed_sample_pauses_and_memory_is_bounded(self):
        self.history=PositionHistory(capacity=3,clock_ns=lambda:self.now);self.epoch=self.history.begin_epoch(SCOPE)
        a=self.anchor()
        for i in range(1,9):self.receive(a.received_ns+i*200_000_000,i)
        error=self.paused('history-truncated',self.history.prepare)
        self.assertEqual(error.facts,dict(expected=2,oldest_available=7));self.assertEqual(len(self.history.rows),3)
        self.assertIs(self.history.cursor,a)

    def test_pinned_batch_survives_overwrite_but_later_lost_tail_is_explicit(self):
        self.history=PositionHistory(capacity=2,clock_ns=lambda:self.now);self.epoch=self.history.begin_epoch(SCOPE)
        a=self.anchor();self.receive(a.received_ns+200_000_000,1);batch=self.history.prepare()
        for i in range(2,7):self.receive(a.received_ns+i*200_000_000,i)
        self.assertIs(self.history.prepare(),batch);self.history.commit(batch,lambda:None)
        self.assertEqual(self.history.cursor.sequence,2);self.assertEqual(len(self.history.rows),2)
        self.paused('history-truncated',self.history.prepare)

    def test_original_store_failure_keeps_same_batch_disk_and_cursor_then_retries(self):
        with tempfile.TemporaryDirectory()as directory:
            store=PurchaseStore(Path(directory)/'position.mall.json',ACTOR,{},initial_powers={0:(100,100),1:(100,100)},mono_clock=lambda:self.now/SECOND)
            store._commit(copy.deepcopy(store.state))
            a=self.anchor();self.receive(a.received_ns+200_000_000,200);batch=self.history.prepare()
            before=copy.deepcopy(store.state);disk=store.path.read_bytes();draft=copy.deepcopy(store.state);draft.powers[0]=(90,100)
            with patch('native_purchase_store.os.replace',side_effect=OSError('history Store')):
                with self.assertRaisesRegex(OSError,'history Store'):self.history.commit(batch,lambda:store._commit(draft))
            self.assertEqual(store.state,before);self.assertEqual(store.path.read_bytes(),disk);self.assertIs(self.history.cursor,a)
            self.receive(a.received_ns+400_000_000,400);self.assertIs(self.history.prepare(),batch)
            with patch.object(store,'_commit',wraps=store._commit)as writer:self.history.commit(batch,lambda:store._commit(draft))
            self.assertEqual(writer.call_count,1);self.assertEqual(store.state.powers[0],(90,100));self.assertIs(self.history.cursor,batch.after)
            self.assertEqual([s.sequence for s in self.history.prepare().samples],[2,3])

    def test_new_sample_during_store_is_retained_without_blocking_receive(self):
        a=self.anchor();self.receive(a.received_ns+200_000_000,1);batch=self.history.prepare();arrived=threading.Event();errors=[]
        def receive_during_store():
            try:self.receive(a.received_ns+400_000_000,2)
            except Exception as error:errors.append(error)
            finally:arrived.set()
        def write_store():
            worker=threading.Thread(target=receive_during_store);worker.start()
            self.assertTrue(arrived.wait(2));worker.join();self.assertEqual(errors,[])
            self.assertIs(self.history.cursor,a)
        self.history.commit(batch,write_store)
        self.assertEqual([s.sequence for s in self.history.prepare().samples],[2,3])

    def test_scene_switch_serializes_with_store_and_old_batch_cannot_reenter(self):
        a=self.anchor();self.receive(a.received_ns+200_000_000,1);batch=self.history.prepare()
        entered=threading.Event();finished=threading.Event();worker=None
        def reset():entered.set();self.history.begin_epoch(SCOPE);finished.set()
        def write_store():
            nonlocal worker
            worker=threading.Thread(target=reset);worker.start();self.assertTrue(entered.wait(2))
            self.assertFalse(finished.is_set());self.assertEqual(self.history.epoch,self.epoch)
        self.history.commit(batch,write_store);worker.join(2);self.assertTrue(finished.is_set())
        self.assertIsNone(self.history.cursor);self.paused('stale-prepared-batch',lambda:self.history.commit(batch,lambda:self.fail('must not write')))

    def test_disconnect_and_same_scope_rebind_require_new_source_epoch(self):
        a=self.anchor();self.history.begin_epoch(None);self.bridge.deactivate()
        self.assertFalse(self.bridge.receive(self.payload()))
        self.paused('wrong-source-epoch-or-scope',lambda:self.history.append_validated(self.payload(),epoch=self.epoch))
        self.bridge.activate(*SCOPE);new_epoch=self.history.begin_epoch(SCOPE)
        # 现有桥无法识别同scope旧包，候选要求来源回显新epoch。
        self.assertTrue(self.bridge.receive(self.payload()))
        self.paused('wrong-source-epoch-or-scope',lambda:self.history.append_validated(self.payload(),epoch=self.epoch))
        self.assertIsNone(self.history.cursor);self.assertEqual(len(self.history.rows),0)
        self.epoch=new_epoch;self.receive(a.received_ns+100*SECOND,100)
        self.history.commit(self.history.prepare_anchor(),lambda:None)
        self.assertEqual(self.history.cursor.sequence,2)

    def test_failed_anchor_preserves_same_sample_and_cannot_implicitly_reanchor(self):
        self.receive(self.now,1);batch=self.history.prepare_anchor()
        def failing():raise OSError('anchor')
        with self.assertRaises(OSError):self.history.commit(batch,failing)
        self.receive(self.now+200_000_000,2);self.assertIs(self.history.prepare_anchor(),batch)
        self.history.commit(batch,lambda:None)
        with self.assertRaisesRegex(ValueError,'重锚'):self.history.prepare_anchor()
        self.assertEqual([s.sequence for s in self.history.prepare().samples],[1,2])

    def test_batch_is_immutable_and_identity_prevents_repeated_consumption(self):
        a=self.anchor();p=self.payload(50);self.now+=200_000_000;b=self.history.append_validated(p,epoch=self.epoch)
        p['physical_position'][0]=999;self.assertEqual(b.physical[0],50);batch=self.history.prepare()
        with self.assertRaises(FrozenInstanceError):batch.samples=()
        self.paused('stale-prepared-batch',lambda:self.history.commit(replace(batch),lambda:self.fail('forged batch')))
        self.history.commit(batch,lambda:None)
        self.paused('stale-prepared-batch',lambda:self.history.commit(batch,lambda:self.fail('duplicate batch')))

    def test_tick_boundary_after_commit_is_not_replayed(self):
        a=self.anchor();self.receive(a.received_ns+200_000_000,20);batch=self.history.prepare()
        self.assertEqual(len(batch.flower_ticks(origin_ns=a.received_ns,first_index=1)),2);self.history.commit(batch,lambda:None)
        self.receive(a.received_ns+400_000_000,40);batch=self.history.prepare()
        self.paused('tick-already-before-cursor',lambda:batch.flower_ticks(origin_ns=a.received_ns,first_index=2))
        self.assertEqual([p['at']-a.received_ns for p in batch.flower_ticks(origin_ns=a.received_ns,first_index=3)],[300_000_000,400_000_000])

    def test_same_time_conflict_arriving_during_commit_pauses_next_batch(self):
        a=self.anchor();self.receive(a.received_ns+200_000_000,20);batch=self.history.prepare()
        self.history.commit(batch,lambda:self.receive(self.now,99))
        self.assertIs(self.history.cursor,batch.after)
        self.paused('same-time-conflicting-position',self.history.prepare)

    def test_party_reader_keeps_unconsumed_same_time_samples_until_local_commit(self):
        a=self.anchor()
        for _ in range(2):self.receive(a.received_ns)
        self.history.retain_reader(self,a.received_ns)
        end=self.receive(a.received_ns+200_000_000,20)
        batch=self.history.prepare_until(end.received_ns)
        self.assertEqual([s.sequence for s in batch.samples],[1,2,3,4])
        self.history.commit(batch,lambda:None)
        self.history.retain_reader(self,end.received_ns)
        self.assertEqual(tuple(self.history.rows),(end,))

    def test_party_reader_cannot_prune_a_conflicting_same_time_sample(self):
        a=self.anchor()
        self.receive(a.received_ns,99)
        self.receive(a.received_ns)
        self.history.retain_reader(self,a.received_ns)
        self.paused('same-time-conflicting-position',self.history.prepare)

    def test_stale_scene_actor_map_never_enter_history(self):
        self.anchor();before=tuple(self.history.rows)
        for changes in(dict(scene='old-scene'),dict(actor=str(ACTOR+1)),dict(map_id=11618)):
            p=dict(self.payload(),**changes)
            self.paused('wrong-source-epoch-or-scope',lambda:self.history.append_validated(p,epoch=self.epoch))
        self.assertEqual(tuple(self.history.rows),before);self.assertEqual(self.history.sequence,1)


if __name__=='__main__':unittest.main(verbosity=2)

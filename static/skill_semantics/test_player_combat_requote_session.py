"""真实双Coordinator受方重新报价；合法状态更新不能让已付款主击无效果。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics import test_player_combat_session as fixture


class PlayerCombatRequoteSessionTests(unittest.TestCase):
    def setUp(self):
        self.f=fixture.PlayerCombatSessionTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.a=self.f.a;self.b=self.f.b;self.f.duel()

    def submit(self):
        raw,_=self.f.cast();self.a.pump()
        jobs=list(self.f.service.transfers.jobs.values());self.assertEqual(len(jobs),1)
        self.assertEqual(jobs[0].status,'pending')
        return raw,jobs[0]

    def set_receiver_hp(self,value):
        def write():
            entry=self.b.c.active[0].entry_skills
            draft=copy.deepcopy(self.b.store.state);draft.powers[0]=(value,draft.powers[0][1])
            self.b.store._commit(draft);self.b.c.active[2]._restore()
            self.assertIs(self.b.c.active[0].entry_skills,entry)
            return tuple(self.b.store.state.powers[0])
        return self.b.call(write)

    def receiver_liyuan(self):
        self.b.dispatch(fixture.skill_request(18106001,70,0,actor=self.b.role['actor_id'],direction=0.))
        self.assertTrue(self.b.call(lambda:self.b.e.last_result['accepted']))

    def assert_source_gain(self):
        powers=self.a.state()['powers']
        self.assertEqual(powers[9][0],30);self.assertEqual(powers[3][0],25)

    def assert_refused(self,job,hp):
        self.assertFalse(job.target_committed);self.assertFalse(job.ack.accepted)
        self.assertEqual(self.b.state()['hp'],hp)
        powers=self.a.state()['powers']
        self.assertEqual(powers[9][0],20);self.assertEqual(powers[3][0],20)

    @staticmethod
    def quotation_spy(quoted):
        import native_player_combat_receiver as receiver
        original=receiver.prepare
        def observe(*args,**kwargs):
            draft=original(*args,**kwargs)
            quoted.append(dict(store=draft.store,rng=copy.deepcopy(kwargs['rng_state']),value=copy.deepcopy(draft.value)))
            return draft
        return patch.object(receiver,'prepare',side_effect=observe)

    @staticmethod
    def player_commits(writer,quoted):
        # 实际普通poll还会写离渊阶段或资源4；只统计该Request真实报价的Store草稿。
        return [call for call in writer.call_args_list if any(call.args[0]is q['store']for q in quoted)]

    def test_liyuan_between_original_phases_requotes_zero_damage_and_duplicate_gains_once(self):
        self.receiver_liyuan();self.f.flush(2)
        hp=self.b.state()['hp'];quoted=[]
        with self.quotation_spy(quoted),patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:
            raw,job=self.submit();self.f.flush(4)
            self.assertTrue(job.ack.accepted,job.ack.error)
            self.assertTrue(job.ack.value['hit']);self.assertEqual(job.ack.value['plan']['damage'],0)
            self.assertEqual(self.b.state()['hp'],hp);self.assert_source_gain()
            self.assertEqual(len(self.player_commits(writer,quoted)),1)
            self.a.dispatch(raw);self.f.flush(2)
            self.assertEqual(len(self.player_commits(writer,quoted)),1);self.assert_source_gain()
            self.assertEqual(self.b.state()['hp'],hp)
        self.assertEqual(len(quoted),1)

    def test_receiver_same_entry_store_hp_change_requotes_from_current_hp(self):
        _,job=self.submit();hp=self.set_receiver_hp(self.b.state()['hp'][1]//2);quoted=[]
        with self.quotation_spy(quoted),patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:self.f.flush(4)
        self.assertTrue(job.ack.accepted,job.ack.error);plan=job.ack.value['plan']
        self.assertEqual(tuple(plan['expected_hp']),hp);self.assertGreater(plan['damage'],0)
        self.assertEqual(self.b.state()['hp'][0],hp[0]-plan['damage'])
        self.assertEqual(len(self.player_commits(writer,quoted)),1);self.assertEqual(len(quoted),1);self.assert_source_gain()

    def test_receiver_moves_outside_original_range_before_quote_is_refused(self):
        _,job=self.submit();hp=self.b.state()['hp'];quoted=[]
        self.b.x=self.a.x+2101;self.b.call(self.b.sample)
        with self.quotation_spy(quoted),patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:self.f.flush(4)
        self.assert_refused(job,hp);self.assertEqual(quoted,[])
        self.assertEqual(len(self.player_commits(writer,quoted)),0)

    def test_receiver_committed_scene_change_before_quote_is_refused(self):
        from native_travel_catalog import route
        _,job=self.submit();hp=self.b.state()['hp']
        self.b.call(lambda:self.b.c.transfer_scene(route(39)['location'],prepare=False))
        self.a.pump();self.a.pump()
        self.assert_refused(job,hp);self.assertFalse(self.f.service.relations.duels)

    def test_failed_store_retry_requotes_new_hp_and_liyuan_with_same_rng_then_commits_once(self):
        quoted=[]
        raw,job=self.submit();rng=copy.deepcopy(job.request.payload['rng'])
        with self.quotation_spy(quoted):
            with patch.object(self.b.store,'_commit',side_effect=OSError('receiver first quote storage failure')):
                self.b.pump()
            self.assertEqual(job.status,'pending');self.assertIsNone(job.ack)
            self.assertEqual(self.a.call(lambda:self.a.c.world_mobs.rng.getstate()),rng)
            self.assertEqual(len(quoted),1);self.assertGreater(quoted[0]['value']['plan']['damage'],0)
            hp=self.set_receiver_hp(self.b.state()['hp'][1]//2);self.receiver_liyuan()
            with patch.object(self.b.store,'_commit',wraps=self.b.store._commit)as writer:
                self.f.advance(.26);self.f.flush(4)
                self.assertTrue(job.ack.accepted,job.ack.error)
                self.assertEqual(len(self.player_commits(writer,quoted)),1)
                self.a.dispatch(raw);self.f.flush(2);self.assertEqual(len(self.player_commits(writer,quoted)),1)
        self.assertEqual(len(quoted),2);self.assertEqual([q['rng']for q in quoted],[rng,rng])
        self.assertEqual(quoted[0]['value']['after_rng'],quoted[1]['value']['after_rng'])
        self.assertEqual(tuple(job.ack.value['plan']['expected_hp']),hp)
        self.assertTrue(job.ack.value['hit']);self.assertEqual(job.ack.value['plan']['damage'],0)
        self.assertEqual(self.b.state()['hp'],hp);self.assert_source_gain()
        self.assertEqual(self.a.call(lambda:self.a.c.world_mobs.rng.getstate()),job.ack.value['after_rng'])


if __name__=='__main__':unittest.main()

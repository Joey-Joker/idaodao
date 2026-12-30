"""五韵五次实际输入与共享谢晋唯一受方 Store 回归。"""
import copy
from unittest.mock import patch

from static.skill_semantics.test_longshou_party_entry import LongshouPartyCase,skill_request
from native_yihua_wuyun_charge import ROOT,STAGES


class WuyunSharedTests(LongshouPartyCase):
    career_pair=(9,9)

    def ready(self):
        for owner in(self.a,self.b):
            def enable(owner=owner):
                owner.c.profile['_description_semantics_enabled']=True
                owner.e.update_profile(owner.c.profile)
            owner.call(enable)
        self.enter_pair()
        boss=self.a.dungeon_state()['boss']
        x,y,_,layer=boss['physical']
        self.record(self.b,self.b.at(round(x-100),round(y),layer));self.flush(2)
        return boss['actor']

    def issue(self,actor,index,*,prepare_only=False):
        raw=skill_request(ROOT,9300+index,actor,actor=self.b.role['actor_id'],direction=0.)
        self.record(self.b,self.b.dispatch(raw))
        for _ in range(40):
            self.now+=.05
            for owner in(self.a,self.b):owner.call(owner.sample)
            self.record(self.b,self.b.pump())
            job=self.a.call(lambda:self.a.c.shared_npc.encounter.combat_active)
            if prepare_only and job is not None and job['status']=='prepared':return raw,job
            self.record(self.a,self.a.pump());self.record(self.b,self.b.pump())
            result=self.b.call(lambda:copy.deepcopy(self.b.e.last_result))
            if result.get('accepted') and self.b.call(lambda:self.b.e.pending is None):break
        self.assertTrue(result.get('accepted'),(result,self.b.events[-20:]))
        self.assertEqual(result['flow'],9300+index)
        self.assertIsNone(self.b.call(lambda:self.b.e.pending),(index,self.b.events[-20:]))
        if index<4:
            eligible=self.b.call(lambda:__import__('native_changsheng_five_source')._rows(self.b.e)[ROOT].eligible_at)
            if self.now<eligible:self.advance(eligible-self.now+.00001)
        self.flush(2)
        return raw,None

    def test_fifth_shared_target_store_failure_retries_then_replay_is_idempotent(self):
        actor=self.ready()
        for index in range(4):self.issue(actor,index)
        before=self.a.dungeon_state()
        self.assertEqual(before['boss'].get('career_control_until',0),0)
        raw,job=self.issue(actor,4,prepare_only=True)
        self.assertEqual(job['status'],'prepared')
        self.assertTrue(job['event'].endswith(f':{STAGES[-1]}'),job['event'])
        with patch.object(self.a.store,'_commit',side_effect=OSError('五韵共享第五段受方写盘失败'))as commit:
            self.record(self.a,self.a.pump())
            self.assertEqual(commit.call_count,1)
        failed=self.a.dungeon_state()
        self.assertEqual(failed['boss']['hp'],before['boss']['hp'])
        self.assertEqual(failed['file'],before['file'])
        self.assertEqual(failed['boss'].get('career_control_until',0),0)
        # 受方写盘失败后等待超过原压制时长；成功提交才开始实际控制。
        self.now+=1.2
        for owner in(self.a,self.b):owner.call(owner.sample)
        self.flush(4)
        after=self.a.dungeon_state()
        self.assertLess(after['boss']['hp'][0],before['boss']['hp'][0])
        remaining=after['boss']['career_control_until']-self.now
        self.assertAlmostEqual(remaining,1.)
        self.assertTrue(self.b.call(lambda:self.b.e.controlled(actor)))
        self.assertTrue(any(v.startswith(f'shared:phase:{ROOT}:9304:')for v in after['context']['casts']))
        self.record(self.b,self.b.dispatch(raw));self.flush(3)
        replay=self.a.dungeon_state()
        self.assertEqual(replay['boss']['hp'],after['boss']['hp'])
        self.assertEqual(replay['boss']['career_control_until'],after['boss']['career_control_until'])
        self.advance(1.01);self.flush(2)
        self.assertFalse(self.b.call(lambda:self.b.e.controlled(actor)))

    def test_shared_receiver_new_immunity_before_commit_rejects_only_suppression(self):
        actor=self.ready()
        for index in range(4):self.issue(actor,index)
        before=self.a.dungeon_state()['boss']['hp']
        raw,job=self.issue(actor,4,prepare_only=True)
        self.a.call(lambda:self.a.c.dungeon.boss.update(control_immune=True))
        self.flush(4)
        after=self.a.dungeon_state()
        self.assertLess(after['boss']['hp'][0],before[0])
        self.assertEqual(after['boss'].get('career_control_until',0),0)
        self.assertNotIn('wuyun_suppression_until',after['boss'])
        self.assertFalse(self.b.call(lambda:self.b.e.controlled(actor)))
        self.record(self.b,self.b.dispatch(raw));self.flush(3)
        self.assertEqual(self.a.dungeon_state()['boss']['hp'],after['boss']['hp'])


if __name__=='__main__':
    import unittest
    unittest.main()

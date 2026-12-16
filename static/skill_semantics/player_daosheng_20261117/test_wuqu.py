"""武曲真实受方安装与完整伤害报价；不同来袭来源的独立契约另行验证。"""
import copy,unittest
from unittest.mock import patch
from static.skill_semantics.player_daosheng_20261117 import test_main as fixture
from static.skill_semantics.player_daosheng_20261117 import test_boundaries as boundaries
from static.world_mobs.test_world_mob_runtime import request
from native_player_combat_skills import HEGUANG,WEIMING
import native_player_combat_daosheng_wuqu as wuqu


class DaoshengWuquTests(unittest.TestCase):
    def setUp(self):
        self.x=fixture.PlayerDaoshengTests();self.x.setUp();self.addCleanup(self.x.doCleanups)

    def ready(self,*,miss=False):
        x=self.x
        boundaries.select_knack(x,44502,18105100)
        def source():
            profile=copy.deepcopy(x.a.c.profile)
            profile['fight'][37]=0 if miss else 1000
            return x.a.c.sync_shenbing_profile(profile)
        def target():
            profile=copy.deepcopy(x.b.c.profile);profile['fight'][38]=750
            return x.b.c.sync_shenbing_profile(profile)
        for owner,change in((x.a,source),(x.b,target)):
            for packet in owner.call(change):owner.send(packet)
        x.target_hp(50000);x.flush(2);x.duel()
        # 原计算器：seed3命中且格挡；seed23低命中MISS，不替换计算器。
        x.a.call(lambda:x.a.c.world_mobs.rng.seed(23 if miss else 3))

    def no_source_mark(self):
        state=self.x.a.state()['entry']
        statuses=state['career_semantics']['0']['statuses']
        self.assertFalse(any(key.startswith('cannot_block:')for key in statuses))
        self.assertNotIn(wuqu.KEY,state.get('status',{}))
        self.assertIsNone(self.x.a.call(lambda:getattr(self.x.a.e,wuqu.ATTR,None)))

    def target_mark(self):
        x=self.x
        def inspect():
            e=x.b.e;lease=getattr(e,wuqu.ATTR)
            self.assertIs(type(lease),wuqu.Lease)
            self.assertIs(lease.entry,e);self.assertIs(lease.owner,x.b.c.world_mobs)
            row=e.state['status'][wuqu.KEY]
            self.assertEqual(row,lease.row);self.assertEqual(row['source_actor'],x.a.e.actor)
            self.assertEqual(row['until']-row['since'],3.)
            return copy.deepcopy(row)
        return x.b.call(inspect)

    def followup(self,root,flow):
        x=self.x;before=len(x.service.transfers.jobs)
        x.a.dispatch(request(root,flow,x.b.e.actor,actor=x.a.e.actor,direction=0.))
        self.assertTrue(x.a.call(lambda:x.a.e.last_result['accepted']),x.a.events[-8:])
        for _ in range(20):
            x.ground();x.flush()
            jobs=list(x.service.transfers.jobs.values())
            if len(jobs)>before and jobs[-1].status=='settled':
                self.assertTrue(jobs[-1].ack.accepted)
                return jobs[-1]
            x.advance(.1)
        self.fail(('武曲后续主击未完成',root,x.a.events[-8:],x.b.events[-8:]))

    def test_only_later_hit_uses_receiver_cannot_block_and_expiry_restores_block(self):
        x=self.x;self.ready();x.cast(941);job=x.settle();first=job.ack.value['plan']['hits'][0]
        self.assertTrue(first['hit']);self.assertEqual(first['block_chance'],.75);self.assertTrue(first['blocked'])
        row=self.target_mark();self.assertEqual(row['request'],job.request.token)
        self.no_source_mark()
        next_job=self.followup(HEGUANG,942);hit=next_job.ack.value['plan']['hits'][0]
        self.assertTrue(hit['hit']);self.assertFalse(hit['blocked']);self.assertEqual(hit['block_chance'],0.)
        self.assertIs(next_job.ack.value['source_modifiers']['unblockable'],False)
        self.no_source_mark();self.assertEqual(self.target_mark(),row)
        x.advance(row['until']-x.now+.01)
        expired=self.followup(WEIMING,943)
        self.assertIs(expired.ack.value['source_modifiers']['unblockable'],False)
        self.assertEqual(expired.ack.value['plan']['hits'][0]['block_chance'],.75)

    def test_liyuan_keeps_actual_hit_and_prevents_hp_and_dingli_loss(self):
        x=self.x;self.ready()
        x.b.x+=301;x.advance(.01)
        x.b.dispatch(request(18106001,940,0,actor=x.b.e.actor,direction=0.));x.flush(2)
        self.assertTrue(x.b.call(lambda:x.b.e.last_result['accepted']))
        x.b.x-=301;x.advance(.01)
        target=x.b.state();x.cast(941);job=x.settle()
        plan=job.ack.value['plan']
        self.assertTrue(plan['hits'][0]['hit'])
        self.assertEqual((plan['damage'],plan['dingli_damage']),(0,0))
        self.assertEqual(x.b.state()['hp'],target['hp'])
        self.assertEqual(x.b.state()['powers'][3],target['powers'][3])
        self.assertEqual(self.target_mark()['request'],job.request.token)

    def test_failed_then_slow_store_installs_full_three_seconds_once(self):
        x=self.x;self.ready();x.cast(944)
        for _ in range(10):
            x.ground();x.a.pump()
            if x.a.call(lambda:x.a.c.player_combat.tx.active is not None):break
        self.assertTrue(x.a.call(lambda:x.a.c.player_combat.tx.active is not None))
        job=next(iter(x.service.transfers.jobs.values()));before=x.b.state()
        with patch.object(x.b.store,'_commit',side_effect=OSError('武曲受方写盘失败')):x.b.pump()
        self.assertFalse(job.target_committed);self.assertIsNone(job.ack)
        self.assertEqual(x.b.state()['file'],before['file'])
        self.assertNotIn(wuqu.KEY,x.b.state()['entry'].get('status',{}))
        self.assertIsNone(x.b.call(lambda:getattr(x.b.e,wuqu.ATTR,None)))
        original=x.b.store._commit;commit_times=[]
        def slow(draft):
            target_write=job.status=='target_committing'and not job.target_committed
            value=original(draft)
            if target_write:x.now+=.6;commit_times.append(x.now)
            return value
        x.now+=.26
        for owner in(x.a,x.b):owner.call(owner.sample)
        with patch.object(x.b.store,'_commit',side_effect=slow)as writer:
            x.b.pump();self.assertEqual(len(commit_times),1)
        for owner in(x.a,x.b):owner.call(owner.sample)
        x.a.pump();x.flush(2)
        self.assertEqual(job.status,'settled');self.assertTrue(job.ack.accepted)
        row=self.target_mark();self.assertEqual(row['since'],commit_times[0])
        self.assertEqual(row['until'],commit_times[0]+3.)
        x.flush(3);self.assertEqual(self.target_mark(),row);self.no_source_mark()
        x.advance(2.9)
        later=self.followup(HEGUANG,945)
        self.assertLess(later.ack.value['plan']['quoted_at'],row['until'])
        self.assertEqual(later.ack.value['plan']['hits'][0]['block_chance'],0.)
        self.assertIs(later.ack.value['source_modifiers']['unblockable'],False)

    def test_real_miss_never_installs_target_or_source_cannot_block(self):
        x=self.x;self.ready(miss=True);before=x.a.state();target=x.b.state()
        x.cast(946);job=x.settle()
        self.assertFalse(job.ack.value['plan']['hits'][0]['hit'])
        self.assertEqual(x.b.state()['hp'],target['hp'])
        self.assertEqual(x.a.state()['powers'][9],before['powers'][9])
        self.assertNotIn(wuqu.KEY,x.b.state()['entry'].get('status',{}))
        self.assertIsNone(x.b.call(lambda:getattr(x.b.e,wuqu.ATTR,None)))
        self.no_source_mark()


if __name__=='__main__':unittest.main()

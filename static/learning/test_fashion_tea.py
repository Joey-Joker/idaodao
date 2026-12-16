"""茶戏原动作书学习、空间检查、两次子动作和退出的真实Entry事务。"""
from pathlib import Path
from unittest.mock import patch
import copy,json,sys,unittest
CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static'),str(CORE/'static/learning')]
import test_fashion_spatial_cast as fixture
from literal_skill_books import material

ROOT=20201813
FIRST=20201814
SECOND=20201815
STOP=20201826


class TeaTests(unittest.TestCase):
    def start(self):
        self.case=fixture.SpatialTests();self.addCleanup(self.case.doCleanups)
        self.case.start(ROOT);self.c=self.case.c;self.e=self.case.e

    def cast(self,spell,flow):
        self.case.sample()
        output=self.c.handle_request(0x172,fixture.request(spell,flow,actor=self.case.owner))
        output+=self.c.accepted_combat(self.c.active[0].poll_replies())
        return output

    def test_real_book_root_two_children_and_exit_release_owned_pose(self):
        self.start();f=self.case
        self.assertEqual(material()['books'][2020338]['learns'],[ROOT,FIRST,SECOND,STOP])
        self.assertTrue(all(self.e.handles(sid)for sid in(ROOT,FIRST,SECOND,STOP)))
        disk=f.store.path.read_bytes();items=copy.deepcopy(f.store.state.items)
        f.queue(ROOT);output=f.finish()
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        rows=self.e.state['buffs'][str(f.owner)]
        self.assertEqual(set(rows),{'402237','402240'})
        first=self.cast(FIRST,2)
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertEqual(set(self.e.state['buffs'][str(f.owner)]),{'402238','402240'})
        second=self.cast(SECOND,3)
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertEqual(set(self.e.state['buffs'][str(f.owner)]),{'402239','402240'})
        previous=self.e.pending;old_generation=self.e.generation
        stop=self.cast(STOP,4)
        self.assertTrue(self.e.last_result['accepted'],self.e.last_result)
        self.assertEqual(self.e.state['buffs'].get(str(f.owner),{}),{})
        self.assertIsNot(self.e.pending,previous);self.assertGreater(self.e.generation,old_generation)
        self.assertEqual(f.store.state.items,items)
        before=json.loads(disk);after=json.loads(f.store.path.read_bytes())
        before.pop('saved_at');after.pop('saved_at')
        self.assertEqual(after,before)
        self.assertFalse(any(fixture.fixture.op(p)in(0x3e81,0x187,0x10cf)for p in output+first+second+stop))

    def test_failed_exit_authority_keeps_original_pose_pending_and_serial(self):
        self.start();f=self.case;f.queue(ROOT);f.finish()
        before=(self.e.state,self.e.pending,self.e.issued,self.e.serial,self.e.cancellation_serial)
        values=copy.deepcopy(before);disk=f.store.path.read_bytes();authority=self.e.authority
        def fail_commit(action,proposal):
            if action=='commit':raise OSError('tea exit authority commit failed')
            return authority(action,proposal)
        f.sample()
        with patch.object(self.e,'authority',side_effect=fail_commit):
            output=self.c.handle_request(0x172,fixture.request(STOP,8,actor=f.owner))
        self.assertFalse(self.e.last_result['accepted'])
        for current,old in zip((self.e.state,self.e.pending,self.e.issued),before[:3]):self.assertIs(current,old)
        self.assertEqual((self.e.state,self.e.pending,self.e.issued,self.e.serial,self.e.cancellation_serial),values)
        self.assertEqual(f.store.path.read_bytes(),disk)
        self.assertTrue(any(fixture.fixture.op(p)==0x17d for p in output))
        self.assertFalse(any(fixture.fixture.op(p)in(0x161,0x162,0x15f)for p in output))

    def test_failed_root_space_keeps_existing_tea_pose_and_action(self):
        self.start();f=self.case;f.queue(ROOT);f.finish();f.now+=6;f.sample()
        f.queue(ROOT,flow=9)
        before=(self.e.state,self.e.pending,self.e.serial,self.e.cancellation_serial)
        value=copy.deepcopy(before);disk=f.store.path.read_bytes()
        f.answer(cylinder=False);output=f.s.poll()
        self.assertIs(self.e.state,before[0]);self.assertIs(self.e.pending,before[1])
        self.assertEqual((self.e.state,self.e.pending,self.e.serial,self.e.cancellation_serial),value)
        self.assertEqual(f.store.path.read_bytes(),disk)
        self.assertTrue(any(fixture.fixture.op(p)==0x17d for p in output))

    def test_exit_requires_original_pose_and_does_not_consume_cooldown_when_missing(self):
        self.start();f=self.case;disk=f.store.path.read_bytes()
        output=self.c.handle_request(0x172,fixture.request(STOP,10,actor=f.owner))
        self.assertFalse(self.e.last_result['accepted'])
        self.assertIn('NeedsStatusFunc_blocked',self.e.last_result['reason'])
        self.assertNotIn(STOP,self.c.world_mobs.cooldowns)
        self.assertEqual(f.store.path.read_bytes(),disk)
        self.assertTrue(any(fixture.fixture.op(p)==0x17d for p in output))


if __name__=='__main__':unittest.main()

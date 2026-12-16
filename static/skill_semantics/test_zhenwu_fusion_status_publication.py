"""实际融合阵施放和成功翻滚的状态须随本次回包发布。"""
import unittest
from unittest.mock import patch

from native_zhenwu_fusion import FIELD, POJUN, QISHA
from static.skill_semantics import test_player_combat_zhenwu_fusion as fusion
from static.world_mobs.test_world_mob_runtime import request


class FusionStatusPublicationTests(unittest.TestCase):
    def prepare(self, serial, root):
        f = fusion.ZhenwuFusionPlayerTests()
        self.addCleanup(f.doCleanups)
        x = f.merge(serial)
        x.b.dispatch(request(root, 1890, 0, actor=x.b.e.actor, direction=0.))
        self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']))
        return x

    def published(self, x):
        return x.b.call(lambda: x.service.relations.casts.snapshots[
            x.b.c.player_combat.lease.token].state['career_semantics']['0']['statuses'].get(FIELD))

    def test_successful_cast_publishes_both_fusion_fields_before_next_poll(self):
        for serial, root in ((1, QISHA), (14, POJUN)):
            with self.subTest(root=root):
                x = self.prepare(serial, root)
                own = x.b.state()['entry']['career_semantics']['0']['statuses'][FIELD]
                self.assertEqual(self.published(x), own)

    def test_failed_roll_keeps_live_field_and_same_request_retry_publishes_end(self):
        for serial, root in ((1, QISHA), (14, POJUN)):
            with self.subTest(root=root):
                x = self.prepare(serial, root)
                x.advance(.31)
                x.flush(4)
                before = x.b.state()
                published = self.published(x)
                raw = request(1107006, 1891, 0, actor=x.b.e.actor, direction=0.)
                with patch.object(x.b.store, '_commit', side_effect=OSError('融合阵翻滚临时保存失败')):
                    x.b.dispatch(raw)
                self.assertFalse(x.b.call(lambda: x.b.e.last_result['accepted']))
                self.assertEqual(self.published(x), published)
                for key in ('entry', 'powers', 'cooldowns', 'file'):
                    self.assertEqual(x.b.state()[key], before[key], key)
                x.b.dispatch(raw)
                self.assertTrue(x.b.call(lambda: x.b.e.last_result['accepted']))
                own = x.b.state()['entry']['career_semantics']['0']['statuses'][FIELD]
                self.assertEqual(own['until'], x.now)
                self.assertEqual(self.published(x), own)
                x.b.dispatch(raw)
                self.assertEqual(self.published(x), own)


if __name__ == '__main__':
    unittest.main()

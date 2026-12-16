"""真实破穴提案不能覆盖NPC已有的强制位移路径。"""
import copy
import math
import unittest

import native_taibai_mechanics as tb
from static.skill_semantics.test_taibai_shared_debuffs import SharedTaibaiDebuffTests
from static.skill_semantics import test_taibai_current_description as description


class PoxueMotionBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        description.CurrentDescriptionTests.setUpClass()
        cls.profiles = description.CurrentDescriptionTests.profiles

    def test_private_hit_preserves_existing_forced_path(self):
        f, e = description.CurrentDescriptionTests.ready(self)
        x, y, z, layer = f.r.boss['physical']
        wx, wy, wz, wl = f.r.boss['wire']
        step = dict(path=((x, y, z, layer), (x + 100, y, z, layer)),
                    wires=((wx, wy, wz, wl), (wx + 100, wy, wz, wl)),
                    begin=f.clock(), end_at=f.clock() + .3, career_gather_direction=0., lengths=(100.,))
        f.r.boss['step'] = copy.deepcopy(step)
        description.CurrentDescriptionTests.cast(self, f, e, tb.POXUE, 6416)
        description.CurrentDescriptionTests.pump(self, f, .15)
        self.assertEqual(f.r.boss['step'], step)
        self.assertGreater(f.r.boss['taibai_poxue_until'], f.clock())

    def test_committed_slow_preserves_existing_forced_path(self):
        helper = SharedTaibaiDebuffTests()
        self.addCleanup(helper.doCleanups)
        helper.setUp()
        helper.ready()
        helper.prepare_skill_hit(tb.POXUE, 6415)
        job = helper.a.call(lambda: helper.a.c.shared_npc.encounter.combat_active)
        actor, proposal = job['payload']['patches'][0]
        node = copy.deepcopy(job['npc'])
        self.assertEqual(actor, node['actor'])
        x, y, z, layer = node['physical']
        wx, wy, wz, wl = node['wire']
        # 原共享聚拢的path/wires结构；这里只检查破穴补丁消费，不代替聚拢入口验证。
        path = ((x, y, z, layer), (x + 100, y, z, layer))
        step = dict(path=path, wires=((wx, wy, wz, wl), (wx + 100, wy, wz, wl)),
                    begin=helper.now, end_at=helper.now + .3, career_gather_direction=0.,
                    lengths=(math.dist(path[0][:2], path[1][:2]),))
        node['step'] = step
        from native_longshou_party_combat import apply_npc_patch
        after, stop = apply_npc_patch(node, job['npc'], proposal, helper.now)
        self.assertEqual(after['step'], step)
        self.assertEqual(after['taibai_poxue_until'], helper.now + 3)
        self.assertIsNone(stop)


if __name__ == '__main__':
    unittest.main(verbosity=2)

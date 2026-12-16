"""原单移动组必须接收到完整终点；四点地形检查仍独立保留。"""
import copy
import unittest

from native_career_motion_owner import _events, MotionRejected
from static.skill_semantics import test_career_motion_owner as fixture
from static.movement.roll_path_consumer_model_20261103 import group_endpoint_indexes


class SingleMotionTests(unittest.TestCase):
    cases = (
        (0, 18105001, dict(kind='movement', mode='rush_to_target', maximum_range_cm=2000, stop_distance_cm=200)),
        (1, 16103001, dict(kind='delegate_motion')),
        (1, 16112001, dict(kind='delegate_motion', direction='backward')),
    )

    @classmethod
    def setUpClass(cls):
        fixture.MotionOwnerTests.setUpClass()

    def prepare(self, career, root, action, *, middle_step=0):
        test = fixture.MotionOwnerTests()
        self.addCleanup(test.doCleanups)
        test.profiles = dict(test.profiles)
        test.profiles[career] = copy.deepcopy(test.profiles[career])
        test.profiles[career]['_description_semantics_enabled'] = True
        if career == 1:
            # 苍龙和燕回在付款回复中已进入原默认阶段，同一地形任务只签发一次。
            f = fixture.audit.RouteCase(test.profiles[career])
            self.addCleanup(f.close)
            f.route(root, 333)
            e = f.skills.entry_skills
            self.assertTrue(e.last_result['accepted'])
            service = e._career_motion_bridge.service
            job, = service.jobs.values()
            self.assertEqual((job.authority.root, job.authority.flow), (root, 333))
            self.assertIs(e.authorize(job.authority.packet), job.authority.phase)
            self.assertEqual(job.authority.phase['kind'], 'default')
            self.assertEqual({k: job.action[k] for k in action}, action)
        else:
            f, e, service, job = test.start(career=career, root=root, action=action)
            service.discard(job)
            f.r.boss['physical'] = (f.f.terrain.point[0] + 700, f.f.terrain.point[1], 1000, 0)
            job = service.begin(job.authority, [action], e.state, job.authority.original_context)
        answer = test.answer(f, job)
        answer['points'][1]['physical_z'] += middle_step
        return f, e, service, service.poll_prepare(job)

    def test_daosheng_canglong_yanhui_native_group_receives_final_ground_point(self):
        for career, root, action in self.cases:
            with self.subTest(root=root):
                f, e, service, proposal = self.prepare(career, root, action)
                self.assertEqual(len(proposal.job.points), 4)
                event, = [event for event in _events(proposal.packet) if event[0] == 31]
                points = [tuple(int.from_bytes(event[5+10*i+j:8+10*i+j], 'big')
                                for j in (0, 3, 6)) for i in range(event[4])]
                endpoint, = group_endpoint_indexes(len(points), 1)
                self.assertEqual(points[endpoint], proposal.path[-1][:3])
                self.assertEqual(len(points), 2)
                self.assertEqual(fixture.CPU(proposal.packet[12:]).run(0x3BEFEF0), (0, len(proposal.packet) - 12))
                location = copy.deepcopy(f.store.state.travel['location'])
                service.validate_store_draft(proposal, proposal.after_store_state)
                f.store._commit(proposal.after_store_state)
                result = service.install_after_store(proposal, committed_store=f.store.state)
                self.assertFalse(result['arrival_verified'])
                self.assertEqual(f.store.state.travel['location'], location)
                self.doCleanups()

    def test_single_group_still_rejects_middle_ground_step(self):
        for career, root, action in self.cases:
            with self.subTest(root=root):
                with self.assertRaisesRegex(MotionRejected, 'ground step'):
                    self.prepare(career, root, action, middle_step=81)
                self.doCleanups()


if __name__ == '__main__':
    unittest.main(verbosity=2)

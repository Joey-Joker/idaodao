"""角色初次激活及切换时，属性使用正在激活的原模型性别。"""
import unittest
from unittest.mock import patch

from native_role_store import save_roles
from static.test_career_session_integration import CareerSessionTests


class CareerProfileRoleActivationTests(unittest.TestCase):
    def test_initial_activation_and_reselection_use_current_model_gender(self):
        import native_fybattle_equipment
        f = CareerSessionTests()
        f.setUp()
        self.addCleanup(f.tearDown)
        c = f.session
        base = c.roles.roles[0]
        roles = [dict(base, actor_id=base['actor_id'] + 610 + gender, career=0,
                      name='激活性别' + str(gender), model=f'{gender:08x}' + base['model'][8:])
                 for gender in (0, 1)]
        save_roles(f.root / 'offline_roles.json', roles)
        c = f.fresh()
        self.addCleanup(c.close)
        f.login(c)
        self.assertIsNone(c.role)
        with patch.object(native_fybattle_equipment, 'project', wraps=native_fybattle_equipment.project) as project:
            for gender, role in enumerate(roles):
                project.reset_mock()
                packets = f.select(c, role)
                self.assertTrue(packets)
                self.assertEqual(c.role['actor_id'], role['actor_id'])
                self.assertTrue(project.called)
                self.assertEqual({call.kwargs['sex'] for call in project.call_args_list}, {gender + 1})


if __name__ == '__main__':
    unittest.main()

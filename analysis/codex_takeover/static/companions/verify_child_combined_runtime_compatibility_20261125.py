"""复跑已更新为协议错误响应契约的原合击长流程。"""

import unittest


from test_child_combined_combat import ChildCombinedCombatTests

case = ChildCombinedCombatTests(
    'test_equipped_skill_requires_delivery_range_and_current_rank_and_awards_experience_once')
result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([case]))
raise SystemExit(not result.wasSuccessful())

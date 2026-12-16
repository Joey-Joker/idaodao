"""移花正式登录首个队伍轮询；尚未施法时没有可接收伤害的幻象。"""
from dataclasses import asdict
import unittest
from static.skill_semantics import probe_career_coordinator_smoke as smoke
import native_career_image_transfer as transfer


class InitialTeamPollTests(unittest.TestCase):
    def test_real_yihua_activation_and_profile_refresh_poll_before_first_skill(self):
        case=smoke.Case();self.addCleanup(case.doCleanups)
        case.ready(9)
        for owner in(case.a,case.b):
            self.assertEqual(owner.call(lambda:owner.e.generation),0)
            self.assertEqual(owner.call(lambda:transfer.incoming(owner.c.world_mobs,owner.e)),())
            self.assertTrue(owner.call(lambda:owner.c.career_image_owner is not None))
        result=case.one(20009001,'天地醉心',False,601)
        self.assertEqual(result['state'],'completed',result.get('error'))
        self.assertTrue(result['accepted']['accepted'])
        self.assertFalse(any(result['pending'].values()))

    def test_original_equipment_survives_actual_dayin_and_jieyu_image_commits(self):
        for root,purpose in((20003001,'dayin'),(20013001,'jieyu')):
            with self.subTest(root=root):
                case=smoke.Case();self.addCleanup(case.doCleanups)
                case.ready(9);owner=case.b
                before=owner.call(lambda:asdict(owner.store.state)['equipped'])
                self.assertTrue(before)
                result=case.one(root,purpose,True,602)
                self.assertEqual(result['state'],'completed',result.get('error'))
                self.assertTrue(result['accepted']['accepted'],result['accepted'])
                self.assertTrue(result['cast']['charged'])
                self.assertFalse(any(result['pending'].values()))
                row=result['after']['entry']['career_image_owner']['entities'][purpose]
                for _ in range(30):
                    if row['phase']in('active','missing'):break
                    case.now+=.1;case.flush()
                    row=owner.state()['entry']['career_image_owner']['entities'][purpose]
                self.assertEqual(row['phase'],'active')
                self.assertGreater(row['transport_write'],0)
                self.assertEqual(owner.call(lambda:asdict(owner.store.state)['equipped']),before)
                case.doCleanups()


if __name__=='__main__':unittest.main()

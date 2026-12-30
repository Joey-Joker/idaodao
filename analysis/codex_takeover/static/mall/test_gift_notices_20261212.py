"""用临时角色核对礼盒提示、重复回执与无法结算的原脚本。"""
from copy import deepcopy
import unittest
from unittest.mock import patch

from static import test_native_gifts as example


class GiftNotices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        example.GiftTests.setUpClass()

    def setUp(self):
        self.case = example.GiftTests()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)

    def test_owned_collector_rewards_leave_inventory_untouched(self):
        blocked = {
            18068: '极光如昼',
            18073: '山海沧溟',
            1801705: '随身特效礼盒',
        }
        mall = self.case.attach([example.NormalItem(tid, 501+i, 1, i, flags=1)
                                 for i, tid in enumerate(blocked)])
        draft = deepcopy(mall.store.state)
        draft.rare_backgrounds = [3,4,5,6,7]
        draft.rare_collection_themes = dict(selected=2,from_gift=[2,3])
        draft.fashion_owned[5017] = 0
        mall.store._commit(draft)
        mall._restore()
        before = deepcopy(mall.store.state), mall.store.path.read_bytes()
        gifts = self.case.handler_for(mall, dict(example.ROLE, level=150))
        for i, tid in enumerate(blocked):
            replies = gifts.handle_request(0x3e80, example.request(slot=i, tick=i+1))
            self.assertEqual(example.error(replies), -120008)
            notice, = [p for p in replies if example.op(p) == 0x1343]
            self.assertIn(blocked[tid].encode(), notice)
            self.assertIn('已保留'.encode(), notice)
            self.assertNotIn(str(tid).encode(), notice)
            self.assertEqual((mall.store.state, mall.store.path.read_bytes()), before)

    def test_two_available_keys_require_explicit_choice(self):
        mall = self.case.attach([example.NormalItem(tid, 501+i, count, i, flags=bound)
                                 for i, (tid, count, bound) in enumerate(((180959,1,1),
                                     (180960,2,0), (180965,2,0)))])
        mall.persist()
        before = deepcopy(mall.store.state), mall.store.path.read_bytes()
        gifts = self.case.handler_for(mall,dict(example.ROLE,level=150))
        replies = gifts.handle_request(0x3e80,example.request(slot=0))
        self.assertEqual(example.error(replies),-120008)
        notice, = [p for p in replies if example.op(p)==0x1343]
        for detail in ('请先选择','两把同类钥匙','定数之钥','流转之钥','未扣钥匙'):
            self.assertIn(detail.encode(),notice)
        self.assertEqual((mall.store.state,mall.store.path.read_bytes()),before)

    def test_yanwu_box_uses_its_own_level_and_preserves_timer(self):
        from career_transfer_rules import YANWU_BOX
        mall = self.case.attach([example.NormalItem(YANWU_BOX, 501, 1, 7, flags=1)])
        mall.persist()
        before = deepcopy(mall.store.state), mall.store.path.read_bytes()
        role = dict(example.ROLE, level=81)
        handler = self.case.handler_for(mall, role)
        for level in (81, 119):
            role['level'] = level
            replies = handler.handle_request(0x3e80, example.request(tick=level))
            self.assertEqual(example.error(replies), -120008)
            self.assertIn('一百二十级'.encode(), replies[0])
            self.assertIn('礼盒已保留'.encode(), replies[0])
            self.assertEqual((mall.store.state, mall.store.path.read_bytes()), before)
        role['level'] = 120
        replies = handler.handle_request(0x3e80, example.request(tick=120))
        self.assertEqual(example.error(replies), 0)
        self.assertNotIn('尚未接通'.encode(), b''.join(replies))

    def test_voucher_sale_hint_only_on_first_commit(self):
        mall = self.case.attach([example.NormalItem(88102, 501, 2, 7, flags=1)])
        handler = self.case.handler_for(mall, dict(example.ROLE, level=30))
        raw = example.request()
        hint = '旧版七天会员券可在商店出售，换取三百一十五绑定点券。'.encode()
        with patch('native_inventory_store.atomic_replace', side_effect=OSError('写入失败')) as write:
            failed = handler.handle_request(0x3e80, raw)
        write.assert_called_once()
        self.assertLess(example.error(failed), 0)
        self.assertNotIn(hint, b''.join(failed))
        success = handler.handle_request(0x3e80, raw)
        self.assertEqual(example.error(success), 0)
        self.assertEqual(b''.join(success).count(hint), 1)
        self.assertNotIn(hint, b''.join(handler.handle_request(0x3e80, raw)))
        self.case.now[0] += 1
        denied = handler.handle_request(0x3e80, example.request(tick=2))
        self.assertIn('已领取过'.encode(), b''.join(denied))
        self.assertNotIn(hint, b''.join(denied))

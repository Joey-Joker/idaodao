"""商城减负令真实处理路径验证；严格临时库存写入，不夸大未实现的副作用。"""
from pathlib import Path
from unittest.mock import patch
from dataclasses import replace
import copy,hashlib,json,sys,tempfile,unittest
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE/'static'),str(HERE/'static/mall')]
import native_inventory_store as store_io
from static.calendar import test_daily_service as daily_tests,test_force_quick as force_tests
from native_activity_calendar import ActivityCalendar
from native_purchase_store import PurchaseStore,VERSION

class MonsterItem(unittest.TestCase):
    def test_bound_and_unbound_actual_calendar_route_complete_state_reload_replay_and_failure(self):
        for bound in(0,1):
            with self.subTest(bound=bound):
                daily_tests.DailyService.setUpClass();f=daily_tests.DailyService();f.setUp();self.addCleanup(f.doCleanups)
                state=copy.deepcopy(f.store.state);state.items=[replace(i,flags=bound)if i.template_id==9554048 else i for i in state.items];f.store._commit(state)
                calendar=ActivityCalendar(f.temp.name,daily_tests.ACTOR,lambda *a,**kw:None,daily=f.daily)
                raw=daily_tests.request(slot=1);before=copy.deepcopy(f.store.state);saved=f.path.read_bytes()
                with patch('native_purchase_store.os.replace',side_effect=OSError('fixture disk full')):
                    packets=calendar.handle_request(0x3e80,raw)
                self.assertEqual(f.store.state,before);self.assertEqual(f.path.read_bytes(),saved)
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x3e81 and int.from_bytes(p[13:17],'big',signed=True)!=0 for p in packets))
                packets=calendar.handle_request(0x3e80,raw)
                self.assertTrue(any(int.from_bytes(p[4:8],'big')==0x3e81 and p[13:17]==bytes(4)for p in packets))
                self.assertEqual(f.store.state.actor_experience['current'],800000)
                self.assertEqual(next(i.count for i in f.store.state.items if i.template_id==9554048),1)
                self.assertEqual(f.store.state.wallets,before.wallets)
                after=copy.deepcopy(f.store.state);after.items=before.items;after.actor_experience=before.actor_experience
                after.daily_calendar=before.daily_calendar;after.weekly_calendar=before.weekly_calendar
                self.assertEqual(after,before)
                loaded=PurchaseStore(f.path,daily_tests.ACTOR,f.policies,wall_clock=lambda:f.now)
                expected=copy.deepcopy(f.store.state);expected.items.sort(key=lambda i:(i.container,i.position));self.assertEqual(loaded.state,expected)
                f.store.state=loaded.state;saved=f.path.read_bytes();calendar.handle_request(0x3e80,raw)
                self.assertEqual(f.path.read_bytes(),saved)

if __name__=='__main__':
    names=['verify_mall_calendar_items.py','native_daily_calendar.py','daily_calendar_state.py','calendar_daily_pool_protocol.py',
        'native_force_quick.py','native_social.py','force_completion_state.py','native_activity_calendar.py','native_force_calendar.py','force_calendar_state.py',
        'force_reputation.py','actor_experience_rewards.py','actor_experience_state.py','weekly_calendar_events.py',
        'native_purchase_store.py','native_inventory_store.py','native_items.py','native_mall_catalog.py','mall_sale_time.py','mall_promotions.py','static/mall/commodity_promotions_20261112.json','static/mall/sale_windows_20261112.json',
        'static/calendar/test_daily_service.py','static/calendar/test_force_quick.py','static/calendar/resources_daily_catalog.json',
        'static/calendar/resources_force_quick_catalog.json','static/gifts/item_gift_rows.json']
    hashes={name:hashlib.sha256((HERE/name).read_bytes()).hexdigest()for name in names}
    writes=set();writer=store_io.atomic_replace
    def guarded(source,target):
        dest=Path(target).resolve()
        if not dest.is_relative_to(Path(tempfile.gettempdir()).resolve()):raise AssertionError('Non-temporary calendar inventory write')
        writes.add(str(dest));return writer(source,target)
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromModule(daily_tests),unittest.defaultTestLoader.loadTestsFromModule(force_tests),unittest.defaultTestLoader.loadTestsFromTestCase(MonsterItem)])
    with patch.object(store_io,'atomic_replace',side_effect=guarded):result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    assert all(hashlib.sha256((HERE/name).read_bytes()).hexdigest()==digest for name,digest in hashes.items())
    proof=dict(schema='mall-calendar-item-transaction-verification-v1',fixture_only=True,real_role_written=False,store_version=VERSION,tests=result.testsRun,
        items={'9554048':dict(status='verified',mode='monster_experience_quota',scope='原场景/等级/日额度下的阅历、扣料、原回复、冷重登、重放和失败回滚；绑定/非绑均验证，画面未验收'),
            '9554047':dict(status='partial',mode='meditation_experience_xiuwei_quota',pending=['原LuaActorFinishBattleFieldEvent(50001,100)未实现']),
            '9554049':dict(status='partial',mode='force_task_personal_rewards',
                scope='帮主与普通帮众完成减负轮次后，15万资金均汇入同一帮派。已验证普通帮众重放、重载，及个人奖励的磁盘失败回滚。',
                pending=['尚未接通的盟会任务会跳过。'])},
        source_hashes=hashes,inventory_write_scope=dict(enforced_system_temp=True,destinations=sorted(writes)))
    (HERE/'static/mall/calendar_item_verification_20261112.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(store_version=VERSION,tests=result.testsRun,fully_verified_items=1,partial_items=2,destinations=len(writes))))

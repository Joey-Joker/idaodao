"""GM社交概览兼容现有在线桥，发放材料不改变成员身份。"""
import copy
from pathlib import Path
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path(__file__).resolve().parents[1])]
import test_gm_tool as fixtures
from gm_core import CommandBus,execute
from gm_features import PRESENTATION_VERSION
from gm_server import GMApp
from native_mall_catalog import MallCatalog
from native_purchase_store import ItemPolicy,State


class SocialGMTests(unittest.TestCase):
    def setUp(self):
        self.case=fixtures.GMTests();self.case.setUp()
        self.addCleanup(self.case.tearDown)

    def test_current_v4_bridge_receives_new_presentation_without_restart_or_mutation(self):
        role=dict(fixtures.ROLE,level=150)
        state=State([],{},{},{},{})
        state.social.update(alliance_id=6,divination=6)
        mall=SimpleNamespace(catalog=MallCatalog(),store=SimpleNamespace(state=state))
        bus=CommandBus(self.case.root/'presentation.sqlite3')
        live=dict(actor_id=str(role['actor_id']),level=150,gm_version=4,online=True,updated_at=time.time(),
                  presets={'medicine':[dict(template_id=2220250,count=5,bound=0)]},powers={'0':[50,100]})
        bus.publish(live)
        original=bus.read_snapshot(role['actor_id']);before=copy.deepcopy(state)
        app=SimpleNamespace(bus=bus,role=lambda actor:role,mall_for=lambda role:mall,
            composed_profile_for=lambda role,mall:dict(primary=[1,2,3,4,5]))
        upgraded=GMApp.role_state(app,role['actor_id'])
        self.assertEqual(upgraded['gm_version'],4)
        self.assertTrue(upgraded['online'])
        self.assertEqual(upgraded['powers'],live['powers'])
        self.assertEqual(upgraded['presets']['medicine'],live['presets']['medicine'])
        self.assertEqual(upgraded['presentation_version'],PRESENTATION_VERSION)
        self.assertEqual(upgraded['presets']['social'][0]['template_id'],2002063)
        self.assertIn('已加入 青龙会',next(r['detail'] for r in upgraded['progression'] if r['name']=='盟会'))
        self.assertEqual(state,before)
        self.assertEqual(bus.read_snapshot(role['actor_id']),original)
        bus.publish(upgraded)
        with patch.object(app,'mall_for',side_effect=AssertionError('不应重复补充当前展示版本')):
            self.assertEqual(GMApp.role_state(app,role['actor_id'])['presentation_version'],PRESENTATION_VERSION)

    def test_grant_and_retry_preserve_social_identity_and_saved_divination(self):
        case=self.case
        case.catalog.policies={**case.catalog.policies,2002063:ItemPolicy('normal',9999,allowed_flags=(0,1))}
        mall=case.make_mall()
        saved=copy.deepcopy(mall.store.state)
        saved.social.update(alliance_id=6,divination=5,
                            applications=[dict(family_id=123,reason='申请',created_at=1,token='a'*32)])
        mall.store._commit(saved)
        command=dict(action='grant',template_id=2002063,count=1,bound=1)
        before=copy.deepcopy(mall.store.state.social)
        execute(mall,command,'a'*32)
        cold=case.make_mall()
        execute(cold,command,'a'*32)
        self.assertEqual(cold.store.state.social,before)
        self.assertEqual(sum(i.count for i in cold.store.state.items if i.template_id==2002063),1)
        disk=cold.store.path.read_bytes();state=copy.deepcopy(cold.store.state)
        with patch('native_purchase_store.os.replace',side_effect=OSError('测试写入失败')):
            with self.assertRaises(OSError):execute(cold,command,'b'*32)
        self.assertEqual(cold.store.path.read_bytes(),disk)
        self.assertEqual(cold.store.state,state)
        self.assertEqual(case.make_mall(fixtures.ACTOR+1).store.state.social['alliance_id'],0)


if __name__=='__main__':unittest.main()

"""当前消费者目录的 GM 显示与旧会话新币提交边界；只写临时队列。"""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from http.server import ThreadingHTTPServer
import copy,json,sys,tempfile,threading,time,unittest
import urllib.request,urllib.error
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gm_catalog import EFFECT_FILTERS,effect_presentation,effects
from gm_core import CommandBus
from gm_server import GMApp,handler_class,offline_lock
from native_mall_catalog import MallCatalog
from gift_catalog import load_catalog
from key_box_catalog import load_catalog as key_boxes


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        gifts=load_catalog()['items'];gifts.update(key_boxes()['items'])
        cls.app=SimpleNamespace(catalog=MallCatalog(),fixed_gifts=gifts)

    def test_current_consumers_are_searchable_without_changing_restore_filter(self):
        expected={'skill_book':18069,'xinfa_fragment':450021001,'affix':150241,
                  'langwen':180960,'dye':2490092,'fitting':3000774,
                  'encore':3000779,'growth':180931,'fashion':4013001,'consumable':18023000,'social':2002063}
        for category,tid in expected.items():
            with self.subTest(category=category):
                rows=GMApp.find_items(self.app,str(tid),'',0,category)['items']
                row=next(r for r in rows if r['template_id']==tid)
                self.assertTrue(row['effect_supported']);self.assertIn(category,row['effect_categories'])
                self.assertTrue(row['effect_label']);self.assertFalse(row['usable'])
                if category=='consumable':self.assertEqual(row['gift_label'],'消耗品可使用')
                if category=='social':
                    self.assertEqual(row['name'],'聚义令牌')
                    self.assertIn('150000',row['effect_note'])
                    self.assertFalse(row['gift_supported'])
        restored=GMApp.find_items(self.app,'','',0,'usable')
        self.assertEqual({r['template_id'] for r in restored['items']},{2002018,2220250})
        self.assertFalse(effect_presentation(2**32-1)['effect_supported'])

    def test_gift_labels_remain_independent_and_tables_remain_read_only(self):
        before=copy.deepcopy(effects())
        row=next(r for r in GMApp.find_items(self.app,'2220409','',0,'gift')['items'] if r['template_id']==2220409)
        self.assertEqual((row['gift_mode'],row['gift_label']),('native_nonrepeat_fashion','不重复外观礼包可开'))
        self.assertEqual(effects(),before)
        self.assertTrue(all(GMApp.find_items(self.app,'','',0,key)['total'] for key in EFFECT_FILTERS))


class BridgeTests(unittest.TestCase):
    def test_new_currency_waits_for_v4_bridge_and_offline_submission_is_allowed(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);bus=CommandBus(root/'queue.sqlite3')
            role=dict(actor_id=9000001)
            app=SimpleNamespace(token='test',bus=bus,catalog=SimpleNamespace(policies={}),
                role=lambda actor:role,stopping=threading.Event())
            server=ThreadingHTTPServer(('127.0.0.1',0),handler_class(app))
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            def submit(currency,rid):
                command=dict(action='wallet',currency=currency,amount=1)
                body=json.dumps(dict(actor_id=str(role['actor_id']),command=command,request_id=rid)).encode()
                request=urllib.request.Request(f'http://127.0.0.1:{server.server_port}/api/command',data=body,
                    headers={'X-GM-Token':'test','Content-Type':'application/json'})
                return urllib.request.urlopen(request,timeout=3)
            try:
                with patch('gm_server.HERE',root):
                    with offline_lock(root) as held:
                        self.assertTrue(held)
                        bus.publish(dict(actor_id=str(role['actor_id']),online=True,gm_version=3))
                        with self.assertRaises(urllib.error.HTTPError) as denied:submit('qingmei_tokens','a'*32)
                        self.assertIn('GM v4',json.loads(denied.exception.read())['error'])
                        denied.exception.close();self.assertEqual(bus.pending(),[])
                        with submit('points','b'*32) as response:self.assertEqual(response.status,200)
                        bus.publish(dict(actor_id=str(role['actor_id']),online=True,gm_version=4))
                        with submit('langwen_smelt_points','c'*32) as response:self.assertEqual(response.status,200)
                    with submit('qingmei_tokens','d'*32) as response:self.assertEqual(response.status,200)
                self.assertEqual(len(bus.pending()),3)
            finally:
                server.shutdown();server.server_close();worker.join()


if __name__=='__main__':unittest.main()

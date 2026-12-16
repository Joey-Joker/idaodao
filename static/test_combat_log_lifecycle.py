"""日志复用、即时可读及多连接并发的回归；仅操作临时文件。"""
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

CORE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(CORE))
from native_local_server import LocalServer


class CombatLogLifecycleTests(unittest.TestCase):
    def test_concurrent_events_use_one_stream_and_are_visible_before_close(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'server.jsonl'
            server=LocalServer(CORE/'player_speed_candidate.dat',path)
            opened=[];original=Path.open
            def tracked(current,*args,**kwargs):
                stream=original(current,*args,**kwargs)
                if current==path and args and args[0]=='a':opened.append(stream)
                return stream
            try:
                with patch.object(Path,'open',tracked):
                    threads=[threading.Thread(target=lambda worker=worker:[
                        server.emit('命中',worker=worker,index=index) for index in range(50)])
                        for worker in range(4)]
                    for thread in threads:thread.start()
                    for thread in threads:thread.join()
                    rows=[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
                    self.assertEqual(len(rows),200)
                    self.assertEqual({(row['worker'],row['index']) for row in rows},
                                     {(worker,index) for worker in range(4) for index in range(50)})
                    self.assertTrue(all(row['kind']=='命中' for row in rows))
                    self.assertEqual(len(opened),1)
                    self.assertFalse(opened[0].closed)
            finally:server.close()
            self.assertTrue(opened[0].closed)
            self.assertIsNone(server._log_stream)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8').splitlines()[-1])['kind'],'stopped')

    def test_repeated_shutdown_closes_every_opened_stream(self):
        with tempfile.TemporaryDirectory() as folder:
            server=LocalServer(CORE/'player_speed_candidate.dat',Path(folder)/'server.jsonl')
            server.emit('before_stop')
            stream=server._log_stream
            server.close();server.close()
            self.assertTrue(stream.closed)
            self.assertIsNone(server._log_stream)


    def test_emit_after_close_cannot_reopen_log(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'server.jsonl'
            server=LocalServer(CORE/'player_speed_candidate.dat',path)
            try:
                server.emit('before_stop');server.close();before=path.read_bytes()
                with self.assertRaisesRegex(ValueError,'log is closed'):
                    server.emit('late_callback')
                self.assertIsNone(server._log_stream)
                self.assertEqual(path.read_bytes(),before)
            finally:server.close()

    def test_concurrent_shutdown_stops_once_and_never_reopens_log(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'server.jsonl';opened=[];original_open=Path.open
            entered=threading.Event();release=threading.Event();second_started=threading.Event();errors=[]
            def tracked(current,*args,**kwargs):
                stream=original_open(current,*args,**kwargs)
                if current==path and args and args[0]=='a':opened.append(stream)
                return stream
            with patch.object(Path,'open',tracked):
                server=LocalServer(CORE/'player_speed_candidate.dat',path)
                server.emit('before_stop');stream=server._log_stream;original_close=stream.close
                def blocked_close():
                    entered.set()
                    if not release.wait(2):raise AssertionError('fixture close was not released')
                    original_close()
                def stop(second=False):
                    if second:second_started.set()
                    try:server.close()
                    except Exception as error:errors.append(error)
                first=threading.Thread(target=stop);second=threading.Thread(target=stop,args=(True,))
                try:
                    with patch.object(stream,'close',side_effect=blocked_close):
                        first.start();self.assertTrue(entered.wait(1))
                        second.start();self.assertTrue(second_started.wait(1));release.set()
                        first.join(2);second.join(2)
                    self.assertFalse(first.is_alive());self.assertFalse(second.is_alive())
                    self.assertEqual(errors,[])
                    self.assertEqual(len(opened),1)
                    self.assertTrue(stream.closed);self.assertIsNone(server._log_stream)
                    rows=[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
                    self.assertEqual([row['kind'] for row in rows],['before_stop','stopped'])
                finally:
                    release.set()
                    if first.is_alive():first.join(2)
                    if second.is_alive():second.join(2)
                    server.close()


if __name__=='__main__':unittest.main()

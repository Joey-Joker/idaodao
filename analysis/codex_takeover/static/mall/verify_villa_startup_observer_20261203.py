"""在自有隐藏子进程中验证启动只读采样，不启动游戏。"""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import threading

import frida


HERE = Path(__file__).resolve().parent
PROBE = HERE/'villa_startup_observer_20261203.js'
REPORT = HERE/'villa_startup_observer_check_20261203.json'


def main():
    child = subprocess.Popen([sys.executable, '-B', '-c', 'import time;time.sleep(10)'],
                             creationflags=subprocess.CREATE_NO_WINDOW)
    session = None
    messages = []
    finished = threading.Event()
    def received(message, _):
        messages.append(message)
        if message.get('type') == 'error' or sum(
                item.get('payload', {}).get('kind') in ('villa_startup_thread_sample', 'villa_startup_sample_error')
                for item in messages) == 2:
            finished.set()
    try:
        session = frida.attach(child.pid)
        script = session.create_script('globalThis.VILLA_STARTUP_SAMPLE_DELAYS_MS=[10,40];\n'+PROBE.read_text(encoding='utf-8'))
        script.on('message', received)
        script.load()
        assert finished.wait(5), '启动观察器未在独立进程内按时返回'
        assert not [message for message in messages if message.get('type') == 'error']
        payloads = [message['payload'] for message in messages]
        ready, *samples = payloads
        assert ready == dict(kind='villa_startup_observer_ready', pid=child.pid, delays_ms=[10,40], read_only=True)
        assert [sample['requested_delay_ms'] for sample in samples] == [10,40]
        for sample in samples:
            assert sample['kind'] == 'villa_startup_thread_sample' and sample['pid'] == child.pid
            assert sample['read_only'] and sample['total_threads'] >= 1
            assert sample['omitted_threads'] == sample['total_threads']-len(sample['threads'])
            assert sample['elapsed_ms'] >= sample['requested_delay_ms']
            assert 1 <= len(sample['threads']) <= 160
            assert len({row['id'] for row in sample['threads']}) == len(sample['threads'])
            for row in sample['threads']:
                assert row['id'] > 0 and int(row['pc']['address'],16) != 0
                assert row['state'] in ('running','stopped','waiting','uninterruptible','halted')
                if row['backtrace_sampled']:
                    assert 'frames' in row or 'backtrace_error' in row
        assert child.poll() is None, '采样结束前独立进程已退出'
    finally:
        if session is not None:
            session.detach()
        child.terminate()
        child.wait(timeout=5)
    report = dict(schema='villa-startup-observer-check-v1', as_of='2026-12-03',
        frida=frida.__version__, child_pid=child.pid, child_cleaned=child.poll() is not None,
        producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        probe=dict(path=str(PROBE), sha256=sha256(PROBE.read_bytes()).hexdigest()),
        tested_delays_ms=[10,40], production_delays_ms=[20000,45000], messages=messages,
        limits=['只验证独立进程采样和清理，不是游戏启动、UI、自动放置或融合验收。'])
    REPORT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    saved = json.loads(REPORT.read_bytes())
    assert saved['child_cleaned'] and len(saved['messages']) == 3
    print(json.dumps(dict(report=str(REPORT),sha256=sha256(REPORT.read_bytes()).hexdigest(),
        child_cleaned=saved['child_cleaned'], samples=len(samples),
        thread_counts=[sample['total_threads'] for sample in samples]),ensure_ascii=False))


if __name__ == '__main__':
    main()

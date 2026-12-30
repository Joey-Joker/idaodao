"""每个指定TestCase独立进程，保留成功和实际失败输出。"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CASES = ('ShuangyueSourceTests','ShuangyuePlaybackTests','ShuangyueProductionContractTests')


def main():
    runs = []
    for case in CASES:
        command = [sys.executable,'-B','-m','unittest','static.test_story_modern_shuangyue.'+case,'-v']
        started = time.monotonic()
        result = subprocess.run(command,cwd=ROOT,capture_output=True,encoding='utf8',errors='replace',timeout=60)
        runs.append(dict(case=case,command=command,exit_code=result.returncode,
            elapsed_seconds=round(time.monotonic()-started,3),stdout=result.stdout,stderr=result.stderr))
        print(json.dumps({k:v for k,v in runs[-1].items() if k not in ('stdout','stderr')},ensure_ascii=False))
    files = [ROOT/'story_modern_shuangyue.py',ROOT/'static/test_story_modern_shuangyue.py',
             HERE/'source.json',HERE/'scene.json']
    report = dict(date='2026-11-25',runs=runs,
        files={path.relative_to(ROOT).as_posix():hashlib.sha256(path.read_bytes()).hexdigest() for path in files},
        scope='临时目录/角色；组件协议回放使用JSON存储桩，真实PurchaseStore及共享注册另列，不修改任何生产注册。',
        unresolved=['原12011服务端成功判定/转移图未恢复，27203继续禁止提交和发奖。',
            '生产共享注册及锁定任务0..8持久化由父级负责，以ProductionContractTests本次实际结果为准。',
            '没有运行客户端画面验证；原跳跃弧线、地面采样落点和TEAM语义不宣称完全还原。'],
        corrected_attempts=[
            '已有聊天表16891所在70..76MB范围没有18238；一次针对18238的定位得到1512627242，后续仅查邻近20KB。',
            '首次来源脚本正则转义丢失导致TypeError，改为显式字符类后提取成功。',
            '首次scene生成器括号多一个，修复后生成成功。',
            '首次组件5项中4项通过；移动opcode断言误写0x3ef，核对原构包为7后修复测试。',
            '首次生产契约测试发现12314未注册及PurchaseStore拒绝bits=8，没有绕过或猴补。'])
    (HERE/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),'utf8')
    return int(any(run['exit_code'] for run in runs))


if __name__ == '__main__':
    raise SystemExit(main())

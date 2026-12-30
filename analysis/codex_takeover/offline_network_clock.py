"""为离线客户端补齐原生单调时钟到服务器秒的偏移。"""
import ctypes
import hashlib
import json
import time
from pathlib import Path

from offline_game_path import resolve_client_exe

HERE=Path(__file__).resolve().parent
EXE_SHA256='e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'


def build_hook():
    exe=resolve_client_exe()
    if hashlib.sha256(exe.read_bytes()).hexdigest()!=EXE_SHA256:
        raise ValueError('离线网络时钟客户端 SHA256 不匹配')
    tick=ctypes.WinDLL('kernel32',use_last_error=True).GetTickCount64
    tick.argtypes=[];tick.restype=ctypes.c_uint64
    config=dict(exe_sha256=EXE_SHA256,offset_seconds=int(time.time())-tick()//1000)
    return (HERE/'offline_network_clock.js').read_text(encoding='utf8').replace(
        '__OFFLINE_NETWORK_CLOCK_CONFIG__',json.dumps(config,separators=(',',':')))

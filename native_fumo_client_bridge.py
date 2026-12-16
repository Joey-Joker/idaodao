"""仅拼装同进程天心铸消费桥；不启动、附加或调用客户端。"""
from pathlib import Path

def build_hook():
    return Path(__file__).with_suffix('.js').read_text(encoding='utf8')

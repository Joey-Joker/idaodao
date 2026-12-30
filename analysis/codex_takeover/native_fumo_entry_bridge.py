"""拼装原打磨窗口的天心铸标签恢复候选；本模块不访问客户端。"""
from pathlib import Path


def build_hook():
    return Path(__file__).with_suffix('.js').read_text(encoding='utf8')

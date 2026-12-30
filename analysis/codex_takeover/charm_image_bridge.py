"""生成收藏室两个原COS调用点的本地地址替换。"""
from pathlib import Path


def build_hook(port):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('魅力照片本地端口错误')
    return Path(__file__).with_suffix('.js').read_text(encoding='utf8').replace('__CHARM_IMAGE_PORT__', str(port))

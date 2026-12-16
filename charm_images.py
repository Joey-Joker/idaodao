"""收藏室外观照片：原7307签名、本地HTTP传输及持久化。"""
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import secrets
import struct
import tempfile
import threading
import time

import native_inventory_store
from skill_protocol import request_body, response

SIGN = 0x7307
MAX_BYTES = 4 * 1024 * 1024
PREFIX = '/SumeruCollector/'
server = None


def image_key(key, actor=None, fid=None):
    key = key.replace('\\', '/')
    if key.startswith(PREFIX):
        key = key[len(PREFIX):]
    match = re.fullmatch(
        r'temp/collector_box_card_temp/([1-9][0-9]{0,19})/'
        r'\1_temp_image_fashion_set_([1-9][0-9]{0,9})\.png(?:!-?[0-9]+)?(?:\?[0-9]+)?', key)
    if not match:
        raise ValueError('魅力照片路径错误')
    owner, fashion = map(int, match.groups())
    if (owner >= 2**64 or fashion >= 2**31
            or actor is not None and owner != actor or fid is not None and fashion != fid):
        raise ValueError('魅力照片角色或外观不匹配')
    plain = re.split('[!?]', key, maxsplit=1)[0]
    return PREFIX + plain, owner, fashion


def decode(inner, actor):
    body = request_body(SIGN, inner)
    if int.from_bytes(inner[16:24], 'big') != actor or len(body) < 4:
        raise ValueError('魅力照片签名角色或长度错误')
    kind, = struct.unpack_from('>i', body)
    values, offset = [], 4
    for capacity in (8, 256, 128, 256, 128, 256):
        if len(body) < offset + 4:
            raise ValueError('魅力照片签名字段缺失')
        length, = struct.unpack_from('>I', body, offset)
        offset += 4
        raw = body[offset:offset + length]
        if not 1 <= length <= capacity or len(raw) != length or raw[-1] or b'\0' in raw[:-1]:
            raise ValueError('魅力照片签名字段长度错误')
        values.append(raw[:-1].decode('utf8'))
        offset += length
    if offset != len(body):
        raise ValueError('魅力照片签名多余数据')
    method, resource, headers, header_values, query, query_values = values
    if ((kind, method) not in ((7, 'put'), (8, 'get')) or query or query_values
            or (headers, header_values) not in (('', ''), ('content-type', 'content-type=image%2Fjpeg'))):
        raise ValueError('魅力照片签名参数错误')
    if not resource.startswith(PREFIX):
        raise ValueError('魅力照片签名资源错误')
    image_key(resource, actor)
    return kind, method.upper(), resource


def handle(service, inner):
    from charm_snapshots import string
    mall = service.c.active[2]
    try:
        kind, method, resource = decode(inner, mall.actor)
        mall.store.assert_current_save()
        if server is None:
            raise ValueError('魅力照片服务未启动')
        signature = server.sign(method, resource, mall.actor)
        return [response(SIGN + 1, struct.pack('>i', kind) + string(resource) + string(signature))]
    except (ValueError, OSError) as error:
        service.emit('charm_image_rejected', actor=mall.actor, reason=str(error))
        return []


class ImageServer:
    def __init__(self, root, emit, *, clock=time.time):
        self.root, self.emit, self.clock = Path(root), emit, clock
        self.secret = secrets.token_bytes(32)
        self.http = ThreadingHTTPServer(('127.0.0.1', 0), handler_class(self))
        self.http.daemon_threads = True
        self.thread = threading.Thread(target=self.http.serve_forever, kwargs={'poll_interval': .05}, daemon=True)
        self.thread.start()

    @property
    def port(self):
        return self.http.server_port

    def close(self):
        self.http.shutdown()
        self.http.server_close()
        self.thread.join()

    def path(self, resource, actor=None, fid=None):
        canonical, owner, _ = image_key(resource, actor, fid)
        return self.root / str(owner) / (hashlib.sha256(canonical.encode('ascii')).hexdigest() + '.png')

    def sign(self, method, resource, actor):
        canonical, _, _ = image_key(resource, actor)
        if method == 'GET' and not self.path(resource, actor).is_file():
            raise ValueError('魅力照片尚未上传')
        expires = str(int(self.clock()) + 300)
        digest = hmac.new(self.secret, f'{method}\n{canonical}\n{expires}'.encode('ascii'), 'sha256').hexdigest()
        return expires + ':' + digest

    def authorize(self, method, resource, signature):
        canonical, actor, fid = image_key(resource)
        match = re.fullmatch(r'([0-9]{1,12}):([0-9a-f]{64})', signature)
        if not match or not self.clock() <= int(match[1]) <= self.clock() + 300:
            raise PermissionError('魅力照片签名已失效')
        expected = hmac.new(self.secret, f'{method}\n{canonical}\n{match[1]}'.encode('ascii'), 'sha256').hexdigest()
        if not hmac.compare_digest(match[2], expected):
            raise PermissionError('魅力照片签名不匹配')
        return actor, fid

    def require_saved(self, actor, fid, key):
        if not self.path(key, actor, fid).is_file():
            raise ValueError('魅力照片尚未上传，不能保存图片键')

    def put(self, resource, data):
        # 原客户端保存PNG，却固定发送Content-Type: image/jpeg。
        if not 20 <= len(data) <= MAX_BYTES or not data.startswith(b'\x89PNG\r\n\x1a\n') or data[-12:] != b'\0\0\0\0IEND\xaeB\x60\x82':
            raise ValueError('魅力照片PNG或大小错误')
        target = self.path(resource)
        target.parent.mkdir(parents=True, exist_ok=True)
        name = None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent, suffix='.tmp', delete=False) as stream:
                name = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            native_inventory_store.atomic_replace(name, target)
        finally:
            if name is not None:
                name.unlink(missing_ok=True)
        _, actor, fid = image_key(resource)
        self.emit('charm_image_uploaded', actor=actor, fashion_id=fid, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def handler_class(images):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def log_message(self, *_args):
            pass

        def reply(self, status, body=b''):
            self.send_response(status)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Content-Type', 'image/png' if body else 'text/plain')
            self.send_header('Connection', 'close')
            self.end_headers()
            self.close_connection = True
            self.wfile.write(body)

        def transfer(self):
            try:
                images.authorize(self.command, self.path, self.headers.get('Authorization', ''))
                if self.command == 'GET':
                    body = images.path(self.path).read_bytes()
                    self.reply(200, body)
                    return
                lengths = self.headers.get_all('Content-Length', [])
                if self.headers.get('Transfer-Encoding') or len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal():
                    raise ValueError('魅力照片长度头错误')
                size = int(lengths[0])
                if not 20 <= size <= MAX_BYTES:
                    self.reply(413)
                    return
                data = self.rfile.read(size)
                if len(data) != size:
                    raise ValueError('魅力照片传输不完整')
                images.put(self.path, data)
                self.reply(200)
            except PermissionError:
                self.reply(403)
            except FileNotFoundError:
                self.reply(404)
            except ValueError:
                self.reply(400)
            except OSError as error:
                images.emit('charm_image_transfer_failed', reason=str(error))
                self.reply(500)

        do_PUT = do_GET = transfer

    return Handler

"""临时目录中的原签名协议、真实HTTP照片传输和角色快照事务。"""
import http.client
import io
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib

import charm_images as images
import charm_snapshots as snapshots
from native_charm import Charm
from native_purchase_store import PurchaseStore
import native_inventory_store

ACTOR = 0x1000000000064


def png(red=20):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(bytes([0, red, 30, 40]))) + chunk(b'IEND', b''))


def key(actor=ACTOR, fid=53):
    return f'temp/collector_box_card_temp/{actor}/{actor}_temp_image_fashion_set_{fid}.png'


def request(mid, body, actor=ACTOR):
    return struct.pack('>IIIIQI', 28 + len(body), mid, 0, 1, actor, mid) + body


def sign_body(kind=7, resource=None):
    return struct.pack('>i', kind) + b''.join(snapshots.string(s) for s in (
        'put' if kind == 7 else 'get', resource or images.PREFIX + key() + '!123',
        'content-type' if kind == 7 else '', 'content-type=image%2Fjpeg' if kind == 7 else '', '', ''))


def strings(body, offset):
    values = []
    while offset < len(body):
        n, = struct.unpack_from('>I', body, offset)
        values.append(body[offset + 4:offset + 3 + n].decode('utf8'))
        offset += 4 + n
    return values


class ImageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.events = []
        self.now = 1795300000.
        self.http = images.ImageServer(self.root / 'images', lambda *a, **kw: self.events.append((a, kw)), clock=lambda: self.now)
        self.addCleanup(self.http.close)
        configured = patch.object(images, 'server', self.http)
        configured.start()
        self.addCleanup(configured.stop)
        self.store = PurchaseStore(self.root / 'bag.json', ACTOR, {})
        mall = SimpleNamespace(actor=ACTOR, store=self.store)
        self.charm = Charm(SimpleNamespace(active=[None, None, mall]), lambda *a, **kw: self.events.append((a, kw)))

    def transfer(self, method, resource, signature, data=None, **headers):
        connection = http.client.HTTPConnection('127.0.0.1', self.http.port, timeout=5)
        try:
            connection.request(method, resource, data, {'Authorization': signature, **headers})
            reply = connection.getresponse()
            return reply.status, reply.read()
        finally:
            connection.close()

    def sign(self, kind=7):
        reply = self.charm.handle(images.SIGN, request(images.SIGN, sign_body(kind)))[0]
        self.assertEqual(struct.unpack_from('>i', reply, 12)[0], kind)
        return strings(reply, 16)

    def save(self, value=None, fid=53):
        return self.charm.handle(snapshots.SAVE, request(snapshots.SAVE, struct.pack('>i', fid) + snapshots.string(value or key())))

    def test_http_upload_snapshot_and_cold_download(self):
        resource, signature = self.sign()
        actual_url = resource.split('!')[0]
        self.assertEqual(self.transfer('PUT', actual_url, signature, png(), **{'Content-Type': 'image/jpeg', 'Expect': '100-continue'}), (200, b''))
        self.assertEqual(self.http.path(resource).read_bytes(), png())
        saved = self.save()
        self.assertEqual(struct.unpack_from('>i', saved[0], 12)[0], 0)
        self.assertEqual(self.store.state.charm['snapshots']['53']['key'], key())
        self.assertEqual(PurchaseStore(self.store.path, ACTOR, {}).state.charm, self.store.state.charm)
        cold = images.ImageServer(self.root / 'images', lambda *a, **kw: None, clock=lambda: self.now)
        try:
            signed = cold.sign('GET', resource, ACTOR)
            with patch.object(self, 'http', cold):
                status, data = self.transfer('GET', actual_url, signed)
            self.assertEqual((status, data), (200, png()))
            from PIL import Image
            with Image.open(io.BytesIO(data)) as image:
                self.assertEqual(image.getpixel((0, 0)), (20, 30, 40))
            with patch.object(self, 'http', cold):
                self.assertEqual(self.transfer('PUT', actual_url, signature, png())[0], 403)
        finally:
            cold.close()
        resource, signature = self.sign(8)
        self.assertEqual(self.transfer('GET', resource.split('!')[0], signature), (200, png()))

    def test_save_requires_existing_matching_photo_and_current_role(self):
        self.assertNotEqual(struct.unpack_from('>i', self.save()[0], 12)[0], 0)
        self.assertFalse(self.store.path.exists())
        self.http.put(key(ACTOR + 1), png())
        self.assertNotEqual(struct.unpack_from('>i', self.save(key(ACTOR + 1))[0], 12)[0], 0)
        self.http.put(key(), png())
        self.assertNotEqual(struct.unpack_from('>i', self.save(fid=54)[0], 12)[0], 0)
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('fixture failed save')):
            self.assertNotEqual(struct.unpack_from('>i', self.save()[0], 12)[0], 0)
        self.assertFalse(self.store.path.exists())
        self.assertEqual(struct.unpack_from('>i', self.save()[0], 12)[0], 0)
        before = self.store.path.read_bytes()
        self.save()
        self.assertEqual(self.store.path.read_bytes(), before)
        stale = self.store
        current = PurchaseStore(stale.path, ACTOR, {})
        from copy import deepcopy
        changed = deepcopy(current.state)
        changed.wallets['family_salary_charm'] = 1
        current._commit(changed)
        self.assertNotEqual(struct.unpack_from('>i', self.save()[0], 12)[0], 0)
        self.assertEqual(self.charm.handle(images.SIGN, request(images.SIGN, sign_body())), [])

    def test_http_rejects_bad_signature_role_method_size_and_failed_write(self):
        resource, signature = self.sign()
        url = resource.split('!')[0]
        self.assertEqual(self.transfer('PUT', url, '', png())[0], 403)
        self.assertEqual(self.transfer('PUT', url.replace(str(ACTOR), str(ACTOR + 1)), signature, png())[0], 403)
        self.assertEqual(self.transfer('GET', url, signature)[0], 403)
        self.assertEqual(self.transfer('PUT', url, signature, b'x' * 30)[0], 400)
        self.assertEqual(self.transfer('PUT', url, signature, b'', **{'Content-Length': str(images.MAX_BYTES + 1)})[0], 413)
        self.assertFalse(self.http.path(resource).exists())
        self.http.put(resource, png())
        with patch.object(native_inventory_store, 'atomic_replace', side_effect=OSError('fixture failed image write')):
            self.assertEqual(self.transfer('PUT', url, signature, png(90))[0], 500)
        self.assertEqual(self.http.path(resource).read_bytes(), png())
        self.assertFalse(list(self.http.path(resource).parent.glob('*.tmp')))
        self.now += 301
        self.assertEqual(self.transfer('PUT', url, signature, png())[0], 403)

    def test_signature_boundary_and_original_decoders_every_truncation(self):
        from mall.emulate_empty_actor import CPU
        body = sign_body()
        self.assertEqual(CPU(body).run(0x3BA9CD0), (0, len(body)))
        response = self.charm.handle(images.SIGN, request(images.SIGN, body))[0][12:]
        self.assertEqual(CPU(response).run(0x3BAA3D0), (0, len(response)))
        for payload, decoder in ((body, 0x3BA9CD0), (response, 0x3BAA3D0)):
            for n in range(len(payload)):
                self.assertNotEqual(CPU(payload[:n]).run(decoder)[0], 0)
        self.http.put(key(), png())
        get_body = sign_body(8)
        get_reply = self.charm.handle(images.SIGN, request(images.SIGN, get_body))[0][12:]
        for payload, decoder in ((get_body, 0x3BA9CD0), (get_reply, 0x3BAA3D0)):
            self.assertEqual(CPU(payload).run(decoder), (0, len(payload)))
            for n in range(len(payload)):
                self.assertNotEqual(CPU(payload[:n]).run(decoder)[0], 0)
        for n in range(len(body)):
            with self.assertRaises(ValueError):
                images.decode(request(images.SIGN, body[:n]), ACTOR)
        invalid = [request(images.SIGN, body + b'x'), request(images.SIGN, body, ACTOR + 1),
                   request(images.SIGN, sign_body(resource=images.PREFIX + key(ACTOR + 1))),
                   request(images.SIGN, sign_body(resource=images.PREFIX + '../x.png')),
                   request(images.SIGN, body.replace(b'put\0', b'get\0')),
                   request(images.SIGN, body.replace(b'image%2Fjpeg', b'image%2Fpng!'))]
        for packet in invalid:
            self.assertEqual(self.charm.handle(images.SIGN, packet), [])
        for path in (key().replace('temp/', '../', 1), 'https://example.invalid/' + key(), key() + '?x=1', key() + '%00'):
            with self.assertRaises(ValueError):
                images.image_key(path, ACTOR)


if __name__ == '__main__':
    unittest.main()

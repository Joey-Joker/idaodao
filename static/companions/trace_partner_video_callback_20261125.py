"""只读 UI.sfc，保留伙伴晋升视频的 GFx/ABC 原字节和可复查调用位置。"""
import argparse
import hashlib
import json
import re
import struct
import sys
from compression import zstd
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = HERE / 'partner_video_callback_20261125'
sys.path.insert(0, str(ROOT / 'analysis/server_build/src'))
sys.path.insert(0, str(HERE.parent / 'mall'))
from sfc_unpack import scan_zstd_frames
from inspect_gfx_abc import abc
from dis_gfx_abc import dis

TERMS = (b'partnerpanel', b'partnerpromote', b'promotestartview',
         b'watchvideo', b'playfullscreenmovie', b'promotewatch',
         b'playmovie', b'videocomplete', b'moviecomplete', b'memoryvideo',
         b'promotequest', b'onvideo', b'videofinish', b'openwebbrowserwithurl',
         b'fullscreenmovie', b'videoid', b'playvideo', b'videocallback',
         b'videoplayer', b'qrt_partner_promote_watch_video')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def scan():
    OUT.mkdir(exist_ok=True)
    source = ROOT / 'SFC/UI.sfc'
    positions = scan_zstd_frames(source)
    sha = hashlib.sha256()
    with source.open('rb') as stream:
        while chunk := stream.read(8 * 1024 * 1024):
            sha.update(chunk)
    report = dict(source=str(source), source_size=source.stat().st_size,
                  source_sha256=sha.hexdigest(), terms=[t.decode() for t in TERMS],
                  frame_magic_candidates=len(positions), decoded=0, decoded_bytes=0,
                  failures=[], hits=[])
    with source.open('rb') as stream:
        for index, position in enumerate(positions):
            stream.seek(position - 4)
            size, = struct.unpack('<I', stream.read(4))
            if not 0 < size <= 8 * 1024 * 1024:
                report['failures'].append(dict(offset=position, compressed_size=size, reason='size_bound'))
                continue
            blob = stream.read(size)
            try:
                data = zstd.ZstdDecompressor().decompress(blob, max_length=1 << 30)
            except zstd.ZstdError as exc:
                report['failures'].append(dict(offset=position, compressed_size=size, reason=str(exc)))
                continue
            report['decoded'] += 1
            report['decoded_bytes'] += len(data)
            lower = data.lower()
            terms = [term for term in TERMS if term in lower]
            if terms:
                target = OUT / f'UI_{position}_video_callback_20261125.bin'
                target.write_bytes(data)
                row = dict(offset=position, compressed_size=size, compressed_sha256=digest(blob),
                           size=len(data), sha256=digest(data), file=target.name,
                           terms=[t.decode() for t in terms], signature=data[:8].hex(),
                           matches=[dict(term=t.decode(), offsets=[m.start() for m in re.finditer(re.escape(t), lower)])
                                    for t in terms])
                report['hits'].append(row)
                print('hit', position, len(data), ','.join(row['terms']), flush=True)
            if (index + 1) % 500 == 0:
                print('scanned', index + 1, '/', len(positions), flush=True)
    save_json(OUT / 'scan_video_callback_20261125.json', report)
    print('DONE', report['decoded'], 'decoded;', len(report['hits']), 'hits;', report['failures'], flush=True)


def parse():
    report = json.loads((OUT / 'scan_video_callback_20261125.json').read_text(encoding='utf8'))
    inventory = []
    for row in report['hits']:
        path = OUT / row['file']
        data = path.read_bytes()
        assert digest(data) == row['sha256']
        if data[:3] not in (b'GFX', b'FWS'):
            inventory.append(dict(file=path.name, status='not_uncompressed_swf', signature=data[:8].hex()))
            continue
        n = data[8] >> 3
        pos = 8 + (5 + 4 * n + 7) // 8 + 4
        blocks = []
        while pos + 2 <= len(data):
            tag_header = pos
            tag, = struct.unpack_from('<H', data, pos)
            pos += 2
            code, size = tag >> 6, tag & 63
            if size == 63:
                size, = struct.unpack_from('<I', data, pos)
                pos += 4
            start = pos
            pos += size
            assert pos <= len(data), (path, tag_header, size, len(data))
            if code == 82:
                abc_start = data.index(0, start + 4, pos) + 1
            elif code == 72:
                abc_start = start
            else:
                if code == 0:
                    break
                continue
            parsed = abc(data[abc_start:pos])
            blocks.append(dict(tag_header=tag_header, tag_offset=start, abc_offset=abc_start,
                               abc_size=pos - abc_start, abc_sha256=digest(data[abc_start:pos]), abc=parsed))
        target = path.with_suffix('.abc.json')
        save_json(target, blocks)
        inventory.append(dict(file=path.name, abc_file=target.name, blocks=len(blocks),
                              classes=[s for b in blocks for m in b['abc']['methods']
                                       for s in m['traits'] if s.endswith('/$init')],
                              status='parsed'))
        print(path.name, len(blocks), 'ABC blocks', flush=True)
    save_json(OUT / 'abc_inventory_video_callback_20261125.json', inventory)


def methods(pattern, file_pattern='*.abc.json', ids=None, output=None):
    regex = re.compile(pattern, re.I)
    lines = []
    for path in sorted(OUT.glob(file_pattern)):
        blocks = json.loads(path.read_text(encoding='utf8'))
        for block_index, block in enumerate(blocks):
            d = block['abc']
            for body in d['bodies']:
                mid = body['method']
                method = d['methods'][mid]
                label = str(method)
                listing = dis(d, mid)
                if (ids is None and regex.search(label + '\n' + listing)) or (ids is not None and mid in ids):
                    absolute = block['abc_offset'] + body['offset']
                    lines.extend([f'FILE {path.name} ABC {block_index} METHOD {mid} DECODED_OFFSET {absolute} LENGTH {body["length"]}',
                                  label, listing, ''])
    result = '\n'.join(lines)
    if output:
        (OUT / output).write_text(result + '\n', encoding='utf8')
        print('saved', OUT / output, len(lines) // 4, 'methods')
    else:
        print(result)


def evidence():
    scan_report = json.loads((OUT / 'scan_video_callback_20261125.json').read_text(encoding='utf8'))
    selected = {312477859: (182, 183, 184, 186, 187, 205, 206),
                504857035: (554, 555, 556, 557, 558), 164181055: (652, 655)}
    records = []
    definitions = []
    literals = []
    needles = ('RequestWatchVideo', 'QSUIPartnerPromoteQuestPanel', 'OpenWebBrowserWithUrl',
               'QRT_PARTNER_PROMOTE_WATCH_VIDEO', 'VideoComplete', 'VideoFinish', 'VideoCallback')
    for row in scan_report['hits']:
        blocks = json.loads((OUT / row['file']).with_suffix('.abc.json').read_text(encoding='utf8'))
        for index, block in enumerate(blocks):
            d = block['abc']
            for string_index, string in enumerate(d['strings']):
                if any(n.lower() in string.lower() for n in needles):
                    literals.append(dict(frame=row['offset'], abc=index, string_index=string_index, value=string))
            for mid, method in enumerate(d['methods']):
                if any(n.lower() in str(method).lower() for n in needles):
                    definitions.append(dict(frame=row['offset'], abc=index, method=mid, metadata=method))
            for body in d['bodies']:
                if body['method'] in selected.get(row['offset'], ()):
                    records.append(dict(frame=row['offset'], decoded_file=row['file'], decoded_sha256=row['sha256'],
                                        compressed_size=row['compressed_size'], compressed_sha256=row['compressed_sha256'],
                                        abc=index, abc_offset=block['abc_offset'], abc_sha256=block['abc_sha256'],
                                        decoded_offset=block['abc_offset'] + body['offset'], method=body['method'],
                                        metadata=d['methods'][body['method']], body=body,
                                        code_sha256=digest(bytes.fromhex(body['code'])), listing=dis(d, body['method'])))
    common = HERE / 'common_scripts'
    sources = json.loads((common / 'sources.json').read_text(encoding='utf8'))
    existing_common = []
    for row in sources:
        if row['offset'] in (8823168, 164135335, 169032673):
            raw = (common / row['file']).read_bytes()
            existing_common.append(dict(manifest_entry=row, current_sha256=digest(raw), current_size=len(raw),
                                        byte_identity_matches_manifest=digest(raw) == row['sha256']))
    result = dict(
        scope='read original UI.sfc and existing Common/UI extracts; no native executable or runtime execution',
        source={k: scan_report[k] for k in ('source', 'source_size', 'source_sha256', 'frame_magic_candidates',
                                           'decoded', 'decoded_bytes', 'failures')},
        keyword_block_counts={term: sum(term in row['terms'] for row in scan_report['hits']) for term in scan_report['terms']},
        selected_original_methods=records, relevant_string_literals=literals, matching_method_definitions=definitions,
        existing_common_evidence=existing_common,
        synthetic_six_parameter_execution=json.loads((OUT / 'six_parameter_execution_video_callback_20261125.json').read_text(encoding='utf8')),
        observations=[
            'method184: data && watchVideoBtn.visible==true; call global.func_obj.OpenWebBrowserWithUrl(data.videoId) at +0x32',
            'method184: only when data.questState==0, call ExternalInterface.call(QSUIPartnerPromoteQuestPanel, RequestWatchVideo, data.questId, data.videoId) at +0x56',
            'method184 returns in the same click handler; no playback-ended wait or asynchronous completion registration occurs in this method',
            'method186 consumes SetData(Object): video button visible when questState!=2 and isVideoQuest==true; event button visible when questState==0 and isCompleteEvent==true',
            'method205 receives questListData from SetData(Object); no mapping from quest goal param2 to videoId is constructed in the inspected panel methods',
            'method183 calls ExternalInterface.call(QSUIPartnerPromoteQuestPanel, EnterEvent, data.eventId)',
            'wushuang memory renderer method652 is a different path: OpenWebBrowserWithUrl(memoryVideoId), then QSUIPartnerMainPanel.GetWatchVideoReward(memoryId); no binding to six promotion targets established',
        ],
        unresolved=[
            'native host implementation and registration of QSUIPartnerPromoteQuestPanel.RequestWatchVideo',
            'wire opcode, request/reply field order, widths, type conversions and server confirmation semantics',
            'native construction of six panel questListData rows: numeric goal param2 -> data.videoId, including data.videoId type',
            'implementation of global.func_obj.OpenWebBrowserWithUrl and its videoId -> final URL/media resolution',
            'no new evidence for a third promotion material available before third-stage reward; existing offline contract preserved',
        ])
    target = OUT / 'evidence_video_callback_20261125.json'
    save_json(target, result)
    print('saved', target, 'methods=', len(records), 'matching native method definitions=', len(definitions))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('mode', choices=('scan', 'parse', 'methods', 'evidence'))
    parser.add_argument('--pattern', default='promote|watchvideo|playfullscreenmovie')
    parser.add_argument('--file', default='*.abc.json')
    parser.add_argument('--ids', type=int, nargs='+')
    parser.add_argument('--output')
    args = parser.parse_args()
    if args.mode == 'scan':
        scan()
    elif args.mode == 'parse':
        parse()
    elif args.mode == 'evidence':
        evidence()
    else:
        methods(args.pattern, args.file, args.ids, args.output)

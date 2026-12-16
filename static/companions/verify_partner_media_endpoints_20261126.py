"""读取原播放器页面、对原媒体URL发HEAD；不下载或播放媒体。"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlsplit, urlunsplit
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'partner_native_bridge_20261126/media_resource_native_bridge_20261126.json'
OUT = HERE / 'partner_media_endpoints_20261126'
PAGE = 'https://wuxia.qq.com/ingame/preview_video.html'


def fetch(url, method):
    parts = urlsplit(url)
    encoded = urlunsplit((parts.scheme, parts.netloc, quote(parts.path, safe='/%'), parts.query, parts.fragment))
    request = Request(encoded, method=method, headers={'User-Agent': 'Mozilla/5.0'})
    try:
        with urlopen(request, timeout=15) as response:
            result = dict(request_url=url, encoded_request_url=encoded, method=method,
                status=response.status, final_url=response.url,
                headers={name: response.headers.get(name) for name in
                         ('Content-Type', 'Content-Length', 'Last-Modified', 'ETag', 'Accept-Ranges')})
            if method == 'GET':
                body = response.read(1024 * 1024 + 1)
                if len(body) > 1024 * 1024:
                    raise ValueError('Original player page exceeds 1MiB bound')
                result.update(body_bytes=len(body), body_sha256=hashlib.sha256(body).hexdigest())
                return result, body
            return result
    except HTTPError as error:
        return dict(request_url=url, method=method, status=error.code, error=str(error))
    except (URLError, TimeoutError) as error:
        return dict(request_url=url, method=method, status=None, error=str(error))


def main():
    OUT.mkdir(exist_ok=True)
    source = SOURCE.read_bytes()
    records = json.loads(source)['objects'][0]['selected']
    jobs = []
    for row in records:
        params = parse_qs(urlsplit(row['attributes']['url']).query)
        media = params['videoid'][0]
        jobs.append(dict(id=row['id'], name=row['attributes']['nNote'],
                         player_url=row['attributes']['url'], media_url=media,
                         fullscreen=params.get('playmode') == ['fullscreen']))
    page = fetch(PAGE, 'GET')
    body = None
    if isinstance(page, tuple):
        page, body = page
        (OUT / 'preview_video.html').write_bytes(body)
        text = body.decode('utf8')
        page.update(saved_file='preview_video.html', scripts=re.findall(r'<script src="([^"]+)"', text),
                    uses_videoid_parameter='getParameterByName("videoid")' in text,
                    contains_fullscreen_gate="if (playmode === 'fullscreen')" in text,
                    contains_completed_cef_call="qs.CefCall('VideoPlayCompleted')" in text)
    with ThreadPoolExecutor(max_workers=3) as pool:
        checks = list(pool.map(lambda row: fetch(row['media_url'], 'HEAD'), jobs))
    result = dict(observed_at_utc=datetime.now(timezone.utc).isoformat(),
        source=dict(path=str(SOURCE), sha256=hashlib.sha256(source).hexdigest()),
        player_page=page, media=[dict(job, response=check) for job, check in zip(jobs, checks)],
        limits=['当前远端网页及HTTP响应，与保留客户端资源的版本独立。',
                '仅GET播放器HTML及HEAD媒体，没有下载媒体、执行网页、播放或启动客户端。',
                'HEAD成功不证明浏览器能解码或实际播放；HEAD失败也不直接证明GET不可用。',
                '原六个player_url没有playmode=fullscreen；当前页面仅fullscreen分支含VideoPlayCompleted宿主调用。',
                '未改生产视频URL、提交时机或剧情完成条件。'])
    (OUT / 'evidence.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps(dict(page_status=page['status'],
                          media=[dict(id=job['id'], status=check['status'],
                                      content_type=check.get('headers', {}).get('Content-Type'))
                                 for job, check in zip(jobs, checks)]), ensure_ascii=False))


if __name__ == '__main__':
    main()

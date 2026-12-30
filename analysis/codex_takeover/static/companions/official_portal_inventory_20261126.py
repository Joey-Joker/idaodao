from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin, urlsplit
import urllib.request


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.scripts = []
        self.current = None
        self.texts = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == 'a' and values.get('href'):
            self.current = [values['href'], []]
        elif tag == 'script' and values.get('src'):
            self.scripts.append(values['src'])

    def handle_data(self, data):
        self.texts.append(data)
        if self.current is not None:
            self.current[1].append(data)

    def handle_endtag(self, tag):
        if tag == 'a' and self.current is not None:
            url, parts = self.current
            self.links.append((url, ''.join(parts).strip()))
            self.current = None


folder = Path(__file__).with_name('official_sources_20261126')
folder.mkdir(exist_ok=True)
for url in sys.argv[1:] or ['https://wuxia.qq.com/main.shtml']:
    if not url.startswith(('https://wuxia.qq.com/', 'https://game.gtimg.cn/images/js/fillnewsgicp/',
                           'https://apps.game.qq.com/wmp/v3.1/')):
        raise ValueError('only the supplied official PC portal is allowed')
    request = urllib.request.Request(url, headers={'Referer': 'https://wuxia.qq.com/'})
    with urllib.request.urlopen(request, timeout=25) as response:
        raw = response.read()
    try:
        document = raw.decode('utf-8')
        charset = 'utf-8'
    except UnicodeDecodeError:
        document = raw.decode('gb18030')
        charset = 'gb18030'
    if 'apps.game.qq.com/' in url:
        name = 'search_' + hashlib.sha256(url.encode()).hexdigest()[:12]
        (folder / (name + '.jsonp')).write_bytes(raw)
        payload = json.loads(document.partition('=')[2].removesuffix(';'))
        message = payload['msg']
        records = message.get('result', []) if isinstance(message, dict) else []
        matches = [row for row in records if any(word in str(row)
                   for word in ('伙伴', '师妹', '合击', '晋升', '神思'))]
        detail = Links()
        if isinstance(message, dict):
            detail.feed(message.get('sContent', ''))
        content = ' '.join(detail.texts)
        excerpts = [content[max(0, match.start()-50):match.end()+300]
                    for match in re.finditer('伙伴|师妹|合击|晋升|神思|破伤', content)]
        print(json.dumps(dict(url=url, sha256=hashlib.sha256(raw).hexdigest(),
                              status=payload['status'], total=message.get('totalpage')
                              if isinstance(message, dict) else message, matches=matches,
                              title=message.get('sTitle') if isinstance(message, dict) else None,
                              content_keys=list(message) if isinstance(message, dict) else [],
                              excerpts=excerpts), ensure_ascii=False))
        continue
    if url.endswith('.js'):
        (folder / Path(url).name).write_bytes(raw)
        print(json.dumps(dict(url=url, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                              urls=re.findall(r'https?[^\s\"\']+', document)), ensure_ascii=False))
        continue
    parser = Links()
    parser.feed(document)
    flat = ' '.join(parser.texts)
    excerpts = [flat[max(0, match.start()-100):match.end()+240]
                for match in re.finditer('伙伴|师妹|合击|晋升|神思', flat)]
    links = [(urljoin(url, href), title) for href, title in parser.links
             if any(word in title for word in ('伙伴', '师妹', '合击', '晋升', '神思'))]
    result = dict(url=url, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                  charset=charset, title=re.search('<title>(.*?)</title>', document, re.S).group(1),
                  links=links, excerpts=excerpts, scripts=parser.scripts)
    name = Path(urlsplit(url).path).name.replace('.', '_')
    if urlsplit(url).query:
        name += '_' + hashlib.sha256(url.encode()).hexdigest()[:8]
    (folder / (name + '.html')).write_bytes(raw)
    (folder / (name + '.json')).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))

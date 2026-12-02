#!/usr/bin/env python3
"""Read a public LinkedIn post's preview (title, text, image) into admin/drafts/linkedin.json.
The image is saved under images/news/ because LinkedIn image links expire."""
import datetime, html, json, pathlib, re, sys, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
url = sys.argv[1].strip()
out = {'url': url, 'requested': datetime.datetime.utcnow().isoformat(timespec='seconds') + 'Z', 'ok': False}
UAS = ['LinkedInBot/1.0 (compatible; Mozilla/5.0; Apache-HttpClient +http://www.linkedin.com)',
       'facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)',
       'Twitterbot/1.0',
       'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36']


def fetch(u, ua, binary=False):
    req = urllib.request.Request(u, headers={'User-Agent': ua, 'Accept-Language': 'en-US,en;q=0.9'})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
        return data if binary else data.decode('utf-8', 'replace')


def meta(page, key):
    for pat in (r'<meta[^>]+(?:property|name)="%s"[^>]+content="([^"]*)"' % re.escape(key),
                r'<meta[^>]+content="([^"]*)"[^>]+(?:property|name)="%s"' % re.escape(key)):
        m = re.search(pat, page)
        if m:
            return html.unescape(m.group(1)).strip()
    return ''


try:
    if not re.match(r'^https://([a-z]+\.)?linkedin\.com/', url):
        raise ValueError('Please paste a linkedin.com post link.')
    page, used = '', ''
    for ua in UAS:
        try:
            page = fetch(url, ua)
            if meta(page, 'og:title') or meta(page, 'og:description'):
                used = ua
                break
        except Exception as e:  # try the next client name
            print('  ', ua.split('/')[0], '->', e)
    if not used:
        raise RuntimeError('LinkedIn did not share a preview for this post. It may be private, '
                           'or LinkedIn blocked the request. You can still fill in the post by hand.')
    title = meta(page, 'og:title')
    text = meta(page, 'og:description') or meta(page, 'description')
    title = re.sub(r'\s*\|\s*LinkedIn\s*$', '', title)
    title = re.sub(r'^.*? on LinkedIn:\s*', '', title)
    img = meta(page, 'og:image')
    date = ''
    m = re.search(r'"datePublished"\s*:\s*"(\d{4}-\d{2}-\d{2})', page)
    if m:
        date = m.group(1)
    local = ''
    if img and 'static.licdn.com' not in img:  # skip LinkedIn's generic logo
        data = fetch(html.unescape(img), UAS[-1], binary=True)
        if len(data) > 2000:
            name = 'li-' + datetime.datetime.utcnow().strftime('%Y%m%d%H%M%S') + '.jpg'
            (ROOT / 'images' / 'news').mkdir(parents=True, exist_ok=True)
            (ROOT / 'images' / 'news' / name).write_bytes(data)
            local = 'images/news/' + name
    first = re.split(r'(?<=[.!?])\s', text, 1)[0] if text else ''
    out.update({'ok': True, 'title': (first if len(first) < 110 else title)[:140], 'text': text[:600],
                'image': local, 'date': date})
except Exception as e:
    out['error'] = str(e)

(ROOT / 'admin' / 'drafts').mkdir(parents=True, exist_ok=True)
(ROOT / 'admin' / 'drafts' / 'linkedin.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False)[:400])

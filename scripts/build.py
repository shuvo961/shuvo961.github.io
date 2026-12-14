#!/usr/bin/env python3
"""Render data/*.json into index.html (static, SEO-friendly). Run from the repo root."""
import json, re, html, datetime, pathlib
import content

ROOT = pathlib.Path(__file__).resolve().parent.parent
D = lambda n: json.loads((ROOT / 'data' / n).read_text(encoding='utf-8'))

def nice(d):
    t = datetime.date.fromisoformat(d)
    return f"{t.strftime('%b')} {t.day}, {t.year}"

def sub_block(s, key, val):
    pat = re.compile(r'(<!--b:%s-->).*?(<!--/b:%s-->)' % (key, key), re.S)
    s2, n = pat.subn(lambda m: m.group(1) + val + m.group(2), s)
    assert n >= 1, f'marker {key} not found'
    return s2

def sub_re(s, pat, repl):
    s2, n = re.subn(pat, repl, s, count=1, flags=re.S)
    assert n == 1, f'pattern not found: {pat[:60]}'
    return s2

def main():
    pubs, news, m = D('publications.json'), D('news.json'), D('metrics.json')
    sch, rev = m['scholar'], m['reviews']
    s = (ROOT / 'index.html').read_text(encoding='utf-8')
    s = content.render(s, D('content.json'))

    pubs = sorted(pubs, key=lambda p: (bool(p.get('other')), -int(p.get('y') or 0)))
    npapers = sum(1 for p in pubs if not p.get('other') and p.get('k') != 'Manuscript' and not p.get('hidden'))
    shown = [p for p in pubs if not p.get('hidden')]
    cites, h, i10 = sch['citations'], sch['h'], sch['i10']
    py = [list(x) for x in sch['per_year']]
    cmax = max([c for _, c in py] + [1])

    j = lambda o: json.dumps(o, ensure_ascii=False).replace('</', '<\\/')
    s = sub_re(s, r'const pubs = \[.*?\];\n', lambda _: f'const pubs = {j(shown)};\n')
    news = sorted(news, key=lambda n: n.get('date', ''), reverse=True)
    s = sub_re(s, r'const news = \[.*?\];\n', lambda _: f'const news = {j(news)};\n')
    s = sub_re(s, r'const cy = \[.*?\], cmax = \d+;', lambda _: f'const cy = {j(py)}, cmax = {cmax};')
    s = sub_re(s, r'aria-label="Citations per year: [^"]*"',
               lambda _: 'aria-label="Citations per year: ' + ', '.join(f'{y} {c}' for y, c in py) + '"')
    for label, val in [('Citations', cites), ('h-index', h), ('i10-index', i10), ('Papers and preprints', npapers)]:
        s = sub_re(s, r'<strong data-n="\d+">0</strong><span>%s</span>' % re.escape(label),
                   lambda _, v=val, l=label: f'<strong data-n="{v}">0</strong><span>{l}</span>')

    tot = rev['total']
    yrs = sorted({jn['year'] for jn in rev['journals']})
    yr = f'{yrs[0]}–{yrs[-1]}' if len(yrs) > 1 else f'{yrs[0]}'
    s = sub_block(s, 'impact', f'{cites} citations · {tot} verified peer reviews')
    s = sub_block(s, 'schdate', nice(sch['updated']))
    s = sub_block(s, 'cites', str(cites))
    s = sub_block(s, 'h', str(h))
    s = sub_block(s, 'papcites', f'{npapers} papers and preprints, {cites} citations')
    s = sub_block(s, 'npapers', str(npapers))
    lis = '\n'.join(
        f'      <li><span class="n">{jn["count"]}<small>review{"s" if jn["count"] != 1 else ""}</small></span><div><b>{html.escape(jn["name"])}</b>'
        f'<small>{html.escape(jn.get("publisher", ""))}</small></div><span class="yr">{jn["year"]}</span></li>'
        for jn in sorted(rev['journals'], key=lambda x: (-x['year'], -x['count'])))
    s = sub_block(s, 'reviews',
                  f'<div class="prv-h"><h3>Peer review · {tot} verified reviews</h3><span>Source: ORCID · updated {nice(rev["updated"])}</span></div>\n'
                  f'    <ul>\n{lis}\n    </ul>')
    note = rev.get('note', '')
    s = sub_re(s, r'<div class="note" style="margin-top:12px">.*?</div>|<!--rnote-->',
               lambda _: f'<div class="note" style="margin-top:12px">{html.escape(note)}</div>' if note else '<!--rnote-->')
    s = sub_re(s, r'"p": "\d+ verified reviews on ORCID \([^)]*\)\.',
               lambda _: f'"p": "{tot} verified reviews on ORCID ({yr}).')
    (ROOT / 'resume').mkdir(exist_ok=True)
    (ROOT / 'resume' / 'index.html').write_text(content.resume(D('content.json'), pubs, m), encoding='utf-8')
    (ROOT / 'index.html').write_text(s, encoding='utf-8')
    print(f'built: {len(shown)} pubs, {len(news)} news, {cites} cites, {tot} reviews')

if __name__ == '__main__':
    main()


# ---------------------------------------------------------------- extra pages
PAGES = {
    'about': ('About Sabbir Alom Shuvo · Ph.D. Candidate, Louisiana Tech University',
              'About Sabbir Alom Shuvo: Ph.D. candidate in Computational Analysis and Modeling and Graduate Research '
              'Assistant in the AM³ Laboratory at Louisiana Tech University\'s Institute for Micromanufacturing. '
              'Background, education, experience, leadership and awards.'),
    'research': ('Research & Publications · Sabbir Alom Shuvo',
                 'Research and publications by Sabbir Alom Shuvo at Louisiana Tech University\'s Institute for '
                 'Micromanufacturing: digital twins for additive manufacturing, scientific machine learning, '
                 'citations and peer review.'),
}


def pages():
    s = (ROOT / 'index.html').read_text(encoding='utf-8')
    for slug_, (title, desc) in PAGES.items():
        url = f'https://sashuvo.com/{slug_}/'
        t = sub_re(s, r'<title>.*?</title>', lambda _: f'<title>{html.escape(title, False)}</title>')
        t = sub_re(t, r'<meta name="description" content="[^"]*">',
                   lambda _: f'<meta name="description" content="{html.escape(desc)}">')
        t = sub_re(t, r'<link rel="canonical" href="[^"]*">', lambda _: f'<link rel="canonical" href="{url}">')
        t = sub_re(t, r'<meta property="og:url" content="[^"]*">', lambda _: f'<meta property="og:url" content="{url}">')
        t = sub_re(t, r'<meta property="og:title" content="[^"]*">',
                   lambda _: f'<meta property="og:title" content="{html.escape(title)}">')
        d = ROOT / slug_
        d.mkdir(exist_ok=True)
        (d / 'index.html').write_text(t, encoding='utf-8')
    # old Hostinger gallery address
    d = ROOT / 'portfoilo'
    d.mkdir(exist_ok=True)
    (d / 'index.html').write_text('<!DOCTYPE html><meta charset="utf-8"><title>Gallery · Sabbir Alom Shuvo</title>'
                                  '<link rel="canonical" href="https://sashuvo.com/#gallery">'
                                  '<meta http-equiv="refresh" content="0; url=/#gallery">'
                                  '<a href="/#gallery">Gallery</a>\n', encoding='utf-8')
    today = datetime.date.today().isoformat()
    urls = [('https://sashuvo.com/', '1.0'), ('https://sashuvo.com/about/', '0.8'), ('https://sashuvo.com/research/', '0.8'), ('https://sashuvo.com/resume/', '0.7')]
    (ROOT / 'sitemap.xml').write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
        ''.join(f'  <url><loc>{u}</loc><lastmod>{today}</lastmod><priority>{p}</priority></url>\n' for u, p in urls) +
        '</urlset>\n', encoding='utf-8')
    print('pages: about, research, portfoilo, sitemap')


if __name__ == '__main__':
    pages()

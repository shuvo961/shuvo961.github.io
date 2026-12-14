#!/usr/bin/env python3
"""Editable site sections (data/content.json) rendered into index.html.

Run `python3 scripts/content.py extract` once to pull the current sections out of
index.html; build.py calls render() on every build.
"""
import html, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
E = lambda t: html.escape(str(t or ''), quote=False)
J = lambda o: json.dumps(o, ensure_ascii=False).replace('</', '<\\/')
DEFAULT_ICON = '<circle cx="12" cy="12" r="8"/><path d="M12 8v8M8 12h8"/>'


def _one(pat, s, flags=re.S):
    m = re.search(pat, s, flags)
    assert m, f'not found: {pat[:60]}'
    return m


def _sub(s, pat, repl):
    s2, n = re.subn(pat, repl, s, count=1, flags=re.S)
    assert n == 1, f'pattern not found: {pat[:60]}'
    return s2


def _jsarr(src):
    """Parse the hand-written `{t:'..', d:'..', i:'..'}` arrays."""
    out = []
    for m in re.finditer(r"\{t:'((?:[^'\\]|\\.)*)', d:'((?:[^'\\]|\\.)*)', i:'((?:[^'\\]|\\.)*)'\}", src):
        out.append({k: v.replace("\\'", "'") for k, v in zip('tdi', m.groups())})
    return out


def _text(h):
    return html.unescape(re.sub(r'<[^>]+>', '', h)).strip()


def extract():
    s = (ROOT / 'index.html').read_text(encoding='utf-8')
    c = {}
    c['objective'] = _text(_one(r'<p class="objtext">(.*?)</p>', s).group(1)).replace('  ', ' ')
    c['areas'] = _jsarr(_one(r'const areas = \[(.*?)\n\];', s).group(1))
    c['analysis'] = _jsarr(_one(r'const ana = \[(.*?)\n\];', s).group(1))
    tl2 = _one(r'<div class="tl2">(.*?)\n  </div>\n', s).group(1)
    for key, cap in [('education', 'Education'), ('experience', 'Experience')]:
        col = _one(r'<h3 class="tcap">%s</h3><ol class="tlist">(.*?)</ol></div>' % cap, tl2).group(1)
        items = []
        for li in re.findall(r'<li class="ti[^"]*" style="--i:\d+">(.*?</ul>)</li>', col, re.S):
            when = _one(r'<div class="when">(.*?)</div>', li).group(1)
            cur = '<b>Current</b>' in when
            items.append({'title': _text(_one(r'<h3>(.*?)</h3>', li).group(1)),
                          'org': _text(_one(r'<div class="org">(.*?)</div>', li).group(1)),
                          'when': _text(when.replace(' · <b>Current</b>', '')), 'current': cur,
                          'points': [_text(p) for p in re.findall(r'<li>(.*?)</li>', li)]})
        c[key] = items
    bg = json.loads(_one(r'const bg = (\{.*?\});\n', s).group(1))
    c['leadership'] = [{'title': x['h'], 'detail': x.get('o', ''), 'note': x.get('p', ''), 'current': bool(x.get('now'))}
                       for x in bg['Leadership & service']]
    skg = _one(r'<div class="skgs">(.*?)</div></div></div>\n', s).group(1) + '</div></div>'
    c['skills'] = [{'group': _text(g), 'items': [_text(x) for x in re.findall(r'<span class="sk">(.*?)</span>', body)]}
                   for g, body in re.findall(r'<div class="skg reveal"><h3>(.*?)</h3><div class="chips">(.*?)</div></div>', skg)]
    c['tools'] = [{'abbr': a, 'color': col, 'name': _text(n)} for col, a, n in
                  re.findall(r'<div><i style="--c:([^"]+)">(.*?)</i>(.*?)</div>', _one(r'<div class="tools reveal"[^>]*>(.*?)</div>\n', s).group(1))]
    cgs = _one(r'<div class="cgs">(.*?)</ul></div></div>\n', s).group(1) + '</ul></div>'
    for key, cap in [('certifications', 'Certifications'), ('awards', 'Honors &amp; awards'), ('memberships', 'Professional memberships')]:
        ul = _one(r'<h3>%s</h3><ul class="clist">(.*?)</ul>' % re.escape(cap), cgs).group(1)
        c[key] = [{'name': _text(b), 'note': _text(n)} for b, n in re.findall(r'<li><b>(.*?)</b><span>(.*?)</span></li>', ul)]
    res = _one(r'<div class="res reveal">(.*?)\n  </div>', s).group(1)
    c['results'] = []
    for b, sp, sm in re.findall(r'<div><b>(.*?)</b><span>(.*?)</span><small>(.*?)</small></div>', res):
        fix = lambda t: _text(re.sub(r'<!--b:(\w+)-->.*?<!--/b:\1-->', r'{\1}', t))
        c['results'].append({'big': fix(b), 'label': fix(sp), 'note': fix(sm)})
    (ROOT / 'data' / 'content.json').write_text(json.dumps(c, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print('extracted', {k: len(v) if isinstance(v, list) else 'text' for k, v in c.items()})


def tok(t):
    """{cites} and {h} become build markers that build.py fills with live numbers."""
    return re.sub(r'\{(cites|h)\}', lambda m: f'<!--b:{m.group(1)}-->0<!--/b:{m.group(1)}-->', E(t))


def render(s, c):
    words = c['objective'].split()
    s = _sub(s, r'<p class="objtext">.*?</p>', lambda _: '<p class="objtext">' + ''.join(
        f'<span style="--d:{i * 25}ms">{E(w)} </span>' for i, w in enumerate(words)) + '</p>')
    for name, key in [('areas', 'areas'), ('ana', 'analysis')]:
        arr = [{'t': x['t'], 'd': x['d'], 'i': x.get('i') or DEFAULT_ICON} for x in c[key]]
        s = _sub(s, r'const %s = \[.*?\n\];' % name, lambda _: f'const {name} = {J(arr)};'.replace('}, {', '},\n  {').replace('[{', '[\n  {').replace('}];', '}\n];'))

    def col(cap, items):
        lis = ''.join(
            f'<li class="ti{" now" if x.get("current") else ""}" style="--i:{i}"><div class="when">{E(x["when"])}'
            f'{" · <b>Current</b>" if x.get("current") else ""}</div><h3>{E(x["title"])}</h3><div class="org">{E(x["org"])}</div>'
            f'<ul>{"".join(f"<li>{E(p)}</li>" for p in x.get("points", []) if p)}</ul></li>' for i, x in enumerate(items))
        return f'<div class="tcol"><h3 class="tcap">{cap}</h3><ol class="tlist">{lis}</ol></div>'
    s = _sub(s, r'<div class="tl2">.*?\n  </div>\n', lambda _: '<div class="tl2">\n    ' + col('Education', c['education']) +
             '\n    ' + col('Experience', c['experience']) + '\n  </div>\n')

    nsk = sum(len(g['items']) for g in c['skills'])
    s = _sub(s, r'<p>\d+ skills across', lambda _: f'<p>{nsk} skills across')
    s = _sub(s, r'<div class="tools reveal"([^>]*)>.*?</div>\n', lambda m: f'<div class="tools reveal"{m.group(1)}>' + ''.join(
        f'<div><i style="--c:{E(t["color"]) or "#ff5a1f"}">{E(t["abbr"])}</i>{E(t["name"])}</div>' for t in c['tools']) + '</div>\n')
    s = _sub(s, r'<div class="skgs">.*?</div></div></div>\n', lambda _: '<div class="skgs">' + ''.join(
        f'<div class="skg reveal"><h3>{E(g["group"])}</h3><div class="chips">' +
        ''.join(f'<span class="sk">{E(x)}</span>' for x in g['items']) + '</div></div>' for g in c['skills']) + '</div>\n')
    ul = lambda cap, xs: (f'<div class="cg reveal"><h3>{cap}</h3><ul class="clist">' +
                          ''.join(f'<li><b>{E(x["name"])}</b><span>{E(x["note"])}</span></li>' for x in xs) + '</ul></div>') if xs else ''
    s = _sub(s, r'<div class="cgs">.*?</ul></div></div>\n', lambda _: '<div class="cgs">' + ul('Certifications', c['certifications']) +
             ul('Honors &amp; awards', c['awards']) + ul('Professional memberships', c['memberships']) + '</div>\n')
    s = _sub(s, r'<div class="res reveal">.*?\n  </div>', lambda _: '<div class="res reveal">' + ''.join(
        f'\n    <div><b>{tok(r["big"])}</b><span>{tok(r["label"])}</span><small>{tok(r["note"])}</small></div>' for r in c['results']) + '\n  </div>')

    old = json.loads(_one(r'const bg = (\{.*?\});\n', s).group(1))
    tl = lambda xs: [{k: v for k, v in {'h': x['title'], 'o': f'{x["org"]} · {x["when"]}', 'p': ' '.join(x.get('points', [])),
                                        'now': 1 if x.get('current') else None}.items() if v} for x in xs]
    bg = {'Education': tl(c['education']), 'Experience': tl(c['experience']),
          'Leadership & service': [{k: v for k, v in {'h': x['title'], 'o': x.get('detail'), 'p': x.get('note'),
                                                      'now': 1 if x.get('current') else None}.items() if v} for x in c['leadership']],
          'Honors & certifications': [{'h': x['name'], 'o': x['note']} for x in c['awards'] + c['certifications']],
          'Skills': [{'h': g['group'], 'o': ' · '.join(g['items'])} for g in c['skills']]}
    for k, v in old.items():
        bg.setdefault(k, v)
    s = _sub(s, r'const bg = \{.*?\};\n', lambda _: f'const bg = {J(bg)};\n')

    # availability tags under "Seeking full-time roles"
    av = (c.get('availability') or [{}])[0]
    s = _sub(s, r'<!--c:avail-->.*?<!--/c:avail-->', lambda _: '<!--c:avail-->' + (
        '<div class="otags">' + ''.join(f'<span>{E(t.strip())}</span>' for t in av['text'].split('·') if t.strip()) + '</div>'
        if av.get('show') and av.get('text') else '') + '<!--/c:avail-->')
    # talks & posters
    tk = c.get('talks', [])
    ev = tk[0]['event'] if tk else ''
    lis = ''.join(f'\n      <li>' + (f'<a href="{E(x["link"])}" target="_blank" rel="noopener">{E(x["title"])} ↗</a>' if x.get('link', '').startswith('http') else E(x['title'])) +
                  f'<small>{E(" · ".join(v for v in [x.get("role"), x.get("event") if x.get("event") != ev else ""] if v))}</small></li>' for x in tk)
    s = _sub(s, r'<div class="pres reveal" id="talks">.*?</ol>\n  </div>', lambda _: (
        '<div class="pres reveal" id="talks">\n    <div class="prv-h" style="margin-bottom:12px"><h3 style="font-size:24px;font-weight:800">Talks &amp; presentations</h3>'
        f'<span>{E(ev)}</span></div>\n    <ol>{lis}\n    </ol>\n  </div>') if tk else '<div class="pres reveal" id="talks" hidden><ol></ol>\n  </div>')
    # recommendations
    rs = [r for r in c.get('testimonials', []) if r.get('quote')]
    s = _sub(s, r'<!--c:recs-->.*?<!--/c:recs-->', lambda _: '<!--c:recs-->' + ((
        '<section class="band" id="recs"><div class="wrap">\n  <div class="sec-h reveal"><h2>Recommendations</h2><p>What advisors and colleagues say about working with me.</p></div>\n  <div class="recs">' +
        ''.join(f'<figure class="rec reveal"><blockquote>{E(r["quote"])}</blockquote><figcaption><b>{E(r.get("name"))}</b><span>{E(r.get("role"))}</span>'
                + (f'<a href="{E(r["link"])}" target="_blank" rel="noopener">Profile ↗</a>' if r.get('link', '').startswith('http') else '') + '</figcaption></figure>' for r in rs) +
        '</div>\n</div></section>') if rs else '') + '<!--/c:recs-->')
    return s


if __name__ == '__main__':
    if sys.argv[1:] == ['extract']:
        extract()


def resume(c, pubs, metrics):
    """A printable one-page résumé at /resume/, built from the same data."""
    sch, rev = metrics['scholar'], metrics['reviews']
    av = (c.get('availability') or [{}])[0]
    tl = lambda xs: ''.join(
        f'<div class="it"><div class="r"><b>{E(x["title"])}</b><span>{E(x["when"])}</span></div><div class="o">{E(x["org"])}</div>'
        + (f'<ul>{"".join(f"<li>{E(p)}</li>" for p in x.get("points", []) if p)}</ul>' if x.get('points') else '') + '</div>' for x in xs)
    mine = [p for p in pubs if not p.get('hidden') and not p.get('other')]
    pl = ''.join(f'<li>{E(p.get("au") or "Sabbir Alom Shuvo")} ({E(p.get("y"))}). <i>{E(p["t"])}</i>. {E(p.get("v"))}.'
                 + (f' <a href="https://doi.org/{E(p["doi"])}">doi:{E(p["doi"])}</a>' if p.get('doi') else '') + '</li>' for p in mine)
    pl = pl.replace('Sabbir Alom Shuvo', '<b>Sabbir Alom Shuvo</b>')
    certs = ' · '.join(E(x['name']) for x in c['certifications'])
    awards = ''.join(f'<li><b>{E(x["name"])}</b>, {E(x["note"])}</li>' for x in c['awards'])
    lead = ''.join(f'<li><b>{E(x["title"])}</b>, {E(x.get("detail"))}</li>' for x in c['leadership'])
    skills = ''.join(f'<div><b>{E(g["group"])}:</b> {E(", ".join(g["items"]))}</div>' for g in c['skills'])
    talks = ''.join(f'<li>{E(x["title"])} <span>({E(x.get("event"))})</span></li>' for x in c.get('talks', []))
    return f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'unsafe-inline' https://*.googletagmanager.com; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data: https:; connect-src 'self' https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com; object-src 'none'; base-uri 'self'">
<title>Résumé · Sabbir Alom Shuvo</title>
<meta name="description" content="One-page résumé of Sabbir Alom Shuvo: Ph.D. candidate in Computational Analysis and Modeling at Louisiana Tech University. Machine learning, statistics, process modeling.">
<link rel="canonical" href="https://sashuvo.com/resume/">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700&family=Sora:wght@600;700;800&family=Syne:wght@700&display=swap">
<script async src="https://www.googletagmanager.com/gtag/js?id=G-E55VW374ZQ"></script>
<script>window.dataLayer = window.dataLayer || []; function gtag(){{dataLayer.push(arguments);}} gtag('js', new Date()); gtag('config', 'G-E55VW374ZQ');</script>
<style>
:root{{--hot:#e0480f;--ink:#14201f;--mute:#56656a;--line:#dfe5e4}}
*{{box-sizing:border-box}}body{{margin:0;background:radial-gradient(50% 40% at 85% 0%,#ff5a1f33,transparent 70%),radial-gradient(40% 40% at 0% 60%,#1fa4b52a,transparent 70%),#060b0d;background-attachment:fixed;color:var(--ink);font:13.5px/1.5 'Plus Jakarta Sans',system-ui,sans-serif}}
.bar{{position:sticky;top:0;display:flex;justify-content:space-between;align-items:center;gap:10px;padding:12px 20px;background:rgba(6,11,13,.6);backdrop-filter:blur(16px);border-bottom:1px solid rgba(255,255,255,.08);color:#fff;z-index:2}}.bar a b{{font:700 18px Syne,sans-serif}}.bar a b i{{font-style:normal;color:#ff7a3d}}
.bar a{{color:#fff;text-decoration:none;font-weight:600}}.bar button{{font:700 14px 'Plus Jakarta Sans',sans-serif;background:#ff5a1f;color:#fff;border:0;border-radius:999px;padding:10px 18px;cursor:pointer}}
.page{{max-width:860px;margin:24px auto;background:#fff;padding:44px 52px;box-shadow:0 30px 80px -30px #000;border-radius:14px}}
h1{{font:800 30px/1.1 Sora,'Plus Jakarta Sans',sans-serif;margin:0}}h1 span{{color:var(--hot)}}
.sub{{font-weight:600;margin:6px 0 4px}}.ct{{color:var(--mute);font-size:12.5px}}.ct a{{color:inherit}}
.av{{display:inline-block;margin-top:8px;font-size:12px;font-weight:700;color:#1d8a5c;background:#e5f7ee;border-radius:999px;padding:3px 10px}}
h2{{font:800 13px Sora,sans-serif;letter-spacing:.12em;text-transform:uppercase;color:var(--hot);border-bottom:1.5px solid var(--line);padding-bottom:4px;margin:20px 0 8px}}
.it{{margin:0 0 9px}}.r{{display:flex;justify-content:space-between;gap:10px}}.r span{{color:var(--mute);white-space:nowrap;font-size:12.5px}}.o{{color:var(--mute);font-size:12.5px}}
ul{{margin:3px 0 0;padding-left:18px}}li{{margin:1px 0}}.sk div{{margin:2px 0}}.pubs li{{margin:3px 0}}.pubs a{{color:var(--mute)}}
.two{{display:grid;grid-template-columns:1fr 1fr;gap:0 28px}}li span{{color:var(--mute)}}
@media(max-width:700px){{.page{{padding:26px 20px;margin:0;border-radius:0}}.two{{grid-template-columns:1fr}}.r{{flex-direction:column;gap:0}}}}
@media print{{@page{{margin:12mm}}body{{background:#fff}}.bar{{display:none}}.page{{box-shadow:none;margin:0;padding:0;max-width:none}}a{{text-decoration:none}}h2{{break-after:avoid}}.it{{break-inside:avoid}}}}
</style></head><body>
<div class="bar"><a href="/">← <b>Sabbir <i>Shuvo</i></b></a><button type="button" onclick="print()">Save as PDF / Print</button></div>
<main class="page">
<h1>Sabbir Alom <span>Shuvo</span></h1>
<div class="sub">Ph.D. Candidate, Computational Analysis &amp; Modeling · Graduate Research Assistant, AM³ Lab, Institute for Micromanufacturing, Louisiana Tech University</div>
<div class="ct">Ruston, Louisiana · <a href="mailto:shovon961@gmail.com">shovon961@gmail.com</a> · <a href="https://sashuvo.com">sashuvo.com</a> · <a href="https://www.linkedin.com/in/s-shuvo/">linkedin.com/in/s-shuvo</a> · <a href="https://scholar.google.com/citations?user=EXq6ingAAAAJ">Google Scholar</a> ({sch["citations"]} citations, h-index {sch["h"]})</div>
{f'<div class="av">{E(av.get("text"))}</div>' if av.get('show') and av.get('text') else ''}
<h2>Summary</h2><p style="margin:0">{E(c["objective"])}</p>
<h2>Experience</h2>{tl(c["experience"])}
<h2>Education</h2>{tl(c["education"])}
<h2>Skills</h2><div class="sk">{skills}</div>
<h2>Selected publications</h2><ol class="pubs">{pl}</ol>
<div class="two"><div><h2>Certifications</h2><p style="margin:0">{certs}</p>
<h2>Honors &amp; awards</h2><ul>{awards}</ul></div>
<div><h2>Leadership &amp; service</h2><ul>{lead}<li><b>Peer reviewer</b>, {rev["total"]} verified reviews on ORCID</li></ul></div></div>
{f'<h2>Talks &amp; presentations</h2><ul>{talks}</ul>' if talks else ''}
</main></body></html>
'''

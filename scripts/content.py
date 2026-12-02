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
    return s


if __name__ == '__main__':
    if sys.argv[1:] == ['extract']:
        extract()

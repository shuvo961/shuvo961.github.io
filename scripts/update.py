#!/usr/bin/env python3
"""Nightly refresh of data/*.json from Google Scholar, ORCID and OpenAlex.

Every source is optional: if one fails (Scholar often blocks automated
requests), the last good values are kept and the others still update.
Hand-written fields (abstracts, topics, short titles, "other" flags,
manual papers) are never overwritten.
"""
import datetime, json, os, pathlib, re, sys, time, unicodedata, urllib.request, urllib.error, html

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
ORCID = '0000-0002-7124-2459'
SCHOLAR = 'EXq6ingAAAAJ'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36'
TODAY = datetime.date.today().isoformat()
log = lambda *a: print(*a, file=sys.stderr)


def get(url, accept='application/json', tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': accept,
                                                       'Accept-Language': 'en-US,en;q=0.9'})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            log(f'  {url[:80]} -> HTTP {e.code}')
            if e.code in (403, 404, 429):
                return None
        except Exception as e:  # network hiccup
            log(f'  {url[:80]} -> {e}')
        time.sleep(3 * (i + 1))
    return None


def norm(t):
    t = unicodedata.normalize('NFKD', html.unescape(t or '')).lower()
    return re.sub(r'[^a-z0-9]+', '', t)


def ndoi(d):
    d = (d or '').lower().strip()
    return re.sub(r'^https?://(dx\.)?doi\.org/', '', d)


def load(name):
    return json.loads((DATA / name).read_text(encoding='utf-8'))


def save(name, obj):
    (DATA / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')


# ---------------------------------------------------------------- Scholar
def scholar():
    page = get(f'https://scholar.google.com/citations?user={SCHOLAR}&hl=en&cstart=0&pagesize=100',
               accept='text/html')
    if not page or 'gsc_rsb_std' not in page:
        log('Scholar: blocked, trying SerpApi')
        return serpapi()
    std = [int(x) if x.isdigit() else 0 for x in re.findall(r'class="gsc_rsb_std">(\d*)<', page)]
    if len(std) < 6:
        return None
    years = [int(y) for y in re.findall(r'class="gsc_g_t"[^>]*>(\d{4})<', page)]
    counts = {y: 0 for y in years}
    for z, v in re.findall(r'class="gsc_g_a"[^>]*z-index:(\d+)[^>]*>\s*<span class="gsc_g_al">(\d+)<', page):
        idx = len(years) - int(z)
        if 0 <= idx < len(years):
            counts[years[idx]] = int(v)
    per_paper = {}
    for row in re.findall(r'<tr class="gsc_a_tr">(.*?)</tr>', page, re.S):
        t = re.search(r'class="gsc_a_at"[^>]*>(.*?)</a>', row, re.S)
        c = re.search(r'class="gsc_a_ac[^"]*"[^>]*>(\d*)<', row)
        if t:
            per_paper[norm(re.sub('<[^>]+>', '', t.group(1)))] = int(c.group(1)) if c and c.group(1) else 0
    out = {'citations': std[0], 'h': std[2], 'i10': std[4],
           'per_year': [[y, counts[y]] for y in years], 'updated': TODAY}
    log(f'Scholar: {out["citations"]} citations, h {out["h"]}, {len(per_paper)} papers')
    return out, per_paper


def serpapi():
    """Scholar numbers through SerpApi (free plan), used when Scholar blocks us."""
    key = os.environ.get('SERPAPI_KEY')
    if not key:
        log('Scholar: no SERPAPI_KEY, keeping last values')
        return None
    raw = get('https://serpapi.com/search.json?engine=google_scholar_author&hl=en&num=100'
              f'&author_id={SCHOLAR}&api_key={key}')
    try:
        d = json.loads(raw)
        tab = {k: v['all'] for row in d['cited_by']['table'] for k, v in row.items()}
        out = {'citations': int(tab['citations']), 'h': int(tab['h_index']), 'i10': int(tab['i10_index']),
               'per_year': [[int(g['year']), int(g.get('citations') or 0)] for g in d['cited_by'].get('graph', [])],
               'updated': TODAY}
    except Exception as e:
        log(f'SerpApi: could not read the answer ({e}), keeping last values')
        return None
    py = dict(out['per_year'])  # SerpApi leaves out years with no citations
    if py:
        out['per_year'] = [[y, py.get(y, 0)] for y in range(min(py), max(py) + 1)]
    per_paper = {norm(a.get('title')): int((a.get('cited_by') or {}).get('value') or 0)
                 for a in d.get('articles', []) if a.get('title')}
    log(f'Scholar via SerpApi: {out["citations"]} citations, h {out["h"]}, {len(per_paper)} papers')
    return out, per_paper


# ---------------------------------------------------------------- OpenAlex
KIND = {'article': 'Journal', 'review': 'Journal', 'preprint': 'Preprint', 'posted-content': 'Preprint',
        'conference-paper': 'Conference', 'proceedings-article': 'Conference', 'book-chapter': 'Book chapter',
        'dissertation': 'Thesis'}


def openalex():
    raw = get(f'https://api.openalex.org/works?filter=author.orcid:{ORCID}&per_page=100'
              '&select=id,doi,title,publication_year,type,cited_by_count,primary_location,authorships,'
              'open_access,abstract_inverted_index&mailto=site-bot@users.noreply.github.com')
    if not raw:
        log('OpenAlex: unavailable')
        return []
    works = json.loads(raw).get('results', [])
    log(f'OpenAlex: {len(works)} works')
    return works


def abstract(inv):
    if not inv:
        return ''
    pos = sorted((p, w) for w, ps in inv.items() for p in ps)
    text = ' '.join(w for _, w in pos)
    return text if len(text) < 1200 else text[:1180].rsplit(' ', 1)[0] + '…'


def slug(t):
    s = re.sub(r'[^a-z0-9]+', '-', (t or '').lower()).strip('-')
    return '-'.join(s.split('-')[:5]) or f'paper-{int(time.time())}'


def guess_topic(t):
    t = t.lower()
    if re.search(r'manufactur|additive|powder|weld|alloy|melt|deposition|catalys|material|wire.?arc|friction', t):
        return 'Manufacturing & materials'
    return 'Computing & AI'


# ---------------------------------------------------------------- ORCID
def orcid_reviews():
    raw = get(f'https://pub.orcid.org/v3.0/{ORCID}/peer-reviews')
    if not raw:
        log('ORCID peer reviews: unavailable')
        return None
    groups = json.loads(raw).get('group', [])
    out = []
    for g in groups:
        gid = g['external-ids']['external-id'][0]['external-id-value']
        sums = [s for pg in g.get('peer-review-group', []) for s in pg.get('peer-review-summary', [])]
        if not sums:
            continue
        years = [int(s['completion-date']['year']['value']) for s in sums
                 if s.get('completion-date') and s['completion-date'].get('year')]
        org = (sums[0].get('convening-organization') or {}).get('name', '')
        out.append({'issn': gid.replace('issn:', ''), 'count': len(sums), 'year': max(years) if years else None,
                    'org': org})
    log(f'ORCID peer reviews: {sum(o["count"] for o in out)} in {len(out)} journals')
    return out


def journal_name(issn):
    raw = get(f'https://api.openalex.org/sources/issn:{issn}?select=display_name,host_organization_name')
    if raw:
        j = json.loads(raw)
        return j.get('display_name'), j.get('host_organization_name')
    return None, None


def orcid_works():
    raw = get(f'https://pub.orcid.org/v3.0/{ORCID}/works')
    if not raw:
        return []
    out = []
    for g in json.loads(raw).get('group', []):
        s = g['work-summary'][0]
        doi = next((e['external-id-value'] for e in (s.get('external-ids') or {}).get('external-id', [])
                    if e['external-id-type'] == 'doi'), '')
        y = ((s.get('publication-date') or {}).get('year') or {}).get('value')
        out.append({'title': s['title']['title']['value'], 'doi': ndoi(doi), 'year': int(y) if y else None,
                    'type': s.get('type', ''), 'venue': (s.get('journal-title') or {}).get('value', '')})
    log(f'ORCID works: {len(out)}')
    return out


# ---------------------------------------------------------------- main
def main():
    pubs, metrics = load('publications.json'), load('metrics.json')
    by_doi = {ndoi(p.get('doi')): p for p in pubs if p.get('doi')}
    by_title = {norm(p.get('t')): p for p in pubs}

    # Scholar totals + per-paper citations
    sch = scholar()
    if sch:
        sch[0]['per_year'] = sch[0]['per_year'] or metrics['scholar'].get('per_year', [])
        metrics['scholar'], per_paper = sch
        for p in pubs:
            c = per_paper.get(norm(p.get('t')))
            if c is not None:
                p['c'] = c

    # OpenAlex: new works, citation floor, abstracts
    for w in openalex():
        d = ndoi(w.get('doi'))
        p = by_doi.get(d) if d else None
        p = p or by_title.get(norm(w.get('title')))
        if p:
            if not sch:
                p['c'] = max(p.get('c') or 0, w.get('cited_by_count') or 0)
            if d and not p.get('doi'):
                p['doi'] = d
            if not p.get('ab') and w.get('abstract_inverted_index'):
                p['ab'], p['absrc'] = abstract(w['abstract_inverted_index']), 'Abstract via OpenAlex.'
            continue
        src = (w.get('primary_location') or {}).get('source') or {}
        authors = ', '.join(a['author']['display_name'] for a in w.get('authorships', []))
        first = bool(w.get('authorships')) and (w['authorships'][0]['author'].get('orcid') or '').endswith(ORCID)
        new = {'id': slug(w.get('title')), 'y': w.get('publication_year'), 'k': KIND.get(w.get('type'), 'Journal'),
               'topic': guess_topic(w.get('title', '') + ' ' + src.get('display_name', '')),
               't': w.get('title'), 'au': authors, 'v': src.get('display_name', ''), 'doi': d,
               'c': w.get('cited_by_count') or 0, 'oa': bool((w.get('open_access') or {}).get('is_oa')),
               'first': first, 'ab': abstract(w.get('abstract_inverted_index')),
               'absrc': 'Abstract via OpenAlex.' if w.get('abstract_inverted_index') else '', 'auto': True}
        if not first:
            new['other'] = True
            new['topic'] = 'Other co-authored'
        log(f'  + new paper from OpenAlex: {new["t"][:70]}')
        pubs.append(new)
        by_title[norm(new['t'])] = new
        if d:
            by_doi[d] = new

    # ORCID works that neither the site nor OpenAlex has yet
    for w in orcid_works():
        if (w['doi'] and w['doi'] in by_doi) or norm(w['title']) in by_title:
            continue
        new = {'id': slug(w['title']), 'y': w['year'], 'k': KIND.get(w['type'].replace('_', '-'), 'Journal'),
               'topic': guess_topic(w['title']), 't': w['title'], 'au': '', 'v': w['venue'], 'doi': w['doi'],
               'c': 0, 'oa': False, 'ab': '', 'absrc': '', 'auto': True}
        log(f'  + new paper from ORCID: {w["title"][:70]}')
        pubs.append(new)
        by_title[norm(w['title'])] = new

    # Peer reviews from ORCID
    revs = orcid_reviews()
    if revs is not None:
        old = {j['issn']: j for j in metrics['reviews'].get('journals', [])}
        journals = []
        for r in revs:
            o = old.get(r['issn'], {})
            name, pub = (o.get('name'), o.get('publisher')) if o.get('name') else journal_name(r['issn'])
            journals.append({'name': name or f'ISSN {r["issn"]}', 'publisher': pub or r['org'] or '',
                             'issn': r['issn'], 'count': r['count'], 'year': r['year'] or o.get('year')})
        orcid_issn = {j['issn'] for j in journals}
        journals += [j for j in metrics['reviews'].get('journals', []) if j.get('manual') and j.get('issn') not in orcid_issn]
        if journals:
            metrics['reviews'].update({'total': sum(j['count'] for j in journals), 'journals': journals,
                                       'updated': TODAY})

    # keep "updated" dates honest only when something was refreshed
    save('publications.json', pubs)
    save('metrics.json', metrics)


if __name__ == '__main__':
    main()

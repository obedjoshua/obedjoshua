#!/usr/bin/env python3
"""Refreshes data from GitHub (when GH_TOKEN is set) and rebuilds README.md + assets/."""
import base64, datetime as dt, json, os, urllib.request
from pathlib import Path
from xml.sax.saxutils import escape
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen

HERE = Path(__file__).parent; ROOT = HERE.parent; OUT = ROOT / 'assets'
CFG = json.loads((HERE / 'config.json').read_text('utf-8'))
DATA = json.loads((HERE / 'data.json').read_text('utf-8'))
LOGIN = CFG['login']
FONTS = {k: TTFont(HERE / 'fonts' / f'{k}.ttf') for k in ('sans', 'bold', 'mono', 'monob', 'impact', 'md', 'mdb')}
INK, SOFT, LIME, EDGE = '#ffffff', '#a1a1a6', '#cbf43c', '#46464c'
# ---------------------------------------------------------------- live data
def refresh():
    token = os.environ.get('GH_TOKEN')
    if not token:
        return print('No GH_TOKEN: using saved data.')
    q = '''query($login:String!){user(login:$login){followers{totalCount}
      repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC){totalCount nodes{name description isFork
        stargazerCount forkCount primaryLanguage{name} languages(first:10){edges{size node{name}}}}}
      contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionLevel}}}}}}'''
    req = urllib.request.Request('https://api.github.com/graphql',
        json.dumps({'query': q, 'variables': {'login': LOGIN}}).encode(),
        {'Authorization': 'Bearer ' + token, 'User-Agent': 'readme'})
    u = json.load(urllib.request.urlopen(req, timeout=30))['data']['user']
    repos = u['repositories']['nodes']; cal = u['contributionsCollection']['contributionCalendar']
    sizes = {}
    for r in repos:
        if not r['isFork']:
            for e in r['languages']['edges']:
                sizes[e['node']['name']] = sizes.get(e['node']['name'], 0) + e['size']
    total = sum(sizes.values()) or 1
    levels = ['NONE', 'FIRST_QUARTILE', 'SECOND_QUARTILE', 'THIRD_QUARTILE', 'FOURTH_QUARTILE']
    DATA.update(followers=u['followers']['totalCount'], repos=u['repositories']['totalCount'],
        stars=sum(r['stargazerCount'] for r in repos), total=cal['totalContributions'],
        days=[[d['date'], levels.index(d['contributionLevel'])] for w in cal['weeks'] for d in w['contributionDays']],
        languages=[[n, round(s * 100 / total)] for n, s in sorted(sizes.items(), key=lambda x: -x[1])[:5]],
        featured={r['name']: {'description': r['description'] or '', 'language': (r['primaryLanguage'] or {}).get('name', ''),
                  'stars': r['stargazerCount'], 'forks': r['forkCount']} for r in repos if r['name'] in CFG['featured']})
    (HERE / 'data.json').write_text(json.dumps(DATA, indent=1), 'utf-8')
    try:
        (HERE / 'avatar.png').write_bytes(urllib.request.urlopen(f'https://github.com/{LOGIN}.png?size=160', timeout=30).read())
    except OSError as e:
        print('Kept old avatar:', e)

# ---------------------------------------------------------------- drawing helpers
def width(s, size, font, track=0):
    f = FONTS[font]; cm = f.getBestCmap()
    return sum(f['hmtx'][cm.get(ord(c), '.notdef')][0] * size / f['head'].unitsPerEm + track for c in s)

def text(s, x, y, size, fill=INK, font='sans', track=0, anchor='start', stroke=None):
    f = FONTS[font]; cm = f.getBestCmap(); gs = f.getGlyphSet(); k = size / f['head'].unitsPerEm
    w = width(s, size, font, track)
    x -= w if anchor == 'end' else w / 2 if anchor == 'middle' else 0
    out, px = [], 0
    for c in s:
        g = cm.get(ord(c), '.notdef'); p = SVGPathPen(gs); gs[g].draw(p)
        if p.getCommands() and g != '.notdef':
            out.append(f'<path transform="translate({px:.0f})" d="{p.getCommands()}"/>')
        px += f['hmtx'][g][0] + track / k
    paint = f'fill="none" stroke="{stroke}" stroke-width="{1.2 / k:.0f}"' if stroke else f'fill="{fill}"'
    return f'<g {paint} transform="translate({x:.1f},{y}) scale({k:.5f},{-k:.5f})">{"".join(out)}</g>'

CSS = '''@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}@keyframes glow{50%{opacity:.3}}
@keyframes pop{from{opacity:0;transform:translateY(10px)}}@keyframes scan{from{transform:translateX(-160px)}60%,to{transform:translateX(900px)}}
.gl{animation:glow 2.4s ease-in-out infinite}.in{animation:pop .8s cubic-bezier(.2,.8,.2,1) both}.scan{animation:scan 6s ease-in-out infinite}
@media(prefers-reduced-motion:reduce){*{animation:none!important}}'''

def svg(w, h, body, css=''):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}"><style>{CSS}{css}</style>{body}</svg>'

def panel(w, h, body, delay=0):
    """Black card, grey outline, and a thin light that travels along the top edge."""
    b = f'''<defs><linearGradient id="ln" x1="0" x2="1"><stop stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<clipPath id="c"><rect width="{w}" height="{h}" rx="14"/></clipPath></defs><g clip-path="url(#c)"><rect width="{w}" height="{h}" fill="#000"/>{body}</g>
<rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="14" fill="none" stroke="{EDGE}" stroke-width="1.5"/>
<g clip-path="url(#c)"><rect class="scan" style="animation-delay:{delay}s" y="0" width="140" height="1.5" fill="url(#ln)"/></g>'''
    return b

def dot(x, y, r=3.5):
    return f'<circle class="gl" cx="{x}" cy="{y}" r="{r}" fill="{LIME}"/>'

def label(s, x, y, color=SOFT, size=11):
    return text(s, x, y, size, color, 'impact', 1.4)

def title(s, x, y, size=20):
    return dot(x + 4, y - size * .36) + text(s, x + 17, y, size, INK, 'impact', 1)

# ---------------------------------------------------------------- panels
def hero():
    shapes = ['M561 99V140L479 222V230L488 239V277L437 226V222Z',
              'M593 123V160L526 227L538 240L560 218V207L591 176V226L494 323V295L523 265V262L489 227Z',
              'M495 249L509 263L495 277Z', 'M599 182L645 227L520 352V312L605 226L599 220Z']
    b = '''<defs><linearGradient id="lg" gradientUnits="userSpaceOnUse" x1="440" y1="0" x2="640" y2="0"><stop stop-color="#55555a"/><stop offset=".75" stop-color="#fff"/></linearGradient>
<clipPath id="card"><rect x="17" y="39" width="702" height="414" rx="14"/></clipPath></defs><g clip-path="url(#card)"><rect x="17" y="39" width="702" height="414" fill="#000"/>'''
    b += text(f'@{LOGIN.upper()}', 49, 74, 10, INK, 'md', 1.6) + text('PORTFOLIO', 368, 74, 10, SOFT, 'md', 1.6, 'middle')
    b += text(f'ON GITHUB SINCE {CFG["since"]}', 687, 74, 10, INK, 'md', 1.6, 'end')
    b += f'<rect x="49" y="85" width="638" height="1" fill="{EDGE}"/>'
    b += '<g class="float">' + ''.join(f'<path class="pc" style="animation-delay:{i * .18}s" d="{d}" fill="url(#lg)"/>' for i, d in enumerate(shapes)) + '</g>'
    b += dot(54, 127, 5) + text("HI, I'M", 68, 133, 16, INK, 'impact', 2.4)
    size = min(108, 108 * 385 / width(CFG['hero'], 108, 'impact', 1))
    b += '<g class="in">' + text(CFG['hero'], 47, 242, size, INK, 'impact', 1) + '</g>'
    for i, line in enumerate(CFG['role']):
        b += f'<g class="in" style="animation-delay:{.3 + i * .2}s">' + text(line, 48, 299 + i * 48, 42, INK, 'impact', 2, stroke=INK if i else None) + '</g>'
    b += text('SCROLL', 49, 389, 9, SOFT, 'md', 2)
    b += f'<path class="down" d="M103 381V391M99 387L103 392L107 387" stroke="{LIME}" stroke-width="1.5" fill="none"/>'
    b += f'<rect x="17" y="410" width="702" height="1" fill="{EDGE}"/>'
    run, x = '', 0
    for word in CFG['ticker']:
        run += f'<circle cx="{x + 12}" cy="432" r="2.5" fill="{LIME}"/>' + text(word, x + 27, 438, 16, INK, 'impact', 1.6)
        x += 42 + width(word, 16, 'impact', 1.6)
    reps = int(702 // x) + 2
    b += '<g class="tick">' + ''.join(f'<g transform="translate({17 + i * x:.1f})">{run}</g>' for i in range(reps)) + '</g></g>'
    b += f'<rect x="17.75" y="39.75" width="700.5" height="412.5" rx="14" fill="none" stroke="{EDGE}" stroke-width="1.5"/>'
    css = (f'.tick{{animation:t {x / 40:.1f}s linear infinite}}@keyframes t{{to{{transform:translateX(-{x:.1f}px)}}}}'
           '.pc{animation:sl 1s cubic-bezier(.2,.8,.2,1) both}@keyframes sl{from{opacity:0;transform:translate(60px,-60px)}}'
           '.float{animation:fl 6s ease-in-out infinite}@keyframes fl{50%{transform:translateY(-7px)}}'
           '.down{animation:dn 1.4s ease-in-out infinite}@keyframes dn{50%{transform:translateY(4px)}}')
    return svg(702, 414, b, css).replace('viewBox="0 0 702 414"', 'viewBox="17 39 702 414"')

def keeper():
    raw = (HERE / 'avatar.png').read_bytes()
    av = base64.b64encode(raw).decode(); mime = 'jpeg' if raw[:2] == b'\xff\xd8' else 'png'
    b = label('ABOUT', 22, 30) + '<g class="in">' + text(CFG['name'].upper(), 22, 70, 34, INK, 'impact', 1) + text(CFG['bio'], 22, 95, 14, SOFT, 'impact', .4) + '</g>'
    b += dot(25, 118.5, 3) + text(f'{DATA["followers"]} followers  \u00b7  {DATA["repos"]} repositories  \u00b7  {DATA["stars"]} stars', 35, 122, 10, SOFT, 'md')
    b += f'<clipPath id="a"><circle cx="498" cy="73" r="39"/></clipPath><image x="458" y="33" width="80" height="80" clip-path="url(#a)" href="data:image/{mime};base64,{av}"/>'
    b += f'<circle cx="498" cy="73" r="41" fill="none" stroke="{EDGE}" stroke-width="1.5"/>'
    b += f'<circle class="arc" cx="498" cy="73" r="45" fill="none" stroke="{LIME}" stroke-width="1.5" stroke-dasharray="36 247" stroke-linecap="round"/>'
    css = '.arc{transform-origin:498px 73px;animation:spin 5s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}'
    return svg(560, 147, panel(560, 147, b), css)

def wrap(s, limit=238, size=9):
    lines = ['']
    for word in s.split():
        t = (lines[-1] + ' ' + word).strip()
        if width(t, size, 'md') > limit and lines[-1]:
            lines.append(word)
        else:
            lines[-1] = t
    return lines[:2]

def specimen(i, name):
    r = DATA['featured'].get(name, {'description': '', 'language': '', 'stars': 0, 'forks': 0})
    b = label(f'PROJECT {i:02d}', 19, 31) + f'<path d="M246 32L256 22M248 22H256V30" stroke="{INK}" stroke-width="1.5" fill="none"/>'
    ns = min(19, 19 * 235 / max(width(name, 19, 'impact'), 1))
    b += text(name, 19, 58, ns, INK, 'impact')
    for n, line in enumerate(wrap(r['description'] or 'A project in progress.')):
        b += text(line, 19, 75 + n * 12, 9, SOFT, 'md')
    b += f'<path transform="translate(23,107)" d="M0 -5L1.4 -1.6L5 -1.5L2.2 .7L3.1 4.2L0 2.2L-3.1 4.2L-2.2 .7L-5 -1.5L-1.4 -1.6Z" fill="{SOFT}"/>'
    b += text(str(r['stars']), 31, 110, 8.5, SOFT, 'md')
    b += f'<path d="M49 103V105Q49 107 52 107Q55 107 55 105V103M52 107V112" stroke="{SOFT}" fill="none"/>' + text(str(r['forks']), 59, 110, 8.5, SOFT, 'md')
    if r['language']:
        b += f'<circle cx="78" cy="107" r="3.5" fill="{LIME}"/>' + text(r['language'], 86, 110, 8.5, SOFT, 'mdb')
    return svg(275, 130, panel(275, 130, b, i * .7))

def chemistry():
    b = title('LANGUAGES', 22, 36)
    for i, (name, pct) in enumerate(DATA['languages']):
        y = 58 + i * 23
        b += text(name, 22, y + 9, 9.5, INK, 'mdb')
        b += f'<rect x="146" y="{y}" width="344" height="10" rx="5" fill="#242428"/>'
        b += f'<rect x="146" y="{y}" width="{max(344 * pct / max(DATA["languages"][0][1], 1), 6):.0f}" height="10" rx="5" fill="{LIME if i == 0 else INK}" style="transform-origin:146px 0;animation:grow 1.6s {i * .15:.2f}s ease-out both"/>'
        b += text(f'{pct}%', 537, y + 9, 9, SOFT, 'md', anchor='end')
    return svg(560, 183, panel(560, 183, b, 1.5))

def streaks():
    days = [(dt.date.fromisoformat(d), v) for d, v in DATA['days']]
    best = run = 0
    for _, v in days:
        run = run + 1 if v else 0; best = max(best, run)
    now = 0
    past = days if days[-1][1] else days[:-1]   # today may still be empty
    for _, v in reversed(past):
        if not v: break
        now += 1
    return days, now, best

def tide():
    days, now, best = streaks()
    start = days[-1][0] - dt.timedelta(days=(days[-1][0].weekday() + 1) % 7 + 25 * 7)
    fills = ['#19191c', '#4a4a50', '#8a8a91', '#dcdce0', LIME]
    b = title('ACTIVITY', 22, 36)
    for d, v in days:
        if d >= start:
            col, row = divmod((d - start).days, 7)
            b += f'<rect class="in" style="animation-delay:{col * .04 + row * .02:.2f}s" x="{22 + col * 10.2:.1f}" y="{54 + row * 10.2:.1f}" width="8.2" height="8.2" rx="1.5" fill="{fills[v]}"/>'
    unit = lambda n: f'{n} day' + ('' if n == 1 else 's')
    for i, (k, v) in enumerate([('CURRENT STREAK', unit(now)), ('LONGEST STREAK', unit(best)), ('CONTRIBUTIONS THIS YEAR', str(DATA['total']))]):
        b += label(k, 330, 61 + i * 35, SOFT, 10) + text(v, 330, 78 + i * 35, 15, INK, 'mdb')
    return svg(560, 168, panel(560, 168, b, 3))

def build():
    OUT.mkdir(exist_ok=True)
    def save(n, s): (OUT / f'{n}.svg').write_text(s, 'utf-8')
    def img(n, alt, w='100%'): return f'<img src="assets/{n}.svg" width="{w}" alt="{escape(alt, {chr(34): "&quot;"})}">'
    save('hero', hero()); save('keeper', keeper()); save('water', chemistry()); save('tide', tide())
    links = f'<a href="https://github.com/{LOGIN}">GitHub</a>'
    if CFG['website']:
        links += f' / <a href="{CFG["website"]}">Website</a>'
    cards = []
    for i, name in enumerate(CFG['featured'], 1):
        save(f'specimen-{i}', specimen(i, name))
        cards.append(f'<a href="https://github.com/{LOGIN}/{name}">{img(f"specimen-{i}", name, "49%")}</a>')
    rows = '<br>\n'.join(' '.join(cards[i:i + 2]) for i in range(0, len(cards), 2))
    md = [f'<!-- Built by profile/build.py. Edit profile/config.json instead. -->',
          img('hero', f"Hi, I'm {CFG['name']}, creative developer"), links,
          img('keeper', CFG['name'] + ': ' + CFG['bio']), f'<p align="center">\n{rows}\n</p>',
          img('water', 'Languages: ' + ', '.join(f'{n} {p}%' for n, p in DATA['languages'])),
          img('tide', f'{DATA["total"]} contributions this year')]
    (ROOT / 'README.md').write_text('\n\n'.join(md) + '\n', 'utf-8')

refresh(); build()
print('Built.')

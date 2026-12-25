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
FONTS = {k: TTFont(HERE / 'fonts' / f'{k}.ttf') for k in ('sans', 'bold', 'mono', 'monob')}
CYAN, INK, SOFT, LIME = '#4cc9dd', '#e6f4fb', '#b7cddd', '#cbf43c'
LANG = {'PHP': ('#4f5d95', 'php'), 'Blade': ('#e8503f', 'B'), 'CSS': ('#9b7cc4', '#'), 'JavaScript': ('#e5c84a', 'JS'),
        'HTML': ('#d9532c', '<>'), 'Rust': ('#b7603a', 'Rs'), 'QML': ('#3f9c5a', 'Q'), 'Python': ('#3776ab', 'Py'), 'Dart': ('#1f9bb0', 'D')}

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

CSS = '''@keyframes swim{0%{transform:translateX(0) scaleX(1)}48%{transform:translateX(var(--d)) scaleX(1)}50%{transform:translateX(var(--d)) scaleX(-1)}98%{transform:translateX(0) scaleX(-1)}100%{transform:translateX(0) scaleX(1)}}
@keyframes bob{50%{transform:translateY(-5px)}}@keyframes tail{50%{transform:scaleX(.55)}}
@keyframes rise{from{transform:translateY(0);opacity:.7}to{transform:translateY(-190px);opacity:0}}
@keyframes wave{to{transform:translateX(-140px)}}@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@keyframes glow{50%{opacity:.45}}@keyframes pop{from{opacity:0;transform:translateY(8px)}}
.sw{animation:swim 9s ease-in-out infinite}.bob{animation:bob 2.6s ease-in-out infinite}.tl{animation:tail .5s ease-in-out infinite}
.bu{animation:rise 6s linear infinite;opacity:0}.wv{animation:wave 5s linear infinite}.gl{animation:glow 3s ease-in-out infinite}
.in{animation:pop .8s ease-out both}@media(prefers-reduced-motion:reduce){*{animation:none!important}}'''

def svg(w, h, body, css=''):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}"><style>{CSS}{css}</style>{body}</svg>'

def tank(w, h, body, bubbles=4):
    """A glass panel of water with moving surface and rising bubbles."""
    wave = 'M0 0' + ' q35 -9 70 0 t70 0' * (w // 140 + 3)
    b = f'''<defs><linearGradient id="w" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#0f4f78"/><stop offset="1" stop-color="#071c31"/></linearGradient>
<clipPath id="c"><rect width="{w}" height="{h}" rx="14"/></clipPath></defs><g clip-path="url(#c)"><rect width="{w}" height="{h}" fill="url(#w)"/>
<g transform="translate(0,{h - 22})"><g class="wv"><path d="{wave} V40 H0Z" fill="{CYAN}" opacity=".07"/></g></g>'''
    for i in range(bubbles):
        b += f'<circle class="bu" style="animation-delay:-{i * 1.7:.1f}s" cx="{(i * 149 + 47) % w}" cy="{h}" r="{2 + i % 3}" fill="none" stroke="#9fe3f5"/>'
    b += body + f'</g><rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="14" fill="none" stroke="#2b5d7d"/>'
    return b + f'<rect class="gl" x="10" y="7" width="{min(215, w // 2)}" height="2.5" rx="1" fill="#8fb9d0" opacity=".8"/>'

def fish(x, y, color, scale=1.0, travel=0, delay=0):
    f = (f'<g class="bob" style="animation-delay:-{delay}s"><g transform="scale({scale:.2f})">'
         f'<g class="tl" style="transform-origin:9px 0"><path d="M8 0 L20 -8 V8Z" fill="{color}" opacity=".8"/></g>'
         f'<ellipse rx="12" ry="7" fill="{color}"/><circle cx="-6" cy="-2" r="2" fill="#fff"/></g></g>')
    if travel:
        f = f'<g class="sw" style="--d:{-travel}px;animation-delay:-{delay}s">{f}</g>'
    return f'<g transform="translate({x},{y})">{f}</g>'

def icon(lang, x, y, s=14):
    c, t = LANG.get(lang, ('#667', lang[:1]))
    return f'<rect x="{x}" y="{y}" width="{s}" height="{s}" rx="3" fill="{c}"/>' + text(t, x + s / 2, y + s * .72, s * .5, '#fff', 'bold', anchor='middle')

def label(s, x, y, color=CYAN):
    return text(s, x, y, 9, color, 'monob', 1.8)

# ---------------------------------------------------------------- panels
def hero():
    b = '''<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#1c191d"/><stop offset="1" stop-color="#0a0913"/></linearGradient>
<linearGradient id="lg" gradientUnits="userSpaceOnUse" x1="440" y1="0" x2="640" y2="0"><stop stop-color="#5d595f"/><stop offset=".75" stop-color="#f6f3ff"/></linearGradient>
<linearGradient id="sh" x1="0" x2="1"><stop stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".9"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
<clipPath id="card"><rect x="17" y="39" width="702" height="414" rx="14"/></clipPath>'''
    shapes = ['M561 99V140L479 222V230L488 239V277L437 226V222Z',
              'M593 123V160L526 227L538 240L560 218V207L591 176V226L494 323V295L523 265V262L489 227Z',
              'M495 249L509 263L495 277Z', 'M599 182L645 227L520 352V312L605 226L599 220Z']
    b += '<clipPath id="logo">' + ''.join(f'<path d="{d}"/>' for d in shapes) + '</clipPath></defs><g clip-path="url(#card)">'
    b += '<rect x="17" y="39" width="702" height="414" fill="url(#bg)"/>'
    b += text(f'@{LOGIN.upper()}', 49, 74, 9.5, '#eeecec', 'mono', 1.6) + text('(PORTFOLIO)', 368, 74, 9.5, '#8d8890', 'mono', 1.6, 'middle')
    b += text(f'ON GITHUB SINCE {CFG["since"]}', 687, 74, 9.5, '#eeecec', 'mono', 1.6, 'end')
    b += '<rect x="49" y="85" width="638" height="1" fill="#48444c"/>'
    b += '<g class="float">' + ''.join(f'<path class="pc" style="animation-delay:{i * .18}s" d="{d}" fill="url(#lg)"/>' for i, d in enumerate(shapes))
    b += '<g clip-path="url(#logo)"><rect class="shine" x="340" y="90" width="70" height="280" fill="url(#sh)"/></g></g>'
    b += f'<rect class="gl" x="49" y="122" width="11" height="11" fill="{LIME}"/>' + text("HI, I'M", 68, 133, 14, '#eeecec', 'bold', 2.6)
    size = min(96, 96 * 430 / width(CFG['hero'], 96, 'sans'))
    b += '<g class="in">' + text(CFG['hero'], 47, 229, size, '#eeecec') + '</g>'
    b += f'<rect class="blink" x="437" y="213" width="17" height="17" fill="{LIME}"/>'
    for i, line in enumerate(CFG['role']):
        b += f'<g class="in" style="animation-delay:{.3 + i * .2}s">' + text(line, 47, 283 + i * 44, 46, stroke='#eeecec') + '</g>'
    b += text('(SCROLL)', 49, 389, 9, '#8d8890', 'mono', 1.8)
    b += f'<path class="down" d="M116 381V391M112 387L116 392L120 387" stroke="{LIME}" stroke-width="1.5" fill="none"/>'
    b += f'<rect x="17" y="410" width="702" height="43" fill="{LIME}"/>'
    run, x = '', 0
    for word in CFG['ticker']:
        run += f'<path transform="translate({x + 11},432)" d="M0 -6L1.6 -1.6L6 0L1.6 1.6L0 6L-1.6 1.6L-6 0L-1.6 -1.6Z" fill="#111"/>'
        run += text(word, x + 26, 438, 15, '#111')
        x += 38 + width(word, 15, 'sans')
    reps = int(702 // x) + 2
    b += '<g class="tick">' + ''.join(f'<g transform="translate({17 + i * x:.1f})">{run}</g>' for i in range(reps)) + '</g></g>'
    css = (f'.tick{{animation:t {x / 45:.1f}s linear infinite}}@keyframes t{{to{{transform:translateX(-{x:.1f}px)}}}}'
           '.pc{animation:sl 1s cubic-bezier(.2,.8,.2,1) both}@keyframes sl{from{opacity:0;transform:translate(60px,-60px)}}'
           '.float{animation:bob 6s ease-in-out infinite}.shine{animation:sn 5s ease-in-out infinite}@keyframes sn{60%,100%{transform:translateX(360px)}}'
           '.blink{animation:bl 1.2s steps(1) infinite}@keyframes bl{50%{opacity:0}}.down{animation:dn 1.4s ease-in-out infinite}@keyframes dn{50%{transform:translateY(5px)}}')
    return svg(736, 456, b, css).replace('viewBox="0 0 736 456" width="736" height="456"', 'viewBox="17 39 702 414" width="702" height="414"')

def keeper():
    av = base64.b64encode((HERE / 'avatar.png').read_bytes()).decode()
    mime = 'jpeg' if (HERE / 'avatar.png').read_bytes()[:2] == b'\xff\xd8' else 'png'
    b = fish(400, 126, '#e8503f', .8, 150, 2) + fish(520, 24, '#f0a24a', .6, 260, 5)
    b += label('TANK KEEPER', 22, 33) + text(CFG['name'], 22, 66, 19, INK, 'bold') + text(CFG['bio'], 22, 89, 11, SOFT)
    b += text(f'{DATA["followers"]} followers  \u00b7  {DATA["repos"]} repositories  \u00b7  {DATA["stars"]} stars', 22, 121, 8.5, SOFT, 'mono')
    b += f'<clipPath id="a"><circle cx="498" cy="73" r="39"/></clipPath><image x="458" y="33" width="80" height="80" clip-path="url(#a)" href="data:image/{mime};base64,{av}"/>'
    b += f'<circle cx="498" cy="73" r="41" fill="none" stroke="{CYAN}" stroke-width="2.5"/><circle class="ring" cx="498" cy="73" r="41" fill="none" stroke="{CYAN}"/>'
    css = '.ring{transform-origin:498px 73px;animation:rg 3s ease-out infinite}@keyframes rg{to{transform:scale(1.4);opacity:0}}'
    return svg(560, 147, tank(560, 147, b, 6), css)

def wrap(s, limit=238, size=8.5):
    lines = ['']
    for word in s.split():
        t = (lines[-1] + ' ' + word).strip()
        if width(t, size, 'sans') > limit and lines[-1]:
            lines.append(word)
        else:
            lines[-1] = t
    return lines[:2]

def specimen(i, name):
    r = DATA['featured'].get(name, {'description': '', 'language': '', 'stars': 0, 'forks': 0})
    color = LANG.get(r['language'], ('#e8503f',))[0]
    b = label(f'SPECIMEN {i:02d}', 19, 31) + fish(238, 27, color, .9 + min(r['stars'], 20) * .03, 70, i * 2)
    ns = min(11.5, 11.5 * 235 / max(width(name, 11.5, 'monob'), 1))
    b += text(name, 19, 56, ns, INK, 'monob')
    for n, line in enumerate(wrap(r['description'] or 'A project in progress.')):
        b += text(line, 19, 73 + n * 12, 8.5, SOFT)
    b += f'<path transform="translate(23,107)" d="M0 -5L1.4 -1.6L5 -1.5L2.2 .7L3.1 4.2L0 2.2L-3.1 4.2L-2.2 .7L-5 -1.5L-1.4 -1.6Z" fill="{SOFT}"/>'
    b += text(str(r['stars']), 31, 110, 8, SOFT, 'mono')
    b += f'<path d="M49 103V105Q49 107 52 107Q55 107 55 105V103M52 107V112" stroke="{SOFT}" fill="none"/>' + text(str(r['forks']), 59, 110, 8, SOFT, 'mono')
    if r['language']:
        b += icon(r['language'], 74, 101, 11) + text(r['language'], 89, 110, 8, SOFT, 'monob')
    return svg(275, 130, tank(275, 130, b, 3))

def chemistry():
    b = label('WATER CHEMISTRY', 22, 33)
    for i, (name, pct) in enumerate(DATA['languages']):
        y = 58 + i * 23
        b += icon(name, 22, y - 2) + text(name, 43, y + 9, 9, INK, 'bold')
        b += f'<rect x="146" y="{y}" width="344" height="10" rx="5" fill="#31536b"/>'
        b += f'<rect x="146" y="{y}" width="{max(344 * pct / max(DATA["languages"][0][1], 1), 6):.0f}" height="10" rx="5" fill="{CYAN}" style="transform-origin:146px 0;animation:grow 1.6s {i * .15:.2f}s ease-out both"/>'
        b += text(f'{pct}%', 537, y + 9, 8.5, SOFT, 'mono', anchor='end')
    return svg(560, 183, tank(560, 183, b))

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
    fills = ['#1d4560', '#1d627f', '#24819c', '#35aec6', '#8ee8f5']
    b = label('TIDE CHART', 22, 33)
    for d, v in days:
        if d >= start:
            col, row = divmod((d - start).days, 7)
            b += f'<rect class="gl" style="animation-delay:-{3 - col * .12 - row * .05:.2f}s" x="{22 + col * 10.2:.1f}" y="{54 + row * 10.2:.1f}" width="8.2" height="8.2" rx="1.5" fill="{fills[v]}"/>'
    unit = lambda n: f'{n} day' + ('' if n == 1 else 's')
    for i, (k, v) in enumerate([('DAYS SWIMMING', unit(now)), ('LONGEST SWIM', unit(best)), ('BUBBLES THIS YEAR', str(DATA['total']))]):
        b += label(k, 330, 60 + i * 35, '#86a9bf') + text(v, 330, 77 + i * 35, 14, INK, 'bold')
    return svg(560, 168, tank(560, 168, b, 5))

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
          'Every fish is one of my repositories; the big ones have the most stars.',
          img('keeper', CFG['name'] + ': ' + CFG['bio']), f'<p align="center">\n{rows}\n</p>',
          img('water', 'Languages: ' + ', '.join(f'{n} {p}%' for n, p in DATA['languages'])),
          img('tide', f'{DATA["total"]} contributions this year')]
    (ROOT / 'README.md').write_text('\n\n'.join(md) + '\n', 'utf-8')

refresh(); build()
print('Built.')

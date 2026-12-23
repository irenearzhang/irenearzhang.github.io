#!/usr/bin/env python3
"""Build Irene's static site locally. See README.md or python3 build.py --help."""
import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import sys
from html import escape
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

import books
from markup import link, rich, text

ROOT = Path(__file__).resolve().parent
SITE = 'https://irenearzhang.github.io/'
LANGUAGES = {'Cantonese': 'yue', 'Indonesian': 'id'}
MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
NAV = {
    'index': 'About',
    'writing': 'Writing',
    'bookshelf': 'Bookshelf',
    'made': '<span class="wide">Things I’ve made</span><span class="narrow">Made</span>',
    'elsewhere': 'Elsewhere',
}
REDIRECTS = {
    'podcasts': ('elsewhere.html#podcasts', 'Elsewhere'),
    'quotes': ('elsewhere.html#press', 'Elsewhere'),
    'policy': ('writing.html#policy', 'Writing'),
}

SHELL = '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{description}">
<meta property="og:site_name" content="Irene Zhang">
<meta property="og:title" content="{title}">
<meta name="twitter:title" content="{title}">
<meta property="og:description" content="{description}">
<meta property="og:type" content="website">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{site}images/share.jpg">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="{url}">{schema}
<link rel="icon" href="images/favicon.svg" type="image/svg+xml">
<link rel="preload" href="fonts/dm-sans-latin-400.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="fonts/fraunces-latin-400-500.woff2" as="font" type="font/woff2" crossorigin>
<script src="{script}"></script>
<link rel="stylesheet" href="{style}">
</head>
<body>
<div class="page">
<header>
<a class="name" href="./">Irene Zhang</a>
<nav aria-label="Pages">{nav}</nav>
</header>
<main class="{slug}">
{body}
</main>
<footer>
<button type="button" id="light" hidden></button>
<p><a href="https://www.linkedin.com/in/irenearzhang/" rel="me">LinkedIn</a> <a href="https://substack.com/@irenezhang" rel="me">Substack</a></p>
</footer>
</div>
</body>
</html>
'''


def asset(name):
    content = (ROOT / name).read_bytes()
    if not content:
        raise ValueError(f'Empty site asset: {name}')
    digest = hashlib.sha256(content).hexdigest()[:10]
    return f'{name}?{digest}'


def profile_schema(title, description):
    profile = {
        '@context': 'https://schema.org',
        '@type': 'ProfilePage',
        '@id': SITE + '#profile',
        'url': SITE,
        'name': title,
        'description': description,
        'mainEntity': {
            '@type': 'Person',
            '@id': SITE + '#irene-zhang',
            'name': 'Irene Zhang',
            'url': SITE,
            'image': SITE + 'images/share.jpg',
            'jobTitle': 'Writer',
            'worksFor': {'@type': 'Organization', 'name': 'ChinaTalk', 'url': 'https://www.chinatalk.media/'},
            'alumniOf': [
                {'@type': 'CollegeOrUniversity', 'name': 'University of Oxford', 'url': 'https://www.ox.ac.uk/'},
                {'@type': 'CollegeOrUniversity', 'name': 'Stanford University', 'url': 'https://www.stanford.edu/'},
            ],
            'knowsAbout': ['Artificial intelligence', 'Robotics', 'US-China relations'],
            'sameAs': [
                'https://www.linkedin.com/in/irenearzhang/',
                'https://substack.com/@irenezhang',
                'https://chinabooksreview.com/contributor/irene-zhang/',
            ],
        },
    }
    # JSON-LD is a data block, not executable JS. Keep literal closing tags out of it.
    payload = json.dumps(profile, ensure_ascii=False, indent=2).replace('<', r'\u003c')
    return f'\n<script type="application/ld+json">\n{payload}\n</script>'


def page(slug, title, description, body, assets):
    nav = []
    for target, label in NAV.items():
        url = './' if target == 'index' else target + '.html'
        current = ' aria-current=page' if target == slug else ''
        nav.append(f'<a class="{target}" href="{url}"{current}>{label}</a>')
    canonical = SITE if slug == 'index' else SITE + slug + '.html'
    schema = profile_schema(title, description) if slug == 'index' else ''
    return SHELL.format(title=escape(title), description=escape(description), site=SITE,
                        nav=''.join(nav), body=body, slug=slug, url=canonical, schema=schema, **assets)


def require(row, *fields):
    for field in fields:
        if not isinstance(row.get(field), str) or not row[field].strip():
            raise ValueError(f'Expected non-empty text for {field}')


def date(value, *, monthly=False):
    full = value + '-01' if monthly else value
    parsed = dt.date.fromisoformat(full)
    if parsed.isoformat() != full:
        raise ValueError(f'Expected an ISO calendar date, got {value!r}')
    return parsed


def about(word, letter):
    require(word, 'word', 'meaning', 'language', 'date')
    date(word['date'])
    lang = LANGUAGES[word['language']]
    sound = f' <span class="sound">{escape(word["sound"])}</span>' if word.get('sound') else ''
    return f'''<div class="letter">
{letter}
</div>
<div class="signoff">
<img src="{asset('images/reader.jpg')}" width="504" height="401" decoding="async" alt="Irene’s reflection in a 读者 (Reader) magazine mirror on a brick wall, holding a phone and a coffee">
<div>
<p id="word" data-date="{word['date']}">Today, Irene learned the word</p>
<p class="word"><span lang="{lang}">{escape(word['word'])}</span>{sound}</p>
<p>{escape(word['meaning'])} ({escape(word['language'])})</p>
</div>
</div>'''


def dated(items):
    rows, urls = [], set()
    for item in sorted(items, key=lambda row: row['date'], reverse=True):
        require(item, 'title', 'url', 'outlet', 'date')
        if item['url'] in urls:
            raise ValueError(f'Duplicate link for {item["title"]}')
        urls.add(item['url'])
        d = date(item['date'], monthly=True)
        rows.append(f'<li><span>{link(item["url"], item["title"])} <small>{text(item["outlet"])}</small></span>'
                    f'<time datetime="{item["date"]}">{MONTHS[d.month - 1]} {d.year}</time></li>')
    return '<ul class="list">' + ''.join(rows) + '</ul>'


def writing(pieces):
    favorites, urls = {}, set()
    for i, piece in enumerate(pieces, 1):
        require(piece, 'title', 'outlet', 'date', 'url')
        date(piece['date'])
        if piece['url'] in urls:
            raise ValueError(f'Duplicate article URL at entry {i}')
        urls.add(piece['url'])
        if 'with' in piece and not isinstance(piece['with'], list):
            raise ValueError(f'Entry {i}: use a list of names for "with"')
        if 'favorite' in piece:
            rank = piece['favorite']
            if type(rank) is not int or rank < 1 or rank in favorites:
                raise ValueError(f'Entry {i}: favorite must be a unique positive integer')
            require(piece, 'note')
            favorites[rank] = piece

    body = ['<h1>Writing</h1>', '<ul class="notes">']
    for rank in sorted(favorites):
        p = favorites[rank]
        outlet = '' if p['outlet'] == 'ChinaTalk' else f' <small>{text(p["outlet"])}</small>'
        body.append(f'<li>{link(p["url"], p["title"])}{outlet}<p>{text(p["note"])}</p></li>')
    body.append('</ul>')
    ordered = sorted(pieces, key=lambda p: p['date'], reverse=True)
    for i, (year, group) in enumerate(groupby(ordered, key=lambda p: p['date'][:4])):
        articles = list(group)
        expanded = ' open' if i == 0 else ''
        body.append(f'<details{expanded}><summary><h2>{year}</h2><span>{len(articles)}</span></summary><ul class="list">')
        for p in articles:
            extra = [p['outlet']] if p['outlet'] != 'ChinaTalk' else []
            if p.get('with'):
                extra.append('with ' + ' and '.join(p['with']))
            aside = f' <small>{text(", ".join(extra))}</small>' if extra else ''
            month = MONTHS[int(p['date'][5:7]) - 1]
            body.append(f'<li><span>{link(p["url"], p["title"])}{aside}</span><time datetime="{p["date"]}">{month}</time></li>')
        body.append('</ul></details>')
    body.append('<p class="quiet">Published in ChinaTalk unless it says otherwise.</p>')
    return '\n'.join(body)


RIBBON = '<svg class="ribbon" viewBox="0 0 9 15" width="9" height="15" {}><path d="M0 0h9v15L4.5 11 0 15z"/></svg>'


def book(b):
    ribbon = RIBBON.format('role="img" aria-label="I liked it a lot"') if b.get('recommended') else ''
    english = f' <span class="english">{text(b["english"])}</span>' if b.get('english') else ''
    return f'<li>{ribbon}<cite>{text(b["title"])}</cite>{english} <small>{text(b["author"])}</small></li>'


def bookshelf(shelf):
    books.validate(shelf)
    return '\n'.join([
        '<h1>Bookshelf</h1>', f'<p class="club">{rich(shelf["club"])}</p>',
        '<h2>Reading now</h2>', '<ul class="shelf">', *map(book, shelf['reading']), '</ul>',
        f'<div class="key"><h2>Read</h2><p>{RIBBON.format("aria-hidden=true")}I liked it a lot</p></div>',
        '<ul class="shelf">', *map(book, shelf['read']), '</ul>',
    ])


def made(projects):
    items = []
    for project in projects:
        require(project, 'title', 'url', 'note')
        items.append(f'<li>{link(project["url"], project["title"])}<p>{rich(project["note"])}</p></li>')
    return '<h1>Things I’ve made</h1>\n<ul class="notes">' + ''.join(items) + '</ul>'


def elsewhere(sections):
    body = ['<h1>Elsewhere</h1>']
    ids = set()
    for s in sections:
        require(s, 'id', 'title')
        if not re.fullmatch('[a-z][a-z0-9-]*', s['id']) or s['id'] in ids or s['id'] in ('light', 'word'):
            raise ValueError('Each section needs a unique lowercase id; light and word are reserved')
        ids.add(s['id'])
        intro = f'<p class="intro">{rich(s["intro"])}</p>' if s.get('intro') else ''
        body.append(f'<section id="{s["id"]}"><h2>{text(s["title"])}</h2>{intro}{dated(s["items"])}</section>')
    return '\n'.join(body)


def redirect(target, title):
    canonical = SITE + target.split('#')[0]
    return (f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Moved</title>'
            f'<link rel="canonical" href="{canonical}"><meta http-equiv="refresh" content="0; url={target}">'
            f'<p>This page is now part of <a href="{target}">{title}</a>.</p></html>\n')


def render(data):
    """Render everything in memory so a bad entry never leaves a half-built site."""
    assets = {'script': asset('light.js'), 'style': asset('style.css')}

    def section(source, make, *args, **kwargs):
        try:
            return make(data[source], *args, **kwargs)
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise ValueError(f'data/{source}: {error}') from None

    letter = section('letter.html', rich, paragraphs=True).strip()
    policy = section('policy.json', dated)
    archive = section('writing.json', writing)
    pages = {
        'index': ('Irene Zhang',
                  'Writing, projects, books and more from Irene Zhang. Reporting on AI, robotics and US-China relations for ChinaTalk.',
                  section('word.json', about, letter)),
        'writing': ('Writing', 'Essays, reporting and book reviews by Irene Zhang.',
                    f'{archive}\n<section id="policy"><h2>Policy publications</h2>{policy}</section>'),
        'bookshelf': ('Bookshelf', 'What Irene Zhang is reading.', section('books.json', bookshelf)),
        'made': ('Things I’ve made', 'Small tools and interactive projects by Irene Zhang.', section('made.json', made)),
        'elsewhere': ('Elsewhere', 'Podcasts and press mentions.', section('elsewhere.json', elsewhere)),
    }
    files = {}
    for slug, (name, description, body) in pages.items():
        title = name if slug == 'index' else name + ' — Irene Zhang'
        files[slug + '.html'] = page(slug, title, description, body, assets)
    for old, (target, title) in REDIRECTS.items():
        dest, anchor = target.split('#')
        if f'id="{anchor}"' not in files[dest]:
            raise ValueError(f'Missing destination for {old}.html: {target}')
        files[old + '.html'] = redirect(target, title)
    return files


def unique_fields(pairs):
    # json.loads normally drops the first value silently when a key is repeated.
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'Duplicate field: {key}')
        result[key] = value
    return result


def load_data():
    data = {'letter.html': (ROOT / 'data/letter.html').read_text(encoding='utf-8')}
    if not data['letter.html'].strip():
        raise ValueError('data/letter.html is empty')
    originals = {}
    for name in ('word.json', 'writing.json', 'policy.json', 'books.json', 'made.json', 'elsewhere.json'):
        originals[name] = (ROOT / 'data' / name).read_bytes()
        try:
            value = json.loads(originals[name], object_pairs_hook=unique_fields)
            expected = dict if name in ('books.json', 'word.json') else list
            if not isinstance(value, expected):
                raise ValueError('Expected a JSON object' if expected is dict else 'Expected an array of entries')
            data[name] = value
        except ValueError as error:
            raise ValueError(f'data/{name}: {error}') from None
    return data, originals


def update(args, data):
    if args.command == 'word':
        data['word.json'] = {'word': args.word.strip(), 'sound': args.sound.strip(),
                             'meaning': args.meaning.strip(), 'language': args.language,
                             'date': dt.date.today().isoformat()}
        return 'word.json'
    if args.command in ('book', 'goodreads'):
        try:
            books.validate(data['books.json'])
        except ValueError as error:
            raise ValueError(f'data/books.json: {error}') from None
    if args.command == 'book':
        books.add_book(data['books.json'], args.title, args.author, args.recommend)
        return 'books.json'
    if args.command == 'goodreads':
        additions = books.import_goodreads(data['books.json'], args.csv)
        print(f'{len(additions)} new read book(s). Existing entries kept.')
        for item in additions:
            print(' +', item['title'], '—', item['author'])
        return 'books.json'
    if args.command in ('article', 'link'):
        piece = {'date': args.date, 'title': args.title.strip(), 'url': args.url, 'outlet': args.outlet.strip()}
        if args.command == 'article':
            if args.coauthor:
                piece['with'] = args.coauthor
            data['writing.json'].insert(0, piece)
            return 'writing.json'
        if args.section == 'policy':
            filename, items = 'policy.json', data['policy.json']
        else:
            filename = 'elsewhere.json'
            section = next((s for s in data[filename] if isinstance(s, dict) and s.get('id') == args.section), None)
            if not section or not isinstance(section.get('items'), list):
                raise ValueError(f'data/{filename}: missing list for {args.section}')
            items = section['items']
        items.insert(0, piece)
        return filename
    return None


def check_assets():
    css = (ROOT / 'style.css').read_text(encoding='utf-8')
    paths = {'images/share.jpg', 'images/favicon.svg', 'fonts/OFL.txt'}
    paths.update(re.findall(r'url\(["\']?([^"\')?]+)', css))
    for name in sorted(paths):
        path = ROOT / name
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f'Missing or empty site asset: {name}')


def build(args):
    check_assets()
    data, originals = load_data()
    changed = update(args, data)
    files = render(data)
    if changed and data[changed] != json.loads(originals[changed]):
        files['data/' + changed] = json.dumps(data[changed], ensure_ascii=False, indent=1) + '\n'
    pending = {name: body for name, body in files.items()
               if not (ROOT / name).exists() or (ROOT / name).read_bytes() != body.encode('utf-8')}
    if not pending:
        print('Site is up to date.')
        return
    names = ', '.join(pending)
    if args.check:
        raise ValueError(f'Out of date: {names}. Run python3 build.py')
    if args.dry_run:
        print('Would update:', names)
        return
    # Finish staging every file before replacing anything. Each rename is atomic.
    with TemporaryDirectory(dir=ROOT, prefix='.build-') as tmp:
        for name, body in pending.items():
            (Path(tmp) / Path(name).name).write_text(body, encoding='utf-8')
        # Don't overwrite an edit made during an import or scheduled word update.
        if changed and (ROOT / 'data' / changed).read_bytes() != originals[changed]:
            raise ValueError(f'data/{changed} changed during the build. Review it and run again.')
        for name in pending:
            (Path(tmp) / Path(name).name).replace(ROOT / name)
    print('Updated:', names)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='validate and fail on stale pages without writing')
    mode.add_argument('--dry-run', action='store_true', help='preview updates without writing')
    commands = parser.add_subparsers(dest='command')
    word = commands.add_parser('word', help='replace the daily word')
    word.add_argument('word')
    word.add_argument('sound', help='pronunciation, or ""')
    word.add_argument('meaning')
    word.add_argument('language', choices=LANGUAGES)
    book_cmd = commands.add_parser('book', help='add a Read book or recommend one already listed')
    book_cmd.add_argument('title')
    book_cmd.add_argument('author')
    book_cmd.add_argument('--recommend', action='store_true', help='add the ribbon')
    library = commands.add_parser('goodreads', help='add missing Read titles from a Goodreads export')
    library.add_argument('csv', type=Path)
    article = commands.add_parser('article', help='add an article to Writing')
    article.add_argument('date', help='YYYY-MM-DD')
    article.add_argument('title')
    article.add_argument('url')
    article.add_argument('--outlet', default='ChinaTalk')
    article.add_argument('--coauthor', action='append', help='repeat for multiple names')
    listing = commands.add_parser('link', help='add a citation, podcast or policy publication')
    listing.add_argument('section', choices=('press', 'podcasts', 'policy'))
    listing.add_argument('date', help='YYYY-MM')
    listing.add_argument('title')
    listing.add_argument('url')
    listing.add_argument('--outlet', required=True)
    args = parser.parse_args()
    if args.check and args.command:
        parser.error('Use --dry-run before an update command, not --check')
    try:
        build(args)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f'Build failed: {error}\n')


if __name__ == '__main__':
    main()

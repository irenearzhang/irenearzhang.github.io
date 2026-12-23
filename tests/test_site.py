"""Run with python3 -m unittest discover -s tests. All edits use temporary copies."""
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from types import SimpleNamespace

import books
import build
from markup import link, rich


class EditorialCopy(unittest.TestCase):
    def test_chinese_text_not_link_attributes(self):
        result = rich('<a href="https://example.org/书?a=1&amp;b=2"><i>书</i></a>')
        self.assertEqual(result, '<a href="https://example.org/书?a=1&amp;b=2"><i><span lang="zh">书</span></i></a>')
        self.assertIn('&lt;b&gt;', link('https://example.org/', '<b>'))

    def test_unintended_markup_is_rejected(self):
        for value in ('<script>oops</script>', '<a href="https://example.org/" onclick="oops">x</a>',
                      '<a href="javascript:example">x</a>', '<a href="//example.org">x</a>',
                      '<a href="https://example.org:bad/">x</a>', '<i>unclosed', '<b>x</i>'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                rich(value)

    def test_series_and_aliases_match_manual_additions(self):
        shelf = {'reading': [], 'read': [{'title': 'Novel', 'author': 'A', 'goodreads': '原名'},
                                         {'title': 'Series', 'author': 'B', 'series': True}]}
        books.add_book(shelf, '原名', 'A', recommend=True)
        books.add_book(shelf, 'Series, Vol. 2', 'B', recommend=True)
        self.assertEqual(len(shelf['read']), 2)
        self.assertTrue(all(row['recommended'] for row in shelf['read']))
        books.add_book(shelf, 'Novel', 'Another author')
        self.assertEqual(len(shelf['read']), 3)

    def test_malformed_books(self):
        for invalid in ({'skip': 'title'}, {'read': {}}, {'reading': [{'title': 'A', 'author': 'B', 'review': 'text'}]},
                        {'read': [{'title': 'A', 'author': 'B', 'recommended': 'false'}]}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                books.validate({'reading': [], 'read': [], **invalid})


class Updates(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'site'
        self.root.mkdir()
        for name in ('build.py', 'books.py', 'markup.py', 'style.css', 'light.js'):
            shutil.copyfile(build.ROOT / name, self.root / name)
        for folder in ('data', 'fonts', 'images'):
            shutil.copytree(build.ROOT / folder, self.root / folder, ignore=shutil.ignore_patterns('profile.jpg'))
        self.command()

    def command(self, *args, failure=False):
        run = subprocess.run([sys.executable, '-B', str(self.root / 'build.py'), *args],
                             cwd=self.root.parent, text=True, capture_output=True, timeout=5)
        self.assertEqual(run.returncode, 1 if failure else 0, run.stderr or run.stdout)
        self.assertNotIn('Traceback', run.stderr)
        return run.stderr if failure else run.stdout

    def contents(self, name):
        return (self.root / name).read_text(encoding='utf-8')

    def snapshot(self):
        return {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for pattern in ('*.html', 'data/*')
                for p in self.root.glob(pattern)}

    def test_only_homepage_describes_the_author(self):
        script = '<script type="application/ld+json">'
        home = self.contents('index.html')
        self.assertEqual(home.count(script), 1)
        profile = json.loads(home.split(script)[1].split('</script>')[0])
        self.assertEqual(profile['@type'], 'ProfilePage')
        self.assertEqual(profile['name'], 'Irene Zhang')
        self.assertIn('<title>Irene Zhang</title>', home)
        self.assertIn('<meta property="og:title" content="Irene Zhang">', home)
        self.assertIn('<meta name="twitter:title" content="Irene Zhang">', home)
        self.assertIn('<meta property="og:site_name" content="Irene Zhang">', home)
        self.assertIn(f'<meta name="description" content="{profile["description"]}">', home)
        person = profile['mainEntity']
        self.assertEqual(person['@type'], 'Person')
        self.assertEqual(person['name'], 'Irene Zhang')
        self.assertEqual(person['worksFor']['name'], 'ChinaTalk')
        for url in person['sameAs']:
            self.assertIn(f'href="{url}"', home)
        for slug in set(build.NAV) - {'index'}:
            self.assertNotIn(script, self.contents(slug + '.html'))

    def test_repeat_build_and_stale_check(self):
        before = self.snapshot()
        self.command('--check')
        self.command()
        self.assertEqual(self.snapshot(), before)
        (self.root / 'index.html').write_text('stale')
        self.assertIn('index.html', self.command('--check', failure=True))
        self.assertEqual(self.contents('index.html'), 'stale')
        self.command()
        self.assertEqual((self.root / 'index.html').read_bytes(), before['index.html'][1])

    def test_word_is_escaped_and_changes_only_about(self):
        before = self.snapshot()
        args = ('word', 'A & B', '', '<sample>', 'Indonesian')
        self.command('--dry-run', *args)
        self.assertEqual(self.snapshot(), before)
        self.command(*args)
        self.assertIn('lang="id">A &amp; B</span>', self.contents('index.html'))
        self.assertIn('&lt;sample&gt;', self.contents('index.html'))
        self.assertNotIn('class="sound"', self.contents('index.html'))
        self.assertEqual({n for n, v in self.snapshot().items() if before[n] != v}, {'word.json', 'index.html'})
        self.command('--check')

    def test_invalid_input_never_overwrites_a_word_or_page(self):
        for name, bad in [('data/made.json', '[{'), ('data/letter.html', '<p>oops'),
                          ('data/books.json', '{"read": [], "read": []}'), ('images/washi.svg', '')]:
            path = self.root / name
            original = path.read_bytes()
            path.write_text(bad)
            before = self.snapshot()
            with self.subTest(name=name):
                error = self.command('word', 'new', 'sound', 'meaning', 'Cantonese', failure=True)
                self.assertIn(name, error)
                self.assertEqual(self.snapshot(), before)
            path.write_bytes(original)

    def test_manual_edit_during_update_is_preserved(self):
        original_render = build.render
        word_file = self.root / 'data/word.json'
        old_page = self.contents('index.html')
        manual_copy = self.contents('data/word.json') + '\n'

        def edit_while_rendering(data):
            word_file.write_text(manual_copy, encoding='utf-8')
            return original_render(data)

        args = SimpleNamespace(command='word', word='lain', sound='', meaning='different',
                               language='Indonesian', check=False, dry_run=False)
        with patch.object(build, 'ROOT', self.root), patch.object(build, 'render', edit_while_rendering):
            with self.assertRaisesRegex(ValueError, 'changed during the build'):
                build.build(args)
        self.assertEqual(self.contents('data/word.json'), manual_copy)
        self.assertEqual(self.contents('index.html'), old_page)

    def test_article_byline_archive_and_duplicate_check(self):
        args = ('article', '2099-02-01', 'A & B', 'https://example.org/story', '--coauthor', 'Lee')
        self.command(*args)
        html = self.contents('writing.html')
        self.assertIn('<details open><summary><h2>2099</h2>', html)
        self.assertEqual(html.count('<details open>'), 1)
        self.assertIn('A &amp; B</a> <small>with Lee</small>', html)
        before = self.snapshot()
        self.command(*args, failure=True)
        self.command('article', '2099-02-29', 'B', 'https://example.org/b', failure=True)
        self.assertEqual(self.snapshot(), before)

    def test_new_links_land_in_the_right_section_once(self):
        for section in ('press', 'podcasts', 'policy'):
            with self.subTest(section=section):
                url = f'https://example.org/{section}'
                args = ('link', section, '2099-01', 'New link', url, '--outlet', 'Example')
                self.command(*args)
                page = 'writing.html' if section == 'policy' else 'elsewhere.html'
                block = self.contents(page).split(f'id="{section}"')[1].split('</section>')[0]
                self.assertEqual(block.count(url), 1)
                self.assertIn('Jan 2099', block)
                self.command(*args, failure=True)
                self.command('--check')

    def test_finish_and_recommend_a_book(self):
        shelf = {'reading': [{'title': 'Book', 'author': 'Writer', 'english': 'Translated'}], 'read': [], 'club': 'Club'}
        (self.root / 'data/books.json').write_text(json.dumps(shelf))
        self.command('book', 'Book', 'Writer')
        self.command('book', 'Book', 'Writer', '--recommend')
        result = json.loads(self.contents('data/books.json'))
        self.assertEqual(result['reading'], [])
        self.assertEqual(result['read'], [dict(shelf['reading'][0], recommended=True)])

    def test_private_partial_export_is_additive_and_repeatable(self):
        shelf = {'club': 'Club', 'skip': ['Skipped'], 'reading': [{'title': 'Current', 'author': 'A'}],
                 'read': [{'title': 'Chosen', 'goodreads': '另名', 'author': 'B', 'recommended': True},
                          {'title': 'Series', 'author': 'C', 'series': True},
                          {'title': 'Manual', 'author': 'D', 'added': True}]}
        (self.root / 'data/books.json').write_text(json.dumps(shelf, ensure_ascii=False))
        export = self.root.parent / 'export.csv'
        with export.open('w', encoding='utf-8-sig', newline='') as out:
            writer = csv.writer(out)
            writer.writerow(['Title', 'Author', 'Exclusive Shelf', 'Date Read', 'My Review', 'Private Notes', 'My Rating'])
            for title, author in [('Current', 'A'), ('另名', 'Other'), ('Series, Vol. 2 (Series, #2)', 'C'),
                                  ('Skipped: Subtitle', 'Writer'), ('Same', 'X'), ('Same', 'Y'), ('Same', 'X'),
                                  ('<sample>', 'Y')]:
                writer.writerow([title, author, 'read', '2020/03/05', 'do not copy', 'secret,\nmulti-line', 4])
            writer.writerow(['Wishlist', 'Z', 'to-read', '', '', '', ''])
        args = ('goodreads', str(export))
        before = self.snapshot()
        self.assertIn('3 new', self.command('--dry-run', *args))
        self.assertEqual(self.snapshot(), before)
        self.command(*args)
        stored = self.contents('data/books.json')
        result = json.loads(stored)
        self.assertEqual(result['reading'], shelf['reading'])
        self.assertEqual(result['read'][3:], shelf['read'])
        self.assertEqual([b['author'] for b in result['read'][:3]], ['X', 'Y', 'Y'])
        self.assertIn('&lt;sample&gt;', self.contents('bookshelf.html'))
        for private in ('do not copy', 'secret', 'My Rating', 'Wishlist', '2020', 'finished'):
            self.assertNotIn(private, stored + self.contents('bookshelf.html'))
        after = self.snapshot()
        self.command(*args)
        self.assertEqual(self.snapshot(), after)
        export.write_text('Title,Author,Exclusive Shelf\nNew,Name,read\nBroken,Row\n')
        self.command(*args, failure=True)
        self.assertEqual(self.snapshot(), after)


if __name__ == '__main__':
    unittest.main()

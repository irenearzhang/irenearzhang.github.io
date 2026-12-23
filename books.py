"""Bookshelf edits. Only titles and authors from the read shelf enter the site."""
import csv
import datetime as dt
import re
import unicodedata
from pathlib import Path


def key(value):
    """Match punctuation variants without discarding non-Latin letters."""
    return re.sub(r'\W+', '', unicodedata.normalize('NFKC', value).casefold())


def identity(title, author):
    # A translator or additional author added by hand isn't in Goodreads' Author field.
    return key(title), key(re.split(r'、|, trans\. ', author, maxsplit=1)[0])


def validate(books):
    allowed = {'title', 'author', 'english', 'goodreads', 'recommended', 'added', 'series'}
    if not isinstance(books, dict) or set(books) - {'read', 'reading', 'skip', 'club'}:
        raise ValueError('Expected only read, reading, skip and club in the bookshelf')
    skip = books.get('skip', [])
    if not isinstance(skip, list) or not all(isinstance(t, str) and key(t) for t in skip):
        raise ValueError('skip must be a list of book titles')
    seen = set()
    for shelf in ('reading', 'read'):
        if not isinstance(books.get(shelf), list):
            raise ValueError(f'{shelf} must be a list of books')
        for i, book in enumerate(books[shelf], 1):
            label = f'{shelf} book #{i}'
            if not isinstance(book, dict) or set(book) - allowed:
                raise ValueError(f'{label}: invalid book or unexpected fields')
            for field in ('title', 'author', 'english', 'goodreads'):
                if field in ('title', 'author') or field in book:
                    if not isinstance(book.get(field), str) or not key(book[field]):
                        raise ValueError(f'{label}: expected text for {field}')
            for field in ('recommended', 'added', 'series'):
                if field in book and not isinstance(book[field], bool):
                    raise ValueError(f'{label}: {field} must be true or false')
            name = identity(book['title'], book['author'])
            if name in seen:
                raise ValueError(f'{label}: duplicate book: {book["title"]}')
            seen.add(name)


def series_name(title):
    return re.sub(r',?\s+Vol\.?\s*\d+$', '', title, flags=re.I)


def add_book(books, title, author, recommend=False):
    """Explicitly finishing a book moves its existing entry, including hand edits."""
    title, author = title.strip(), author.strip()
    for shelf in ('read', 'reading'):
        for book in books[shelf]:
            candidate = series_name(title) if book.get('series') else title
            same_edition = identity(candidate, author) == identity(book['title'], book['author'])
            if not same_edition and not ('goodreads' in book and key(title) == key(book['goodreads'])):
                continue
            if recommend:
                book['recommended'] = True
            if shelf == 'reading':
                books['reading'].remove(book)
                books['read'].insert(0, book)
            return
    book = {'title': title, 'author': author, 'added': True}
    if recommend:
        book['recommended'] = True
    books['read'].insert(0, book)


def read_rows(path):
    with Path(path).expanduser().open(encoding='utf-8-sig', newline='') as f:
        rows = csv.DictReader(f, strict=True)
        fields = rows.fieldnames or []
        if len(set(fields)) != len(fields) or not {'Title', 'Author', 'Exclusive Shelf'} <= set(fields):
            raise ValueError('Expected a Goodreads CSV with Title, Author and Exclusive Shelf columns')
        for row in rows:
            if None in row or None in row.values():
                raise ValueError(f'CSV row ending on line {rows.line_num}: wrong number of columns')
            if row['Exclusive Shelf'].strip() != 'read':
                continue
            title = ' '.join(row['Title'].split()).replace("'", '’')
            title = re.sub(r'\s+\([^()]*#\d+[^()]*\)$', '', title)
            author = ' '.join(row['Author'].split())
            if not key(title) or not key(author):
                raise ValueError(f'CSV line {rows.line_num}: missing title or author')
            # Use the date only to order new books. It never goes into public files.
            finished = row.get('Date Read', '').strip().replace('/', '-')
            if finished:
                try:
                    finished = dt.date.fromisoformat(finished).isoformat()
                except ValueError:
                    raise ValueError(f'CSV line {rows.line_num}: expected Date Read as YYYY/MM/DD') from None
            yield finished, title, author


def import_goodreads(books, path):
    """Add missing books, never mirror. Imports cannot erase or move hand edits."""
    entries = books['read'] + books['reading']
    known = {identity(b['title'], b['author']) for b in entries}
    series = {identity(b['title'], b['author']) for b in entries if b.get('series')}
    aliases = {key(b['goodreads']) for b in entries if 'goodreads' in b}
    skip = {key(t) for t in books.get('skip', [])}
    new = {}
    for finished, title, author in read_rows(path):
        name = identity(title, author)
        if name in known or key(title) in aliases or key(title) in skip or key(title.split(':')[0]) in skip:
            continue
        if identity(series_name(title), author) in series:
            continue
        if name not in new or finished > new[name][0]:
            new[name] = (finished, {'title': title, 'author': author})
    additions = [book for _, book in sorted(new.values(), key=lambda pair: pair[0], reverse=True)]
    books['read'][:0] = additions
    return additions

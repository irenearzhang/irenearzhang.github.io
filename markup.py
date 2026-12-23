"""Turn plain text and the site's small set of editorial HTML into safe markup."""
import re
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlsplit

HAN = re.compile(r'([\u3400-\u9fff\u3000-\u303f\uff00-\uffef]+)')


def text(value):
    # Apply language spans to text only, never to a URL or other attribute.
    return HAN.sub(r'<span lang="zh">\1</span>', escape(value))


def href(url):
    if not isinstance(url, str) or re.search(r'[\s\\\x00-\x1f\x7f]', url):
        raise ValueError('Links cannot contain spaces, backslashes or control characters')
    parts = urlsplit(url)
    if parts.scheme == 'https' and parts.hostname and parts.username is None:
        # urlsplit checks port syntax and range only when .port is accessed.
        if parts.port == 0 or parts.netloc.endswith(':'):
            raise ValueError('Invalid link port')
        return escape(url)
    if parts.scheme == 'mailto' and '@' in parts.path and not parts.netloc:
        return escape(url)
    raise ValueError('Use a full https:// link or a mailto: address')


def link(url, label):
    if not url.lower().startswith('https://'):
        raise ValueError('Use an https:// URL for published work')
    return f'<a href="{href(url)}">{text(label)}</a>'


class _Copy(HTMLParser):
    """Rebuild approved formatting; never splice raw input into the page."""
    def __init__(self, paragraphs):
        super().__init__()
        self.paragraphs = paragraphs
        self.output = []
        self.stack = []

    def handle_data(self, data):
        self.output.append(text(data))

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            fields = dict(attrs)
            if ('a' in self.stack or not fields.get('href') or len(fields) != len(attrs)
                    or set(fields) - {'class', 'href'} or fields.get('class', '') not in ('', 'to-writing')):
                raise ValueError('Expected <a href="…"> with optional class="to-writing"')
            style = ' class="to-writing"' if fields.get('class') else ''
            self.output.append(f'<a{style} href="{href(fields["href"])}">')
        elif not attrs and (tag in ('i', 'em', 'b', 'strong') or
                            (tag == 'p' and self.paragraphs and not self.stack)):
            self.output.append(f'<{tag}>')
        else:
            raise ValueError(f'Unsupported tag or attributes on <{tag}> at line {self.getpos()[0]}')
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            raise ValueError(f'Unexpected </{tag}> at line {self.getpos()[0]}')
        self.output.append(f'</{tag}>')


def rich(value, *, paragraphs=False):
    parser = _Copy(paragraphs)
    parser.feed(value)
    parser.close()
    if parser.stack:
        raise ValueError(f'Missing </{parser.stack[-1]}>')
    return ''.join(parser.output)

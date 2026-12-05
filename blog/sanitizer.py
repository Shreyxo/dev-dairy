from html import escape
from html.parser import HTMLParser
import re
from urllib.parse import urlparse


ALLOWED_TAGS = frozenset({
    'p', 'div', 'br', 'span', 'b', 'strong', 'i', 'em', 'u', 's', 'strike',
    'sub', 'sup', 'h1', 'h2', 'h3', 'h4', 'blockquote', 'ul', 'ol', 'li',
    'a', 'hr', 'pre', 'code', 'font', 'img',
})

VOID_TAGS = frozenset({'br', 'hr', 'img'})

DROP_CONTENT_TAGS = frozenset({
    'script', 'style', 'iframe', 'object', 'embed', 'noscript', 'svg',
    'math', 'form', 'input', 'button', 'textarea', 'select', 'option',
    'meta', 'link', 'base', 'applet',
})

BLOCK_ALIGN_TAGS = frozenset({'p', 'div', 'h1', 'h2', 'h3', 'h4', 'blockquote'})
SAFE_ALIGN_RE = re.compile(r'text-align\s*:\s*(left|right|center|justify)\b', re.IGNORECASE)
SAFE_COLOR_RE = re.compile(r'^(#[0-9a-fA-F]{3,8}|[a-zA-Z]{1,20})$')


def _is_safe_url(value, allow_relative=True, allow_mailto=False):
    raw = (value or '').strip()
    if not raw:
        return False
    # Reject control characters / whitespace obfuscation in schemes like java\nscript:
    cleaned = re.sub(r'[\x00-\x20]+', '', raw)
    if cleaned.startswith(('#', '/')) and not cleaned.startswith('//'):
        return allow_relative
    parsed = urlparse(cleaned)
    allowed_schemes = {'http', 'https'}
    if allow_mailto:
        allowed_schemes.add('mailto')
    return parsed.scheme.lower() in allowed_schemes and bool(parsed.netloc or parsed.scheme.lower() == 'mailto')


class _BlogHTMLSanitizer(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self._parts = []
        self._drop_depth = 0
        self._open_tags = []

    def handle_starttag(self, tag, attrs):
        tag_lower = tag.lower()
        if tag_lower in DROP_CONTENT_TAGS:
            self._drop_depth += 1
            return
        if self._drop_depth > 0 or tag_lower not in ALLOWED_TAGS:
            return

        rendered_attrs = self._clean_attrs(tag_lower, attrs)
        attr_str = (' ' + ' '.join(rendered_attrs)) if rendered_attrs else ''
        self._parts.append(f'<{tag_lower}{attr_str}>')
        if tag_lower not in VOID_TAGS:
            self._open_tags.append(tag_lower)

    def handle_startendtag(self, tag, attrs):
        tag_lower = tag.lower()
        if self._drop_depth > 0 or tag_lower in DROP_CONTENT_TAGS or tag_lower not in ALLOWED_TAGS:
            return
        rendered_attrs = self._clean_attrs(tag_lower, attrs)
        attr_str = (' ' + ' '.join(rendered_attrs)) if rendered_attrs else ''
        self._parts.append(f'<{tag_lower}{attr_str}>')

    def handle_endtag(self, tag):
        tag_lower = tag.lower()
        if tag_lower in DROP_CONTENT_TAGS:
            if self._drop_depth > 0:
                self._drop_depth -= 1
            return
        if self._drop_depth > 0 or tag_lower not in ALLOWED_TAGS or tag_lower in VOID_TAGS:
            return
        if tag_lower in self._open_tags:
            while self._open_tags:
                top = self._open_tags.pop()
                self._parts.append(f'</{top}>')
                if top == tag_lower:
                    break

    def handle_data(self, data):
        if self._drop_depth > 0:
            return
        self._parts.append(escape(data, quote=False))

    def handle_entityref(self, name):
        if self._drop_depth > 0:
            return
        self._parts.append(f'&{name};')

    def handle_charref(self, name):
        if self._drop_depth > 0:
            return
        self._parts.append(f'&#{name};')

    def _clean_attrs(self, tag_lower, attrs):
        attr_map = {k.lower(): v for k, v in attrs if k}
        out = []

        if tag_lower in BLOCK_ALIGN_TAGS and 'style' in attr_map:
            match = SAFE_ALIGN_RE.search(attr_map['style'] or '')
            if match:
                out.append(f'style="text-align: {match.group(1).lower()}"')

        if tag_lower == 'a':
            href = (attr_map.get('href') or '').strip()
            if _is_safe_url(href, allow_relative=True, allow_mailto=True):
                out.append(f'href="{escape(href, quote=True)}"')
            if attr_map.get('title'):
                out.append(f'title="{escape(attr_map["title"], quote=True)}"')
            if attr_map.get('target') == '_blank':
                out.append('target="_blank"')
                out.append('rel="noopener noreferrer"')
        elif tag_lower == 'img':
            src = (attr_map.get('src') or '').strip()
            if _is_safe_url(src, allow_relative=True, allow_mailto=False):
                out.append(f'src="{escape(src, quote=True)}"')
                if attr_map.get('alt') is not None:
                    out.append(f'alt="{escape(attr_map["alt"], quote=True)}"')
                if attr_map.get('title'):
                    out.append(f'title="{escape(attr_map["title"], quote=True)}"')
        elif tag_lower == 'font':
            color = (attr_map.get('color') or '').strip()
            if color and SAFE_COLOR_RE.match(color):
                out.append(f'color="{escape(color, quote=True)}"')
            size = (attr_map.get('size') or '').strip()
            if size.isdigit() and 1 <= int(size) <= 7:
                out.append(f'size="{size}"')

        return out

    def get_sanitized(self):
        while self._open_tags:
            self._parts.append(f'</{self._open_tags.pop()}>')
        return ''.join(self._parts)


def sanitize_blog_html(raw_html):
    """Sanitize rich-text blog HTML while preserving safe formatting, spaces, and emojis."""
    if not raw_html:
        return ''
    parser = _BlogHTMLSanitizer()
    parser.feed(raw_html)
    parser.close()
    return parser.get_sanitized()

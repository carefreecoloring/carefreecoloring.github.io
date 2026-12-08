"""Deterministic, read-only catalog/HTML validation (Python standard library).

Default mode is strict release validation. --baseline accepts only the frozen
M2 preparation snapshot; success there never means production readiness.
"""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Node:
    def __init__(self, tag, attrs=(), parent=None, line=0):
        self.tag, self.attrs, self.parent, self.line = tag, dict(attrs), parent, line
        self.children, self.text = [], ''

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()

    def content(self):
        return ' '.join((self.text + ' ' + ' '.join(c.content() for c in self.children)).split())


class Document(HTMLParser):
    VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'}

    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.root = self.current = Node('document')
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.current, self.getpos()[0])
        self.current.children.append(node)
        if tag not in self.VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        cursor = self.current
        while cursor.parent:
            if cursor.tag == tag:
                self.current = cursor.parent
                return
            cursor = cursor.parent

    def handle_data(self, text):
        self.current.text += text


def retailer(url):
    host = urlparse(url).hostname or ''
    return host in {'a.co', 'amzn.to', 'amazon.com', 'www.amazon.com'} or host.endswith('.amazon.com')


def inventory(root):
    cards, links = [], []
    for path in sorted(root.rglob('*.html')):
        if '.git' in path.parts:
            continue
        page = path.relative_to(root).as_posix()
        doc = Document(path.read_text(encoding='utf-8'))
        for node in doc.root.walk():
            if 'product-card' in node.attrs.get('class', '').split():
                descendants = list(node.walk())
                titles = [n.content() for n in descendants if 'card__title' in n.attrs.get('class', '').split()]
                images = [n.attrs.get('src') for n in descendants if n.tag == 'img']
                urls = [n.attrs.get('href', '') for n in descendants if n.tag == 'a' and
                        (retailer(n.attrs.get('href', '')) or set(n.attrs.get('class', '').split()) & {'product-card__media', 'product-card__link'} or 'data-book-id' in n.attrs)]
                cards.append({'page': page, 'ordinal': sum(c['page'] == page for c in cards) + 1,
                              'id': node.attrs.get('data-book-id'), 'title': titles[0] if len(titles) == 1 else None,
                              'cover': images[0] if len(images) == 1 else None, 'urls': urls})
            if node.tag == 'a' and (retailer(node.attrs.get('href', '')) or 'data-book-id' in node.attrs):
                links.append({'page': page, 'ordinal': sum(x['page'] == page for x in links) + 1,
                              'id': node.attrs.get('data-book-id'), 'url': node.attrs['href']})
    return cards, links


def groups(records, key):
    found = defaultdict(list)
    for record in records:
        if record.get(key):
            found[record[key]].append(record['id'])
    return {asin: sorted(ids) for asin, ids in found.items() if len(ids) > 1}


def validate(root, catalog, baseline=None):
    errors = []
    records = catalog.get('records', [])
    if catalog.get('schema_version') != 1 or not records:
        errors.append('invalid schema version or empty records')
    ids = [r.get('id') for r in records]
    if len(set(ids)) != len(ids) or any(not isinstance(i, str) or not re.fullmatch(r'(book|journal)-[a-z0-9]+(?:-[a-z0-9]+)*', i) for i in ids):
        errors.append('invalid or duplicate stable IDs')
    required = {'id', 'title', 'retailer_title', 'kind', 'category', 'audience', 'edition', 'asin', 'retailer_url',
                'cover', 'native_dimensions', 'verified_crop_bounds', 'fact_status', 'evidence', 'availability', 'legacy'}
    for record in records:
        rid = record.get('id')
        if not required <= record.keys():
            errors.append(f'{rid}: missing required catalog fields')
            continue
        if not record['title'] or not record['category'] or not record['evidence'] or not record['fact_status']:
            errors.append(f'{rid}: empty fact/evidence fields')
        if not (isinstance(record['native_dimensions'], list) and len(record['native_dimensions']) == 2 and all(type(n) is int and n > 0 for n in record['native_dimensions'])):
            errors.append(f'{rid}: invalid native dimensions')
        if record['availability'] == 'unavailable':
            if record['asin'] is not None or record['retailer_url'] is not None:
                errors.append(f'{rid}: unavailable record has active destination')
        elif not (isinstance(record['asin'], str) and re.fullmatch(r'[A-Z0-9]{10}', record['asin']) and record['retailer_url'] == f'https://www.amazon.com/dp/{record["asin"]}'):
            errors.append(f'{rid}: ASIN and exact retailer URL disagree')
        path = root / record['cover']
        if not path.is_file() or digest(path) != record.get('cover_sha256'):
            errors.append(f'{rid}: cover missing or hash drift')
    duplicates = groups(records, 'asin')
    exceptions = catalog.get('shared_asin_exceptions', [])
    declared = {e.get('asin'): sorted(e.get('ids', [])) for e in exceptions if e.get('evidence') and e.get('reason')}
    if len(declared) != len(exceptions) or declared != duplicates:
        errors.append('missing, stale, or unsupported exact shared-ASIN exception')
    cards, links = inventory(root)
    by_id = {r['id']: r for r in records}
    if baseline is not None:
        if baseline.get('catalog_sha256') != digest(root / 'data/catalog.json'):
            errors.append('baseline catalog hash drift')
        actual = {'cards': cards, 'links': links}
        if actual != baseline.get('occurrences'):
            errors.append('unexplained baseline occurrence discrepancy')
        routes = {p.relative_to(root).as_posix() for p in root.rglob('*.html') if '.git' not in p.parts}
        if routes != set(baseline.get('html_sha256', {})):
            errors.append('unexplained baseline route discrepancy')
        if groups([{'id': r['id'], 'legacy_asin': r['legacy']['asin']} for r in records], 'legacy_asin') != baseline.get('legacy_shared_asins'):
            errors.append('missing or stale baseline shared-ASIN declaration')
        for page, sha in baseline.get('html_sha256', {}).items():
            if not (root / page).is_file() or digest(root / page) != sha:
                errors.append(f'{page}: frozen preparation HTML drift')
        # Every baseline card maps once to a reconciled M1 record and retains its
        # exact legacy fields; the snapshot is never a broad mismatch waiver.
        for card in cards:
            matches = [r for r in records if card['title'] == r['title'] and card['cover'] == r['cover'] and card['urls'] == [r['legacy']['url']] * 2]
            if len(matches) != 1:
                errors.append(f'{card["page"]}:{card["ordinal"]}: baseline no longer maps exactly to M1')
        if set(r['title'] for r in records) != set(c['title'] for c in cards):
            errors.append('baseline records and card coverage disagree')
    else:
        if not cards:
            errors.append('no product cards found')
        for card in cards:
            rid = card['id']
            label = f'{card["page"]}:{card["ordinal"]}'
            if rid not in by_id:
                errors.append(f'{label}: missing or unknown card ID {rid!r}')
                continue
            r = by_id[rid]
            if card['title'] != r['title'] or card['cover'] != r['cover']:
                errors.append(f'{label}: title or cover drift for {rid}')
            if r['retailer_url'] is None:
                if card['urls']:
                    errors.append(f'{label}: unavailable product retains purchase link')
            elif not card['urls'] or any(url != r['retailer_url'] for url in card['urls']):
                errors.append(f'{label}: exact URL/ASIN drift for {rid}')
        for link in links:
            if link['id'] not in by_id:
                errors.append(f'{link["page"]}: missing or unknown retailer-link ID {link["id"]!r}')
            elif link['url'] != by_id[link['id']]['retailer_url']:
                errors.append(f'{link["page"]}: exact retailer-link URL/ASIN drift')
        if set(ids) != {c['id'] for c in cards}:
            errors.append('catalog/card stable-ID coverage differs')
        # An ID on any future product-page element must be known, even where
        # it is neither a card nor a retailer link.
        for path in sorted(root.rglob('*.html')):
            for node in Document(path.read_text(encoding='utf-8')).root.walk():
                if 'data-book-id' in node.attrs and node.attrs['data-book-id'] not in by_id:
                    errors.append(f'{path.name}: unknown element ID')
    return errors, {'records': len(records), 'cards': len(cards), 'retailer_links': len(links),
                    'mode': 'preparation-baseline' if baseline is not None else 'strict-release',
                    'production_ready': baseline is None and not errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--json', type=Path, dest='output')
    args = parser.parse_args()
    try:
        catalog = json.loads((args.root / 'data/catalog.json').read_text(encoding='utf-8'))
        baseline = json.loads(args.baseline.read_text(encoding='utf-8')) if args.baseline else None
        errors, result = validate(args.root, catalog, baseline)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        errors, result = [f'input error: {exc}'], {'production_ready': False}
    result['errors'] = errors
    if args.output:
        args.output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({**result, 'errors': errors[:4], 'error_count': len(errors)}))
    return 1 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())

"""Read-only gate for the five shared static routes and local references."""
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urlsplit
from check_catalog import Document, retailer

ROOT = Path(__file__).resolve().parents[1]
ROUTES = ('index.html', 'journals.html', 'license.html', 'privacy.html', 'books/dogs-in-cars/index.html')

def check():
    errors = []
    docs = {name: Document((ROOT / name).read_text(encoding='utf-8')) for name in ROUTES}
    ids = {name: Counter(n.attrs['id'] for n in doc.root.walk() if 'id' in n.attrs) for name, doc in docs.items()}
    refs = 0
    for name, doc in docs.items():
        nodes = list(doc.root.walk())
        if any(count > 1 for count in ids[name].values()): errors.append(f'{name}: duplicate ID')
        viewports = [n.attrs.get('content', '') for n in nodes if n.tag == 'meta' and n.attrs.get('name') == 'viewport']
        if len(viewports) != 1 or re.search(r'user-scalable\s*=\s*(no|0)|maximum-scale', viewports[0]): errors.append(f'{name}: restricted zoom')
        if not any(n.tag == 'a' and n.attrs.get('href') == '#main' and 'skip-link' in n.attrs.get('class', '').split() for n in nodes): errors.append(f'{name}: skip link missing')
        if not any(n.tag == 'main' and n.attrs.get('id') == 'main' and n.attrs.get('tabindex') == '-1' for n in nodes): errors.append(f'{name}: focusable main missing')
        menus = [n for n in nodes if 'site-menu-toggle' in n.attrs.get('class', '').split()]
        if len(menus) != 1 or 'hidden' not in menus[0].attrs or menus[0].attrs.get('aria-controls') != 'site-primary-nav': errors.append(f'{name}: fallback disclosure invalid')
        navs = [n for n in nodes if n.attrs.get('id') == 'site-primary-nav']
        if len(navs) != 1 or 'hidden' in navs[0].attrs: errors.append(f'{name}: fallback navigation hidden')
        for node in nodes:
            if node.tag == 'a' and retailer(node.attrs.get('href', '')):
                label = node.attrs.get('aria-label', '')
                if not node.attrs.get('data-book-id') or not label.startswith('View ') or label == 'View on Amazon': errors.append(f'{name}: unnamed retailer destination')
            for attr in ('src', 'href'):
                raw = node.attrs.get(attr)
                if not raw: continue
                url = urlsplit(raw)
                if url.scheme or url.netloc: continue
                refs += 1
                path = ((ROOT if url.path.startswith('/') else (ROOT / name).parent) / unquote(url.path).lstrip('/')).resolve() if url.path else ROOT / name
                if not path.is_file(): errors.append(f'{name}: missing local {raw}')
                route = path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else ''
                if url.fragment and path.suffix == '.html' and route in ids and unquote(url.fragment) not in ids[route]: errors.append(f'{name}: missing anchor {raw}')
    for css in (ROOT / 'assets/css').glob('*.css'):
        for raw in re.findall(r'url\([\"\']?([^\)\"\']+)', css.read_text(encoding='utf-8')):
            url = urlsplit(raw)
            if url.scheme or url.netloc: continue
            refs += 1
            if not (css.parent / unquote(url.path)).is_file(): errors.append(f'{css.name}: missing CSS resource {raw}')
    main = (ROOT / 'assets/css/main.css').read_text(encoding='utf-8')
    if 'color: #fff !important' in main: errors.append('base white button-text override remains')
    return {'routes': len(ROUTES), 'local_references': refs, 'errors': errors, 'pass': not errors}

if __name__ == '__main__':
    result = check()
    print(json.dumps(result))
    raise SystemExit(0 if result['pass'] else 1)

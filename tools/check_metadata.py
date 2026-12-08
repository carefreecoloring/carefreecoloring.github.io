"""Read-only M5 gate: syntax, canonical relationships, verified facts and click data."""
import json,re,xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit
from check_catalog import Document,retailer
from check_site import ROUTES
ROOT=Path(__file__).resolve().parents[1]
HOST='https://'+(ROOT/'CNAME').read_text().strip()

def check():
    errors=[]; titles=[]; descriptions=[]; schema_count=0; links=0
    records={r['id']:r for r in json.loads((ROOT/'data/catalog.json').read_text())['records']}
    for route in ROUTES:
        text=(ROOT/route).read_text(encoding='utf-8'); nodes=list(Document(text).root.walk())
        def one(tag,attr=None,value=None):
            found=[n for n in nodes if n.tag==tag and (attr is None or n.attrs.get(attr)==value)]
            if len(found)!=1: raise ValueError(f'{tag}/{value}: expected exactly one, got {len(found)}')
            return found[0]
        try:
            head=one('head'); title=one('title').content(); h1=one('h1').content()
            description=one('meta','name','description').attrs['content']
            assert title and h1 and description and len(description)<=200,'empty or excessive page metadata'
            assert one('title').parent is head and one('meta','name','description').parent is head,'metadata outside head'
            titles.append(title); descriptions.append(description)
            canonical=HOST+'/'+('' if route=='index.html' else route)
            assert one('link','rel','canonical').attrs['href']==canonical,'canonical does not match real route'
            for prop,val in [('og:title',title),('og:description',description),('og:url',canonical),('og:type','website')]:
                assert one('meta','property',prop).attrs['content']==val,prop+' mismatch'
            image=one('meta','property','og:image').attrs['content']; split=urlsplit(image)
            assert image.startswith(HOST+'/') and (ROOT/split.path.lstrip('/')).is_file(),'social image missing or off-host'
            assert one('meta','property','og:image:alt').attrs['content'],'empty social image alternative'
            for key,value in [('twitter:title',title),('twitter:description',description),('twitter:image',image)]:
                assert one('meta','name',key).attrs['content']==value,key+' mismatch'
            assert one('meta','name','twitter:card').attrs['content'] in ('summary','summary_large_image'),'unsupported Twitter card'
            assert one('meta','name','twitter:image:alt').attrs['content']==one('meta','property','og:image:alt').attrs['content'],'social alt mismatch'
            schema=one('script','type','application/ld+json'); assert schema.parent is head,'schema outside head'
            # Parse original raw JSON independently of HTML text normalization.
            raw=re.findall(r'<script type="application/ld\+json">(.*?)</script>',text,re.S); assert len(raw)==1
            data=json.loads(raw[0]); schema_count+=1
            expected={'@context':'https://schema.org','@type':'CollectionPage' if route in ('index.html','journals.html') else 'WebPage','name':title,'description':description,'url':canonical,'image':image,'inLanguage':'en'}
            if route.startswith('books/'):
                dog=records['book-dogs-in-cars']
                expected['mainEntity']={'@type':'Book','name':dog['title'],'url':canonical,'image':HOST+'/'+dog['cover'],'sameAs':dog['retailer_url'],'identifier':dog['asin']}
            assert data==expected,'schema has unsupported fields or mismatched canonical facts'
            assert not any(n.tag=='meta' and n.attrs.get('name')=='robots' and 'noindex' in n.attrs.get('content','') for n in nodes),'route blocks indexing'
            for n in nodes:
                if n.tag!='a' or not retailer(n.attrs.get('href','')): continue
                book=records[n.attrs['data-book-id']]; links+=1
                assert n.attrs['href']==book['retailer_url'] and n.attrs.get('data-retailer-asin')==book['asin'],'retailer ID/target mismatch'
                assert re.fullmatch(r'(?:home|journals|dogs)-[a-z0-9-]+',n.attrs.get('data-placement','')),'missing/invalid placement'
        except (AssertionError,ValueError,KeyError,StopIteration) as e: errors.append(f'{route}: {e}')
    if len(set(titles))!=len(ROUTES) or len(set(descriptions))!=len(ROUTES): errors.append('duplicate titles/descriptions')
    try:
        sitemap=ET.parse(ROOT/'sitemap.xml').getroot()
        urls=[n.text for n in sitemap.findall('{http://www.sitemaps.org/schemas/sitemap/0.9}url/{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
        # Only routes observed 200 on the configured public host; Dogs is still a draft.
        expected=[HOST+'/'+('' if r=='index.html' else r) for r in ROUTES if not r.startswith('books/')]
        assert urls==expected,'sitemap includes drafts, aliases, duplicates or missing successful canonical pages'
        assert (ROOT/'robots.txt').read_text()==f'User-agent: *\nAllow: /\n\nSitemap: {HOST}/sitemap.xml\n','robots disagrees with canonical sitemap'
        source=(ROOT/'assets/js/measurement.js').read_text()
        assert 'enabled: false' in source and "automaticOutbound: 'unknown'" in source,'unapproved measurement activation'
    except (AssertionError,ET.ParseError,OSError) as e: errors.append(str(e))
    return {'pass':not errors,'routes':len(ROUTES),'schemas':schema_count,'retailer_links':links,'sitemap_pages':4,'measurement':'disabled; automatic outbound account state unknown','errors':errors}

if __name__=='__main__':
    result=check(); print(json.dumps(result,ensure_ascii=False)); raise SystemExit(0 if result['pass'] else 1)

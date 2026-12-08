"""THE DAILY V3.0: publish readable, openly licensed official articles.
No keys, no paywall bypass, no fabricated news. Python standard library only.
"""
import concurrent.futures as cf
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import hashlib, json, re, sys, time
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

GOV = 'https://www.gov.uk'
OGL = 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/'
NASA = 'https://www.nasa.gov/news-release/feed/'
GLOBAL_VOICES = 'https://globalvoices.org/feed/'
GROUPS = {
 'World': 'foreign-commonwealth-development-office',
 'Entertainment': 'department-for-culture-media-and-sport',
 'Technology': 'department-for-science-innovation-and-technology',
 'Society': 'department-for-education',
 'Lifestyle': 'department-of-health-and-social-care',
 'Economy': 'department-for-business-and-trade',
}
NOW = datetime.now(timezone.utc)
MIN_WORDS = 120
MAX_WORDS = 3000

class TextBlocks(HTMLParser):
    blocks = {'p','h2','h3','h4','li','blockquote','pre','div','section','br'}
    ignored = {'script','style','figure','figcaption','nav','table','svg','iframe','aside','footer','button'}
    def __init__(self):
        super().__init__(convert_charrefs=True); self.parts=[]; self.buf=[]; self.skip=[]
    def flush(self):
        line=' '.join(''.join(self.buf).split()); self.buf=[]
        if line and (not self.parts or self.parts[-1]!=line): self.parts.append(line)
    def handle_starttag(self, tag, attrs):
        if self.skip:
            if tag in self.ignored:self.skip.append(tag)
            return
        if tag in self.ignored:self.flush();self.skip.append(tag);return
        if tag in self.blocks:self.flush()
    def handle_endtag(self,tag):
        if self.skip:
            if tag==self.skip[-1]:self.skip.pop()
            return
        if tag in self.blocks:self.flush()
    def handle_data(self,data):
        if not self.skip:self.buf.append(data)
    def result(self):self.flush();return self.parts

def blocks(html):
    p=TextBlocks();p.feed(html or '');p.close();return p.result()

def text(html):return ' '.join(blocks(html))
def wc(body):return len(re.findall(r"\b[A-Za-z]+(?:['-][A-Za-z]+)*\b",' '.join(body)))
def date(s):
    try:d=datetime.fromisoformat(s.replace('Z','+00:00'))
    except (ValueError,AttributeError):
        try:d=parsedate_to_datetime(s)
        except (ValueError,TypeError,OverflowError):return None
    if not d:return None
    return d.replace(tzinfo=timezone.utc) if not d.tzinfo else d.astimezone(timezone.utc)

def fetch(url):
    for i in range(2):
        try:
            with urlopen(Request(url,headers={'User-Agent':'TheDailyEnglishReader/3.0 (educational; contact via source repository)','Accept':'application/json, application/rss+xml, application/xml, text/html, */*'}),timeout=15) as r:
                if urlsplit(r.geturl()).scheme!='https':raise ValueError('unexpected redirect')
                data=r.read(6_000_001)
                if len(data)>6_000_000:raise ValueError('response too large')
                return data
        except Exception:
            if i==1:raise
            time.sleep(1)

def getjson(url):return json.loads(fetch(url))

def article(title,body,source,cat,url,pub,licence,licence_url,desc='',modified=''):
    n=wc(body);d=date(pub)
    if not title or not d or d>NOW+timedelta(days=1) or n<MIN_WORDS or n>MAX_WORDS or len(body)<2:return None
    # No source paragraph is paraphrased, and no images or third-party tables are included.
    if re.search(r'third.party copyright|all rights reserved|copyrighted material|used (?:here )?by permission|not covered by the open government licen[cs]e', ' '.join(body),re.I):return None
    return dict(id='rss-'+hashlib.sha256(url.encode()).hexdigest()[:20],title=title,body=body,desc=desc[:240] if desc else '',source=source,cat=cat,level='\u672a\u8bc4\u7ea7',url=url,published=d.isoformat(),modified=modified or '',news=True,fulltext=True,wordCount=n,license=licence,licenseUrl=licence_url,v={})

def gov_article(result,cat):
    path=result.get('link','')
    if not path.startswith('/government/news/') or '?' in path:return None
    d=getjson(GOV+'/api/content'+path)
    if d.get('document_type') not in ('press_release','news_story'):return None
    detail=d.get('details') or {};html=detail.get('body','')
    if not isinstance(html,str):return None
    # Reject explicit rights exceptions anywhere in the body.
    if re.search(r'third.party copyright|all rights reserved|not covered by the open government licen[cs]e',html,re.I):return None
    return article(text(d.get('title','')),blocks(html),'GOV.UK | Crown copyright',cat,GOV+path,d.get('first_published_at') or detail.get('first_public_at') or result.get('public_timestamp'), 'Open Government Licence v3.0',OGL,text(d.get('description','')),d.get('public_updated_at',''))

def gov_group(cat,org):
    qs=urlencode([('filter_organisations',org),('filter_content_store_document_type','press_release'),('filter_content_store_document_type','news_story'),('order','-public_timestamp'),('count',10),('fields','title,link,public_timestamp,description')])
    data=getjson(GOV+'/api/search.json?'+qs); out=[];errors=[]
    for r in data.get('results',[]):
        if len(out)>=3:break
        try:
            a=gov_article(r,cat)
            if a:out.append(a)
        except Exception as e:errors.append(type(e).__name__)
    if not out:errors.append('no eligible readable articles')
    return out,errors

def nasa_articles(raw):
    root=ET.fromstring(raw);out=[]
    for item in root.findall('.//item')[:15]:
        url=(item.findtext('link') or '').strip()
        if urlsplit(url).hostname not in ('www.nasa.gov','nasa.gov') or '/news-release/' not in url:continue
        html=item.findtext('{http://purl.org/rss/1.0/modules/content/}encoded') or ''
        if not html:continue
        a=article(text(item.findtext('title')),blocks(html),'NASA | U.S. government release','Technology',url,item.findtext('pubDate'),'NASA media usage guidelines (text only)','https://www.nasa.gov/nasa-brand-center/images-and-media/',text(item.findtext('description')))
        if a:out.append(a)
        if len(out)>=4:break
    return out

def global_voices_articles(raw):
    root=ET.fromstring(raw);out=[]
    for item in root.findall('.//item')[:18]:
        url=(item.findtext('link') or '').strip()
        if urlsplit(url).hostname not in ('globalvoices.org','www.globalvoices.org'):continue
        author=(item.findtext('{http://purl.org/dc/elements/1.1/}creator') or '').strip()
        html=item.findtext('{http://purl.org/rss/1.0/modules/content/}encoded') or ''
        if not author or not html:continue
        # Exclude partner republications and explicit rights exceptions; only text is retained.
        if re.search(r'republished|originally published|first appeared|reproduced with permission|all rights reserved|copyrighted material|not (?:available|licensed) under|syndicat(?:ed|ion)|content partnership',text(html),re.I):continue
        tags=' '.join((x.text or '') for x in item.findall('category')).lower()
        if re.search(r'film|music|arts|entertainment',tags):cat='Entertainment'
        elif re.search(r'technology|digital|internet|artificial intelligence',tags):cat='Technology'
        elif re.search(r'econom|business|labor|labour',tags):cat='Economy'
        elif re.search(r'health|food|travel|environment',tags):cat='Lifestyle'
        elif re.search(r'culture|education|language|human rights',tags):cat='Society'
        else:cat='World'
        a=article(text(item.findtext('title')),blocks(html),'Global Voices | '+author,cat,url,item.findtext('pubDate'),'Creative Commons Attribution 3.0','https://creativecommons.org/licenses/by/3.0/',text(item.findtext('description')))
        if a:out.append(a)
        if len(out)>=8:break
    return out

def collect(name,func):
    try:
        result,errors=func();print(name, 'articles=',len(result),'errors=',errors,flush=True);return result,[name+': '+e for e in errors]
    except Exception as e:
        msg=name+': '+type(e).__name__+' '+str(e)[:180];print(msg,flush=True);return [],[msg]

def old_items(url):
    if not url:return [],None
    try:
        data=getjson(url);return [a for a in data.get('items',[]) if a.get('fulltext') is True and isinstance(a.get('body'),list) and wc(a['body'])>=MIN_WORDS],data.get('updated')
    except Exception as e:print('Prior edition unavailable:',type(e).__name__,flush=True);return [],None

def build(out,previous='',allow_empty=False):
    tasks=[('GOV.UK '+c,lambda c=c,o=o:gov_group(c,o)) for c,o in GROUPS.items()]
    def nasa():
        a=nasa_articles(fetch(NASA));return a,([] if a else ['no full RSS article'])
    tasks.append(('NASA',nasa))
    def gv():
        a=global_voices_articles(fetch(GLOBAL_VOICES));return a,([] if a else ['no eligible original full-text articles'])
    tasks.append(('Global Voices',gv))
    with cf.ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(lambda t:collect(*t),tasks))
    prior,prior_updated=old_items(previous)
    fresh={a['id']:a for rows,_ in results for a in rows}
    errors=[e for _,err in results for e in err]
    merged={a['id']:a for a in prior};merged.update(fresh)
    rows=sorted(merged.values(),key=lambda x:x['published'],reverse=True)
    # Keep the 5 newest articles per topic, including older fallback material.
    counts={};selected=[]
    for a in rows:
        c=a['cat'];counts[c]=counts.get(c,0)+1
        if counts[c]<=6:selected.append(a)
    if not selected and not allow_empty:raise SystemExit('No full articles and no prior edition. Deployment stopped; existing site preserved.')
    updated=NOW.isoformat() if fresh else prior_updated
    new_count=len(set(fresh)-{a['id'] for a in prior})
    payload={'schema':3,'items':selected,'updated':updated,'checked':NOW.isoformat(),'newCount':new_count,'fetchedCount':len(fresh),'errors':errors,'status':'ok' if fresh and not errors else ('partial' if fresh else 'retained' if selected else 'empty')}
    out.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    print('Published readable articles:',len(selected),'new:',new_count,'status:',payload['status'],flush=True)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('output',nargs='?',default='news.json');p.add_argument('--previous',default='');p.add_argument('--allow-empty',action='store_true');a=p.parse_args();build(Path(a.output),a.previous,a.allow_empty)

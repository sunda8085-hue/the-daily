"""Generate a static daily edition. No credentials or third-party dependencies."""
import json, hashlib, re, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from html import unescape
import sys

VOA='https://learningenglish.voanews.com/api/'
FEEDS=[
 ('VOA Learning English','World',VOA+'zkm-ql-vomx-tpej-rqi'),
 ('VOA Learning English','Entertainment',VOA+'zpyp_l-vomx-tpe_rym'),
 ('VOA Learning English','Lifestyle',VOA+'zmmpql-vomx-tpey-_q'),
 ('VOA Learning English','Technology',VOA+'zmg_pl-vomx-tpeymtm'),
 ('VOA Learning English','Society',VOA+'zqmiqol-vomx-tpei-mqp'),
 ('NASA','Technology','https://www.nasa.gov/news-release/feed/'),
 ('U.S. Bureau of Labor Statistics','Economy','https://www.bls.gov/feed/bls_latest.rss'),
]

def plain(s):
 return ' '.join(unescape(re.sub(r'<[^>]*>',' ',s or '')).split())

def parse(raw,source,cat):
 root=ET.fromstring(raw); items=[]
 for node in root.findall('.//item')[:12]:
  title=plain(node.findtext('title')); url=(node.findtext('link') or '').strip()
  if not title or urllib.parse.urlsplit(url).scheme not in ('https','http'):continue
  # Publish headline links only for VOA: third-party wire content may be protected.
  desc='' if source=='VOA Learning English' else plain(node.findtext('description'))
  if len(desc)>280:desc=desc[:280].rsplit(' ',1)[0]+'...'
  pub=node.findtext('pubDate') or ''
  try:pub=parsedate_to_datetime(pub).isoformat()
  except (ValueError,TypeError,OverflowError):pub=''
  items.append(dict(id='rss-'+hashlib.sha256(url.encode()).hexdigest()[:20],title=title,desc=desc,body=[title]+([desc] if desc else []),source=source+' | RSS',cat=cat,level='\u672a\u8bc4\u7ea7',url=url,published=pub,news=True,v={}))
  if len(items)>=6:break
 return items

def fetch(feed):
 source,cat,url=feed
 try:
  req=urllib.request.Request(url,headers={'User-Agent':'TheDailyPersonalLearningReader/2.1 (RSS)'})
  with urllib.request.urlopen(req,timeout=15) as res:raw=res.read(2_000_001)
  if len(raw)>2_000_000:raise ValueError('feed too large')
  items=parse(raw,source,cat)
  if not items:raise ValueError('empty feed')
  return items,None
 except Exception as e:return [],f'{source} / {cat}: {type(e).__name__}'

def build(out):
 with ThreadPoolExecutor(max_workers=7) as pool:results=list(pool.map(fetch,FEEDS))
 rows={}
 for i in range(6):
  for items,err in results:
   if i<len(items):rows.setdefault(items[i]['id'],items[i])
 errors=[err for _,err in results if err]
 print('Items:',len(rows),'Errors:',errors)
 if not rows:raise SystemExit('All feeds unavailable: abort deployment to preserve prior edition.')
 out.write_text(json.dumps({'items':list(rows.values()),'updated':datetime.now(timezone.utc).isoformat(),'errors':errors},ensure_ascii=False),encoding='utf-8')

if __name__=='__main__':build(Path(sys.argv[1] if len(sys.argv)>1 else 'news.json'))

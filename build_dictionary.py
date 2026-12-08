"""Build a small static dictionary from ECDICT (MIT); no API key.
Use exact headword, optional exchange lemma and general Chinese meanings.
If the source fails, retain previous licensed dictionary when available.
"""
import argparse,csv,io,json,re,sys
from pathlib import Path
from urllib.request import Request,urlopen
BASE='https://raw.githubusercontent.com/skywind3000/ECDICT/master/'
WORD=re.compile(r"[a-z][a-z' -]{0,79}$")
def fetch(url,limit=100_000_000):
    with urlopen(Request(url,headers={'User-Agent':'TheDaily/3.0'}),timeout=80) as r:
        b=r.read(limit+1)
        if len(b)>limit:raise ValueError('response too large')
        return b

def needed_words(site):
    # Include all built-in articles and news; extracting extra code words is harmless.
    text=(site/'index.html').read_text(encoding='utf-8')
    p=site/'news.json'
    if p.exists():
        for a in json.loads(p.read_text(encoding='utf-8')).get('items',[]):
            text+=' '+a['title']+' '+' '.join(a['body'])
    return set(re.findall(r"[a-z]+(?:['-][a-z]+)*",text.lower()))
def compile_entries(stream,needed):
    out={}
    for row in csv.DictReader(stream):
        w=(row.get('word') or '').strip().lower();t=(row.get('translation') or '').strip().replace('\\n','\n');rank=row.get('frq') or '0';freq=int(rank) if rank.isdigit() else 0
        if not WORD.fullmatch(w) or w in ('constructor','prototype','__proto__') or not t:continue
        if w not in needed and not (0<freq<=10000):continue
        ex=row.get('exchange') or '';m=re.search(r'(?:^|/)0:([^/]+)',ex);b=m.group(1).strip().lower() if m else ''
        entry={'t':t[:800]}
        if row.get('phonetic'):entry['p']=row['phonetic'][:100]
        if row.get('definition'):entry['e']=row['definition'].replace('\\n','\n')[:500]
        if b and WORD.fullmatch(b) and b!=w:entry['b']=b
        out[w]=entry
    return out

def main(site,previous):
    path=site/'dictionary.json';lic=site/'dictionary-LICENSE.txt'
    try:
        license_bytes=fetch(BASE+'LICENSE',100_000)
        if b'MIT License' not in license_bytes:raise ValueError('license changed')
        raw=fetch(BASE+'ecdict.csv')
        entries=compile_entries(io.StringIO(raw.decode('utf-8-sig')),needed_words(site))
        if len(entries)<1000:raise ValueError('dictionary unexpectedly small')
        path.write_text(json.dumps({'source':'ECDICT','license':'MIT','entries':entries},ensure_ascii=False,separators=(',',':')),encoding='utf-8');lic.write_bytes(license_bytes)
        print('Dictionary entries:',len(entries),flush=True)
    except Exception as e:
        print('Dictionary source unavailable:',str(e),flush=True)
        try:
            if not previous:raise ValueError('no prior site')
            old=fetch(previous.rstrip('/')+'/dictionary.json',30_000_000);old_license=fetch(previous.rstrip('/')+'/dictionary-LICENSE.txt',100_000)
            d=json.loads(old)
            if d.get('source')!='ECDICT' or not d.get('entries') or b'MIT License' not in old_license:raise ValueError('invalid prior dictionary')
            path.write_bytes(old);lic.write_bytes(old_license);print('Retained prior dictionary:',len(d['entries']),flush=True)
        except Exception as e2:
            print('Using embedded fallback dictionary:',str(e2),flush=True)
            path.write_text(json.dumps({'source':'embedded-fallback','entries':{}}),encoding='utf-8');lic.write_text('No ECDICT data in this build. Embedded learning glossary only.',encoding='utf-8')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('site',type=Path);p.add_argument('--previous',default='');a=p.parse_args();main(a.site,a.previous)

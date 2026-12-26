import html,re,time,json
from urllib import request
from concurrent.futures import ThreadPoolExecutor
def get(url):
    with request.urlopen(request.Request(url,headers={'User-Agent':'JobPilot/1.1 personal job search'}),timeout=18) as res:
        return json.load(res)
def plain(x):
    return ' '.join(html.unescape(re.sub('<[^>]*>',' ',x or '')).split())
def hn():
    root='https://hn.algolia.com/api/v1/'
    news=get(root+'search_by_date?tags=story,author_whoishiring&hitsPerPage=6')['hits']
    story=next(n for n in news if 'who is hiring?' in n['title'].lower())
    posts=get(root+'items/'+str(int(story['objectID'])))['children']
    for x in posts:
        t=plain(x.get('text'))
        if len(t)<20:continue
        company=re.split(r'\s*\||\s+[-–—]\s+|https?://| is hiring|\s+\(',t,1,flags=re.I)[0].strip()[:70]
        if not company or '@' in company:continue
        parts=t.split('|')
        role=next((p.strip() for p in parts[1:6] if len(p)<80 and re.search(r'engineer|developer|analyst|intern\b|designer|scientist|associate|specialist|manager|programmer|tester|architect',p,re.I)),'')
        yield company,role,t,'https://news.ycombinator.com/item?id='+str(int(x['id'])),'HN · Who is hiring?',x['created_at_i']
def arbeit():
    for x in get('https://www.arbeitnow.com/api/job-board-api')['data']:
        if x['url'].startswith('https://www.arbeitnow.com/'):
            yield x['company_name'],x['title'],x['location']+' '+plain(x['description']),x['url'],'Arbeitnow',x['created_at']
cache={}
def load(fn):
    if fn not in cache or time.time()-cache[fn][0]>3600:
        cache[fn]=(time.time(),list(fn()))
    return cache[fn][1]
def search(profile,seen,query='',junior=True):
    skills=[k.strip() for k in profile['skills'].split(',') if len(k.strip())>=2]
    if not skills:raise ValueError('Add skills to your resume profile first.')
    found={}
    errors=[]
    scanned=0
    with ThreadPoolExecutor(2) as pool:
        jobs={fn:pool.submit(load,fn) for fn in (hn,arbeit)}
        for fn,future in jobs.items():
            try:posts=future.result()
            except Exception as ex:
                errors.append(('Hacker News' if fn==hn else 'Arbeitnow')+' unavailable ('+str(getattr(ex,'code','connection or format error'))+')')
                continue
            scanned+=len(posts)
            for company,role,desc,url,source,stamp in posts:
                if time.time()-stamp>45*86400:continue
                text=role+' '+desc
                if query and not any(x.strip().lower() in text.lower() for x in query.split(',') if x.strip()):continue
                if junior and re.search(r'\b(senior|sr\.?|staff|principal|lead|director|head of)\b|\b(?:[3-9]|\d\d)\+? years',role or desc[:140],re.I):continue
                if re.search(r'no (?:direct )?emails|do not (?:email|contact)|only apply (?:online|via)|applications? (?:only )?via (?:the )?portal',text,re.I):continue
                matches=[k for k in skills if re.search(r'(?<!\w)'+re.escape(k)+r'(?!\w)',text,re.I)]
                if not matches:continue
                for m in re.finditer(r'[\w.+%-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,24}\b',desc,re.I|re.ASCII):
                    addr=m.group().lower()
                    context=desc[max(0,m.start()-145):m.end()+90]
                    if addr in seen or addr in found or re.search(r'privacy|legal|support|security|noreply|no-reply|accessibility|accommodation|example\.|datenschutz|press@|sales@|dpo@',addr+' '+context,re.I):continue
                    if not (re.match(r'(hr|careers?|hiring|jobs?|recruit\w*|talent|apply|bewerbung)[+._@-]',addr) or re.search(r'apply|résumé|resume|send (?:your|a)|email (?:me|us)|reach out|cv\b|contact me|bewerbung',context,re.I)):continue
                    found[addr]=dict(company=company,role=role,email=addr,description=desc[:2500],url=url,source=source,matches=matches,context=context,posted=time.strftime('%Y-%m-%d',time.gmtime(stamp)))
                    break
    return dict(results=sorted(found.values(),key=lambda x:len(x['matches']),reverse=True)[:50],errors=errors,scanned=scanned)

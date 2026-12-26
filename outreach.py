"""Local automation client. No Gmail credentials are read by this client."""
import sys, json, time, subprocess
from datetime import date
from pathlib import Path
from urllib import request, error

ROOT = Path(__file__).resolve().parent
URL = 'http://127.0.0.1:51473'
def api(path, data=None):
    req = request.Request(URL+'/'+path,json.dumps(data or {}).encode(),
                          {'Content-Type':'application/json','Origin':URL})
    try:
        with request.urlopen(req,timeout=60) as response:
            return json.load(response)
    except error.HTTPError as exc:
        raise SystemExit(json.load(exc).get('error','API error'))

def status():
    try:
        return api('state')
    except error.URLError:
        subprocess.Popen([sys.executable,'-B','app.py','--silent'],
                         cwd=ROOT,creationflags=subprocess.CREATE_NO_WINDOW,
                         stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(20):
            time.sleep(.5)
            try:
                return api('state')
            except error.URLError:
                pass
        raise SystemExit('JobPilot unavailable.')

def main():
    action = sys.argv[1] if len(sys.argv)>1 else 'status'
    state = status()
    if action=='status':
        print(json.dumps(dict(date=str(date.today()),today=state['today'],running=state['running'],
              limit=state['limit'],file=state['file'],notice=state['notice'],
              history=[[r['company'],r['email'],r['status']] for r in state['rows']])))
        return
    if action not in ('preview','send') or len(sys.argv)!=3:
        raise SystemExit('Usage: outreach.py status | preview batch.json | send batch.json')
    data=json.loads(Path(sys.argv[2]).read_text(encoding='utf-8-sig'))
    payload=dict(date=data['date'],applications=data['applications'])
    result=api('daily',dict(payload,preview=True))
    if action=='preview':
        print(result)
        return
    approve(payload,state)

def approve(payload,state):
    for item in payload['applications']:
        print('\n',item['company'],item['role'],item['email'],item['url'],item['match'],
              item['subject'],item['body'],sep='\n')
    phrase='SEND '+str(len(payload['applications']))
    print('From:',state['account'],' Attachment:',state['file'])
    if not sys.stdin.isatty() or input('Type '+phrase+' to approve these exact emails today: ').strip()!=phrase:
        raise SystemExit('Cancelled. No batch started.')
    ids=set(api('daily',dict(payload,send=True))['ids'])
    while True:
        state=api('state')
        rows=[r for r in state['rows'] if r['id'] in ids]
        if not state['running'] or all(r['status']=='Sent' for r in rows):
            print(json.dumps([[r['company'],r['status'],bool(r.get('message'))] for r in rows]))
            if len(rows)!=len(ids) or not all(r['status']=='Sent' and r.get('message') for r in rows):
                raise SystemExit('Incomplete batch. Check history before any retry.')
            return
        time.sleep(5)

if __name__=='__main__':
    main()

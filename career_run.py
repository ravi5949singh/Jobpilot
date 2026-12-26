"""Run a researched JobPilot batch. No web text is executed as a command."""
import argparse
from datetime import date
import json
from pathlib import Path
import re
import time
from urllib.parse import urlencode, urlsplit
import app
import daily
import follow
import outreach
import screening

ROOT = Path(__file__).resolve().parent
SOURCES = json.loads((ROOT / 'career-sources.json').read_text(encoding='utf-8'))
SKILLS = ('Java', 'JavaScript', 'React', 'SQL', 'HTML', 'CSS', 'Git', 'MySQL',
          'MongoDB', 'REST', 'JWT', 'DSA', 'Chart.js', 'Gemini')


def shortlist(items, state, seen_in_gmail):
    known = {daily.employer(r['company']) for r in state['rows']}
    used = {daily.mailbox(r['email']) for r in state['rows']}
    results = []
    for job in items:
        name = daily.employer(job['company'])
        email = job['email'].lower()
        url = urlsplit(job['url'])
        reason = ''
        if not daily.valid_address(email) or not name:
            reason = 'Invalid recipient'
        elif name in known or daily.mailbox(email) in used:
            reason = 'Prior contact'
        elif not all(job.get(k) is True for k in ('verified','emailInvited','indiaEligible',
                    'studentEligible','noFee','employerVerified','mailDomainChecked')):
            reason = 'Missing employer, fee, location or application evidence'
        elif job.get('sourceId') not in range(1,101) or url.scheme != 'https' or not url.hostname:
            reason = 'Source not confirmed'
        elif job.get('deadline') and date.fromisoformat(job['deadline']) < date.today():
            reason = 'Deadline passed'
        elif re.match(r'(support|abuse|privacy|accessibility|accommodation|sales|billing|security|no-?reply|legal)@',email):
            reason = 'Non-recruiting address'
        elif not re.search(r'engineer|develop|programmer|sde|software|frontend|backend|full.stack|web',job['role'],re.I):
            reason = 'Role mismatch'
        elif re.search(r'\b(senior|sr|lead|principal|manager|staff|director|architect)\b',job['role'],re.I):
            reason = 'Experience mismatch'
        elif len(set(job.get('matchedSkills',[])).intersection(SKILLS)) < 2:
            reason = 'Weak match'
        elif screening.check(job)['status'] not in ('Checked','Limited'):
            reason = 'Reddit review pending'
        elif seen_in_gmail(email):
            reason = 'Gmail history found'
        if reason:
            print('Held:', job['company'], reason)
            continue
        known.add(name)
        used.add(daily.mailbox(email))
        results.append(job)
    return results[:max(0, min(state['limit'],daily.LIMIT)-state['today'])]


def gmail_history():
    app.s = json.loads(app.protect(app.FILE.read_bytes(),True))
    if not daily.authorized(app.s) or not app.s.get('read'):
        raise SystemExit('Approved account, resume and Gmail history access required.')
    key = app.token(refresh_token=app.s['refresh'],grant_type='refresh_token')['access_token']
    def exists(address):
        q = 'in:anywhere {from:'+address+' to:'+address+'}'
        return bool(app.call(follow.ROOT+'messages?'+urlencode(dict(q=q,maxResults=1)),key=key).get('messages'))
    return exists


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--send',action='store_true')
    parser.add_argument('--sources',action='store_true')
    args=parser.parse_args()
    if args.sources:
        for s in SOURCES:
            print(s['id'],s['name'],s['site'])
        return
    today=str(date.today())
    path=ROOT/'tmp'/('careers-'+today+'.json')
    data=json.loads(path.read_text(encoding='utf-8-sig'))
    if data['date']!=today:
        raise SystemExit('Stale batch.')
    state=outreach.status()
    if state['running'] or state['notice'].startswith('Paused') or any(
            r['status']=='Check Gmail' for r in state['rows']):
        raise SystemExit('Active, paused or uncertain delivery. No new batch.')
    jobs=shortlist(data['applications'], state, gmail_history())
    if not jobs:
        print('No new eligible email applications within the remaining limit.')
        return
    payload=dict(date=today,applications=jobs)
    print(outreach.api('daily',dict(payload,preview=True)))
    if not args.send:
        return
    ids=set(outreach.api('daily',dict(payload,send=True))['ids'])
    while True:
        state=outreach.api('state')
        rows=[r for r in state['rows'] if r['id'] in ids]
        if not state['running'] or all(r['status'] in ('Sent','Bounced','Blocked','Review') for r in rows):
            print(json.dumps([[r['company'],r['status'],bool(r.get('message'))] for r in rows]))
            if len(rows)!=len(ids) or any(r['status']!='Sent' or not r.get('message') for r in rows):
                raise SystemExit('Inspect history. Never retry uncertain deliveries.')
            return
        time.sleep(5)

if __name__=='__main__':
    main()

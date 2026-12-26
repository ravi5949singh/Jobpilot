import os
"""Validate researched applications before JobPilot starts a scheduled batch."""
import base64, hashlib, re, secrets
from datetime import date
from urllib.parse import urlsplit

LIMIT = 50
# Bind recurring consent to the confirmed sender and exact approved PDF.
APPROVED = os.environ.get('JOBPILOT_APPROVED_SHA256', '')

def authorized(state):
    if not state.get('account') or not state.get('pdf'):
        return False
    content = state['account'].encode() + base64.b64decode(state['pdf'])
    return hashlib.sha256(content).hexdigest() == APPROVED

def employer(name):
    return re.sub('[^a-z0-9]', '', re.sub(r'\b(pvt|private|limited|ltd|llc|inc)\b', '', name.lower()))

def valid_address(email):
    local, _, domain = email.partition('@')
    return (len(local) <= 64 and len(email) <= 254
            and bool(re.fullmatch(r'[a-z0-9_+%-]+(?:\.[a-z0-9_+%-]+)*', local))
            and bool(re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}', domain)))

def mailbox(email):
    local, domain = email.lower().split('@')
    if domain in ('gmail.com','googlemail.com'):
        return local.split('+')[0].replace('.','')+'@gmail.com'
    return local+'@'+domain

def prepare(state, data, sent):
    if not authorized(state):
        raise ValueError('Account or approved resume changed. Review before scheduling.')
    if data.get('date') != date.today().isoformat():
        raise ValueError('Use current local date.')
    items = data.get('applications', [])
    if not isinstance(items,list) or not 0 < len(items) <= LIMIT-sent:
        raise ValueError('Empty batch or too many applications for today.')
    prior = state['rows']
    if any(x['status']=='Check Gmail' for x in prior):
        raise ValueError('Resolve uncertain deliveries first.')
    seen = {mailbox(x['email']) for x in prior} | {mailbox(state['account'])}
    companies = {employer(x['company']) for x in prior}
    batch = secrets.token_hex(12)
    result = []
    for n, item in enumerate(items,1):
        def field(k, size):
            v = item.get(k,'').strip()
            if not v or len(v)>size or re.search(r'[\x00-\x1f]',v):
                raise ValueError(f'Application {n}: invalid {k}')
            return v
        email = field('email',200).lower()
        company, role = field('company',120), field('role',160)
        source, subject = field('url',1500), field('subject',200)
        body = item.get('body','').strip()
        url = urlsplit(source)
        if (url.scheme!='https' or not url.hostname or '.' not in url.hostname or url.username
                or not valid_address(email)
                or re.match(r'(noreply|no-reply|abuse|privacy|security|postmaster)@',email)):
            raise ValueError(f'Application {n}: invalid source or address')
        if mailbox(email) in seen or not employer(company) or employer(company) in companies:
            raise ValueError(f'Application {n}: duplicate employer or recipient')
        if (item.get('verified') is not True or re.search(r'\b(senior|sr|lead|principal|manager|staff|director|architect)\b',role,re.I)
                or not re.search(r'engineer|develop|programmer|sde|software|web|frontend|backend|full.stack|react|java',role,re.I)
                or not 100 <= len(body) <= 2500 or state['profile']['name'] not in body):
            raise ValueError(f'Application {n}: review role, source and draft')
        seen.add(mailbox(email))
        companies.add(employer(company))
        result.append(dict(id=secrets.token_hex(8),batch=batch,status='Ready',email=email,
                           company=company,role=role,name='',url=source,subject=subject,body=body,
                           description=field('match',600)))
    return result

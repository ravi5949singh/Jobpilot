"""Approved Reddit installed-app flow. Only public posts and account identity."""
import base64
import os
import json
import re
import secrets
import time
from urllib.parse import urlencode
from urllib.request import Request, HTTPRedirectHandler, build_opener

USER = os.environ.get('JOBPILOT_REDDIT_USER', '').strip()
SCOPES = {'identity', 'read'}
API = 'https://oauth.reddit.com'
AUTH = 'https://www.reddit.com/api/v1/'
AGENT = f'windows:JobPilot:1.3 (by /u/{USER})'
pending = {}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(url, authorization, form=None):
    data = urlencode(form).encode() if form else None
    req = Request(url, data, {'Authorization': authorization, 'User-Agent': AGENT})
    with build_opener(NoRedirect()).open(req, timeout=8) as response:
        return json.loads(response.read(3_000_000))


def start(client, base):
    if not USER:
        raise ValueError("Set JOBPILOT_REDDIT_USER before starting JobPilot.")
    if not re.fullmatch(r'[A-Za-z0-9_-]{8,80}', client):
        raise ValueError('Enter the public client ID for an approved installed app.')
    pending.clear()
    pending.update(client=client, state=secrets.token_urlsafe(32),
                   redirect=base+'/reddit/callback', expires=time.monotonic()+600)
    return AUTH+'authorize?'+urlencode(dict(client_id=client, state=pending['state'],
        redirect_uri=pending['redirect'], duration='permanent', response_type='code',
        scope='identity read'))


def token(client, **form):
    auth = base64.b64encode((client+':').encode()).decode()
    result = request(AUTH+'access_token', 'Basic '+auth, form)
    if not result.get('access_token') or set(result.get('scope','').split()) != SCOPES:
        raise ValueError('Reddit did not grant the requested read access.')
    return result


def verify(access):
    profile = request(API+'/api/v1/me', 'Bearer '+access)
    if profile.get('name','').casefold() != USER.casefold():
        raise ValueError('Wrong Reddit account.')


def finish(query):
    if (not pending or time.monotonic() >= pending['expires']
            or not secrets.compare_digest(query.get('state',''), pending['state'])):
        raise ValueError('Invalid sign-in request.')
    session = pending.copy()
    pending.clear()
    if not query.get('code') or 'error' in query:
        raise ValueError('Reddit access not granted.')
    auth = token(session['client'], grant_type='authorization_code',
                 code=query['code'], redirect_uri=session['redirect'])
    verify(auth['access_token'])
    if not auth.get('refresh_token'):
        raise ValueError('Reddit did not grant ongoing access.')
    return dict(client=session['client'], refresh=auth['refresh_token'], user=USER)


def search(connection, company):
    if connection.get('user') != USER:
        raise ValueError('Check Reddit connection.')
    auth = token(connection['client'], grant_type='refresh_token', refresh_token=connection['refresh'])
    verify(auth['access_token'])
    params = urlencode(dict(q='"'+company+'"', sort='new', limit=50, raw_json=1, type='link'))
    return request(API+'/search?'+params, 'Bearer '+auth['access_token'])

import time,re
from urllib.parse import urlencode,quote
from email.message import EmailMessage
from email.utils import parseaddr
import base64
ROOT='https://gmail.googleapis.com/gmail/v1/users/me/'
def compose(r,name):
    greeting='Hi '+r['name']+',' if r['name'] else 'Hello '+r['company']+' hiring team,'
    return f"{greeting}\n\nI’m following up on my application for the {r['role']} position at {r['company']}. I’m still interested and would be happy to provide any additional information. Is there an update on the hiring timeline?\n\nThank you,\n{name}"
def inspect(r,key,call):
    def read(path,**kw):
        return call(ROOT+path+'?'+urlencode(kw,doseq=True),key=key)
    orig=read('messages/'+quote(r['message'],safe=''),format='metadata',metadataHeaders=['Message-ID','From','To','Subject'],fields='id,threadId,labelIds,internalDate,payload(headers)')
    h={item['name'].lower():item['value'] for item in orig['payload']['headers']}
    if ('SENT' not in orig['labelIds'] or set(orig['labelIds'])&{'TRASH','SPAM'} or
        parseaddr(h['to'])[1].lower()!=r['email'] or parseaddr(h['from'])[1].lower()!=r['sender'].lower() or
        not re.fullmatch(r'<[^<>\s]+>',h['message-id'])):raise ValueError('Original unavailable')
    tid=orig['threadId']
    thread=read('threads/'+quote(tid,safe=''),format='metadata',fields='messages(id,internalDate,labelIds)')
    if not any(x['id']==orig['id'] for x in thread['messages']):raise ValueError('Thread unavailable')
    if any(x['id']!=orig['id'] and int(x['internalDate'])>=int(orig['internalDate']) for x in thread['messages']):return None
    q='after:'+str(int(orig['internalDate'])//1000-1)+' {from:'+r['email']+' to:'+r['email']+'}'
    other=read('messages',q=q,includeSpamTrash='true',fields='messages(id),nextPageToken')
    ids={x['id'] for x in other.get('messages',[])}
    if orig['id'] not in ids:raise ValueError('Could not verify mailbox')
    if ids!={orig['id']} or other.get('nextPageToken'):return None
    msg=EmailMessage()
    msg['Subject']='Re: '+r['subject']
    msg['From']=r['sender']
    msg['To']=r['email']
    msg['In-Reply-To']=msg['References']=h['message-id']
    msg.set_content(r['followBody'])
    return dict(threadId=tid,raw=base64.urlsafe_b64encode(msg.as_bytes()).decode())

import unittest,sys
sys.path.insert(0,'.')
import app, daily
from unittest.mock import patch
from datetime import date

class DailyTest(unittest.TestCase):
    def test_batch(self):
        self.enterContext(patch.object(app.screening,'allowed',return_value=True))
        old=dict(id='manual',company='Other',email='other@example.org',status='Ready')
        items=[dict(company=f'Comp{i}',email=f'jobs{i}@example.org',role='Developer Intern',
                    url='https://example.org/jobs',verified=True,match='Java',subject='Application',
                    body='Example text '*10+'Example Name') for i in range(51)]
        data=dict(date=str(date.today()),applications=items,send=True)
        state=dict(rows=[old],profile={'name':'Example Name'},account='me@example.org')
        with patch.object(app,'s',state,create=True),patch.object(app,'save'),patch.object(app,'deliver',return_value='mock') as send,patch.object(app,'running',False),patch.object(daily,'authorized',return_value=True):
            for invalid in [items,[items[0]]*2,[dict(items[0],email=old['email'])],[dict(items[1],role='Senior Engineer')],[dict(items[0],verified=False)]]:
                with self.assertRaises(ValueError):
                    app.action('daily',dict(data,applications=invalid))
            data['applications']=items[:50]
            self.assertEqual(app.action('daily',dict(data,preview=True))['eligible'],50)
            self.assertEqual(len(state['rows']),1)
            app.action('daily',data)
            for i in range(51):app.tick()
            self.assertEqual(send.call_count,50)
            self.assertEqual(app.count(),50)
            self.assertEqual(old['status'],'Ready')
            self.assertFalse(app.running)
            with self.assertRaises(ValueError):
                app.action('daily',dict(data,applications=items[50:]))
    def test_unapproved(self):
        self.assertFalse(daily.authorized(dict(account='unknown',pdf='YWJj')))
if __name__=='__main__':unittest.main()

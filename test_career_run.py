import unittest
from unittest.mock import patch
import career_run as c


class CareerTests(unittest.TestCase):
    def setUp(self):
        self.job=dict(company='Test Inc', email='jobs@test.org', sourceId=1,
            role='Software Engineer Intern', url='https://test.org/careers',
            matchedSkills=['Java','React'],verified=True,emailInvited=True,
            indiaEligible=True,studentEligible=True,noFee=True,
            employerVerified=True,mailDomainChecked=True)
        self.state=dict(rows=[],limit=50,today=49)
        self.check=self.enterContext(patch.object(c.screening,'check',return_value={'status':'Limited'}))

    def test_catalog(self):
        self.assertEqual([s['id'] for s in c.SOURCES],list(range(1,101)))
        self.assertEqual(len({s['name'] for s in c.SOURCES}),100)

    def test_risk_and_fit(self):
        for change in [dict(emailInvited=False),dict(studentEligible=False),dict(noFee=False),
                       dict(email='support@test.org'),dict(deadline='2020-01-01'),
                       dict(matchedSkills=['React']),dict(role='Senior Developer')]:
            self.assertFalse(c.shortlist([dict(self.job,**change)],self.state,lambda _:False))
        self.check.return_value={'status':'Review'}
        self.assertFalse(c.shortlist([self.job],self.state,lambda _:False))

    def test_history_and_capacity(self):
        self.assertFalse(c.shortlist([self.job],self.state,lambda _:True))
        self.state['rows']=[dict(company='Test Pvt Ltd',email='hr@test.org')]
        self.assertFalse(c.shortlist([self.job],self.state,lambda _:False))
        self.state['rows']=[]
        other=dict(self.job,company='Another',email='hr@another.org')
        self.assertEqual(c.shortlist([self.job,other],self.state,lambda _:False),[self.job])
        self.state['today']=50
        self.assertFalse(c.shortlist([self.job],self.state,lambda _:False))

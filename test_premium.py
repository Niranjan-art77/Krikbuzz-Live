import unittest
from match import deliver
from ai import innings_highlights,innings_summary
from unittest.mock import patch
class Analytics(unittest.IsolatedAsyncioTestCase):
    async def test_grounded_highlights(self):
        s=deliver(None,'4')
        for e in ['6','Wd','Nb','1','W','0','2']:
            s=deliver(s,e)
        self.assertEqual((s['score'],s['legalBalls'],s['extras'],s['fours'],s['sixes']),(15,6,2,1,1))
        self.assertEqual(sum(v['runs'] for v in s['batting'].values())+s['extras'],s['score'])
        self.assertEqual(sum(v['balls'] for v in s['bowling'].values()),s['legalBalls'])
        self.assertEqual(sum(v['wickets'] for v in s['bowling'].values()),s['wickets'])
        self.assertEqual(s['overHistory'],[dict(over=1,runs=15,score=15,wickets=1)])
        lines=innings_highlights(s)
        self.assertEqual(len(lines),3)
        self.assertIn('15/1',lines[0])
        with patch('ai.select',return_value='5'):
            refined=await innings_summary(s)
        self.assertEqual(set(refined),set(lines))
    async def test_innings_reset(self):
        s=deliver(deliver(None,'6'),'W')
        for _ in range(9):s=deliver(s,'W')
        self.assertTrue(s['end'])
        n=deliver(s,'6')
        self.assertEqual(n['innings'],2)
        self.assertEqual(n['fours'],0)
        self.assertEqual(n['sixes'],1)
        self.assertEqual(n['overHistory'],[])
        self.assertEqual(list(n['batting']),['Head'])

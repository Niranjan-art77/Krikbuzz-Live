import unittest
from unittest.mock import patch
from aiohttp import web
from aiohttp.test_utils import TestServer
from match import deliver
import ai

class ModelBoundary(unittest.IsolatedAsyncioTestCase):
    async def test_mock_provider(self):
        responses=iter(['top scorer','999 invented runs','b','block','allow'])
        async def complete(req):
            data=await req.json()
            self.assertIn('messages',data)
            self.assertEqual(data['max_completion_tokens'],256)
            return web.json_response({'choices':[{'message':{'content':next(responses)}}]})
        mock=web.Application()
        mock.router.add_post('/chat',complete)
        async with TestServer(mock) as server:
            with patch.object(ai,'key','test'),patch.dict('os.environ',LLM_URL=str(server.make_url('/chat'))):
                s=deliver(None,'4')
                self.assertIn('Gill leads with 4',await ai.answer('Highest batter?',s))
                self.assertIn("can't",await ai.answer('Something unrelated?',s))
                self.assertIn('Four runs',await ai.commentary(s))
                self.assertTrue(await ai.blocked('test message'))
                self.assertFalse(await ai.blocked('Good shot'))

class GroundedQuestions(unittest.IsolatedAsyncioTestCase):
    async def test_extended_questions(self):
        s=deliver(None,'4')
        for e in ['6','Wd','Nb','1','W','0','2']:s=deliver(s,e)
        cases={
            'How many runs has Gill scored?':'Gill has scored 11 runs',
            'What is the run rate?':'15.00',
            'How many balls left?':'114 legal balls',
            'How many extras?':'2 extra',
            'What happened in over 1?':'15 runs',
            'Who won?':'not finished',
            'Weather tomorrow?':"can't",
            'What is Kohli career score?':"can't",
        }
        with patch.object(ai,'key',None):
            for question,expected in cases.items():
                with self.subTest(question=question):
                    self.assertIn(expected,await ai.answer(question,s))

class ProviderBudget(unittest.IsolatedAsyncioTestCase):
    async def test_429_backoff(self):
        from collections import deque
        calls=[]
        async def limited(req):
            calls.append(1)
            return web.Response(status=429,headers={'Retry-After':'120'})
        mock=web.Application()
        mock.router.add_post('/chat',limited)
        async with TestServer(mock) as server:
            with patch.object(ai,'key','test'),patch.object(ai,'_calls',deque()),patch.object(ai,'_background_calls',deque()),patch.object(ai,'_retry_after',0),patch.dict('os.environ',LLM_URL=str(server.make_url('/chat'))):
                self.assertEqual(await ai.select('test','data',['a','b'],'a'),'a')
                self.assertGreater(ai._retry_after,ai.time.monotonic()+110)
                self.assertEqual(await ai.select('test','data',['a','b'],'a'),'a')
                self.assertEqual(len(calls),1)

    def test_reserves_fan_budget(self):
        from collections import deque
        with patch.object(ai,'_calls',deque()),patch.object(ai,'_background_calls',deque()),patch.object(ai,'_retry_after',0):
            self.assertTrue(ai.permit(True))
            self.assertFalse(ai.permit(True))
            self.assertTrue(all(ai.permit(False) for _ in range(7)))
            self.assertFalse(ai.permit(False))

class CommentaryCache(unittest.IsolatedAsyncioTestCase):
    async def test_cache_uses_new_ball_facts(self):
        from collections import OrderedDict
        s=deliver(None,'4')
        with patch.object(ai,'_commentary_cache',OrderedDict()),patch.object(ai,'_full_mode',False),patch.object(ai,'select',return_value='c') as provider:
            text,source=await ai.commentary_result(s)
            self.assertEqual(source,'llm')
            self.assertIn('4/0',text)
            later=deliver(s,'4')
            text,source=ai.cached_commentary(later)
            self.assertEqual(source,'llm_cached')
            self.assertIn('8/0',text)
            self.assertEqual(provider.call_count,1)

    async def test_full_mode_attempts_every_ball(self):
        from collections import OrderedDict
        s=deliver(None,'4')
        with patch.object(ai,'_full_mode',True),patch.object(ai,'_commentary_cache',OrderedDict()),patch.object(ai,'select',return_value='b') as provider:
            for _ in range(3):
                line,source=await ai.commentary_result(s)
                self.assertEqual(source,'llm')
                self.assertIn('Four runs',line)
                s=deliver(s,'4')
            self.assertEqual(provider.call_count,3)
            self.assertFalse(ai._commentary_cache)

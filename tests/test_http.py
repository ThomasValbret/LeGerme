import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import HTTPError

class HTTPGameTest(unittest.TestCase):
    def test_http_full_mission_and_resume(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'partie.sqlite'
            opener=build_opener(ProxyHandler({}))
            def start():
                p=subprocess.Popen([sys.executable,'-S','-m','germe','--port','0','--save',str(path),'--no-browser'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                self.addCleanup(stop,p)
                url=p.stdout.readline().strip()
                self.assertTrue(url.startswith('http://127.0.0.1:'))
                return p,url
            def stop(p):
                if p.poll() is None:p.terminate();p.wait(timeout=5)
                p.stdout.close();p.stderr.close()
            def get(endpoint):
                with opener.open(url+endpoint,timeout=5) as r:return r.read()
            def post(revision,kind,args=None,authorized=True,expected=200):
                body=json.dumps(dict(revision=revision,kind=kind,args=args or {})).encode()
                req=Request(url+'/act',data=body,headers={'Content-Type':'application/json','X-Game-Token':token if authorized else 'invalid'})
                try:
                    with opener.open(req,timeout=5) as r:status=r.status;result=json.load(r)
                except HTTPError as e:status=e.code;result=json.load(e);e.close()
                self.assertEqual(status,expected,result);return result
            p,url=start();token=re.search(r"const token='([^']+)'",get('/').decode())[1]
            s=json.loads(get('/state'));self.assertEqual(s['revision'],0)
            post(0,'supply',authorized=False,expected=403)
            s=post(0,'supply');post(0,'supply',expected=409)
            self.assertEqual(s,json.loads(get('/state')))
            s=post(s['revision'],'launch')
            while s['phase']=='remote':s=post(s['revision'],'wait')
            for k in ['1,0,0','1,0,1']:s=post(s['revision'],'inspect',{'cell':k})
            s=post(s['revision'],'deliver');self.assertEqual(s['phase'],'end')
            r=json.loads(get('/receipt'));self.assertIn('démontrés',r['outcome'])
            stop(p);p,url=start();self.assertEqual(s,json.loads(get('/state')));self.assertEqual(r,json.loads(get('/receipt')))

"""Serveur de jeu local, sans dépendance externe ; une seule autorité SQLite."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import sqlite3
import webbrowser
from .game import new_game, view, command, digest, canonical, Refusal, invariants

class Store:
    def __init__(self,path,seed):
        self.db=sqlite3.connect(path)
        self.db.execute('CREATE TABLE IF NOT EXISTS game (id INTEGER PRIMARY KEY CHECK(id=1), state TEXT NOT NULL, sha TEXT NOT NULL)')
        if self.db.execute('SELECT 1 FROM game WHERE id=1').fetchone() is None:
            s=new_game(seed)
            with self.db: self.db.execute('INSERT INTO game VALUES(1,?,?)',(canonical(s),digest(s)))
        self.read()
    def read(self):
        raw,sha=self.db.execute('SELECT state,sha FROM game WHERE id=1').fetchone(); s=json.loads(raw)
        if digest(s)!=sha or s.get('schema')!=1: raise ValueError('Sauvegarde altérée ou version incompatible.')
        invariants(s); return s
    def apply(self,revision,kind,args):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            s=self.read()
            if type(revision) is not int or revision!=s['revision']: raise Refusal('Révision périmée : relire l’état avant de répéter.')
            s=command(s,kind,args)
            self.db.execute('UPDATE game SET state=?,sha=? WHERE id=1',(canonical(s),digest(s)))
            self.db.commit(); return view(s)
        except BaseException:
            self.db.rollback(); raise
    def close(self): self.db.close()

PAGE=Path(__file__).with_name('play.html')
class Handler(BaseHTTPRequestHandler):
    def send(self,data,status=200,content_type='application/json; charset=utf-8'):
        raw=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status); self.send_header('Content-Type',content_type); self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(raw)
    def local(self):
        if self.headers.get('Host') not in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'}:
            self.send({'error':'Adresse locale inconnue.'},421); return False
        return True
    def do_GET(self):
        if not self.local(): return
        if self.path=='/': self.send(PAGE.read_text(encoding='utf-8').replace('__TOKEN__',self.server.token).encode(),content_type='text/html; charset=utf-8')
        elif self.path=='/state': self.send(view(self.server.store.read()))
        elif self.path=='/receipt':
            s=self.server.store.read()
            if s['phase']!='end': self.send({'error':'Chronique complète disponible en fin de mission.'},409); return
            self.send(dict(seed=s['seed'],outcome=s['outcome'],cycles=s['cycle'],state_sha256=digest(s),events=s['events'],ledger=s['ledger'],scope='GAME_CONVENTIONS_NOT_EMPIRICAL'))
        else: self.send({'error':'Page inconnue.'},404)
    def do_POST(self):
        if not self.local(): return
        if self.path!='/act': self.send({'error':'Page inconnue.'},404); return
        if self.headers.get('X-Game-Token')!=self.server.token: self.send({'error':'Session inconnue.'},403); return
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=8192: raise ValueError()
            data=json.loads(self.rfile.read(size))
            if not isinstance(data,dict) or set(data)!={'revision','kind','args'}: raise ValueError()
        except (ValueError,UnicodeError): self.send({'error':'Commande mal formée.'},400); return
        try: self.send(self.server.store.apply(data['revision'],data['kind'],data['args']))
        except Refusal as e: self.send({'error':str(e)},409)
        except (sqlite3.Error,OSError): self.send({'error':'Écriture interrompue ; relire la partie.'},503)
    def log_message(self,*args): pass

def main():
    p=argparse.ArgumentParser(description='Le Germe — premier playtest autonome')
    p.add_argument('--seed',default='germe-2155'); p.add_argument('--save',default='germe-partie.sqlite'); p.add_argument('--port',type=int,default=8766); p.add_argument('--no-browser',action='store_true')
    a=p.parse_args(); store=Store(a.save,a.seed)
    try:
        with HTTPServer(('127.0.0.1',a.port),Handler) as server:
            server.store=store; server.token=secrets.token_urlsafe(24)
            url=f'http://127.0.0.1:{server.server_port}'; print(url,flush=True)
            if not a.no_browser: webbrowser.open(url)
            server.serve_forever()
    except KeyboardInterrupt: pass
    finally: store.close()

if __name__=='__main__': main()

"""Optional DOM-only playtest with a real Store and an offline HTTP fixture."""
import json,tempfile,os
from pathlib import Path
from playwright.sync_api import sync_playwright
from germe.__main__ import Store,PAGE
from germe.game import view,Refusal
out=Path(os.environ.get('GERME_CAPTURE_DIR','captures'));out.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory() as t:
 store=Store(t+'/game.sqlite','germe-2155')
 def fixture(url,body):
  if url=='/state': return dict(status=200,body=view(store.read()))
  if url=='/act':
   d=json.loads(body)
   try:return dict(status=200,body=store.apply(d['revision'],d['kind'],d['args']))
   except Refusal as e:return dict(status=409,body={'error':str(e)})
  return dict(status=404,body={'error':'fixture offline'})
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM', '/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-gpu'])
  page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e: errors.append(str(e)));page.expose_function('fixture_request',fixture)
  shim="<script>window.fetch=async (url,opts={})=>{const r=await window.fixture_request(url,opts.body||null);return {ok:r.status===200,status:r.status,json:async()=>r.body};};</script>"
  page.set_content(PAGE.read_text().replace('</head>',shim+'</head>').replace('__TOKEN__','offline-fixture'),wait_until='domcontentloaded');page.get_by_role('button',name='Expédier le germe',exact=True).wait_for(timeout=10000)
  page.screenshot(path=str(out/'design.png'),full_page=True)
  page.get_by_role('button',name='Embarquer des kits',exact=True).click();page.wait_for_function("document.querySelector('#clock').textContent.includes('r1')")
  page.get_by_role('button',name='Expédier le germe',exact=True).click();page.wait_for_function("document.querySelector('#clock').textContent.includes('r2')")
  for cycle in range(1,10):
   page.get_by_role('button',name='Avancer de 5 jours',exact=True).click();page.wait_for_function(f"document.querySelector('#clock').textContent.includes('Cycle {cycle} ·')")
   if cycle==4:page.screenshot(path=str(out/'remote.png'),full_page=True)
  page.locator('.tile[data-cell="1,0,0"]').click();page.get_by_role('button',name='Inspecter',exact=True).click();page.wait_for_function("document.querySelector('#clock').textContent.includes('Cycle 10 ·')")
  page.get_by_role('button',name='+ étage',exact=True).click();page.locator('.tile[data-cell="1,0,1"]').click();page.get_by_role('button',name='Inspecter',exact=True).click();page.wait_for_function("document.querySelector('#clock').textContent.includes('Cycle 11 ·')")
  page.screenshot(path=str(out/'crew.png'),full_page=True)
  page.get_by_role('button',name='Présenter le contrat complet',exact=True).click();page.get_by_text('Laboratoire livré — contrat et fonctionnement démontrés.',exact=True).first.wait_for(timeout=10000)
  page.screenshot(path=str(out/'end.png'),full_page=True)
  assert not errors,errors;print('PASS: offline DOM with real Store: supply, launch, nine waits, both inspections, delivery, no JS exception');browser.close()
 store.close()

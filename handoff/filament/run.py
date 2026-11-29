from playwright.sync_api import sync_playwright
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from threading import Thread
import time
s=ThreadingHTTPServer(('127.0.0.1',0),SimpleHTTPRequestHandler);Thread(target=s.serve_forever,daemon=True).start()
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--use-angle=swiftshader','--enable-unsafe-swiftshader'])
 for w in [1920,3840]:
  page=b.new_page(viewport={'width':w,'height':w*9//16});page.on('pageerror',lambda e:print(e,flush=True))
  t=time.monotonic();page.goto(f'http://127.0.0.1:{s.server_port}/?{w}');page.wait_for_function('window.ok||window.problem',timeout=90000)
  assert not page.evaluate('window.problem'),page.evaluate('window.problem')
  open(f'f{w}.png','wb').write(__import__('base64').b64decode(page.evaluate('window.png').split(',')[1]));print(w,round(time.monotonic()-t,2),flush=True);page.close()

from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(channel='chrome')
 a=b.new_page(viewport={'width':390,'height':844})
 a.route('**/*', lambda r:r.continue_() if r.request.url.startswith('http://127.0.0.1:4173/') else r.abort())
 a.on('response',lambda r:print(r.status,r.url) if r.status>=400 else None)
 a.goto('http://127.0.0.1:4173/')
 a.wait_for_timeout(1300)
 print(a.locator('h1').first.inner_text(),a.evaluate('[document.body.scrollWidth,document.getAnimations().length,Array.from(document.fonts).filter(f=>f.status==="loaded").map(f=>f.family)]'))
 for i in range(10):
  a.mouse.wheel(0,760)
  a.wait_for_timeout(150)

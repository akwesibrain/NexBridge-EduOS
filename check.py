from playwright.sync_api import sync_playwright
with sync_playwright() as p:
 b=p.chromium.launch(channel='chrome')
 a=b.new_page()
 a.on('pageerror',lambda e:print(str(e)[:150]))
 a.on('requestfailed',lambda r: print(r.url[:100],r.failure))
 a.on('response',lambda r:print(r.status,r.url[:100]) if r.status>=400 else None)
 for path in ['', 'features','pricing','contact','how-it-works','privacy-policy','terms-of-service']:
  a.goto('http://127.0.0.1:4173/'+path,wait_until='domcontentloaded')
  a.wait_for_timeout(850)
  print(a.url,a.locator('body').inner_text()[:90],a.evaluate('document.getAnimations().length'))
  if not path:a.screenshot(path='preview.png')

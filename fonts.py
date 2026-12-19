import re,pathlib,subprocess,concurrent.futures
d=pathlib.Path('site/fonts')
d.mkdir(exist_ok=True)
url=re.search('https://fonts.googleapis.com/css2[^"]+',open('home.html',encoding='utf8').read())[0]
def fetch(url):
 return subprocess.check_output(['curl.exe','-fsSL','--retry','3','--retry-all-errors','-A','Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',url])
css=fetch(url).decode()
def save(pair):
 i,u=pair
 name=str(i)+'.'+u.split('.')[-1]
 if not (d/name).exists(): (d/name).write_bytes(fetch(u))
 return u,name
with concurrent.futures.ThreadPoolExecutor(10) as pool:
 for u,n in pool.map(save,enumerate(sorted(set(re.findall(r'https://[^)]+',css))))):css=css.replace(u,n)
(d/'fonts.css').write_text(css)
for f in d.parent.glob('*.html'):
 s=f.read_text('utf8').replace(url,'/fonts/fonts.css')
 f.write_text(re.sub('<link[^>]+href="https://fonts[.][^"]+"[^>]*>','',s),'utf8')
print(len(list(d.iterdir())))


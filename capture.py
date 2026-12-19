import re, concurrent.futures as cf,urllib.request as u, pathlib, subprocess
root=pathlib.Path('site')
def get(path):
 f=root/(path+'.html' if '.' not in path else path)
 if f.exists():return
 f.parent.mkdir(parents=True,exist_ok=True)
 try:
  b=subprocess.check_output(['curl.exe','-fsSL','--max-time','35','https://smartscholix.com/'+path])
  if f.suffix!='.html' and b[:20].lower().startswith(b'<!doctype'):raise ValueError('HTML')
  f.write_bytes(b)
 except Exception as e:print(path,e,flush=True)
(root/'index.html').write_bytes(pathlib.Path('home.html').read_bytes())
with cf.ThreadPoolExecutor(10) as pool:
 list(pool.map(get,'features how-it-works pricing contact privacy-policy terms-of-service'.split()))
 seen=set()
 while True:
  todo=set()
  for f in root.rglob('*'):
   if f in seen or f.suffix not in ['.js','.html','.css']:continue
   s=f.read_text('utf8');seen.add(f);s=s.replace('import(', 'dynamic(').replace('dynamic('+chr(34)+'./','dynamic('+chr(34)+'lazy/')
   todo.update(re.findall(r'/(assets/[\w.-]+|images/[\w./-]+|favicon[\w./-]*|cdn-cgi/scripts/[\w./-]+)',s))
   todo.update('assets/'+x for x in re.findall(r'["\']\./([\w.-]+\.(?:js|css|svg|png|webp))',s))
  if not todo:break
  print(len(todo),flush=True)
  list(pool.map(get,sorted(todo)))


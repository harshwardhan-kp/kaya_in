import sys, json, urllib.request; sys.path.insert(0,'/tmp/mv')
from cdp import Chrome
c = Chrome(1600,2600,2)
c.goto('http://127.0.0.1:8765/?anim=off', 3)
FIND = """(function(){const q=(t)=>{const h=[...document.querySelectorAll('.card h3')].find(x=>x.textContent.toLowerCase().startsWith(t));return h?h.closest('.card'):null};
const m={pipe:document.querySelector('.pipe'),hero:document.querySelector('.hero'),header:document.querySelector('header'),matrix:q('scope matrix'),gate:q('human gate'),log:q('action log'),risks:q('risks the award'),late:q('other open'),backup:q('backup')};
const o={};for(const k in m){const e=m[k];if(e){const b=e.getBoundingClientRect();o[k]=[b.x+scrollX,b.y+scrollY,b.width,b.height]}}return JSON.stringify(o)})()"""
r = json.loads(c.js(FIND)); print(r)
def grab(name):
    c.shot(f'/tmp/mv/shots/{name}.png', clip=r[name])
for k in r: grab(k)
c.shot('/tmp/mv/shots/full.png', clip=[0,0,1600,1400])
# approve
req = urllib.request.Request('http://127.0.0.1:8765/api/gate/alpha', data=json.dumps({'decision':'approve'}).encode(), method='POST', headers={'Content-Type':'application/json'})
print(urllib.request.urlopen(req).read()[:200])
c.goto('http://127.0.0.1:8765/?anim=off', 3)
r2 = json.loads(c.js(FIND)); print(r2)
for k in ('gate','log','hero'):
    c.shot(f'/tmp/mv/shots/{k}_approved.png', clip=r2[k])
c.close()
json.dump(r, open('/tmp/mv/shots/rects.json','w'))

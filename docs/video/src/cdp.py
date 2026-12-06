import json, base64, subprocess, time, urllib.request, websocket
class Chrome:
    def __init__(self, w=1600, h=1000, scale=1, port=9222):
        self.p = subprocess.Popen(['google-chrome','--headless=new','--no-sandbox','--disable-gpu','--hide-scrollbars',
            f'--remote-debugging-port={port}','--user-data-dir=/tmp/mv/prof%d'%port,'--allow-file-access-from-files','about:blank'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                tabs = json.load(urllib.request.urlopen(f'http://127.0.0.1:{port}/json')); 
                t=[x for x in tabs if x['type']=='page'][0]; break
            except Exception: time.sleep(0.25)
        self.ws = websocket.create_connection(t['webSocketDebuggerUrl'], max_size=None)
        self.i = 0
        self.call('Page.enable')
        self.size(w,h,scale)
    def call(self, m, **p):
        self.i += 1; self.ws.send(json.dumps({'id':self.i,'method':m,'params':p}))
        while True:
            r = json.loads(self.ws.recv())
            if r.get('id') == self.i:
                if 'error' in r: raise RuntimeError(r['error'])
                return r['result']
    def size(self,w,h,scale=1):
        self.call('Emulation.setDeviceMetricsOverride', width=w, height=h, deviceScaleFactor=scale, mobile=False)
    def goto(self,url,wait=1.5):
        self.call('Page.navigate', url=url); time.sleep(wait)
    def js(self, e):
        r = self.call('Runtime.evaluate', expression=e, returnByValue=True, awaitPromise=True)
        return r.get('result',{}).get('value')
    def shot(self, path, clip=None, fmt='png', q=90):
        p = dict(format=fmt)
        if fmt=='jpeg': p['quality']=q
        if clip: p['clip']=dict(x=clip[0],y=clip[1],width=clip[2],height=clip[3],scale=1)
        d = self.call('Page.captureScreenshot', **p)['data']
        open(path,'wb').write(base64.b64decode(d))
    def close(self):
        self.p.terminate()

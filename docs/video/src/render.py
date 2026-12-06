import sys, subprocess; sys.path.insert(0,'/tmp/mv')
from cdp import Chrome
FPS=30; DUR=130.8
out=sys.argv[1]
c=Chrome(1600,900,1,port=9333); c.goto('file:///tmp/mv/video.html',2)
ff=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','image2pipe','-framerate',str(FPS),'-c:v','mjpeg','-i','-','-c:v','libx264','-preset','fast','-crf','17','-pix_fmt','yuv420p','-r',str(FPS),out],stdin=subprocess.PIPE)
import base64
n=int(DUR*FPS)
for i in range(n):
    t=i/FPS
    c.js(f"render({t})")
    d=c.call('Page.captureScreenshot',format='jpeg',quality=93)['data']
    ff.stdin.write(base64.b64decode(d))
    if i%300==0: print(i,n,flush=True)
ff.stdin.close(); ff.wait(); c.close(); print('done',flush=True)

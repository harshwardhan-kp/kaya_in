import numpy as np, wave
import json
WP=json.load(open('/tmp/mv/warp.json'))
WO=[a for a,b in WP]; WN=[b for a,b in WP]
def W(t): return float(np.interp(t,WO,WN)) if t<=WO[-1] else t-WO[-1]+WN[-1]
SR=44100; DUR=131.6
N=int(SR*DUR)
rng=np.random.default_rng(7)
T=[0,7.4,18.0,36.5,61.0,79.0,93.5,103.0,112.5,127.4]
bed=np.zeros(N); sfx=np.zeros(N)
def tt(d): return np.arange(int(d*SR))/SR
def add(buf,t0,x,g=1.0):
    i=int(W(t0)*SR); j=min(N,i+len(x))
    if i<N: buf[i:j]+=x[:j-i]*g
def env(d,a=0.005,r=None):
    t=tt(d); r=r or d*0.8
    e=np.minimum(1,t/a)*np.exp(-t/(r/4)); return e
def lp(x,k):
    k=int(k); 
    if k<2: return x
    return np.convolve(x,np.ones(k)/k,mode='same')
def tone(f,d,g=1,a=0.005,r=None,harm=(1,)):
    t=tt(d); x=sum(h_g*np.sin(2*np.pi*f*h*t) for h,h_g in zip(range(1,len(harm)+1),harm))
    return x*env(d,a,r)*g
def whoosh(d=0.9,f0=300,f1=5000):
    t=tt(d); n=rng.standard_normal(len(t))
    # swept bandpass via modulated filter approximation: mix of lp at different cutoffs
    out=np.zeros(len(t)); 
    cut=np.exp(np.linspace(np.log(f0),np.log(f1),len(t)))
    # simple one-pole sweep
    y=0; 
    a=np.clip(2*np.pi*cut/SR,0,0.95); 
    hp=0; lpv=0; res=np.zeros(len(t))
    for i in range(len(t)):
        lpv+=a[i]*(n[i]-lpv); res[i]=lpv
    res=res-lp(res,SR/ (f0*0.9))
    e=np.sin(np.pi*np.clip(t/d,0,1))**2
    return res*e*2.2
def thump(f=55,d=0.6,g=1):
    t=tt(d); fr=f*(1+2.5*np.exp(-t*18)); ph=2*np.pi*np.cumsum(fr)/SR
    return np.sin(ph)*np.exp(-t*7)*g
def tick(f=1800,g=0.4,d=0.04):
    t=tt(d); return np.sin(2*np.pi*f*t)*np.exp(-t*120)*g
def pop(f=520,g=0.5,d=0.18):
    t=tt(d); fr=f*(1+0.8*np.exp(-t*30)); ph=2*np.pi*np.cumsum(fr)/SR
    return np.sin(ph)*np.exp(-t*24)*g
def chime(freqs,d=1.8,g=0.5,spread=0.04):
    out=np.zeros(int(d*SR))
    for k,f in enumerate(freqs):
        x=tone(f,d-k*spread,1,0.004,d,(1,0.35,0.15)); out[k*int(spread*SR):k*int(spread*SR)+len(x)]+=x
    return out*g
def noise_burst(d=0.5,g=0.5,hi=True):
    n=rng.standard_normal(int(d*SR)); n=n-lp(n,30) if hi else lp(n,12)
    return n*np.exp(-tt(d)*9)*g
# ---- bed: slow pad ----
chords=[[110,164.8,220,261.6],[110,164.8,220,261.6],[87.3,130.8,174.6,220],[98,146.8,196,246.9],[110,164.8,220,261.6],[87.3,130.8,174.6,220],[82.4,123.5,164.8,207.7],[110,164.8,220,329.6],[98,146.8,196,293.7],[110,164.8,220,261.6]]
t=tt(DUR)
for si in range(9):
    a,b=W(T[si]),W(T[si+1])
    for k,f in enumerate(chords[si]):
        i,j=int(a*SR),min(N,int((b+0.8)*SR)); tl=t[:j-i]
        ev=np.minimum(1,tl/2.0)*np.minimum(1,(b+0.8-a-tl)/1.5)
        w=np.sin(2*np.pi*f*tl+0.7*np.sin(2*np.pi*0.2*tl+k))+0.4*np.sin(2*np.pi*f*2.003*tl)+0.2*np.sin(2*np.pi*f*0.5*tl)
        bed[i:j]+=w*ev*(0.045 if k else 0.06)
# rhythmic soft pulse in busy scenes
for b in np.arange(18.0,36.5,0.62*2): add(bed,b,tone(55,0.5,0.12,0.01,0.5))
for b in np.arange(103.0,107.5,0.5): add(bed,b,tone(46,0.45,0.10+0.02*(b-103),0.01,0.45))
# ---- sfx cues ----
for b in T[1:9]: add(sfx,b-0.45,whoosh(1.0,250,6000),0.55); add(sfx,b,thump(60,0.5,0.35))
add(sfx,0.15,whoosh(1.2,150,3500),0.35); add(sfx,0.9,thump(48,1.2,0.7)); add(sfx,1.0,chime([220,330,440],2.5,0.18))
for a,g in [(7.85,.55),(9.02,.5),(10.88,.9)]: add(sfx,a,thump(65,0.5,g)); add(sfx,a,noise_burst(0.2,g*.4))
for a in [12.9,13.4,13.9]: 
    for k in range(10): add(sfx,a+k*0.07,tick(1500+k*130,0.22))
for a in [15.2,15.75,16.3]: add(sfx,a,pop(480,0.6))
add(sfx,16.9,chime([523,659],1.2,0.25))
for t_ in np.arange(18.5,21.4,0.065): add(sfx,t_,tick(2200+rng.integers(0,500),0.18))
for a in [23.0,25.5,26.5]: add(sfx,a,pop(620,0.55))
for i in range(7): add(sfx,28.7+i*0.33,pop(380+i*35,0.5))
add(sfx,28.3,whoosh(0.8,200,2500),0.4)
for i in range(8):
    add(sfx,31.3+i*0.62+0.2,whoosh(0.45,500,3500),0.45); add(sfx,31.3+i*0.62+0.55,pop(700+i*30,0.35,0.12))
for a in [33.0]: add(sfx,a,pop(900,0.5))
add(sfx,36.1,thump(50,1.0,.5))
add(sfx,36.99,chime([330,440,660],1.6,.22))
add(sfx,38.9,pop(560,.5))
for k in range(18): add(sfx,42.9+k*0.07,tick(1400+k*60,0.2))
add(sfx,41.0,pop(700,.5)); add(sfx,38.9,pop(500,.4))
for a in [44.95,46.25,47.35]: add(sfx,a,pop(420,.6)); add(sfx,a+0.05,tick(2600,.4))
for k in range(24): add(sfx,48.4+k*0.075,tick(1300+k*45,0.2))
add(sfx,50.2,chime([392,523,659],1.4,.3))
for a in [51.2,51.45,51.7]: add(sfx,a,pop(450,.45))
add(sfx,54.0,thump(48,0.9,.9)); add(sfx,54.0,noise_burst(0.35,.5))
for a in [54.1,57.0,59.0]: add(sfx,a,pop(300,.55)); add(sfx,a+0.02,tick(900,.4))
for a in [63.5,64.3]: add(sfx,a,pop(720,.5))
for t_ in np.arange(65.2,66.4,0.06): add(sfx,t_,tick(2000+rng.integers(0,600),0.16))
add(sfx,68.6,thump(55,0.7,.9)); add(sfx,68.6,noise_burst(0.25,.5))
add(sfx,69.6,pop(540,.5)); add(sfx,71.3,pop(400,.5))
for k in range(20): add(sfx,74.4+k*0.08,tick(1000+k*90,0.2))
add(sfx,76.0,chime([330,440],1.2,.25))
for a in [76.3,76.9,77.5]: add(sfx,a,pop(500,.4))
for a in [80.8,81.4,83.6,85.6]: add(sfx,a,pop(600,.5))
add(sfx,84.2,whoosh(2.0,300,2500),0.35)
add(sfx,87.4,whoosh(1.0,200,2200),0.5); add(sfx,88.2,thump(52,0.8,.7))
for k in range(26): add(sfx,90.7+k*0.08,tick(900+k*70,0.2))
add(sfx,92.8,thump(48,1.0,.8))
for t_ in np.arange(94.5,102.4,0.26): add(sfx,t_,tick(2400+rng.integers(0,500),0.1))
for i in range(7): add(sfx,93.9+i*0.12,pop(480+i*20,.25))
add(sfx,97.2,thump(40,1.4,1.1)); add(sfx,97.2,noise_burst(0.9,.9)); add(sfx,97.2,whoosh(0.7,3000,300),0.5)
add(sfx,98.1,chime([262,392,523],1.6,.35))
for a in [98.6,99.0,99.4,99.8]: add(sfx,a,pop(560,.4))
add(sfx,103.14,thump(40,1.8,1.0)); add(sfx,103.1,whoosh(1.4,150,1800),0.5)
add(sfx,106.0,whoosh(1.3,300,2800),0.25)
add(sfx,107.5,tick(1100,0.9,0.06)); add(sfx,107.5,pop(300,.7)); add(sfx,107.55,tick(2200,.5))
add(sfx,108.07,chime([392,523,659,784],2.8,.45,0.06))
add(sfx,108.5,pop(660,.5)); add(sfx,110.5,pop(480,.4))
for k in range(20): add(sfx,112.97+k*0.07,tick(1200+k*50,0.2))
add(sfx,115.72,pop(560,.6)); add(sfx,116.8,pop(560,.6))
for k in range(8): add(sfx,116.8+k*0.07,tick(1800-k*100,0.2))
add(sfx,118.7,whoosh(0.8,300,3000),0.35)
add(sfx,119.8,pop(560,.5)); add(sfx,121.2,pop(660,.5))
add(sfx,122.7,whoosh(1.0,150,3500),0.4)
add(sfx,123.0,chime([220,330,440,660],4.2,.35,0.08)); add(sfx,123.0,thump(46,1.8,.6))
def norm(x,peak): m=np.max(np.abs(x))+1e-9; return x/m*peak
bed=norm(bed,0.5); sfx=np.clip(sfx,-1.5,1.5); sfx=norm(sfx,0.8)
mix=np.stack([bed,bed],1); sf=np.stack([sfx,sfx],1)
for name,arr in (('bed',mix),('sfx',sf)):
    with wave.open(f'/tmp/mv/{name}.wav','wb') as w:
        w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes((np.clip(arr,-1,1)*32767).astype('<i2').tobytes())
print('ok')

import math, sys
SMALL='small' in sys.argv
NAVY="#252538"; LAV="#4E4E76"; PAPER="#F3F3FB"; WHITE="#FFFFFF"; MIST="#D6D6E3"; CTRL="#8989B1"
S=1024
def squircle(cx,cy,r,n=5,N=720):
    pts=[]
    for i in range(N):
        t=2*math.pi*i/N; c,s=math.cos(t),math.sin(t)
        pts.append((cx+r*math.copysign(abs(c)**(2/n),c), cy+r*math.copysign(abs(s)**(2/n),s)))
    return "M"+" L".join(f"{x:.2f},{y:.2f}" for x,y in pts)+"Z"
cx,cy=512,575; R=290
a0,a1=math.radians(215),math.radians(-35)
def pt(a,r,c=(cx,cy)): return (c[0]+r*math.cos(a), c[1]-r*math.sin(a))
def band(r,w,aa,ab,n=200):
    L=[pt(aa+(ab-aa)*i/n,r+w/2) for i in range(n+1)]; Rr=[pt(aa+(ab-aa)*i/n,r-w/2) for i in range(n+1)]
    h=w/2
    d="M"+" L".join(f"{x:.2f},{y:.2f}" for x,y in L)
    d+=f" A{h},{h} 0 0 1 {Rr[-1][0]:.2f},{Rr[-1][1]:.2f} L"+" L".join(f"{x:.2f},{y:.2f}" for x,y in Rr[::-1])
    d+=f" A{h},{h} 0 0 1 {L[0][0]:.2f},{L[0][1]:.2f}Z"; return d
W=96 if not SMALL else 130
val=0.70; am=a0+(a1-a0)*val
rim=14 if not SMALL else 22
off=18 if not SMALL else 24
track=band(R,W,a0,a1); lit=band(R,W,a0,am)
ticks=""
if not SMALL:
    for i in range(11):
        a=a0+(a1-a0)*i/10; p,q=pt(a,R-W/2-34),pt(a,R-W/2-(72 if i%5==0 else 58))
        ticks+=f'<line x1="{p[0]:.1f}" y1="{p[1]:.1f}" x2="{q[0]:.1f}" y2="{q[1]:.1f}" stroke="{NAVY}" stroke-width="{14 if i%5==0 else 10}" stroke-linecap="round"/>'
tip=pt(am,R-W/2-(40 if not SMALL else 30)); perp=am+math.pi/2; hw=24 if not SMALL else 40
b1,b2=pt(perp,hw),pt(perp+math.pi,hw)
needle=f"M{tip[0]:.1f},{tip[1]:.1f} L{b1[0]:.1f},{b1[1]:.1f} L{b2[0]:.1f},{b2[1]:.1f}Z"
hub=58 if not SMALL else 84
def shadowed(d, fill):
    return (f'<path d="{d}" fill="{NAVY}" transform="translate({off},{off})"/>'
            f'<path d="{d}" fill="{fill}" stroke="{NAVY}" stroke-width="{rim}" stroke-linejoin="round"/>')
svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="{S}" height="{S}" viewBox="0 0 {S} {S}">
<path d="{squircle(512,512,412)}" fill="{PAPER}"/>
<path d="{squircle(512,512,405)}" fill="none" stroke="{NAVY}" stroke-width="{rim}"/>
{shadowed(track, WHITE)}
<path d="{lit}" fill="{LAV}" stroke="{NAVY}" stroke-width="{rim}" stroke-linejoin="round"/>
{ticks}
<path d="{needle}" fill="{NAVY}" stroke="{NAVY}" stroke-width="{rim}" stroke-linejoin="round"/>
<circle cx="{cx+off}" cy="{cy+off}" r="{hub}" fill="{NAVY}"/>
<circle cx="{cx}" cy="{cy}" r="{hub}" fill="{LAV}" stroke="{NAVY}" stroke-width="{rim}"/>
<circle cx="{cx}" cy="{cy}" r="{hub*0.32:.0f}" fill="{PAPER}" stroke="{NAVY}" stroke-width="{rim*0.7:.0f}"/>
</svg>'''
open('icon-small.svg' if SMALL else 'icon.svg','w').write(svg)

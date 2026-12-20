import math, sys
SMALL='small' in sys.argv
S=1024
def squircle(cx,cy,r,n=5,N=720):
    pts=[]
    for i in range(N):
        t=2*math.pi*i/N; c,s=math.cos(t),math.sin(t)
        pts.append((cx+r*math.copysign(abs(c)**(2/n),c), cy+r*math.copysign(abs(s)**(2/n),s)))
    return "M"+" L".join(f"{x:.2f},{y:.2f}" for x,y in pts)+"Z"
cx,cy=512,590; R=300
a0,a1=math.radians(215),math.radians(-35)  # sweep 250 deg, clockwise from lower-left to lower-right
def pt(a,r): return (cx+r*math.cos(a), cy-r*math.sin(a))
def tapered_arc(r,w0,w1,aa,ab,n=240):
    L=[];Rr=[]
    for i in range(n+1):
        t=i/n; a=aa+(ab-aa)*t
        w=(w0+(w1-w0)*(0.5-0.5*math.cos(math.pi*t)))/2
        L.append(pt(a,r+w)); Rr.append(pt(a,r-w))
    # round caps via arcs
    d="M"+" L".join(f"{x:.2f},{y:.2f}" for x,y in L)
    w=w1/2; d+=f" A{w:.2f},{w:.2f} 0 0 1 {Rr[-1][0]:.2f},{Rr[-1][1]:.2f}"
    d+=" L"+" L".join(f"{x:.2f},{y:.2f}" for x,y in Rr[::-1])
    w=w0/2; d+=f" A{w:.2f},{w:.2f} 0 0 1 {L[0][0]:.2f},{L[0][1]:.2f}Z"
    return d
val=0.72
am=a0+(a1-a0)*val
track=tapered_arc(R,46,46,a0,a1) if not SMALL else tapered_arc(R,80,80,a0,a1)
lit=tapered_arc(R,30,58,a0,am) if not SMALL else tapered_arc(R,80,80,a0,am)
ticks=""
for i in (range(11) if not SMALL else []):
    a=a0+(a1-a0)*i/10
    p,q=pt(a,R-62),pt(a,R-(92 if i%5==0 else 80))
    ticks+=f'<line x1="{p[0]:.1f}" y1="{p[1]:.1f}" x2="{q[0]:.1f}" y2="{q[1]:.1f}" stroke="#ffffff" stroke-opacity="{0.55 if i%5==0 else 0.3}" stroke-width="{12 if i%5==0 else 9}" stroke-linecap="round"/>'
# needle: tapered kite from hub to tip
tip=pt(am,R-70); back=pt(am+math.pi,26); perp=am+math.pi/2
b1,b2=pt(perp,20 if not SMALL else 34),pt(perp+math.pi,20 if not SMALL else 34)
b1=(b1[0],b1[1]); 
needle=f"M{tip[0]:.1f},{tip[1]:.1f} L{b1[0]:.1f},{b1[1]:.1f} L{back[0]:.1f},{back[1]:.1f} L{b2[0]:.1f},{b2[1]:.1f}Z"
svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="{S}" height="{S}" viewBox="0 0 {S} {S}">
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#26324a"/><stop offset="1" stop-color="#0e1420"/></linearGradient>
<linearGradient id="lit" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#3fd0a4"/><stop offset="1" stop-color="#7ef0c4"/></linearGradient>
<filter id="sh" x="-20%" y="-20%" width="140%" height="140%"><feDropShadow dx="0" dy="12" stdDeviation="14" flood-color="#000" flood-opacity="0.35"/></filter>
<filter id="glow"><feGaussianBlur stdDeviation="10"/></filter>
</defs>
<path d="{squircle(512,512,412)}" fill="url(#bg)" filter="url(#sh)"/>
<path d="{squircle(512,512,410)}" fill="none" stroke="#ffffff" stroke-opacity="0.08" stroke-width="3"/>
<path d="{track}" fill="#ffffff" fill-opacity="0.09"/>
<path d="{lit}" fill="url(#lit)" opacity="0.45" filter="url(#glow)"/>
<path d="{lit}" fill="url(#lit)"/>
{ticks}
<path d="{needle}" fill="#ffb547"/>
<circle cx="{cx}" cy="{cy}" r="{44 if not SMALL else 64}" fill="#ffb547"/>
<circle cx="{cx}" cy="{cy}" r="{18 if not SMALL else 22}" fill="#0e1420"/>
</svg>'''
open('icon-small.svg' if SMALL else 'icon.svg','w').write(svg)

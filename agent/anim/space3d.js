// Real 3D shots for the videos, drawn with plain WebGL (no library): planets, orbits, galaxies, black
// holes, landscapes... The camera never stands still. scene.html calls S3.draw(...) for each frame and
// gets back where things are on the screen, so that arrows and numbers can be drawn next to them.
"use strict";
const S3 = (() => {
  let gl = null, cv = null, GW = 0, GH = 0, TEX = {}, PROG = {}, BUF = {}, SKY = null, failed = false, TINT = 0;
  const TAU = Math.PI * 2;
  const cl = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v)), mix = (a, b, k) => a + (b - a) * k;
  const out3 = k => 1 - Math.pow(1 - cl(k), 3), inOut = k => { k = cl(k); return k * k * (3 - 2 * k); };
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const mul = (a, k) => [a[0] * k, a[1] * k, a[2] * k], dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const len = a => Math.hypot(...a), norm = a => mul(a, 1 / (len(a) || 1)), mix3 = (a, b, k) => a.map((v, i) => mix(v, b[i], k));
  const rnd = seed => { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; };

  // ---------- shaders ----------
  const NOISE = `
float hash(vec3 p){ p=fract(p*.3183099+.1); p*=17.; return fract(p.x*p.y*p.z*(p.x+p.y+p.z)); }
float noise(vec3 x){ vec3 i=floor(x), f=fract(x); f=f*f*(3.-2.*f);
 return mix(mix(mix(hash(i),hash(i+vec3(1,0,0)),f.x),mix(hash(i+vec3(0,1,0)),hash(i+vec3(1,1,0)),f.x),f.y),
  mix(mix(hash(i+vec3(0,0,1)),hash(i+vec3(1,0,1)),f.x),mix(hash(i+vec3(0,1,1)),hash(i+vec3(1,1,1)),f.x),f.y),f.z); }
float fbm(vec3 p){ float a=.5,s=0.; for(int i=0;i<5;i++){ s+=a*noise(p); p=p*2.03+7.1; a*=.5; } return s; }
`;
  const HEAD = "precision highp float;\n";
  const SH = {
    sphere: [`attribute vec3 a; uniform mat4 VP; uniform vec3 C; uniform float R, rough; uniform mat3 M; varying vec3 o, n, w;
${NOISE} void main(){ o=a; float k=1.; if(rough>0.) k=1.+rough*(fbm(a*1.7+3.)-.5)*1.6+rough*.35*(noise(a*6.)-.5); vec3 q=M*(a*k); n=normalize(M*a); w=C+q*R; gl_Position=VP*vec4(w,1.); }`,
`uniform float mode, time, cut, hasTex, bump, amb, air, seed, hasC, hasN; uniform sampler2D tex, texc, texn; uniform vec3 grade; uniform vec3 eye, L, c1, c2, c3, atm; varying vec3 o, n, w;
${NOISE}
vec3 tx(vec3 p){ return texture2D(tex, vec2(atan(p.z,-p.x)/6.2831853+.5, asin(clamp(p.y,-1.,1.))/3.1415927+.5)).rgb; }
void main(){ vec3 p=normalize(o), N=normalize(n), V=normalize(eye-w), l=normalize(L-w); vec3 c;
 if(cut>0. && p.x>0. && p.z>0.) discard;
 if(mode>2.5 && mode<3.5){ float f=fbm(p*5.+vec3(0,time*.12,0))*1.1+.5*fbm(p*14.-time*.2); float e=pow(1.-max(dot(N,V),0.),2.2);
  c=mix(c2,c1,smoothstep(.45,1.,f)); if(hasTex>.5) c=mix(c,tx(p)*c1*1.5,.5); c=c*(1.-.3*e)+c3*e*.7; gl_FragColor=vec4(c/(1.+max(0.,max(c.r,max(c.g,c.b))-.8)*.75),1.); return; }
 if(mode>4.5){ float f=fbm(p*7.+time*.1); gl_FragColor=vec4(mix(c2,c1,f)*(.55+.6*max(dot(N,V),0.)),1.); return; }
 if(hasTex>.5) c=tx(p);
 else if(mode<1.5){ float f=fbm(p*2.6+c1*9.), g=fbm(p*11.); c=mix(c2,c1,smoothstep(.32,.68,f)); c=mix(c,c3,smoothstep(.55,.75,g)*.6); c*=.65+.6*g; }
 else if(mode<2.5){ float y=p.y+.05*(fbm(vec3(p.x*3.,p.y*9.,p.z*3.)+time*.01)-.5); float b=.5+.5*sin(y*23.+2.*fbm(vec3(0,y*8.,1.))); c=mix(c1,c2,b); c=mix(c,c3,smoothstep(.55,.8,fbm(vec3(p.x*2.,y*26.,p.z*2.)))*.6); }
 else { float f=fbm(p*2.2+4.); c=mix(vec3(.02,.1,.28),mix(vec3(.1,.3,.1),vec3(.5,.42,.25),fbm(p*6.)),smoothstep(.5,.54,f)); c=mix(c,vec3(1.),smoothstep(.52,.72,fbm(p*4.+time*.01+9.))*.85); c=mix(c,vec3(.95),smoothstep(.82,.9,abs(p.y))); }
 if(bump>0.){ float e=.012, h=dot(c,vec3(.33)); vec3 t1=normalize(cross(p,vec3(.01,1.,.02))), t2=cross(p,t1); float hx,hy;
  if(hasTex>.5){ hx=dot(tx(normalize(p+t1*e)),vec3(.33))-h; hy=dot(tx(normalize(p+t2*e)),vec3(.33))-h; }
  else { float b0=fbm(p*9.); hx=fbm((p+t1*e)*9.)-b0; hy=fbm((p+t2*e)*9.)-b0; }
  vec3 T1=normalize(cross(N,vec3(.01,1.,.02))); N=normalize(N-bump*(T1*hx+cross(N,T1)*hy)); }
 float d=dot(N,l), lit=smoothstep(-.12,1.,d)*1.25, rim=pow(1.-max(dot(normalize(n),V),0.),2.6);
 c=pow(c,vec3(1.15))*(lit+amb)+atm*rim*(smoothstep(-.35,.6,d)*1.1+.04);
 if(air>=0.){  // the Earth: its own weather in every video, the Sun on the water, cities at night, a red edge of day
  float a0=seed*1.7+time*.012, C=cos(a0), S=sin(a0); vec3 cp=vec3(C*p.x+S*p.z,p.y,C*p.z-S*p.x); float big=fbm(cp*1.6+seed*3.1), k;
  if(hasC>.5) k=smoothstep(.12,.8,texture2D(texc,vec2(atan(cp.z,-cp.x)/6.2831853+.5,asin(clamp(cp.y,-1.,1.))/3.1415927+.5)).r*(.35+1.5*big)); else k=smoothstep(.5,.78,fbm(cp*3.4+1.6*fbm(cp*2.1+seed*5.)+seed))*(.4+big);
  k=clamp(k*air,0.,.96); vec3 g=hasTex>.5?tx(p):c; float sea=smoothstep(.0,.08,g.b-g.r)*(1.-k); vec3 q=normalize(n), h=normalize(V+l); float dl=dot(q,l), day=smoothstep(-.08,.35,dl);
  c*=grade; c+=vec3(1.,.93,.8)*sea*day*(pow(max(dot(q,h),0.),60.)*.75+pow(max(dot(q,h),0.),9.)*.10); c=mix(c,vec3(1.02,1.,.98)*(max(dl,0.)*1.08+.03),k); c=mix(c,c*vec3(1.35,.72,.42),smoothstep(.3,.02,abs(dl-.05))*.6); c+=atm*rim*day*.35;
  float dark=smoothstep(.04,-.16,dl); vec3 ci=hasN>.5?pow(texture2D(texn,vec2(atan(p.z,-p.x)/6.2831853+.5,asin(clamp(p.y,-1.,1.))/3.1415927+.5)).rgb,vec3(1.25))*1.9:vec3(1.,.72,.35)*pow(noise(p*46.),9.)*6.*(1.-sea)*smoothstep(.45,.6,fbm(p*5.)); c+=ci*dark*(1.-.75*k); }
 gl_FragColor=vec4(c,1.); }`],
    sprite: [`attribute vec2 a; uniform mat4 VP; uniform vec3 C, U, Rt; uniform float R; varying vec2 q; void main(){ q=a; gl_Position=VP*vec4(C+(U*a.y+Rt*a.x)*R,1.); }`,
`uniform vec4 col; uniform float edge, pw; varying vec2 q; void main(){ float r=length(q); if(r>1.) discard; float a= edge>0. ? (r<edge? smoothstep(edge*.86,edge,r) : 1.)*pow(1.-smoothstep(0.,1.,max(r-edge,0.)/(1.-edge)),pw) : pow(1.-r,pw); gl_FragColor=vec4(col.rgb*col.a*a,1.); }`],
    points: [`attribute vec3 a; attribute vec4 c; attribute float s; uniform mat4 VP; uniform float px; varying vec4 v; void main(){ v=c; gl_Position=VP*vec4(a,1.); gl_PointSize=clamp(s*px/max(gl_Position.w,.01),1.3,90.); }`,
`varying vec4 v; void main(){ float r=length(gl_PointCoord-.5)*2.; if(r>1.) discard; gl_FragColor=vec4(v.rgb*v.a*pow(1.-r,1.4)*1.6,1.); }`],
    line: [`attribute vec3 a; attribute float e; attribute vec4 c; varying vec4 v; varying float f; void main(){ v=c; f=e; gl_Position=vec4(a,1.); }`,
`varying vec4 v; varying float f; void main(){ float k=1.-abs(f); gl_FragColor=vec4(v.rgb*v.a*smoothstep(0.,.45,k),1.); }`],
    disk: [`attribute vec2 a; uniform mat4 VP; uniform vec3 C, U, Rt; uniform float R; varying vec2 q; varying vec3 w; void main(){ q=a; w=C+(Rt*a.x+U*a.y)*R; gl_Position=VP*vec4(w,1.); }`,
`uniform float kind, time, inner, alpha, PR; uniform vec3 c1, c2, c3, L, PC; varying vec2 q; varying vec3 w; ${NOISE}
void main(){ float r=length(q); if(r>1.||r<inner) discard; float a=atan(q.y,q.x);
 if(kind<.5){ float x=(r-inner)/(1.-inner); float b=.55+.45*noise(vec3(x*38.,0,1.))*noise(vec3(x*9.,3.,1.))*1.8; b*=1.-.85*smoothstep(.02,.0,abs(x-.62)-.012); b*=smoothstep(0.,.06,x)*smoothstep(1.,.94,x);
  vec3 l=normalize(L-w), d=w-PC; float t=dot(d,l); float sh= t<0. ? smoothstep(PR*.96,PR*1.04,length(d-l*t)) : 1.; gl_FragColor=vec4(mix(c1,c2,noise(vec3(x*14.,1.,1.)))*(.12+.95*sh),b*alpha); return; }
 float sw=log(r+.035)*(kind>1.5?3.6:3.1); float tw=a+sw+time; vec3 p=vec3(cos(tw)*r,sin(tw)*r,0.);
 float f=fbm(p*5.+2.), g=fbm(p*15.); float arm=pow(.5+.5*cos(2.*tw+1.6*(f-.5)),1.7);
 if(kind>1.5){ arm=pow(.5+.5*cos(3.*tw+3.*(f-.5)),1.2); float e=smoothstep(.035,.075,r); float den=(.35+.8*arm)*(.55+.9*g)*pow(1.-r,.8)*1.5; float body=smoothstep(.45,.1,r); float A=cl_(max(den,body*.92)*e); gl_FragColor=vec4(mix(c2,c1,.35+.65*g+.25*arm)*(.55+.5*g),A*alpha); return; }
 float core=exp(-r*9.), fall=pow(1.-r,1.5); float dn=arm*(.5+1.5*g)*fall*2.1*smoothstep(0.,.12,r)+.4*fall*f; float dust=smoothstep(.42,.62,fbm(p*9.+5.))*.55*arm;
 vec3 c=mix(c1,c2,smoothstep(.05,.55,r+.2*(g-.5)))*dn*(1.-dust)+c3*core*.95+vec3(1.,.85,.75)*exp(-r*26.)*.7; c+=vec3(1.,.45,.6)*pow(g*arm,5.)*fall*2.2; gl_FragColor=vec4(c*alpha,1.); }`.replace("cl_(", "clamp01(").replace("void main", "float clamp01(float x){return clamp(x,0.,1.);}\nvoid main")],
    sky: [`attribute vec2 a; varying vec2 q; void main(){ q=a; gl_Position=vec4(a,0.,1.); }`,
`uniform sampler2D tex; uniform vec3 F, U, Rt; uniform vec2 f; uniform float gain; varying vec2 q; void main(){ vec3 d=normalize(F+Rt*q.x*f.x+U*(q.y*f.y)); gl_FragColor=vec4(texture2D(tex,vec2(atan(d.z,-d.x)/6.2831853+.5,asin(clamp(d.y,-1.,1.))/3.1415927+.5)).rgb*gain,1.); }`],
    neb: [`attribute vec2 a; varying vec2 q; void main(){ q=a; gl_Position=vec4(a,0.,1.); }`,
`uniform vec3 c1, c2, c3; uniform float seed; varying vec2 q; ${NOISE} void main(){ float lo=q.x*3.14159265, la=q.y*1.5707963; vec3 d=vec3(-cos(la)*cos(lo),sin(la),cos(la)*sin(lo)); vec3 p=d*1.7+seed;
 float f=fbm(p+1.8*fbm(p*1.3)), g=fbm(p*2.7+4.), b=exp(-pow(dot(d,normalize(vec3(.3,1.,.25)))*2.6,2.));
 vec3 c=mix(c3,c1,smoothstep(.35,.75,f))*(.45+.75*b); c+=c2*pow(smoothstep(.45,.85,g*f*2.),2.)*(.12+.4*b); gl_FragColor=vec4(c*1.25+c3*.6,1.); }`],
    hole: [`attribute vec2 a; varying vec2 q; void main(){ q=a; gl_Position=vec4(a,0.,1.); }`,
`uniform sampler2D tex; uniform vec3 F, U, Rt, eye, c1, c2; uniform vec2 f; uniform float time, gain; varying vec2 q; ${NOISE}
vec3 sky(vec3 d){ return texture2D(tex,vec2(atan(d.z,-d.x)/6.2831853+.5,asin(clamp(d.y,-1.,1.))/3.1415927+.5)).rgb*gain; }
void main(){ vec3 v=normalize(F+Rt*q.x*f.x+U*(q.y*f.y)), p=eye; vec3 hv=cross(p,v); float h2=dot(hv,hv); vec3 c=vec3(0.); float T=1.; bool in_=false;
 for(int i=0;i<90;i++){ float r=length(p); if(r<1.){ in_=true; break; } if(r>26.&&dot(p,v)>0.) break; float dt=clamp(.11*r,.05,2.2); if(r>9.) dt=.16*r; vec3 pv=p; v+=-1.5*h2*p/pow(r,5.)*dt; p+=v*dt;
  if(pv.y*p.y<0.){ vec3 x=mix(pv,p,pv.y/(pv.y-p.y)); float R=length(x); if(R>2.3&&R<9.){ float a=atan(x.z,x.x); float w=a+time*2.6/pow(R,.9)*1.2; float n=fbm(vec3(cos(w)*R*.9,sin(w)*R*.9,R*1.8)); float s=.45+.55*fbm(vec3(R*6.,w*.6,1.)); float fa=smoothstep(2.3,3.,R)*smoothstep(9.,5.,R);
    float dop=1.+.55*dot(normalize(vec3(-x.z,0.,x.x)),-normalize(v)); float k=fa*(.35+1.1*n)*s; vec3 cc=mix(c2,c1,smoothstep(7.5,2.5,R)); c+=T*cc*k*2.1*dop*dop; T*=1.-cl1(k*.9); } } }
 if(!in_) c+=T*sky(normalize(v)); gl_FragColor=vec4(c,1.); }`.replace("cl1(", "clamp01(").replace("void main", "float clamp01(float x){return clamp(x,0.,1.);}\nvoid main")],
    land: [`attribute vec3 a; attribute vec3 b; uniform mat4 VP; uniform float time, sea; varying vec3 w, n; void main(){ w=a; n=b;
 if(sea>.5){ float h=0.; vec2 g=vec2(0.); vec2 D=vec2(.8,.6); float A=.16,k=1.1,s=1.3; for(int i=0;i<7;i++){ float x=dot(D,a.xz)*k+time*s; h+=A*sin(x); g+=A*k*cos(x)*D; D=vec2(D.x*.35-D.y*.94,D.x*.94+D.y*.35); A*=.62; k*=1.55; s*=1.22; } w.y+=h; n=normalize(vec3(-g.x,1.,-g.y)); }
 gl_Position=VP*vec4(w,1.); }`,
`uniform vec3 eye, Ld, fog, c1, c2, c3, sunc; uniform float kind, time, fogd, water, snow; varying vec3 w, n; ${NOISE}
void main(){ vec3 V=normalize(eye-w); vec3 N=normalize(n); float D=length(eye-w); vec3 c;
 if(kind>3.5){ float a=noise(vec3(w.xz*5.,time*.9)), b=noise(vec3(w.zx*5.+9.,time*.9)); N=normalize(N+vec3(a-.5,0.,b-.5)*.35*exp(-D*.05)); float fr=.03+.97*pow(1.-max(dot(N,V),0.),5.); vec3 H=normalize(V+Ld); float sp=pow(max(dot(N,H),0.),180.)*3.; c=mix(c1*(.5+.7*max(dot(N,Ld),0.))+c2*pow(max(w.y*1.6,0.),2.),fog*1.05,cl1(fr)); c+=sunc*sp; c+=vec3(.9)*smoothstep(.36,.52,w.y+.2*noise(vec3(w.xz*9.,1.)))*.6; }
 else { float e=fbm(vec3(w.xz*2.3,1.)), g=fbm(vec3(w.xz*11.,w.y*8.)); N=normalize(N+(vec3(noise(w*13.),.5,noise(w*13.+7.))-.5)*(kind>1.5&&kind<2.5?.12:.5)); float sl=N.y; c=mix(c2,c1,smoothstep(.55,.9,sl+.25*(e-.5))); c*=.7+.6*g; c=mix(c,c3,smoothstep(snow,snow+.5,w.y+.6*(e-.5))*smoothstep(.45,.75,sl));
  if(kind>1.5&&kind<2.5) c*=.93+.1*sin(w.x*38.+9.*e+w.z*14.);
  float li=max(dot(N,Ld),0.); c*=sunc*li*1.15+fog*.38;
  if(kind>2.5){ float cr=abs(fbm(vec3(w.xz*1.7,time*.02))-.5); float la=smoothstep(.045,.0,cr)*smoothstep(1.9,.3,w.y)+smoothstep(.16,.0,length(w.xz)-.26)*1.4; la*=.75+.5*noise(vec3(w.xz*6.,time*1.2)); c+=vec3(1.9,.5,.08)*la; }
  if(water>0.){ float ca=pow(noise(vec3(w.xz*3.+time*.4,time*.5)),3.)*2.2; c+=sunc*ca*.35*max(N.y,0.); } }
 float f=1.-exp(-pow(D*fogd,1.5)); gl_FragColor=vec4(mix(c,fog,f),1.); }`.replace("cl1(", "clamp01(").replace("void main", "float clamp01(float x){return clamp(x,0.,1.);}\nvoid main")],
    air: [`attribute vec2 a; varying vec2 q; void main(){ q=a; gl_Position=vec4(a,0.,1.); }`,
`uniform vec3 F, U, Rt, Ld, top, hor, sunc; uniform vec2 f; uniform float time, cloud, water; varying vec2 q; ${NOISE}
void main(){ vec3 d=normalize(F+Rt*q.x*f.x+U*(q.y*f.y)); float s=max(dot(d,Ld),0.);
 if(water>0.){ float up=d.y*.5+.5; vec3 c=mix(hor*.35,top,smoothstep(.2,1.,up)); float a=atan(d.x,d.z); float r=pow(noise(vec3(a*16.,time*.25,1.))*noise(vec3(a*31.,time*.4,5.)),1.2); c+=sunc*r*smoothstep(-.1,.9,d.y)*.9; c+=sunc*pow(s,24.)*.8; gl_FragColor=vec4(c,1.); return; }
 vec3 c=mix(hor,top,pow(clamp(d.y*1.5,0.,1.),.6)); c+=sunc*(pow(s,700.)*4.+pow(s,14.)*.35+pow(s,3.)*.12);
 if(cloud>0.&&d.y>.01){ vec3 p=vec3(d.xz/(d.y+.12)*1.1+time*.02,time*.015); float n=fbm(p+.6*fbm(p*2.)); float k=smoothstep(.62-.35*cloud,.95-.3*cloud,n)*smoothstep(0.,.18,d.y); c=mix(c,mix(hor*.75,sunc*1.02,smoothstep(.8,.45,n)),k*.85); } gl_FragColor=vec4(c,1.); }`],
    // solid things under studio light: painted, glossy, glowing or glass
    solid: [`attribute vec3 a, b; uniform mat4 VP; uniform mat3 M, Q; uniform vec3 C; varying vec3 w, n, o; void main(){ o=a; w=C+M*a; n=Q*b; gl_Position=VP*vec4(w,1.); }`,
`uniform sampler2D tex; uniform vec3 eye, col, accent; uniform float gloss, emis, alpha, glass; varying vec3 w, n, o;
void main(){ vec3 V=normalize(eye-w), N=normalize(n); if(dot(N,V)<0.) N=-N; vec3 K=normalize(vec3(-.45,.8,.6)), F=normalize(vec3(.9,.1,.35)); float nv=max(dot(N,V),0.), fr=pow(1.-nv,3.);
 vec3 R=reflect(-V,N); vec3 env=texture2D(tex,vec2(atan(R.z,-R.x)/6.2831853+.5,asin(clamp(R.y,-1.,1.))/3.1415927+.5)).rgb*2.2+vec3(.9)*smoothstep(.55,.95,R.y)*.55+vec3(.75)*smoothstep(.93,.97,dot(R,K));
 float d=max(dot(N,K)*.62+.38,0.); vec3 c=col*(d*d*1.15+.16+.12*N.y)+col*accent*max(dot(N,F),0.)*.45; c+=accent*fr*.3; c=mix(c,env,gloss*(.06+.6*fr)); c+=vec3(1.)*pow(max(dot(N,normalize(K+V)),0.),70.)*gloss*.8; c=mix(c,col*(1.05+.35*nv),emis);
 float al=alpha; if(glass>.5){ al=alpha*(.12+.88*fr)+pow(max(dot(N,normalize(K+V)),0.),90.)*.8; c=mix(col,vec3(1.),.45)*(.55+.6*fr)+env*.25; } gl_FragColor=vec4(c,min(al,1.)); }`],
    // rock, water and ice cut open: every corner has its own colour; the last number is how much it glows
    geo: [`attribute vec3 a, b, c; attribute float e; uniform mat4 VP; varying vec3 w, n, k; varying float g; void main(){ w=a; n=b; k=c; g=e; gl_Position=VP*vec4(a,1.); }`,
`uniform vec3 eye; uniform float alpha, time, rock; varying vec3 w, n, k; varying float g; ${NOISE}
void main(){ vec3 N=normalize(n), V=normalize(eye-w), K=normalize(vec3(-.45,.8,.6)); float a=fbm(w*2.6+vec3(0.,rock>.5?0.:time*.25,0.)), b=noise(w*vec3(14.,22.,14.)); if(rock>.5) N=normalize(N+(vec3(noise(w*11.),noise(w*11.+5.),noise(w*11.+9.))-.5)*.5);
 vec3 c=k*(.62+.55*a+.22*(b-.5)*rock); float d=max(dot(N,K)*.6+.4,0.); c=mix(c*(d*d*1.25+.2),k*(.8+.6*a),g); if(rock<.5) c+=vec3(.8,.95,1.)*(pow(max(dot(N,normalize(K+V)),0.),40.)*.5+.25*pow(1.-max(dot(N,V),0.),3.)); gl_FragColor=vec4(c,alpha); }`],
    // a little picture or a number cut out of thick material: many thin slices, one behind another
    cut: [`attribute vec2 a; uniform mat4 VP; uniform vec3 C, U, Rt; varying vec2 q; void main(){ q=a*.5+.5; gl_Position=VP*vec4(C+Rt*a.x+U*a.y,1.); }`,
`uniform sampler2D tex; uniform float shade, front, lift; varying vec2 q; void main(){ vec4 c=texture2D(tex,q); if(c.a<(front>.5?.12:.5)) discard; vec3 k=front>.5?c.rgb*(1.+lift*(q.y-.45))+vec3(.10)*smoothstep(.75,1.,q.y):c.rgb*shade; gl_FragColor=vec4(k,front>.5?smoothstep(.12,.62,c.a):1.); }`],
    floor: [`attribute vec2 a; uniform mat4 VP; uniform vec3 C; uniform float R; varying vec2 q; void main(){ q=a*R; gl_Position=VP*vec4(C.x+a.x*R,C.y,C.z+a.y*R,1.); }`,
`uniform vec3 col, accent; uniform float R, time; varying vec2 q; float ln(float x){ float f=abs(fract(x)-.5); return smoothstep(.485,.5,f); } void main(){ float r=length(q), f=1.-smoothstep(R*.35,R*.95,r); vec2 g=q/1.4+.5; float l=max(ln(g.x),ln(g.y))*exp(-r*.13); float w=exp(-pow(r-mod(time*2.2,R)+0.,2.)*1.2); vec3 c=col*(.7+.9*exp(-r*r*.03))+accent*(l*(.22+.5*w)+.10*exp(-r*r*.06)); gl_FragColor=vec4(c,f*(.80-.1*exp(-r*.3))); }`],
    // the finished picture, its jagged edges smoothed (much quicker in software than multisampling)
    post: [`attribute vec2 a; uniform float fac; varying vec2 q; void main(){ q=(a*.5+.5)*fac; gl_Position=vec4(a,0.,1.); }`,
`uniform sampler2D tex; uniform vec2 d; uniform float fac; varying vec2 q; vec3 g(vec2 o){ return texture2D(tex,clamp(q+o*d,d*.5,vec2(fac)-d*.5)).rgb; } float l(vec3 c){ return dot(min(c,1.),vec3(.3,.59,.11)); }
void main(){ vec3 M=g(vec2(0.)); float m=l(M),a=l(g(vec2(-1.,-1.))),b=l(g(vec2(1.,-1.))),c=l(g(vec2(-1.,1.))),e=l(g(vec2(1.,1.))); float lo=min(m,min(min(a,b),min(c,e))),hi=max(m,max(max(a,b),max(c,e)));
 if(hi-lo<max(.04,hi*.1)){ gl_FragColor=vec4(M,1.); return; } vec2 v=vec2(-((a+b)-(c+e)),(a+c)-(b+e)); float r=max((a+b+c+e)*.03,.008); v=clamp(v/(min(abs(v.x),abs(v.y))+r),-6.,6.);
 vec3 A=.5*(g(v*-.1667)+g(v*.1667)),B=A*.5+.25*(g(v*-.5)+g(v*.5)); float z=l(B); gl_FragColor=vec4(z<lo||z>hi?A:B,1.); }`],
  };
  let FBO = null, FTEX = null, FDEP = null, FAC = 1;
  const HEAVY = { black_hole: .62, hurricane: .8 };  // soft pictures that cost the most are drawn smaller
  function target() {
    if (FBO && FBO.w === GW) return;
    FBO = FBO || gl.createFramebuffer(); FTEX = FTEX || gl.createTexture(); FDEP = FDEP || gl.createRenderbuffer(); FBO.w = GW;
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, FTEX); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, GW, GH, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
    for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE);
    gl.bindRenderbuffer(gl.RENDERBUFFER, FDEP); gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH_COMPONENT16, GW, GH);
    gl.bindFramebuffer(gl.FRAMEBUFFER, FBO); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, FTEX, 0); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, FDEP);
  }
  function prog(name) {
    if (PROG[name]) return PROG[name];
    const p = gl.createProgram();
    SH[name].forEach((src, i) => {
      const s = gl.createShader(i ? gl.FRAGMENT_SHADER : gl.VERTEX_SHADER);
      gl.shaderSource(s, HEAD + src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(name + (i ? " frag: " : " vert: ") + gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    });
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(name + ": " + gl.getProgramInfoLog(p));
    const u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < n; i++) { const f = gl.getActiveUniform(p, i); u[f.name] = [gl.getUniformLocation(p, f.name), f.type]; }
    return PROG[name] = { p, u, a: n => gl.getAttribLocation(p, n) };
  }
  function use(name, uni) {
    const P = prog(name); gl.useProgram(P.p);
    for (const k in uni) {
      const u = P.u[k]; if (!u) continue; const v = uni[k], [l, t] = u;
      if (t === gl.FLOAT) gl.uniform1f(l, v); else if (t === gl.FLOAT_VEC2) gl.uniform2fv(l, v); else if (t === gl.FLOAT_VEC3) gl.uniform3fv(l, v);
      else if (t === gl.FLOAT_VEC4) gl.uniform4fv(l, v); else if (t === gl.FLOAT_MAT3) gl.uniformMatrix3fv(l, false, v); else if (t === gl.FLOAT_MAT4) gl.uniformMatrix4fv(l, false, v);
      else if (t === gl.SAMPLER_2D) { const i = k === "texc" ? 1 : k === "texn" ? 2 : 0; gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, v); gl.uniform1i(l, i); gl.activeTexture(gl.TEXTURE0); }
    }
    return P;
  }
  function attrs(P, buf, list, stride) {
    for (let i = 0; i < 6; i++) gl.disableVertexAttribArray(i);
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    for (const [n, size, off] of list) { const l = P.a(n); if (l < 0) continue; gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, size, gl.FLOAT, false, stride * 4, off * 4); }
  }
  const upload = (key, arr, dyn) => { const b = BUF[key] || (BUF[key] = gl.createBuffer()); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, arr, dyn ? gl.DYNAMIC_DRAW : gl.STATIC_DRAW); return b; };
  const blend = m => { if (!m) return gl.disable(gl.BLEND); gl.enable(gl.BLEND); m === "add" ? gl.blendFunc(gl.ONE, gl.ONE) : gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); };
  const depth = (test, write) => { test ? gl.enable(gl.DEPTH_TEST) : gl.disable(gl.DEPTH_TEST); gl.depthMask(!!write); };

  // ---------- camera ----------
  let CAM = null, NEAR = 0.1;  // how close things may come; further away, thin slices keep apart better
  const SHIFT = 0.055;  // the subject sits a little above the middle, over the subtitles
  function look(eye, at, fov = 55, roll = 0) {
    const F = norm(sub(at, eye)); let Rt = norm(cross(F, [Math.sin(roll), Math.cos(roll), 0])); const U = cross(Rt, F);
    const up = 960 * VK / (CH / 2), low = VC === 960 ? 0 : (VC - 960) * VK / (CH / 2), SH = SHIFT * up + low;  // where the tall picture lies on a wide one
    const fy = Math.tan(fov * Math.PI / 360) / up, fx = fy * GW / GH, n = NEAR, f = 900;
    const V = [Rt[0], U[0], -F[0], 0, Rt[1], U[1], -F[1], 0, Rt[2], U[2], -F[2], 0, -dot(Rt, eye), -dot(U, eye), dot(F, eye), 1];
    const P = [1 / fx, 0, 0, 0, 0, 1 / fy, 0, 0, 0, -SH, -(f + n) / (f - n), -1, 0, 0, -2 * f * n / (f - n), 0], VP = new Float32Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) { let s = 0; for (let k = 0; k < 4; k++) s += P[k * 4 + r] * V[c * 4 + k]; VP[c * 4 + r] = s; }
    CAM = { eye, at, F: sub(F, mul(U, SH * fy)), U, Rt, f: [fx, fy], VP, px: GH * FAC / fy };
  }
  const clip = p => { const m = CAM.VP; return [0, 1, 2, 3].map(r => m[r] * p[0] + m[4 + r] * p[1] + m[8 + r] * p[2] + m[12 + r]); };
  // where a point is on the 1080x1920 picture, and how many pixels one unit is there
  function at2d(p) { const c = clip(p); return c[3] < 0.03 ? null : { x: 540 + c[0] / c[3] * CW / 2 / VK, y: VC - c[1] / c[3] * CH / 2 / VK, s: CH / 2 / VK / CAM.f[1] / c[3] }; }
  const polar = (r, az, el) => [r * Math.cos(el) * Math.sin(az), r * Math.sin(el), r * Math.cos(el) * Math.cos(az)];

  // ---------- things ----------
  function rot(tilt, spin) {  // column-major: spin about the axis, then tilt
    const c = Math.cos(spin), s = Math.sin(spin), C = Math.cos(tilt), S = Math.sin(tilt);
    return new Float32Array([C * c, S * c, -s, -S, C, 0, C * s, S * s, c]);
  }
  const BODY = {
    earth: { mode: 4, atm: [.35, .62, 1], tilt: .4, tex: "earth", rim: "110,170,255" }, moon: { mode: 1, c: [[.62, .6, .58], [.34, .33, .33], [.8, .78, .75]], bump: 9 },
    mercury: { mode: 1, c: [[.6, .52, .45], [.33, .29, .27], [.75, .68, .6]], bump: 8 }, venus: { mode: 2, c: [[.93, .78, .5], [.82, .58, .3], [1, .9, .7]], atm: [1, .8, .45] },
    mars: { mode: 1, c: [[.8, .4, .2], [.45, .2, .12], [.9, .6, .4]], atm: [.9, .5, .3], bump: 5 }, jupiter: { mode: 2, c: [[.9, .8, .66], [.64, .42, .28], [.97, .93, .85]], atm: [.6, .5, .4] },
    saturn: { mode: 2, c: [[.9, .8, .58], [.74, .61, .4], [.97, .9, .72]], atm: [.6, .5, .3], ring: 1, tilt: .45 }, uranus: { mode: 2, c: [[.6, .86, .9], [.5, .78, .85], [.75, .93, .95]], atm: [.5, .85, .95] },
    neptune: { mode: 2, c: [[.22, .4, .9], [.12, .24, .68], [.55, .7, 1]], atm: [.3, .5, 1] }, pluto: { mode: 1, c: [[.82, .7, .58], [.42, .3, .24], [.95, .88, .8]], bump: 6 },
    exoplanet: { mode: 2, c: [[.2, .65, .62], [.1, .3, .45], [.75, .95, .8]], atm: [.3, .9, .8] }, asteroid: { mode: 1, c: [[.5, .45, .4], [.26, .23, .21], [.62, .56, .5]], rough: .55, bump: 10 },
    io: { mode: 1, c: [[.93, .8, .34], [.72, .47, .16], [.98, .93, .72]], bump: 3, rim: "255,220,120" }, europa: { mode: 1, c: [[.93, .89, .82], [.66, .47, .34], [1, .98, .95]], bump: 2 },
    ganymede: { mode: 1, c: [[.62, .57, .5], [.36, .32, .29], [.86, .84, .8]], bump: 6 }, callisto: { mode: 1, c: [[.42, .37, .32], [.2, .18, .16], [.8, .76, .68]], bump: 10 },
    titan: { mode: 2, c: [[.9, .66, .28], [.82, .56, .2], [.95, .74, .38]], atm: [1, .7, .3] }, enceladus: { mode: 1, c: [[.95, .97, 1], [.74, .83, .92], [1, 1, 1]], bump: 2 },
    triton: { mode: 1, c: [[.9, .8, .76], [.62, .56, .56], [.96, .93, .92]], bump: 4 },
    comet: { mode: 1, c: [[.6, .62, .66], [.3, .32, .36], [.85, .9, .95]], rough: .4, bump: 8 },
    sun: { mode: 3, c: [[1.25, .95, .55], [1, .42, .08], [1.2, .6, .2]], glow: [1, .55, .2], tex: "sun" }, red_star: { mode: 3, c: [[1.2, .5, .25], [.75, .12, .04], [1, .3, .12]], glow: [1, .25, .1] },
    blue_star: { mode: 3, c: [[.95, 1.1, 1.3], [.3, .5, 1.1], [.5, .7, 1.2]], glow: [.35, .55, 1] }, white_dwarf: { mode: 3, c: [[1, 1.05, 1.15], [.5, .62, .85], [.9, 1, 1.2]], glow: [.7, .85, 1] },
    neutron_star: { mode: 3, c: [[.75, .95, 1.2], [.1, .25, .75], [.45, .75, 1.2]], glow: [.45, .7, 1] },
  };
  // the Earth is seen in very many videos: its weather and colours belong to the video, the side it shows to the shot
  let SEEN = 0; const GRADE = [[1, 1, 1], [.92, 1.02, 1.1], [1.08, 1, .92], [.95, 1.06, 1], [1.02, .96, 1.08]];
  const isStar = b => BODY[b] && BODY[b].mode === 3;
  function sprite(c, r, col, a, pw = 2, edge = 0, over = false) {
    blend("add"); depth(!over, false);
    const P = use("sprite", { VP: CAM.VP, C: c, U: CAM.U, Rt: CAM.Rt, R: r, col: [...col, a], edge, pw });
    attrs(P, BUF.quad, [["a", 2, 0]], 2); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }
  function body(name, c, r, t, L = [-40, 22, 30], o = {}) {
    const b = BODY[name] || BODY.exoplanet, star = b.mode === 3, tx = TEX[b.tex || name];
    if (star) { sprite(c, r * 5.2, b.glow, .5 * (o.glow ?? 1), 3.2); sprite(c, r * 1.9, b.glow, .75 * (o.glow ?? 1), 1.6, .5); }
    else if (b.atm) sprite(c, r * 1.22, b.atm, .34, 2.6, .8);
    blend(null); depth(true, true);
    const n = r * (at2d(c) || { s: 0 }).s > 60 ? "big" : "small";
    const P = use("sphere", { VP: CAM.VP, C: c, R: r, M: rot(o.tilt ?? b.tilt ?? .15, (o.spin ?? .12) * t + (o.phase ?? (name === "earth" ? TINT * 2.4 + SEEN * 1.7 : 0))), rough: b.rough || 0, mode: o.mode ?? b.mode, time: t, cut: o.cut || 0, hasTex: tx ? 1 : 0,
      tex: tx || SKY, eye: CAM.eye, L, air: name === "earth" && !o.cut && !o.mode ? o.air ?? [.95, .7, 1.1, .8][TINT % 4] : -1, seed: TINT * 1.37 % 40 + .5, grade: GRADE[TINT % 5], hasC: TEX.earth_clouds ? 1 : 0, hasN: TEX.earth_night ? 1 : 0, texc: TEX.earth_clouds || SKY, texn: TEX.earth_night || SKY, c1: (o.c || b.c || [[1, 1, 1]])[0], c2: (o.c || b.c || [0, [1, 1, 1]])[1], c3: (o.c || b.c || [0, 0, [1, 1, 1]])[2], atm: b.atm || [0, 0, 0], bump: (b.bump || 0) * (tx ? .07 : .1) * 3, amb: o.amb ?? .035 });
    attrs(P, BUF[n], [["a", 3, 0]], 3); gl.drawArrays(gl.TRIANGLES, 0, BUF[n + "N"]);
    if (b.ring) {
      const ti = o.tilt ?? b.tilt, X3 = [Math.cos(ti), Math.sin(ti), 0], Z3 = [0, 0, 1];
      disk(c, r * 2.35, X3, Z3, { kind: 0, inner: .53, alpha: .95, c1: [.93, .82, .62], c2: [.6, .5, .38], c3: [1, 1, 1], L, PC: c, PR: r }, "alpha");
    }
  }
  function disk(c, r, a, b, u, mode) {
    blend(mode); depth(true, false);
    const P = use("disk", Object.assign({ VP: CAM.VP, C: c, Rt: a, U: b, R: r, time: 0, inner: 0, alpha: 1, L: [0, 9, 0], PC: [0, 0, 0], PR: 0 }, u));
    attrs(P, BUF.quad, [["a", 2, 0]], 2); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }
  const HOLE = [[[1, .83, .6], [.95, .33, .08]], [[.78, .92, 1], [.16, .42, .95]], [[1, .88, .74], [.85, .12, .2]], [[.95, .85, 1], [.52, .2, .9]], [[1, .97, .85], [.85, .62, .12]]];  // hot gas: every video its own colour
  const GAL = [[[.35, .75, .85], [.1, .35, .55], [1, .75, .65]], [[.5, .55, 1], [.25, .2, .6], [1, .8, .6]], [[.75, .6, .9], [.2, .35, .7], [1, .7, .5]], [[.9, .7, .5], [.3, .3, .6], [1, .85, .6]]];
  function galaxy(c, r, t, o = {}) {
    const A = o.A || [1, 0, 0], B = o.B || [0, 0, 1], g = GAL[(o.look ?? TINT) % GAL.length], a = o.alpha ?? 1;
    sprite(c, r * .9, g[2], .1 * a, 3);
    disk(c, r, A, B, { kind: 1, time: t * (o.spin ?? .12), alpha: a, c1: g[0], c2: g[1], c3: g[2] }, "add");
    sprite(c, r * .3, g[2], .3 * a, 2.5);
    if (o.stars === 0) return;
    const key = "gal" + (o.look ?? TINT) % 4, R0 = rnd(77);
    if (!BUF[key + "raw"]) { const q = []; for (let i = 0; i < 5000; i++) { const rr = Math.pow(R0(), .75), arm = Math.floor(R0() * 2) * Math.PI, sp = (R0() + R0() - 1) * .55; q.push([rr, arm - Math.log(rr + .035) * 3.1 + sp, (R0() + R0() + R0() - 1.5) * .035 * (1.3 - rr), R0(), R0()]); } BUF[key + "raw"] = q; }
    const v = new Float32Array(5000 * 8); let k = 0;
    for (const [rr, an, h, s, w] of BUF[key + "raw"]) { const x = Math.cos(an - t * (o.spin ?? .12)) * rr * r, y = Math.sin(an - t * (o.spin ?? .12)) * rr * r, N = cross(B, A); const cc = w > .85 ? [1, .6, .55] : w > .4 ? [.8, .92, 1] : g[0]; v.set([c[0] + A[0] * x + B[0] * y + N[0] * h * r, c[1] + A[1] * x + B[1] * y + N[1] * h * r, c[2] + A[2] * x + B[2] * y + N[2] * h * r, ...cc, (.12 + .4 * s * s * s) * a, r * (.0025 + .006 * Math.pow(s, 8))], k); k += 8; }
    points(v);
  }
  function points(v, key = "pts", test = true) {
    blend("add"); depth(test, false);
    const P = use("points", { VP: CAM.VP, px: CAM.px }), b = upload(key, v, true);
    attrs(P, b, [["a", 3, 0], ["c", 4, 3], ["s", 1, 7]], 8); gl.drawArrays(gl.POINTS, 0, v.length / 8);
  }
  // pts: [[x,y,z]...]; width in picture pixels; col(k) -> [r,g,b,a] along the line
  let LV = [];
  function line(pts, width, col) {
    const s = pts.map(p => { const c = clip(p); return c[3] < .05 ? null : [c[0] / c[3], c[1] / c[3], c[2] / c[3]]; }), hw = width * VK / CW, asp = GW / GH, n = pts.length;
    const f = typeof col === "function" ? col : () => col; let prev = null;
    for (let i = 0; i < n; i++) {
      const p = s[i]; if (!p) { prev = null; continue; }
      const a = s[i - 1] || p, b = s[i + 1] || p; let dx = b[0] - a[0], dy = (b[1] - a[1]) / asp; const l = Math.hypot(dx, dy) || 1; dx /= l; dy /= l;
      const e = [[p[0] - dy * hw, p[1] + dx * hw * asp, p[2]], [p[0] + dy * hw, p[1] - dx * hw * asp, p[2]], f(i / (n - 1))];
      if (prev && Math.abs(p[0]) < 6 && Math.abs(p[1]) < 6) { const [A, B, c] = prev, [C, D, d] = e; LV.push(...A, 1, ...c, ...B, -1, ...c, ...C, 1, ...d, ...C, 1, ...d, ...B, -1, ...c, ...D, -1, ...d); }
      prev = e;
    }
  }
  function lines(test = true) {
    if (!LV.length) return; blend("add"); depth(test, false);
    const P = use("line", {}), b = upload("lines", new Float32Array(LV), true);
    attrs(P, b, [["a", 3, 0], ["e", 1, 3], ["c", 4, 4]], 8); gl.drawArrays(gl.TRIANGLES, 0, LV.length / 8); LV = [];
  }
  const circle = (c, r, A = [1, 0, 0], B = [0, 0, 1], a0 = 0, a1 = TAU, n = 110) => Array.from({ length: n + 1 }, (_, i) => { const a = mix(a0, a1, i / n); return add(c, add(mul(A, Math.cos(a) * r), mul(B, Math.sin(a) * r))); });
  const BLUE = [.45, .85, 1], CORAL = [1, .32, .25], GOLD = [1, .78, .35];
  const trail = (c, a = .9) => k => [...c, a * Math.pow(k, 1.6)];

  let STARV = null;
  function space(gain = 1) {
    blend(null); depth(false, false);
    const P = use("sky", { tex: SKY, F: CAM.F, U: CAM.U, Rt: CAM.Rt, f: CAM.f, gain });
    attrs(P, BUF.quad, [["a", 2, 0]], 2); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    if (!STARV) { const r = rnd(5), v = []; for (let i = 0; i < 2600; i++) { const z = r() * 2 - 1, a = r() * TAU, q = Math.sqrt(1 - z * z), b = Math.pow(r(), 5), w = r(); v.push(q * Math.cos(a) * 400, z * 400, q * Math.sin(a) * 400, w > .8 ? 1 : .8, .88, w < .3 ? 1 : .85, .25 + .75 * b, 1 + 2.6 * b); } STARV = v; }
    const v = new Float32Array(STARV); for (let i = 0; i < v.length; i += 8) { v[i] += CAM.eye[0]; v[i + 1] += CAM.eye[1]; v[i + 2] += CAM.eye[2]; v[i + 6] *= gain; }
    points(v, "stars", false);
  }

  // ---------- landscapes ----------
  const n2 = (() => { const p = []; const r = rnd(11); for (let i = 0; i < 65536; i++) p.push(r()); const g = (x, y) => p[((x & 255) << 8) | (y & 255)]; return (x, y) => { const i = Math.floor(x), j = Math.floor(y); let f = x - i, h = y - j; f = f * f * (3 - 2 * f); h = h * h * (3 - 2 * h); return mix(mix(g(i, j), g(i + 1, j), f), mix(g(i, j + 1), g(i + 1, j + 1), f), h); }; })();
  const f2 = (x, y, o = 6) => { let a = .5, s = 0; for (let i = 0; i < o; i++) { s += a * n2(x, y); const q = x * 1.62 - y * 1.18 + 3.1; y = x * 1.18 + y * 1.62 + 1.7; x = q; a *= .5; } return s; };
  const ridge = (x, y) => { let a = .55, s = 0, w = 1; for (let i = 0; i < 6; i++) { let n = 1 - Math.abs(n2(x, y) * 2 - 1); n *= n * w; w = cl(n * 1.8); s += a * n; const q = x * 1.6 - y * 1.2 + 5; y = x * 1.2 + y * 1.6; x = q; a *= .48; } return s; };
  const HEIGHT = {
    mountain: (x, z) => ridge(x * .16 + 2, z * .16 + 7) * 4.2 - .6 - 1.6 * Math.exp(-x * x * .12), ice: (x, z) => ridge(x * .2 + 9, z * .2) * 2.3 - .5 - 1.2 * Math.exp(-x * x * .1),
    desert: (x, z) => { const u = x * .33 + .5 * f2(x * .2, z * .2, 3) * 3, q = u - Math.floor(u); return (q < .72 ? q / .72 : (1 - q) / .28) ** 1.5 * .9 + f2(x * .2 + 4, z * .2, 3) * 1.6 - .9; },
    volcano: (x, z) => { const r = Math.hypot(x, z) + .5 * (f2(x * .8, z * .8) - .5); const c = 3.3 * Math.exp(-r * .62); return Math.min(c, 2.55 - .9 * cl((.45 - r) / .45)) + (ridge(x * .45, z * .45) - .4) * .55 * cl(r * .8); },
    seabed: (x, z) => f2(x * .35, z * .35) * 1.6 + ridge(x * .22 + 3, z * .22) * 1.5 - 1.6, flat: () => 0,
  };
  function mesh(kind) {
    const key = "land_" + kind; if (BUF[key]) return key;
    const N = 230, S = kind === "flat" ? 60 : 34, h = HEIGHT[kind], g = [], q = u => Math.sign(u) * Math.pow(Math.abs(u), 1.7) * S / 2;
    for (let j = 0; j <= N; j++) for (let i = 0; i <= N; i++) { const x = q(i / N * 2 - 1), z = q(j / N * 2 - 1); g.push([x, h(x, z), z]); }
    const nor = g.map(([x, , z]) => { const e = .04; return norm([h(x - e, z) - h(x + e, z), 2 * e, h(x, z - e) - h(x, z + e)]); }), v = new Float32Array(N * N * 36); let k = 0;
    const put = i => { v.set(g[i], k); v.set(nor[i], k + 3); k += 6; };
    for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) { const a = j * (N + 1) + i; put(a); put(a + 1); put(a + N + 1); put(a + N + 1); put(a + 1); put(a + N + 2); }
    upload(key, v); BUF[key + "N"] = N * N * 6; return key;
  }
  function land(kind, t, u) {
    const key = mesh(kind); blend(null); depth(true, true);
    const P = use("land", Object.assign({ VP: CAM.VP, eye: CAM.eye, time: t, sea: 0, water: 0, snow: 99, kind: 1, fogd: .06 }, u));
    attrs(P, BUF[key], [["a", 3, 0], ["b", 3, 3]], 6); gl.drawArrays(gl.TRIANGLES, 0, BUF[key + "N"]);
  }
  function air(t, u) { blend(null); depth(false, false); const P = use("air", Object.assign({ F: CAM.F, U: CAM.U, Rt: CAM.Rt, f: CAM.f, time: t, cloud: .4, water: 0 }, u)); attrs(P, BUF.quad, [["a", 2, 0]], 2); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); }
  // a cloud of moving specks: fn(i, random) -> [x,y,z,r,g,b,a,size]
  function specks(n, seed, fn, test = true) { const v = new Float32Array(n * 8), r = rnd(seed); for (let i = 0; i < n; i++) v.set(fn(i, r), i * 8); points(v, "specks", test); }

  // ---------- the shots ----------
  // each: (s, p, d, t, v): p seconds into the shot of d seconds; v: a number to vary the camera.
  // They return the point(s) that labels and arrows belong to: {at, r, at2}.
  const go = (p, d, fast = .5) => fast * out3(p / Math.min(1.5, d * .5)) + (1 - fast) * cl(p / d);  // quick start, then a steady drift
  function arc(v, k, r0, r1, span = .9, at = [0, 0, 0], el = null) {
    const side = v % 2 ? 1 : -1, az = side * (.75 - span * k) - (v % 3) * .2 - .15, e0 = el ? el[0] : [.12, .32, -.1, .22][v % 4], e1 = el ? el[1] : [.2, .08, .16, .36][v % 4];
    look(add(at, polar(mix(r0, r1, k), az, mix(e0, e1, k))), at, 55, side * .06 * (1 - k));
  }
  const SUN = [-30, 14, 26], DAY = Math.atan2(-30, 26);  // DAY: the side of a planet that is lit
  const PLAN = ["mercury", "venus", "earth", "mars", "jupiter", "saturn", "uranus", "neptune"], PR = [1.5, 2.1, 2.8, 3.6, 5.2, 6.9, 8.4, 9.8], PS = [.09, .14, .15, .12, .38, .32, .24, .23];
  const SHOTS = {
    planet(s, p, d, t, v) {
      if (s.body === "earth") return earthSeen(((s.pick ?? TINT * 3 + v * 3 + (s.cam || 0)) % 8 + 8) % 8, p, d, t, v);
      const b = s.body, k = go(p, d), star = isStar(b), near = v % 4 === 1 ? [3.2, 5.6] : v % 4 === 3 ? [6.6, 3.6] : [7.5, 4.9], z = BODY[b] && BODY[b].ring ? 1.75 : star ? 1.35 : 1;
      const cam = (s.cam || 0) % 4, side = v % 2 ? 1 : -1;
      if (cam === 1) {  // low over the surface, the horizon tilted
        const a = DAY + side * (.15 + .3 * k), e = polar(star ? 1.9 : mix(1.75, 1.5, k), a, .34), f = polar(1, a + side * .95, .12); look(e, mix3(f, [0, 0, 0], .12), 62, side * .2);
      } else if (cam === 2) {  // far off, then rushing in
        const q = inOut(p / Math.min(2.2, d * .6)); look(polar(mix(26, 5.2, q) * z - .05 * p, DAY + side * (1.5 - .9 * q), mix(.6, .1, q)), [0, 0, 0], 55, side * .3 * (1 - q));
      } else arc(v, k, near[0] * z, near[1] * z);
      space(star ? .7 : 1); body(b, [0, 0, 0], b === "comet" ? .42 : 1, t, SUN, b === "comet" ? { amb: .2 } : {}); if (b === "comet") sprite([0, 0, 0], 1.5, [.5, .8, 1], .7, 2);
      if (b === "neutron_star") { const a = t * 2.2, ax = norm([Math.sin(a) * .5, 1, Math.cos(a) * .5]); for (const w of [70, 22]) { line([[0, 0, 0], mul(ax, 9)], w, q => [.5, .75, 1, .5 * (1 - q)]); line([[0, 0, 0], mul(ax, -9)], w, q => [.5, .75, 1, .5 * (1 - q)]); } lines(); }
      if (b === "comet") specks(2600, 8, (i, r) => { const q = (r() + t * .12) % 1, w = .18 + q * 1.5, a = r() * TAU, z2 = Math.sqrt(r()) * w; return [q * 9 + .3, q * 3.2 + Math.cos(a) * z2, -q * 3 + Math.sin(a) * z2, .5, .8, 1, .3 * (1 - q), .07]; });
      if (star) specks(500, 21, (i, r) => { const a = r() * TAU, z = r() * 2 - 1, q = (r() + t * (.06 + .1 * r())) % 1, m = Math.sqrt(1 - z * z), R = 1 + q * 1.6; return [Math.cos(a) * m * R, z * R, Math.sin(a) * m * R, ...BODY[b].glow, .7 * (1 - q), .03]; });
      return { at: [0, 0, 0], r: 1 };
    },
    orbit(s, p, d, t, v) {
      const a = s.center || "sun", b = s.orbiter || s.body || "earth", k = go(p, d), R = 3.1, sp = .8; arc(v, k, 15, 11.8, .8, [0, 0, 0], [.8, .34]); space();
      const A = t * sp + v, pos = [Math.cos(A) * R, 0, Math.sin(A) * R], L = isStar(a) ? [0, 0, 0] : SUN;
      body(a, [0, 0, 0], a === "sun" || isStar(a) ? .85 : 1.05, t, SUN, {}); if (a === "black_hole") { blend(null); sprite([0, 0, 0], 1.6, GOLD, 1, 1.5, .5); }
      line(circle([0, 0, 0], R, [1, 0, 0], [0, 0, 1], A - TAU * .98 * out3(p / 1.6), A), 11, trail(BLUE, 1)); lines(); body(b, pos, a === "sun" || isStar(a) ? .42 : .34, t, L, { amb: .08 });
      return { at: pos, r: .42, at2: [0, 0, 0] };
    },
    magnetic(s, p, d, t, v) {  // the lines of force round a star or a planet
      const b = BODY[s.body] ? s.body : "neutron_star", k = go(p, d, .3), on = out3((p - .2) / 1.8), ax = norm([.28, 1, .1]), A = norm(cross(ax, [0, 0, 1])), B = cross(ax, A); arc(v, k, 13, 10.5, 1, [0, 0, 0], [.18, .3]); space(.8); body(b, [0, 0, 0], 1, t, SUN);
      for (let j = 0; j < 14; j++) { const w = j / 14 * TAU + t * (b === "neutron_star" ? .9 : .25), e = add(mul(A, Math.cos(w)), mul(B, Math.sin(w))); for (const L of [1.9, 3, 4.6]) line(Array.from({ length: 41 }, (_, i) => { const q = mix(.0, Math.PI, i / 40), r = L * Math.sin(q) ** 2; return add(mul(ax, r * Math.cos(q)), mul(e, r * Math.sin(q))); }), 6, q => { const f = (q * 2 - t * .9 + j * .37 + L) % 1, g = f < 0 ? f + 1 : f; return [.45, .75, 1, q <= on ? .22 + .85 * Math.pow(g, 6) : 0]; }); } lines();
      if (b === "neutron_star") for (const g of [1, -1]) line([mul(ax, g), mul(ax, g * 10)], 46, q => [.5, .75, 1, .55 * on * (1 - q)]); lines(); return { at: [0, 0, 0], r: 1.1 };
    },
    system(s, p, d, t, v) {  // the solar system, from above and then from the side
      const k = go(p, d, .35), q = inOut(k); look(polar(mix(21, 27, q), v + .5 * q, mix(1.25, .33, q)), [0, 0, 0]); space(.8); body("sun", [0, 0, 0], .6, t, SUN);
      PR.forEach((R, i) => { const A = t * 1.5 / Math.sqrt(R * R * R) * 2.2 + i * 2.1 + v, on = cl(p * 1.6 - i * .16); line(circle([0, 0, 0], R, [1, 0, 0], [0, 0, 1], A - TAU * on, A, 130), 6, z => [...BLUE, (.12 + .75 * z * z) * on]); });
      lines(); PR.forEach((R, i) => { const A = t * 1.5 / Math.sqrt(R * R * R) * 2.2 + i * 2.1 + v; if (p * 1.6 > i * .16) body(PLAN[i], [Math.cos(A) * R, 0, Math.sin(A) * R], PS[i] * 1.25, t, [0, 0, 0], { amb: .12 }); });
      const i = Math.max(0, PLAN.indexOf(s.body)), A = t * 1.5 / Math.sqrt(PR[i] ** 3) * 2.2 + i * 2.1 + v; return { at: PLAN.includes(s.body) ? [Math.cos(A) * PR[i], 0, Math.sin(A) * PR[i]] : [0, 0, 0], r: PLAN.includes(s.body) ? PS[i] * 1.6 : .9 };
    },
    helix(s, p, d, t, v) {  // the Sun rushing through space with the planets winding round its path
      const k = go(p, d, .4), dir = norm([1, .35, -.5]), A = norm(cross(dir, [0, 1, 0])), B = cross(dir, A); look(add(polar(mix(7, 12, k), mix(-.6, -1.5, k) + (v % 2) * .5, mix(.05, .5, k)), mul(dir, -1.2 * k)), mul(dir, -1.5 * k), 58, .12);
      space(1.1); specks(420, 31, (i, r) => { const q = ((r() * 40 - t * 14) % 40 + 40) % 40 - 22, a = r() * TAU, w = 2 + 9 * Math.sqrt(r()); const c = add(mul(dir, q), add(mul(A, Math.cos(a) * w), mul(B, Math.sin(a) * w))); return [...c, .7, .85, 1, .5, .035]; });
      body("sun", [0, 0, 0], .75, t, SUN); line([mul(dir, -16), [0, 0, 0]], 20, trail([1, .75, .3], .9));
      const n = 6, at = (i, b) => { const R = 1.15 + i * .36, w = 3.2 / Math.sqrt(1 + i * .9), a = (t - b) * w + i * 2.4; return add(mul(dir, -b * 2.6), add(mul(A, Math.cos(a) * R), mul(B, Math.sin(a) * R))); };
      for (let i = 0; i < n; i++) line(Array.from({ length: 90 }, (_, j) => at(i, (1 - j / 89) * 5.5)), 7, trail(i % 2 ? [.4, .8, 1] : [.55, 1, .9], .85)); lines();
      for (let i = 0; i < n; i++) body(PLAN[i], at(i, 0), [.1, .15, .17, .13, .3, .26][i], t, [0, 0, 0], { amb: .15 }); return { at: [0, 0, 0], r: .8 };
    },
    galaxy(s, p, d, t, v) {
      const k = go(p, d, .35), R = 5; look(polar(mix([11, 6.5, 13][v % 3], [8.2, 11, 9][v % 3], k), v * 1.3 + .5 * k, mix([.35, 1.2, .9][v % 3], [.85, .5, .32][v % 3], k)), [0, 0, 0], 55, .1); space(.75); galaxy([0, 0, 0], R, t, { spin: .16 });
      const a = 2.2 - t * .16, me = [Math.cos(a) * R * .45, .03, Math.sin(a) * R * .45]; if (s.place) { sprite(me, .16, GOLD, 1.2, 1.2); line(circle(me, .22 + .12 * ((t * .8) % 1)), 5, [...GOLD, 1 - (t * .8) % 1]); lines(false); }
      return { at: s.place ? me : [0, 0, 0], r: s.place ? .25 : 1.6 };
    },
    collision(s, p, d, t, v) { const k = cl(p / d), q = 5.5 * (1 - inOut(k)) + .9; look(polar(13, v + .4 * k, mix(.5, .9, k)), [0, 0, 0]); space(.8); galaxy([-q, .5, 0], 3.6, t, { spin: .3, look: 0, A: norm([1, .4, 0]) }); galaxy([q, -.5, 0], 3, t, { spin: .3, look: 2, A: [1, 0, 0], B: norm([0, .7, .7]) }); sprite([0, 0, 0], 3.5, [1, .7, .6], .5 * k * k, 2.5); return { at: [0, 0, 0], r: 1.5 }; },
    black_hole(s, p, d, t, v) {
      const k = go(p, d, .35), r = mix([24, 14, 19][v % 3], [13.5, 19, 12][v % 3], k), el = mix([.1, .42, -.16][v % 3], [.2, .12, .07][v % 3], k); look(polar(r, v + .5 * k, el), [0, 0, 0], 55, .18 * (1 - k) + [0, .45, -.35, .2][(v + TINT) % 4]);
      blend(null); depth(false, false); const P = use("hole", { tex: SKY, F: CAM.F, U: CAM.U, Rt: CAM.Rt, f: CAM.f, eye: CAM.eye, time: t, gain: 1.1, c1: HOLE[TINT % 5][0], c2: HOLE[TINT % 5][1] }); attrs(P, BUF.quad, [["a", 2, 0]], 2); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      if (s.victim && BODY[s.victim]) { const q = cl(p / d), a = v + 1.2 + q * 5, R = mix(9, 1.6, q * q), pos = [Math.cos(a) * R, 0, Math.sin(a) * R]; line(Array.from({ length: 60 }, (_, j) => { const z = Math.max(0, q - (1 - j / 59) * .3), a2 = v + 1.2 + z * 5, R2 = mix(9, 1.6, z * z); return [Math.cos(a2) * R2, 0, Math.sin(a2) * R2]; }), 16, trail(GOLD, .9)); lines(false); if (q < .93) body(s.victim, pos, .6 * (1 - q * .6), t, [0, 0, 0], { amb: .3 }); }
      return { at: [0, 0, 0], r: 5.2 };
    },
    gravity(s, p, d, t, v) {  // space bending under something heavy
      const b = s.body || "sun", hole = b === "black_hole", k = go(p, d, .3), g = out3((p - .2) / 1.6) * (hole ? 5.5 : 3.4), N = 34, S = 9, y = (x, z) => -g / Math.sqrt(1 + (x * x + z * z) * (hole ? 1.1 : .42)); look(polar(mix(15, 12, k), v + .7 * k, mix(.62, .36, k)), [0, -1, 0]); space(.7);
      for (let i = 0; i <= N; i++) { const u = mix(-S, S, i / N), fade = q => { const z = mix(-S, S, q), r = Math.hypot(u, z) / S; return [.4, .6, 1, .95 * cl(1.15 - r)]; }; line(Array.from({ length: 49 }, (_, j) => { const z = mix(-S, S, j / 48); return [u, y(u, z), z]; }), 4, fade); line(Array.from({ length: 49 }, (_, j) => { const z = mix(-S, S, j / 48); return [z, y(z, u), u]; }), 4, fade); } lines();
      const c = [0, hole ? -.9 : y(0, 0) + .95, 0]; if (hole) { sprite(c, 1.5, [1, .6, .25], 1, 1.5, .55); blend(null); depth(true, true); body("sun", c, .62, t, SUN, { mode: 5, c: [[0, 0, 0], [0, 0, 0], [0, 0, 0]], glow: 0 }); } else body(b, c, .9, t, SUN);
      const A = t * 1.3, o = [Math.cos(A) * 3.6, 0, Math.sin(A) * 3.6]; o[1] = y(o[0], o[2]) + .25; line(Array.from({ length: 60 }, (_, j) => { const a = A - (1 - j / 59) * 2.6, x = Math.cos(a) * 3.6, z = Math.sin(a) * 3.6; return [x, y(x, z) + .25, z]; }), 8, trail(GOLD)); lines(); body(s.orbiter || "earth", o, .25, t, isStar(b) ? c : SUN, { amb: .15 }); return { at: c, r: 1.05, at2: o };
    },
    compare(s, p, d, t, v) {  // first the small one, filling the picture; then the camera pulls back
      const q = Math.min(60, Math.max(1.05, s.ratio || 3)), R = Math.min(q, 14), k = inOut((p - Math.min(1.3, d * .28)) / Math.min(2, d * .4)), big = [R + 1.5, R * .15, -R * .55], at = mix3([0, 0, 0], [(2 * R + .5) / 2, R * .1, -R * .4], k); look(add(at, polar(mix(5, Math.max(8, R * 4.5 + 3.6), k), -.25 + .25 * k + .03 * p, mix(.1, .14, k))), at); space();
      const L = [-60, 30, 70]; body(s.big || "sun", big, R, t, L); body(s.small || "earth", [0, 0, 0], R === q ? 1 : Math.max(.22, 14 / q), t, isStar(s.big) ? L : L, { amb: .1 }); return { at: [0, 0, 0], r: 1, at2: big, r2: R, k };
    },
    distance(s, p, d, t, v) {  // flying from one to the other along the line between them
      const a = s.from || "earth", b = s.to || "moon", E = [0, 0, 0], F = [0, 2, -26], k = inOut(p / (d * .92)), on = cl(p / (d * .7)); look(add(mix3(E, F, k * .78), [mix(2.1, -1.2, k), mix(.9, .5, k), 5.2]), add(mix3(E, F, cl(k * .9 + .06)), [0, 0, -1.5]), 58, .08 * (1 - k)); space();
      const n = 44; for (let i = 0; i < n * on; i++) { const z = .05 + .9 * i / n; line([mix3(E, F, z), mix3(E, F, z + .011)], 12, [...GOLD, .95]); } lines(); body(a, E, 1, t, SUN); body(b, F, isStar(b) ? 1.8 : 1.15, t, SUN); return { at: E, r: 1, at2: F, r2: 1.2, k };
    },
    travel(s, p, d, t, v) {  // the camera itself flying at enormous speed past worlds
      const sp = 26, z = -p * sp, light = s.vehicle === "light"; look([Math.sin(p * .5) * .8, .3 * Math.sin(p * .7), z], [Math.sin(p * .5 + .5) * 1.2, 0, z - 10], 64, .16 * Math.sin(p * .6)); space(.8);
      const r = rnd(41 + v); for (let i = 0; i < 260; i++) { const a = r() * TAU, w = .9 + 8 * Math.sqrt(r()), q = z - 2 - ((r() * 60 - p * sp * .9) % 60 + 60) % 60, f = cl((z - q) / 8) * cl((62 - (z - q)) / 20); line([[Math.cos(a) * w, Math.sin(a) * w, q], [Math.cos(a) * w, Math.sin(a) * w, q - (light ? 3.4 : 1.6)]], 3.5, [.7, .88, 1, .7 * f]); } lines();
      const L = ["moon", "mars", "jupiter", "saturn", "neptune", "exoplanet"]; for (let i = 0; i < 8; i++) { const q = -26 - i * 40, sd = (i + v) % 2 ? 1 : -1; if (q < z - .5 && q > z - 85) body(L[(i + v) % 6], [sd * 3.9, (i % 3 - 1) * 1.5, q], 1.9, t, [sd * -30, 20, z + 30]); }
      const tip = [.15 * Math.sin(p * 2), -.35, z - 4.2]; if (light) { sprite(tip, .9, [.8, .92, 1], 1.1, 2.5); line([tip, add(tip, [0, -.05, 4])], 46, q => [.6, .85, 1, .8 * (1 - q)]); lines(false); } return { at: [0, .9, z - 8], r: .5 };
    },
    explosion(s, p, d, t, v) {  // the star shakes, swells and blows itself apart
      const b = s.body || "red_star", T = Math.min(1.7, d * .4), q = p - T; const sh = q < 0 ? .04 * cl(p / T) : .16 * Math.exp(-q * 2.5); look(add(polar(q < 0 ? mix(7, 5.4, inOut(p / T)) : mix(6, 15, out3(q / 2.2)) + q * .75, v + p * .1, .22), [Math.sin(p * 61) * sh, Math.cos(p * 53) * sh, 0]), [0, 0, 0]); space(q < 0 ? .8 : 1);
      if (q < 0) body(b, [0, 0, 0], 1 + .3 * Math.pow(p / T, 3) + .02 * Math.sin(p * 40) - .5 * Math.pow(cl((p - T + .25) / .25), 2), t, SUN, { glow: 1 + p / T });
      else { const R = 5.5 * out3(q / 4) + q * .35, cool = cl(q / 4); sprite([0, 0, 0], 22, [1, .9, .8], 1.7 * Math.exp(-q * 5), 2); sprite([0, 0, 0], R * 1.3, [1, .45, .25], .4 * (1 - cool * .6), 1.4);
        specks(9000, 51, (i, r) => { const z = r() * 2 - 1, a = r() * TAU, m = Math.sqrt(1 - z * z), n = f2(a * 1.6 + 5, z * 3 + 5, 4), w = R * (.35 + 1.05 * n * (.6 + .5 * r())), h = r(); const c = h > .6 ? [1, .4, .25] : h > .3 ? [1, .75, .4] : [.35, .7, 1]; return [Math.cos(a) * m * w, z * w, Math.sin(a) * m * w, ...c, .34 * (.25 + .75 * r()) * cl(R / 3 + .15), .035 + .05 * r() + (i % 40 ? 0 : .22)]; });
        for (let i = 0; i < 2; i++) line(circle([0, 0, 0], R * (1.5 + .5 * i), norm([1, .25, 0]), norm([0, .2, 1])), 16 - 6 * i, [.6, .85, 1, .8 * Math.exp(-q * 1.1)]); lines(); if (s.remnant === "black_hole") { sprite([0, 0, 0], 1, GOLD, 1, 1.5, .5); } else if (q > .6) body("neutron_star", [0, 0, 0], .16, t, SUN, { glow: 1.6 }); }
      return { at: [0, 0, 0], r: 1.2 };
    },
    impact(s, p, d, t, v) {  // something falling onto a world
      const b = s.body || "earth", T = Math.min(d * .55, 2.6), q = p - T, dir = norm([.62, .5, .62]), hit = mul(dir, 1), a = add(hit, mul(dir, Math.max(0, -q) * 2.3)), sh = q > 0 ? .09 * Math.exp(-q * 2) : 0; look(add(polar(mix(5.8, 4.4, go(p, d)), .05 + .12 * p / d + (v % 2) * .3, .25), [Math.sin(p * 60) * sh, Math.cos(p * 51) * sh, 0]), [.25, .2, 0]); space(); body(b, [0, 0, 0], 1, t, [20, 14, 40]);
      if (q < 0) { body("asteroid", a, .13, t, [20, 14, 40], { amb: .3, spin: 2 }); line([add(a, mul(dir, 2)), a], 34, trail([1, .5, .2], 1)); lines(); sprite(a, .32, [1, .5, .2], .9 * cl(1 + q / T), 2); }
      else { sprite(hit, 2.6, [1, .8, .6], 1.5 * Math.exp(-q * 2.6), 2.4, 0, true); sprite(hit, .7, [1, .35, .1], 1.2 * Math.exp(-q * .5), 1.8, 0, true); const A = norm(cross(dir, [0, 1, 0])), B = cross(dir, A); for (let i = 0; i < 3; i++) { const w = cl(q * .45 - i * .12) * 1.35; line(circle(mul(dir, Math.cos(w) * 1.02), Math.sin(w) * 1.02, A, B), 13, [1, .5, .25, .9 * (1 - w / 1.35)]); } lines(); specks(900, 61, (i, r) => { const z = add(dir, [(r() - .5) * 1.5, (r() - .5) * 1.5, (r() - .5) * 1.5]), w = q * (.3 + r()) * .9; return [...add(hit, mul(z, w)), 1, .55, .25, .8 * Math.exp(-q * .7), .03]; }); } return { at: hit, r: .3 };
    },
    belt(s, p, d, t, v) { const k = go(p, d, .3); look([mix(-1.5, 2, k), mix(.8, .25, k), mix(6, 2.5, k) - p * .3], [0, .1, -4], 58, .1); space(); body(s.body && !/asteroid/.test(s.body) ? s.body : "sun", [3, 2.4, -46], 2.6, t, SUN); const r = rnd(71 + v); for (let i = 0; i < 46; i++) body("asteroid", [(r() - .5) * 13, (r() - .5) * 6, 1.5 - r() * 26], .1 + .55 * Math.pow(r(), 3), t, [9, 8, 6], { spin: .3 + r(), phase: r() * 9, tilt: r() * 3, amb: .05 }); specks(900, 72, (i, r) => [(r() - .5) * 22, (r() - .5) * 8, 4 - r() * 34, .7, .62, .55, .5, .025]); return { at: [0, .1, -4], r: .6 }; },
    layers(s, p, d, t, v) {  // cut open, to see what is inside
      const b = BODY[s.body] ? s.body : "earth", k = go(p, d, .35), open = out3((p - .3) / .9); look(polar(mix(6.6, 4.5, k), .78 + .25 * Math.sin(p * .35), .42), [0, 0, 0]); space(); const inner = { earth: [[.82, [.95, .32, .1]], [.55, [1, .55, .12]], [.28, [1.3, 1.05, .6]]], moon: [[.9, [.5, .42, .38]], [.35, [.9, .45, .2]]], io: [[.93, [1.3, .5, .12]], [.8, [.75, .36, .18]], [.4, [1.2, .85, .4]]], europa: [[.93, [.12, .35, .75]], [.82, [.5, .42, .38]], [.3, [.9, .5, .25]]], enceladus: [[.9, [.12, .4, .8]], [.72, [.45, .42, .4]]], jupiter: [[.8, [.8, .6, .45]], [.5, [.55, .6, .75]], [.2, [.9, .6, .35]]], sun: [[.75, [1.2, .7, .25]], [.45, [1.3, 1, .5]], [.22, [1.4, 1.3, 1]]] }[b] || [[.82, [.6, .4, .28]], [.5, [.95, .5, .18]], [.25, [1.2, .9, .5]]];
      body(b, [0, 0, 0], 1, t, [10, 12, 40], { cut: open > .05 ? 1 : 0, tilt: 0, spin: 0, amb: .12 }); if (open > .05) inner.forEach(([r, c], i) => body(b, [0, 0, 0], r, t, SUN, { mode: 5, c: [c, mul(c, .6), c], cut: i < inner.length - 1 ? 1 : 0, tilt: 0, spin: 0, glow: 0 })); return { at: [0, 0, 0], r: 1, marks: inner.map(([r], i) => mul(norm([1, .12 + i * .1, 1]), (r + (inner[i + 1] ? inner[i + 1][0] : 0)) / 2)) };
    },
    nebula(s, p, d, t, v) { const k = go(p, d, .25); look([mix(-2, 2, k), mix(.6, -.3, k), mix(10, 5.5, k)], [0, 0, -3], 58, .1); space(1.5); const cs = [[.9, .35, .5], [.3, .6, .95], [.95, .65, .35], [.5, .35, .9]];
      const gas = (x, y) => f2(x * .22 + 9 + f2(y * .3 + 3, x * .3 + v, 3) * 1.6, y * .22 + v + f2(x * .3 + v, y * .3 + 7, 3) * 1.6, 5);  // folded noise: wisps, not blobs
      specks(5200, 81 + v, (i, r) => { const x = (r() - .5) * 15, y = (r() - .5) * 19, n = gas(x, y), h = cl(f2(x * .16 + 30, y * .16 + v, 2) * 1.8 - .4) * 2.99, j = Math.floor(h), c = mix3(cs[(j + v) % 4], cs[(j + 1 + v) % 4], h - j); return [x, y, (n - .5) * 8 - 3, ...c, .05 * cl((n - .36) * 5), 1.5 + 1.5 * r()]; });
      specks(9000, 83 + v, (i, r) => { const x = (r() - .5) * 15, y = (r() - .5) * 19, n = gas(x, y), rim = Math.exp(-Math.pow((n - .52) * 26, 2)); return [x, y, (n - .5) * 8 - 2.8, 1, .75, .62, .13 * rim, .12 + .3 * r()]; });
      specks(500, 82, (i, r) => [(r() - .5) * 15, (r() - .5) * 16, r() * 8 - 8, .9, .95, 1, .9, .02 + .05 * Math.pow(r(), 4)]); return { at: [0, 0, 0], r: 1.2 }; },
    universe(s, p, d, t, v) { const k = go(p, d, .3), z = mix(6, -4, k); look([mix(1, -1, k), .4, z], [0, 0, z - 10], 60, .12); space(.5); specks(5200, 91, (i, r) => { let x = (r() - .5) * 30, y = (r() - .5) * 34, q = -r() * 40 + 4; const n = f2(x * .25 + 20, y * .25 + q * .25 + 20, 4); return [x, y, q, .65 + .35 * r(), .75, 1, .9 * cl((n - .42) * 7), .03 + .06 * r()]; }); const r = rnd(92 + v); for (let i = 0; i < 12; i++) galaxy([(r() - .5) * 9, (r() - .5) * 12, 1 - r() * 22], .5 + r() * .9, t, { look: i, stars: 0, A: norm([r() - .5, r() - .5, r() - .5]), B: norm([r() - .5, r(), r()]) }); return { at: [0, 0, z - 8], r: 1 }; },
    // ---------- Earth ----------
    globe(s, p, d, t, v) {  // the Earth turns to a place and the camera dives towards it
      const lat = (s.lat || 0) * Math.PI / 180, lon = (s.lon ?? 20) * Math.PI / 180, has = s.lat != null && s.lon != null, k = inOut(p / Math.min(2.6, d * .6));
      const dirLocal = [-Math.cos(lat) * Math.cos(lon), Math.sin(lat), Math.cos(lat) * Math.sin(lon)];
      const az = Math.atan2(dirLocal[0], dirLocal[2]) + (1 - k) * 1.9 * (v % 2 ? 1 : -1), el = has ? lat * k * .9 : .25; look(polar(mix([6.4, 9, 5, 7.5][(TINT + v) % 4], has ? (s.path ? 3 + 1.6 * (s.span || .3) : [3, 2.7, 3.3][TINT % 3]) : 4.6, k) - .06 * p, az, el + [0, .7, -.5, .3][(TINT + v) % 4] * (1 - k)), [0, 0, 0], 55, [.0, .25, -.3, .15][(TINT + v) % 4] * (1 - k)); space(); const L = add(polar(40, az + [.6, -.55, .8, -.3][(TINT + v) % 4], [.5, .25, .15, .7][TINT % 4]), [0, 0, 0]); body("earth", [0, 0, 0], 1, 0, L, { tilt: 0, amb: .07, phase: 0, air: has ? mix(.9, .3, k) : .8 });
      if (has && s.path && s.path.length > 1) {  // a river, a storm track, a migration: drawn from its first place to its last
        const at = ([la, lo]) => { la *= Math.PI / 180; lo *= Math.PI / 180; return [-Math.cos(la) * Math.cos(lo), Math.sin(la), Math.cos(la) * Math.sin(lo)]; }, P = s.path.map(at), n = P.length - 1, q = cl((p - 1.1) / Math.max(1.5, d - 2.2)) * n, spot = u => { const i = Math.min(n - 1, Math.floor(u)); return mul(norm(add(mul(P[i], 1 - (u - i)), mul(P[i + 1], u - i))), 1.008); };
        if (q > 0) { line(Array.from({ length: 80 }, (_, j) => spot(q * j / 79)), 13, [...GOLD, .95]); const e = spot(q), N = norm(e), A = norm(cross(N, [0, 1, .01])); line(circle(e, .02 + .05 * ((p * 1.1) % 1), A, cross(N, A)), 6, [...CORAL, 1 - (p * 1.1) % 1]); lines(); sprite(e, .06, CORAL, 1.6, 1); } return { at: mul(P[0], 1.005), r: .16 };
      }
      const m = mul(dirLocal, 1.005); if (has && k > .7) { const N = norm(dirLocal), A = norm(cross(N, [0, 1, .01])), B = cross(N, A), q = (p * .9) % 1; sprite(m, .05, CORAL, 1.5, 1); line(circle(m, .04 + .12 * q, A, B), 7, [...CORAL, 1 - q]); line(circle(m, .07, A, B), 6, [...CORAL, .9]); lines(); } return { at: has ? m : [0, 0, 0], r: has ? .16 : 1 };
    },
    volcano(s, p, d, t, v) {
      const k = go(p, d, .3), az = v * 1.4 + .55 * k; look(add(polar(mix(9.5, 6.2, k), az, mix(.2, .42, k)), [0, 1, 0]), [0, 2.1, 0], 58); const Ld = norm([-.6, .28, -.5]), fog = [.2, .12, .12]; air(t, { Ld, top: [.07, .06, .1], hor: [.45, .2, .13], sunc: [1, .5, .25], cloud: .75 }); land("volcano", t, { Ld, fog, c1: [.16, .13, .12], c2: [.09, .075, .075], c3: [.4, .35, .3], sunc: [.9, .55, .4], kind: 3, fogd: .05 });
      sprite([0, 2.2, 0], 2.8, [1, .35, .08], .7 + .15 * Math.sin(t * 7), 2); specks(900, 101, (i, r) => { const a = r() * TAU, q = (r() + t * (.35 + .2 * r())) % 1, T = q * 2.4, w = (.3 + r() * .9), h = 3.4 + 2.6 * r(); return [Math.cos(a) * w * T * .7, 1.9 + h * T - 2.6 * T * T, Math.sin(a) * w * T * .7, 1, .42 + .3 * r(), .1, 1.1 * (1 - q), .045 + .05 * r()]; }); specks(420, 102, (i, r) => { const q = (r() + t * .07) % 1, a = r() * TAU, w = .25 + q * 2.6; return [Math.cos(a) * w * r() + q * 1.5, 2.2 + q * 6, Math.sin(a) * w * r(), .42 * (1 - q) + .07, .16, .13, .16 * (1 - q), .6 + 2 * q]; }); return { at: [0, 2.4, 0], r: .7 };
    },
    mountain(s, p, d, t, v) { scape("mountain", p, d, t, v, { Ld: [.7, .5, .3], top: [.16, .36, .68], hor: [.68, .78, .9], sunc: [1.15, 1, .82], c1: [.3, .32, .22], c2: [.3, .27, .25], c3: [.95, .97, 1], snow: 1.1 }); return { at: [0, 1.6, -6], r: .9 }; },
    ice(s, p, d, t, v) { scape("ice", p, d, t, v, { Ld: [-.6, .55, .45], top: [.2, .42, .62], hor: [.72, .85, .95], sunc: [1.1, 1.02, .95], c1: [.8, .9, .98], c2: [.3, .58, .78], c3: [1, 1, 1], snow: .6 }); snow(t, 900); return { at: [0, .9, -6], r: .9 }; },
    desert(s, p, d, t, v) { scape("desert", p, d, t, v, { Ld: [.7, .26, -.4], top: [.3, .42, .62], hor: [.96, .72, .48], sunc: [1.25, .92, .6], c1: [.82, .52, .28], c2: [.62, .36, .18], c3: [1, .8, .5], kind: 2 }); specks(500, 111, (i, r) => [((r() * 20 + t * 2.4) % 20) - 10, r() * 1.6, 4 - r() * 18, 1, .75, .45, .12, .05]); return { at: [0, .6, -6], r: .9 }; },
    ocean(s, p, d, t, v) {
      const k = go(p, d, .25), st = s.look === "storm", Ld = norm([v % 2 ? .14 : -.12, st ? .9 : .13, -1]); look([mix(-1, 1, k), mix(1.6, .75, k), 6 - p * .5], [0, .5, -8], 60, .05 * Math.sin(t * .8)); const hor = st ? [.36, .42, .48] : [.95, .66, .45]; air(t, { Ld, top: st ? [.12, .15, .2] : [.2, .36, .6], hor, sunc: st ? [.3, .33, .36] : [1.2, .8, .5], cloud: st ? 1 : .5 });
      land("flat", t * (st ? 1.7 : 1), { sea: 1, kind: 4, Ld, fog: hor, c1: st ? [.05, .1, .13] : [.02, .12, .2], c2: [.1, .4, .42], c3: [1, 1, 1], sunc: st ? [.16, .18, .2] : [1.3, .9, .55], fogd: .035 }); if (st) { rain(t); if (Math.sin(t * 2.3) > .97) sprite([0, 6, -20], 30, [.7, .8, 1], .8, 1); } return { at: [0, .6, -8], r: 1 };
    },
    underwater(s, p, d, t, v) {
      const k = go(p, d, .25), deep = s.look === "deep"; look([mix(-1.5, 1.5, k), mix(2.2, 1.1, k), 7 - p * .55], [0, mix(1.6, .7, k), -4], 60, .06 * Math.sin(t * .5)); const fog = deep ? [.006, .03, .06] : [.02, .2, .32]; const Ld = norm([.15, 1, -.3]); air(t, { water: 1, Ld, top: deep ? [.02, .09, .16] : [.14, .55, .7], hor: fog, sunc: deep ? [.04, .1, .14] : [.5, .85, .9], cloud: 0 }); land("seabed", t, { Ld, fog, c1: [.5, .55, .45], c2: [.2, .28, .3], c3: [1, 1, 1], sunc: deep ? [.12, .25, .32] : [.6, .95, 1], water: 1, fogd: deep ? .17 : .1 });
      specks(700, 121, (i, r) => [((r() * 14 + Math.sin(t * .3 + i) * .3) % 14) - 7, (r() * 6 + t * .08) % 6, 6 - r() * 14, .7, .95, 1, deep ? .5 : .35, .02 + .03 * r()]); if (deep) specks(60, 122, (i, r) => [(r() - .5) * 10 + Math.sin(t * .4 + i), r() * 5, 4 - r() * 9, .3, 1, .9, .6 + .5 * Math.sin(t * 2 + i * 3), .09]); return { at: [0, 1.2, -4], r: .9 };
    },
    hurricane(s, p, d, t, v) { const k = go(p, d, .35); look(polar(mix(12, 6.5, k), v + .4 * k, mix(1.1, .62, k)), [0, 0, 0], 58); air(t, { Ld: norm([.5, .5, -.6]), top: [.05, .1, .2], hor: [.35, .5, .65], sunc: [.9, .9, .9], cloud: 0 }); land("flat", t, { sea: 1, kind: 4, Ld: norm([.5, .6, -.6]), fog: [.35, .5, .65], c1: [.02, .1, .18], c2: [.05, .2, .25], c3: [1, 1, 1], sunc: [.5, .5, .5], fogd: .025 }); for (let i = 0; i < 5; i++) disk([0, .5 + i * .16, 0], 6.4 - i * .45, [1, 0, 0], [0, 0, 1], { kind: 2, time: t * .55 + i * .05, alpha: .75, c1: [1, 1, 1], c2: [.42, .5, .6], c3: [1, 1, 1] }, "alpha"); return { at: [0, 1, 0], r: .5 }; },
  };
  // eight ways to look at the Earth
  function earthSeen(n, p, d, t, v) {
    const k = go(p, d, .4), side = v % 2 ? 1 : -1, O = [0, 0, 0], sun = (az, el) => polar(45, az, el); let L, o = {};
    if (n === 1) {  // over the horizon while the Sun comes up behind it
      const a = side * (.2 + .22 * k); look(polar(1.62, a, .3), polar(1.12, a + side * .75, .42), 60, side * .16); L = sun(a + side * (2.42 - .12 * k), .1); space(.8); sprite(mul(norm(L), 30), 11, [1, .72, .42], .9, 3); sprite(mul(norm(L), 30), 2.6, [1, .95, .85], 1.2, 1.4);
    } else if (n === 2) {  // the night side: cities, and a thin crescent of day
      const a = side * (.5 - .5 * k); look(polar(mix(5.6, 4.3, k), a, .18), O, 55, side * .1); L = sun(a + side * 2.35, .25); space(.9); o = { air: .55, amb: .05 };
    } else if (n === 3) {  // from the Moon
      const a = side * (.16 - .3 * k); look(polar(9, a, .1), [0, -.25, 0], 42, 0); L = sun(a + side * 1.0, .45); space(.8); body("earth", [0, .15, 0], .95, t, L, {}); body("moon", polar(5.6, a, -.72), 3.35, t, L, { spin: .02, phase: v }); return { at: [0, .15, 0], r: .95 };
    } else if (n === 4) {  // from above the pole
      const a = side * 1.1 * k + v; look(polar(mix(5.4, 4.2, k), a, 1.12), O, 55, side * .3); L = sun(a + .8, .5); space();
    } else if (n === 5) {  // so near that it doesn't fit
      const a = side * (.3 - .35 * k), r = add(O, mul([Math.cos(a), 0, -Math.sin(a)], side * .85)); look(add(polar(mix(3.1, 2.7, k), a, .12), r), r, 55, side * .12); L = sun(a + side * .75, .35); space();
    } else if (n === 6) {  // small and alone, the Moon going round
      const a = side * (.9 - .7 * k); look(polar(mix(8, 11.5, k), a, .25), O, 55, side * .12 * (1 - k)); L = sun(a + side * .75, .3); space(1.25); const m = t * .35 + v; body("moon", [Math.cos(m) * 2.6, .35 * Math.sin(m), Math.sin(m) * 2.6], .27, t, L, {}); line(circle(O, 2.6, [1, 0, 0], norm([0, .13, 1]), m - 4, m), 5, trail(BLUE, .6)); lines();
    } else if (n === 7) {  // half day, half night
      const a = side * (.7 - .6 * k); look(polar(mix(6.4, 4.6, k), a, -.08 + .2 * k), O, 55, side * .22); L = sun(a - side * 1.5, .12); space(.95);
    } else { arc(v, k, 7.2, 4.8); L = add(mul(norm(sub(CAM.eye, O)), 30), mul(CAM.Rt, side * 20)); L[1] += 14; space(); }
    body("earth", O, 1, t, L, o); return { at: O, r: 1 };
  }
  function scape(kind, p, d, t, v, o) {
    const k = go(p, d, .2), z = 9 - p * .75, x = mix(-.8, .8, k) * (v % 2 ? 1 : -1), g = Math.max(HEIGHT[kind](x, z), HEIGHT[kind](x, z - 1.5), HEIGHT[kind](x, z + 1)); look([x, g + mix(1.7, .95, k), z], [x * .3, g * .4 + .9, z - 9], 60, .05 * Math.sin(p * .6)); const Ld = norm(o.Ld); air(t, { Ld, top: o.top, hor: o.hor, sunc: o.sunc, cloud: .45 }); land(kind, t, { Ld, fog: o.hor, c1: o.c1, c2: o.c2, c3: o.c3, sunc: o.sunc, snow: o.snow ?? 99, kind: o.kind || 1, fogd: .05 });
  }
  const snow = (t, n) => specks(n, 131, (i, r) => [((r() * 12 + t * .8) % 12) - 6 + CAM.eye[0], CAM.eye[1] + 4 - (r() * 8 + t * (.8 + r())) % 8, CAM.eye[2] - r() * 9, 1, 1, 1, .6, .025]);
  const rain = t => { const r = rnd(141); for (let i = 0; i < 260; i++) { const x = CAM.eye[0] + (r() - .5) * 9, z = CAM.eye[2] - .8 - r() * 8, y = CAM.eye[1] + 5 - (r() * 10 + t * 13) % 10; line([[x, y, z], [x - .07, y - .5, z]], 2.5, [.6, .7, .8, .35]); } lines(false); };

  // ---------- solid things, for the explanations (explain3d.js) ----------
  const tris = (key, v, dyn) => { upload(key, v instanceof Float32Array ? v : new Float32Array(v), dyn); BUF[key + "N"] = v.length / 6; return key; };
  const quad4 = (v, a, b, c, d, A, B, C, D) => v.push(...a, ...A, ...b, ...B, ...c, ...C, ...c, ...C, ...b, ...B, ...d, ...D);
  const MESH = {
    ball: () => { const v = [], n = 22, P = (i, j) => { const a = j / n * TAU, b = i / (n / 2) * Math.PI; return [Math.sin(b) * Math.cos(a), Math.cos(b), Math.sin(b) * Math.sin(a)]; }; for (let i = 0; i < n / 2; i++) for (let j = 0; j < n; j++) { const a = P(i, j), b = P(i + 1, j), c = P(i, j + 1), d = P(i + 1, j + 1); quad4(v, a, b, c, d, a, b, c, d); } return v; },
    cone: k => { const v = [], n = 40, q = k === "cone" ? 0 : 1, sl = q ? 0 : .5, at = (j, y, r) => [Math.cos(j / n * TAU) * r, y, Math.sin(j / n * TAU) * r]; for (let j = 0; j < n; j++) { const A = norm(at(j, sl, 1)), B = norm(at(j + 1, sl, 1)); quad4(v, at(j, 1, q), at(j, -1, 1), at(j + 1, 1, q), at(j + 1, -1, 1), A, A, B, B); for (const y of [-1, 1]) if (y < 0 || q) v.push(0, y, 0, 0, y, 0, ...at(j, y, 1), 0, y, 0, ...at(j + 1, y, 1), 0, y, 0); } return v; },
  };
  MESH.cyl = MESH.cone;
  function rbox(w, h, d, r, key) {  // a box with round edges
    key = key || `rb${w.toFixed(2)}_${h.toFixed(2)}_${d.toFixed(2)}_${r.toFixed(2)}`; if (BUF[key] && !key.startsWith("dyn")) return key;
    r = Math.min(r, w / 2, h / 2, d / 2); const H = [w / 2, h / 2, d / 2], v = [], cuts = m => { const o = []; for (let i = 0; i <= 5; i++) o.push(-m + r * (1 - Math.cos(i / 5 * Math.PI / 2))); return o.concat(o.slice().reverse().map(x => -x)); };
    for (let ax = 0; ax < 3; ax++) for (const sg of [-1, 1]) { const u = (ax + 1) % 3, x = (ax + 2) % 3, U_ = cuts(H[u]), X_ = cuts(H[x]), P = (i, j) => { const p = [0, 0, 0]; p[ax] = sg * H[ax]; p[u] = U_[i]; p[x] = X_[j]; const q = p.map((c, m) => cl(c, -H[m] + r, H[m] - r)), n = norm(sub(p, q)); return [add(q, mul(n, r)), n]; };
      for (let i = 0; i < U_.length - 1; i++) for (let j = 0; j < X_.length - 1; j++) { const a = P(i, j), b = P(i + 1, j), c = P(i, j + 1), e = P(i + 1, j + 1); quad4(v, a[0], b[0], c[0], e[0], a[1], b[1], c[1], e[1]); } }
    return tris(key, v, key.startsWith("dyn"));
  }
  function tube(pts, r, key = "dyn_tube", n = 12) {  // a bent pipe; r: a number or r(k) along it
    const v = [], R = typeof r === "function" ? r : () => r, m = pts.length - 1; let A = null; const ring = pts.map((p, i) => { const T = norm(sub(pts[Math.min(m, i + 1)], pts[Math.max(0, i - 1)])); A = A ? norm(sub(A, mul(T, dot(A, T)))) : norm(cross(T, Math.abs(T[1]) > .9 ? [1, 0, 0] : [0, 1, 0])); const B = cross(T, A); return Array.from({ length: n + 1 }, (_, j) => { const w = j / n * TAU, N = add(mul(A, Math.cos(w)), mul(B, Math.sin(w))); return [add(p, mul(N, R(i / m))), N]; }); });
    for (let i = 0; i < m; i++) for (let j = 0; j < n; j++) { const a = ring[i][j], b = ring[i + 1][j], c = ring[i][j + 1], e = ring[i + 1][j + 1]; quad4(v, a[0], b[0], c[0], e[0], a[1], b[1], c[1], e[1]); } return tris(key, v, true);
  }
  const ACC = [[.35, .8, 1], [1, .7, .35], [.75, .6, 1], [.35, 1, .8], [1, .55, .5]];
  // o: {at, s: size or [x,y,z], X, Y, Z: its own axes, col, gloss, emis, alpha, glass}
  function solid(key, o) {
    if (!BUF[key] && MESH[key]) tris(key, MESH[key](key));
    const s = Array.isArray(o.s) ? o.s : [o.s ?? 1, o.s ?? 1, o.s ?? 1], A = o.X || [1, 0, 0], B = o.Y || [0, 1, 0], C = o.Z || cross(A, B), clear = o.glass || (o.alpha ?? 1) < 1; blend(clear ? "alpha" : null); depth(true, !clear);
    const P = use("solid", { VP: CAM.VP, C: o.at || [0, 0, 0], M: new Float32Array([...mul(A, s[0]), ...mul(B, s[1]), ...mul(C, s[2])]), Q: new Float32Array([...mul(A, 1 / s[0]), ...mul(B, 1 / s[1]), ...mul(C, 1 / s[2])]), eye: CAM.eye, tex: SKY, col: o.col || [1, 1, 1], accent: ACC[TINT % 5], gloss: o.gloss ?? .6, emis: o.emis || 0, alpha: o.alpha ?? 1, glass: o.glass ? 1 : 0 });
    attrs(P, BUF[key], [["a", 3, 0], ["b", 3, 3]], 6); gl.drawArrays(gl.TRIANGLES, 0, BUF[key + "N"]);
  }
  const axes = Y => { Y = norm(Y); const X = norm(cross(Y, Math.abs(Y[2]) > .9 ? [1, 0, 0] : [0, 0, 1])); return { X, Y, Z: cross(X, Y) }; };
  function rod(a, b, r, o) { const d = sub(b, a), l = len(d); if (l > .01) solid("cyl", Object.assign({ at: mul(add(a, b), .5), s: [r, l / 2, r] }, axes(d), o)); }
  function arrow3(a, b, k, r, o) { if (k <= 0) return; const d = sub(b, a), l = len(d) * k, n = norm(d), h = Math.min(l, r * 4.6), e = add(a, mul(n, l)), m = add(a, mul(n, l - h)); rod(a, m, r, o); solid("cone", Object.assign({ at: mul(add(m, e), .5), s: [r * 2.3, h / 2, r * 2.3] }, axes(n), o)); }
  function geo(v, o = {}) {  // v: 10 numbers a corner: place, normal, colour, glow
    if (!v.length) return; const clear = (o.alpha ?? 1) < 1; blend(clear ? "alpha" : null); depth(true, !clear); const b = upload("dyn_geo", new Float32Array(v), true), P = use("geo", { VP: CAM.VP, eye: CAM.eye, alpha: o.alpha ?? 1, time: o.t || 0, rock: o.rock ?? 1 });
    attrs(P, b, [["a", 3, 0], ["b", 3, 3], ["c", 3, 6], ["e", 1, 9]], 10); gl.drawArrays(gl.TRIANGLES, 0, v.length / 10);
  }
  const CUTS = {};
  function cutout(key, make, c, Rt, U, thick, layers = 14) {  // make(): a canvas; remade when the key's text changes
    const [name, ver] = Array.isArray(key) ? key : [key, 1]; let q = CUTS[name];
    if (!q || q.ver !== ver) { const im = make(); q = CUTS[name] = { t: (q && q.t) || gl.createTexture(), ver }; gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, q.t); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, im); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); }
    const N = norm(cross(Rt, U)), f = dot(N, sub(CAM.eye, c)) < 0 ? -1 : 1;
    for (let i = 0; i <= layers; i++) { const last = i === layers; blend(last ? "alpha" : null); depth(true, true); const P = use("cut", { VP: CAM.VP, C: add(c, mul(N, f * thick * (i / layers - .5))), U, Rt, tex: q.t, shade: .3 + .32 * i / layers, front: last ? 1 : 0, lift: .25 }); attrs(P, BUF.quad, [["a", 2, 0]], 2); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); }
  }
  // draws the things, and their reflection in a dark shining floor at height y
  function floor(y, t, things) {
    const C0 = CAM, m = new Float32Array(CAM.VP); for (let r = 0; r < 4; r++) { m[12 + r] += 2 * y * m[4 + r]; m[4 + r] *= -1; }
    CAM = Object.assign({}, C0, { VP: m, eye: [C0.eye[0], 2 * y - C0.eye[1], C0.eye[2]], U: [C0.U[0], -C0.U[1], C0.U[2]] }); things(true); CAM = C0;
    blend("alpha"); depth(true, true); const P = use("floor", { VP: CAM.VP, C: [0, y, 0], R: 24, col: mul(ACC[TINT % 5], .045), accent: ACC[TINT % 5], time: t }); attrs(P, BUF.quad, [["a", 2, 0]], 2); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); things(false);
  }
  const STUDIO = [[[.015, .05, .10], [.04, .17, .25]], [[.05, .04, .07], [.2, .13, .11]], [[.04, .03, .10], [.14, .11, .28]], [[.01, .06, .07], [.03, .2, .19]], [[.05, .03, .08], [.2, .1, .14]]];
  function studio(t, earth, shift = 0) {  // what is behind: the sky of space, or a deep soft light, with dust floating
    const c = STUDIO[(TINT + shift) % 5]; if (!earth) space(.6); else air(t, { Ld: norm([-.4, .5, -.7]), top: c[0], hor: c[1], sunc: mul(c[1], .9), cloud: 0 });
    specks(130, 151, (i, r) => [(r() - .5) * 16 + .4 * Math.sin(t * .3 + i), (r() * 12 + t * .12) % 12 - 6, 5 - r() * 14, ...ACC[TINT % 5], .10 + .22 * r(), .03 + .07 * r() * r()]);
  }
  function stage(fn, t, fac = 1) {  // fn draws with the things above; the picture comes back as a canvas
    if (!gl || failed) return null; target(); FAC = fac; gl.bindFramebuffer(gl.FRAMEBUFFER, FBO); gl.viewport(0, 0, Math.round(GW * FAC), Math.round(GH * FAC)); depth(true, true); gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); LV = []; NEAR = 1; gl.depthFunc(gl.LEQUAL); try { fn(); } finally { NEAR = 0.1; gl.depthFunc(gl.LESS); } finish(); return cv;
  }
  function finish() {
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, GW, GH); blend(null); depth(false, false);
    const P = use("post", { tex: FTEX, d: [1 / GW, 1 / GH], fac: FAC }); attrs(P, BUF.quad, [["a", 2, 0]], 2); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }
  // for shots kept in files of their own (country3d.js): their shaders and pictures, and how near things may come
  const raw = { shader: (name, src) => { if (SH[name]) throw new Error("there is a shader called " + name); SH[name] = src; }, use, attrs, upload, tris, blend, depth, buf: k => BUF[k], gl: () => gl, vp: () => CAM.VP, near: v => { NEAR = v; },
    picture: im => { const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, t); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, im); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); return t; } };
  const KIT3 = { raw, stage, studio, floor, solid, rbox, tube, rod, arrow3, geo, cutout, look, polar, at2d, body, sprite, disk, galaxy, line, lines, circle, specks, air, land, space, isStar, eye: () => CAM.eye, axis: () => CAM, accent: () => ACC[TINT % 5], tint: () => TINT, add, sub, mul, norm, cross, dot, mix3, rnd, SUN };

  // ---------- outside ----------
  async function setup(o) {  // o: {scale, textures: {name: url}, variant}
    if (failed) return false;
    try {
      if (gl && o.scale) { GW = cv.width = Math.round(CW * o.scale); GH = cv.height = Math.round(CH * o.scale); if (SKY) return true; }
      if (!gl) {
        cv = document.createElement("canvas"); GW = cv.width = Math.round(CW * (o.scale || .75)); GH = cv.height = Math.round(CH * (o.scale || .75));
        gl = cv.getContext("webgl", { antialias: false, alpha: false, preserveDrawingBuffer: true }); if (!gl) throw new Error("no WebGL");
        const sph = n => { const v = [], P = (i, j) => { const a = j / n * TAU * 1, b = i / (n / 2) * Math.PI; return [Math.sin(b) * Math.cos(a), Math.cos(b), Math.sin(b) * Math.sin(a)]; }; for (let i = 0; i < n / 2; i++) for (let j = 0; j < n; j++) { const a = P(i, j), b = P(i + 1, j), c = P(i, j + 1), d = P(i + 1, j + 1); v.push(...a, ...b, ...c, ...c, ...b, ...d); } return new Float32Array(v); };
        for (const [k, n] of [["big", 120], ["small", 36]]) { const v = sph(n); upload(k, v); BUF[k + "N"] = v.length / 3; } upload("quad", new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]));
      }
      const tex = (img, w, h) => { const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, t); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true); img ? gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img) : gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE); return t; };
      for (const [k, url] of Object.entries(o.textures || {})) { if (TEX[k]) continue; try { const im = new Image(); if (!url.startsWith("data:")) im.crossOrigin = "anonymous"; im.src = url; await im.decode(); TEX[k] = tex(im); } catch (e) { console.log("no texture " + k); } }
      TINT = o.variant || 0;
      const EXO = [[[.2, .65, .62], [.1, .3, .45], [.75, .95, .8], [.3, .9, .8]], [[.72, .4, .22], [.4, .16, .1], [.98, .8, .55], [1, .6, .35]], [[.42, .36, .78], [.18, .14, .42], [.8, .76, 1], [.6, .55, 1]], [[.24, .42, .78], [.08, .16, .4], [.8, .9, 1], [.4, .65, 1]], [[.62, .56, .34], [.32, .24, .16], [.95, .9, .7], [.9, .8, .5]]][TINT % 5];
      BODY.exoplanet.c = EXO.slice(0, 3); BODY.exoplanet.atm = EXO[3];  // a planet nobody has seen: another one in every video
      const looks = [[[.09, .13, .34], [.35, .2, .5], [.015, .02, .07]], [[.06, .2, .3], [.5, .28, .2], [.01, .025, .06]], [[.2, .1, .3], [.15, .35, .6], [.02, .012, .06]], [[.08, .12, .24], [.5, .2, .3], [.01, .015, .05]], [[.05, .16, .26], [.2, .45, .45], [.008, .02, .05]]], c = looks[TINT % looks.length];
      SKY = tex(null, 2048, 1024); const fb = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, fb); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, SKY, 0); gl.viewport(0, 0, 2048, 1024); blend(null); depth(false, false); const P = use("neb", { c1: c[0], c2: c[1], c3: c[2], seed: TINT * 3.7 + 2 }); attrs(P, BUF.quad, [["a", 2, 0]], 2); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      return true;
    } catch (e) { failed = true; console.log("3D is not available: " + e.message); return false; }
  }
  // Draws the shot; returns {canvas, anchors...} or null if 3D isn't possible
  function draw(s, p, d, t, v) {
    const f = SHOTS[s.shot]; if (!gl || failed || !f) return null; SEEN = v || 0;
    target(); FAC = HEAVY[s.shot] || 1; gl.bindFramebuffer(gl.FRAMEBUFFER, FBO); gl.viewport(0, 0, Math.round(GW * FAC), Math.round(GH * FAC)); depth(true, true); gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); LV = [];
    const a = f(s, Math.max(0, p), Math.max(.5, d), t, v), o = { canvas: cv, k: a.k };
    finish();
    for (const [n, w] of [["at", a.r || 1], ["at2", a.r2 || a.r || 1]]) if (a[n]) { const q = at2d(a[n]); if (q) o[n] = { x: q.x, y: q.y, r: q.s * w }; }
    if (a.marks) o.marks = a.marks.map(at2d); return o;
  }
  return { setup, draw, KIT: KIT3, SHOTS, BODY, ready: () => !!gl && !failed };
})();

#version 330
uniform float time, shut;
uniform float panelBottom;
uniform vec2 gaze;
out vec4 color;

float sq(float x){ return x*x; }
float noise1(float x) {
    float i=floor(x), f=fract(x);
    vec2 h=fract(sin(vec2(i,i+1.)*127.1)*43758.54);
    return mix(h.x,h.y,f*f*(3.-2.*f));
}
float disc(float d,float r){return 1.-smoothstep(r-.003,r+.003,d);}
vec3 eye(vec2 uv,float side){
    vec2 p=uv-vec2(.425*side,.01);
    float x=p.x*side/.365; // outer corner is positive
    float arch=pow(max(0.,1.-x*x),.69);
    float tilt=.027*x;
    float rest=tilt-.070*arch;
    float top=mix(tilt+(.232+.16*gaze.y)*arch,rest,shut);
    float bottom=mix(tilt-.185*arch,rest,shut);
    float lid=min(top-p.y,p.y-bottom);
    float span=1.-smoothstep(.98,1.006,abs(x));
    vec3 bg=vec3(.003,.009,.026);
    vec3 sea=vec3(.16,.78,.86);
    // A soft orbital glow and tapered brows.
    float halo=exp(-4.5*dot(p,p));
    vec3 c=bg+vec3(.01,.062,.095)*halo;
    float bx=(x-.015)/.91;
    float brow=.340-.077*sq(bx+.12)-.046*shut+.009*sin(2.1*time+side*.45);
    float weight=.031*pow(max(0.,1.-bx*bx),.56);
    float db=abs(p.y-brow);
    c+=sea*.14*exp(-26.*db)*max(0.,1.-bx*bx);
    c=mix(c,vec3(.39,.79,.88)+vec3(.15,.12,.1)*(1.-bx*bx),
        disc(db,weight)*(1.-smoothstep(.98,1.,abs(bx))));
    if(abs(x)>1.03 || abs(p.y)>.29) return c;
    float seal=smoothstep(.83,.97,shut);
    float edge=abs(mix(top,rest,seal)-p.y);
    c+=sea*.26*exp(-60.*max(0.,-lid))*span;
    c=mix(c,mix(vec3(.16,.55,.67),vec3(.65,.96,1.),shut),
          disc(edge,.008+.007*shut)*span);
    if(lid<-.003 || shut>=.97) return c;

    // Spherical sclera under upper lid shadow.
    vec2 n=p/vec2(.40,.345);
    float z=sqrt(max(0.,1.-dot(n,n)));
    vec3 white=mix(vec3(.32,.53,.66),vec3(.97,1.,1.),z);
    vec3 rgb=white;
    // The lower and upper lids move over a fixed-size iris.
    vec2 v=(p-gaze+vec2(.011*side,-.011))/.214;
    v.x*=1.+sq(gaze.x)*6.;
    float r=length(v);
    if(r<1.02){
        float a=atan(v.y,v.x);
        float ray=a*45.2+side*43.+1.1*sin(r*8.+a*4.);
        float tex=.55*noise1(ray)+.32*noise1(ray*2.4)+.13*noise1(ray*5.);
        float caustic=clamp(.57-.55*v.y-.14*v.x,0.,1.);
        vec3 iris=mix(vec3(.018,.115,.21),vec3(.025,.87,.89),caustic);
        iris*=.59+.77*tex+.11*sin(95.*r+tex*14.);
        iris+=vec3(.16,.36,.24)*exp(-sq((r-.77)/.13))*tex;
        iris=mix(iris,vec3(.97,.63,.23),(.33+.46*tex)*exp(-sq((r-.524-.06*tex)/.076)));
        iris=mix(iris,vec3(.009,.047,.084),smoothstep(.858,.99,r));
        float pupil=.49+.014*sin(time*1.7);
        iris=mix(iris,vec3(.006,.018,.039),disc(r,pupil));
        iris+=vec3(.025,.085,.13)*smoothstep(.06,.72,v.y)*(1.-smoothstep(.76,.96,r));
        rgb=mix(white,iris,disc(r,1.));
    }
    rgb*=1.-.42*exp(-max(0.,top-p.y)*26.)-.15*exp(-max(0.,p.y-bottom)*40.);
    // Corneal reflections stay aligned to the common light source.
    vec2 g=v+gaze*2.;
    float glint=length(g-vec2(-.32,.405));
    rgb+=vec3(.44,.72,.85)*.41*exp(-sq(glint/.29));
    rgb=mix(rgb,vec3(1.),disc(glint,.145));
    rgb=mix(rgb,vec3(.89,.98,1.),disc(length(g-vec2(-.055,.57)),.060));
    rgb+=vec3(.48,.83,1.)*.65*disc(length(g-vec2(.36,-.35)),.046);
    return mix(c,rgb,smoothstep(-.002,.002,lid)*span*(1.-seal));
}
void main(){
    // Native 800px square. One fragment maps to one panel pixel.
    vec2 uv=(gl_FragCoord.xy-vec2(400.,panelBottom+400.))/400.;
    uv.y+=.095+.006*sin(2.1*time);
    color=vec4(eye(uv,uv.x<0.?-1.:1.),1.);
}

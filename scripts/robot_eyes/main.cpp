#include <GL/glew.h>
#include <GL/glx.h>
#include <X11/extensions/Xrandr.h>
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <random>
#include <string>
#include <unistd.h>
using namespace std;

struct ScreenArea { int x,y,w,h; };
ScreenArea target(Display *d, Window root){
    int count=0;
    auto screens=XRRGetMonitors(d,root,True,&count);
    ScreenArea out{};
    for(int i=0;i<count;i++){
        auto &s=screens[i];
        char* name=XGetAtomName(d,s.name);
        if(name && string(name).find("HDMI")==0 && s.width==s.height &&
           (s.width==800 || s.width==1600) && !s.primary)
            out={s.x,s.y,s.width,s.height};
        if(name) XFree(name);
    }
    if(screens) XRRFreeMonitors(screens);
    return out;
}
void attach(GLuint prog, GLenum type,const char *source){
    GLuint shader=glCreateShader(type);
    glShaderSource(shader,1,&source,nullptr);
    glCompileShader(shader);
    GLint ok;
    glGetShaderiv(shader,GL_COMPILE_STATUS,&ok);
    if(!ok){
        char err[4096]; glGetShaderInfoLog(shader,sizeof(err),nullptr,err);
        cerr<<err<<endl; exit(1);
    }
    glAttachShader(prog,shader);
    glDeleteShader(shader);
}
float smooth(float f){f=clamp(f,0.f,1.f);return f*f*(3-2*f);}
int main(){
    Display* d=XOpenDisplay(nullptr);
    if(!d) return 1;
    Window root=DefaultRootWindow(d);
    auto a=target(d,root);
    if(!a.w){cerr<<"No compatible secondary HDMI monitor"<<endl;return 2;}
    int attrs[]={GLX_RGBA,GLX_DOUBLEBUFFER,GLX_RED_SIZE,8,GLX_GREEN_SIZE,8,GLX_BLUE_SIZE,8,None};
    auto vi=glXChooseVisual(d,DefaultScreen(d),attrs);
    if(!vi) return 3;
    XSetWindowAttributes wa{};
    wa.colormap=XCreateColormap(d,root,vi->visual,AllocNone);
    wa.override_redirect=True; // No window decorations or changes to keyboard focus.
    wa.event_mask=ButtonPressMask|ExposureMask;
    wa.border_pixel=0;
    Window win=XCreateWindow(d,root,a.x,a.y,a.w,a.h,0,vi->depth,InputOutput,vi->visual,
        CWOverrideRedirect|CWColormap|CWEventMask|CWBorderPixel,&wa);
    XStoreName(d,win,"Prime Lite - Ocean Eyes");
    char empty[1]={0};
    XColor black{};
    Pixmap mask=XCreateBitmapFromData(d,win,empty,1,1);
    XDefineCursor(d,win,XCreatePixmapCursor(d,mask,mask,&black,&black,0,0));
    auto ctx=glXCreateContext(d,vi,nullptr,True);
    if(!ctx || !glXMakeCurrent(d,win,ctx) || glewInit()!=GLEW_OK) return 4;
    cout<<"Renderer: "<<glGetString(GL_RENDERER)<<" | HDMI "<<a.w<<"x"<<a.h<<" at "<<a.x<<","<<a.y<<endl;
    ifstream file("eyes.frag");
    string frag((istreambuf_iterator<char>(file)),{});
    GLuint prog=glCreateProgram();
    attach(prog,GL_VERTEX_SHADER,R"(#version 330
    void main(){
      vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
      gl_Position=vec4(p*2.-1.,0.,1.);
    })");
    attach(prog,GL_FRAGMENT_SHADER,frag.c_str());
    glLinkProgram(prog);
    GLint valid=0;
    glGetProgramiv(prog,GL_LINK_STATUS,&valid);
    if(!valid) return 5;
    glUseProgram(prog);
    GLint ut=glGetUniformLocation(prog,"time"), us=glGetUniformLocation(prog,"shut"), ug=glGetUniformLocation(prog,"gaze");
    // The Prime Lite's NVIDIA PRIME output scans the top-left 800x800
    // even when GNOME advertises a 1600x1600 desktop. GL starts at bottom left.
    auto setPanel=[&](){
        glViewport(0,a.h-800,800,800);
        glUniform1f(glGetUniformLocation(prog,"panelBottom"),a.h-800);
        cout<<"Panel 800x800 at "<<a.x<<","<<a.y<<endl;
    };
    setPanel();
    glClearColor(0,0,0,1);
    XMapRaised(d,win);
    XSync(d,False);
    auto now=[](){timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);return ts.tv_sec+ts.tv_nsec*1e-9;};
    double start=now(),frame=start;
    mt19937 rng(random_device{}());
    auto pick=[&](float lo,float hi){return uniform_real_distribution<float>(lo,hi)(rng);};
    float blink=1.8f,shift=1.f,last=0,x0=0,y0=0,x1=0,y1=0,check=0;
    int moves=0;
    while(true){
        while(XPending(d)){
            XEvent ev;XNextEvent(d,&ev);
            if(ev.type==ButtonPress && ev.xbutton.button==Button3) return 0;
        }
        float t=now()-start;
        if(t>=check){
            auto b=target(d,root);
            if(!b.w) return 0;
            if(a.x!=b.x||a.y!=b.y||a.w!=b.w||a.h!=b.h){
                a=b;
                XMoveResizeWindow(d,win,a.x,a.y,a.w,a.h);
                XSync(d,False);
                setPanel();
            }
            check=t+1;
        }
        if(t>=shift){
            x0=x1;y0=y1;last=t;
            bool center=(++moves%2==0);
            x1=center?0:pick(-.086,.086); y1=center?0:pick(-.032,.041);
            shift=t+pick(1.3,2.9);
        }
        float f=smooth((t-last)/.145f);
        float dt=t-blink;
        float shut=smooth(dt/.105f)*(1-smooth((dt-.145f)/.19f));
        if(dt>.34) blink=t+(pick(0,1)<.105?.105:pick(2.25,4.65));
        glUniform1f(ut,t);glUniform1f(us,shut);
        glUniform2f(ug,x0+(x1-x0)*f,y0+(y1-y0)*f);
        glClear(GL_COLOR_BUFFER_BIT);
        glDrawArrays(GL_TRIANGLES,0,3);
        glXSwapBuffers(d,win);
        frame+=1./60;
        double delay=frame-now();
        if(delay>0) usleep(delay*1e6);
        else if(delay<-.06) frame=now();
    }
}

"""Bundle a self-contained local rehearsal studio. No network listener."""
from pathlib import Path
from base64 import b64encode
import json
import sys

root = Path(__file__).resolve().parent
def read(name):
    return (root / name).read_text(encoding='utf-8')

def bundle(page, style, scripts):
    html = read(page).replace(f'<link rel="stylesheet" href="{style}">','<style>'+read(style)+'</style>')
    for js in scripts.split():
        html=html.replace(f'<script src="{js}.js"></script>','<script>'+read(js+'.js')+'</script>')
    return html

def build(path):
    face=bundle('index.html','face.css','art motion layers traces demo runtime play')
    for name in ('base.png','portrait.png','blink.png'):
        face=face.replace('href="'+name+'"','href="data:image/png;base64,'+b64encode((root/name).read_bytes()).decode()+'"')
    face=face.replace("if(location.pathname==='/face')","if(false)")
    shell=bundle('editor.html','editor.css','layers traces demo review')
    shell=shell.replace('src="index.html?embed=1"','').replace('href="/face"','id="mirror" href="#"')
    shell=shell.replace('面屏工作室</strong>','离线工作室</strong>')
    editor=read('editor.js')
    editor=editor[:editor.index('async function post(')]+read('offline.js')+editor[editor.index('function commit()'):]
    editor=editor[:editor.index('async function poll()')]+editor[editor.index('function setTool('):]
    editor=editor.replace("if(location.protocol==='file:')","if(false)").replace("if(location.protocol!=='file:'&&pic())init();","cv.srcdoc=source;")
    editor=editor.replace("window.open('/face','_blank')","openMirror()").replace("  btn(box,'打开独立试映台',()=>window.open('/preview.html','_blank'));","")
    editor=editor.replace('真实模式接收本机 POST /api/events。排练不会控制机器人。','离线文件仅供编辑和排练。接收订单请启动服务器。')
    editor=editor.replace("live:'真实'","live:'待机'")
    source="const source="+json.dumps(face,ensure_ascii=False).replace('</script>',r'<\/script>')+";\n"
    preview=bundle('preview.html','editor.css','layers traces demo review')
    preview=preview.replace('<script>openReview(', '<script>'+source+'openReview(').replace('projectDefaults())</script>','projectDefaults(),source)</script>')
    path.parent.mkdir(parents=True,exist_ok=True)
    (path.parent/'Carbon-Face-Preview.html').write_text(preview,encoding='utf-8')
    shell=shell.replace('<script src="editor.js"></script>','<script>'+source+editor+'</script>')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(shell,encoding='utf-8')
    print(path.name,path.stat().st_size)

if __name__=='__main__':
    build(Path(sys.argv[1]) if len(sys.argv)>1 else root.parent/'output'/'Carbon-Face-Studio.html')

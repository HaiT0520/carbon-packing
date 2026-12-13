"""Plot the simulated paths in the side view used for table clearance."""
import json
import sys
from pathlib import Path

import matplotlib as mpl
mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Rectangle
import numpy as np
from table import CONFIG

folder = Path(sys.argv[1])
scene = json.loads((folder/'review.json').read_text())['scene']
data = np.load(folder/'paths.npz')
font = FontProperties(fname='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
mpl.rcParams['axes.unicode_minus'] = False
fig, ax = plt.subplots(figsize=(8.1, 5.1), dpi=180)
fig.subplots_adjust(left=.115, bottom=.2, right=.967, top=.84)
blue = '#086962'
red = '#b34025'
ink = '#172f40'
edge = (scene['near_inferred_m']+CONFIG['nominal_camera_forward_m'])*100
top = (CONFIG['nominal_camera_height_m']-scene['table_drop_m'])*100
ax.add_patch(Rectangle((edge, top-4), 60, 4, color='#d0c5b2', zorder=2))
ax.text(44, top-2, '桌面', ha='center', va='center', color=ink, fontproperties=font)
for name, color, label in [('simultaneous', red, '同时转动 · 夹指碰桌'), ('rounded_tuck', blue, '先收肘再前伸 · 采样未碰桌')]:
    p = data[name]
    ax.plot(-100*p[:, 4], 100*p[:, 5], color=color, lw=2.8, label=label)
    distance = np.cumsum(np.linalg.norm(np.diff(p[:, 4:6],axis=0),axis=1))
    for k in np.searchsorted(distance, distance[-1]*np.array([.29,.72])):
        ax.annotate('', xy=(-100*p[k+2, 4], 100*p[k+2, 5]), xytext=(-100*p[k-2, 4], 100*p[k-2, 5]),
                    arrowprops=dict(arrowstyle='-|>', color=color, mutation_scale=16))
for i, label in [(0,'下垂起点'), (-1,'同一终点')]:
    x,y = -100*p[i, 4],100*p[i, 5]
    ax.scatter(x,y,s=44,c=ink,zorder=9)
    ax.text(x+1.5,y-(2.6 if i==0 else .4),label,fontproperties=font,color=ink)
target=scene['yellow_visible_surface']
if target and not target['rgb_clipped']:
    x=(CONFIG['nominal_camera_forward_m']+target['forward_m'])*100
    y=top+target['above_table_m']*100
    ax.scatter(x,y,s=85,c='#efbd44',edgecolor='#9a6200',zorder=8)
    ax.text(x,y+2,'甜椒顶部估计',ha='center',fontproperties=font,color='#855a06')
ax.set(xlim=(-7,50),ylim=(18,60))
ax.grid(color='#e9efef',lw=.8)
ax.set_axisbelow(True)
ax.spines[['top','right']].set_visible(False)
ax.spines[['left','bottom']].set_color('#b9c7ce')
ax.legend(loc='upper left',frameon=False,prop=font,labelcolor=ink)
ax.tick_params(labelsize=9,colors='#40575d')
ax.set_xlabel('相对机身向前距离（厘米）',fontproperties=font,color=ink)
ax.set_ylabel('高度（厘米）',fontproperties=font,color=ink)
fig.text(.06,.915,'同一起点和终点，收肘时机会改变夹爪路线',fontproperties=font,fontsize=16,color=ink)
fig.text(.06,.035,'左爪指尖中心的侧面投影  ·  碰撞判断使用三维网格  ·  机身坐标为估算，未实机执行',fontproperties=font,fontsize=9,color='#415861')
fig.savefig(folder/'paths.png')

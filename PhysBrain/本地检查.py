"""仅检查已下载Demo的解析/坐标逻辑，不加载模型、不联网。"""
import ast
from pathlib import Path
import json,re
root=Path(__file__).parent
tree=ast.parse((root/'demo/app.py').read_text(encoding='utf-8'))
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('_walk','parse_points','to_pixels')]
ns={'json':json,'re':re,'ast':ast}
exec(compile(ast.Module(body=nodes,type_ignores=[]),'demo-functions','exec'),ns)
points=ns['parse_points']('[{"point_2d": [500, 250]}]')
assert points==[[500.,250.]]
assert ns['to_pixels'](points,640,480)==[(320.,120.)]
print('通过：Demo源码语法、点坐标解析、0–1000到图像像素坐标转换。未执行模型推理。')

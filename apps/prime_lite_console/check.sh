#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$(readlink -f -- "$0")")"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH QT_PLUGIN_PATH QT_QPA_PLATFORM_PLUGIN_PATH
export PYTHONNOUSERSITE=1 QT_QPA_PLATFORM=offscreen
/usr/bin/python3 - <<'PY'
import json,sys,importlib.util
from pathlib import Path
from PyQt5 import QtCore, QtWidgets, QtTest
import numpy, yaml
from console.model import ROOT, NAMES
from console.records import Replay
app=QtWidgets.QApplication([])
print('Python',sys.version.split()[0],'PyQt',QtCore.PYQT_VERSION_STR,'Qt',QtCore.qVersion(),'NumPy',numpy.__version__,'PyYAML',yaml.__version__)
if sys.version_info[:2]!=(3,12): print('提示：目标版本为 Python 3.12')
print('pytest', '可用' if importlib.util.find_spec('pytest') else '使用随包离线测试依赖')
assert len(NAMES)==16 and len(json.loads(Path('ros_fields.json').read_text()))==10
for f in ('manual16','trace14','trace16','dropout14','gap18','gap28'):
    print(f,len(Replay(ROOT/'fixtures'/(f+'.csv')).frames),'帧')
cfg=yaml.safe_load(Path('site.yaml').read_text())
for s in ['/opt/ros/jazzy/setup.bash','~/Projects/PrimeLite-VR-TeleopStudio/install-vr/local_setup.bash',
          '~/Projects/lite_hackthon_repo/tools/domain.env',cfg['gripper_project']+'/config/gripper/handoff.json']:
    print('存在' if s and Path(s).expanduser().is_file() else '未接入',s or '标定')
if Path(cfg['gripper_project']).expanduser().is_dir():
    from console.gripper import profile
    _, handoff, _ = profile()
    print("16 轴交付校验通过 · 单指",handoff["finger_speed_m_s"]*1000,"mm/s")
print('离线依赖检查完成。未接触设备、未启动 ROS。')
PY

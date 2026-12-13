#!/usr/bin/env bash
set -eo pipefail
cd -- "$(dirname -- "$(readlink -f -- "$0")")"
[[ "$1" == read ]] || exit 2
vr="$HOME/Projects/PrimeLite-VR-TeleopStudio/install-vr/local_setup.bash"
domain="$HOME/Projects/lite_hackthon_repo/tools/domain.env"
for f in /opt/ros/jazzy/setup.bash "$vr" "$domain"; do
    [[ -r "$f" ]] || { echo "缺少 $f" >&2; exit 1; }
done
id=$(/usr/bin/python3 -I - "$domain" <<'PY'
import re,sys
from pathlib import Path
lines=Path(sys.argv[1]).read_text().splitlines()
ids=[m[1] for s in lines if (m:=re.fullmatch(r"""\s*(?:export\s+)?ROS_DOMAIN_ID\s*=\s*['"]?(\d+)['"]?\s*(?:#.*)?""",s))]
if len(ids)!=1 or not 0<=int(ids[0])<=232:
    sys.exit('domain.env 需唯一有效 ROS_DOMAIN_ID')
print(int(ids[0]))
PY
)
source /opt/ros/jazzy/setup.bash >&2
source "$vr" >&2
export ROS_DOMAIN_ID="$id" ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST PYTHONNOUSERSITE=1
unset ROS_STATIC_PEERS
exec /usr/bin/python3 -u -m console.worker "$1"

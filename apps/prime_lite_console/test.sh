#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$(readlink -f -- "$0")")"
unset PYTHONPATH PYTHONHOME LD_LIBRARY_PATH QT_PLUGIN_PATH QT_QPA_PLATFORM_PLUGIN_PATH
export QT_QPA_PLATFORM=offscreen PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
# Test-only pure Python wheels, never installed into the system or ROS environment.
for wheel in "$PWD"/tests/offline/*.whl; do
    export PYTHONPATH="${PYTHONPATH:+$PYTHONPATH:}$wheel"
done
exec /usr/bin/python3 -m pytest -q -s tests "$@"

# 12 月 13 日实测报告源文件

[阅读报告与核验证据](../../../records/runs/20261213-report/README.md)只需仓库中的文件。直接运行 `python3 -B records/runs/20261213-report/verify.py` 即可核验。

这里保留生成报告时使用的脚本和样式。重建需要现场原始标定目录 `~/.calib/dsh_calib_3`、`~/.calib/dsh_calib_4` 和当时的日志，不随仓库分发。生成时脚本和样式位于项目下的 `tmp/pdfs/calib/`。从项目根目录用 Bash 执行该目录下的 `render.sh`，再用 Python 运行 `pack.py`。渲染依赖 Chrome 和 Poppler，输出写入 `output/pdf/`。打包前检查临时 evidence 目录中是否混入其他文件。

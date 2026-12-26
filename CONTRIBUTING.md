# 开发与贡献

欢迎用中文或英文提交问题与改进。遇到下载失败时，请先用公开测试素材排查，附系统版本、输出格式、复现步骤和已脱敏的错误。请勿粘贴私有链接、带签名的 URL、登录信息或完整的本地记录。

## 运行和测试

按 [README](README.md) 安装运行时依赖。打包还需要 dpkg-deb，桌面文件检查使用 desktop-file-utils。以下命令均在仓库根目录执行。

~~~bash
/usr/bin/python3 -m unittest discover -s tests -v
/usr/bin/python3 tests/ui_smoke.py
/usr/bin/python3 tests/network_smoke.py
/usr/bin/python3 build.py
/usr/bin/python3 tests/ui_smoke.py dist/*.pyz
desktop-file-validate shiliu.desktop
~~~

单元测试会生成测试信号，模拟网络异常，并在有 yt-dlp 时调用真实程序处理本地音频。界面测试在隔离目录中无头运行。网络测试在 127.0.0.1 随机端口启动临时服务器，测试 HTML、HLS 和中断后的字节校验。可选的公网检查会访问 MDN，安装解析器还会访问 GitHub。

~~~bash
bash run.sh install-engine
/usr/bin/python3 tests/network_smoke.py --engine --public
~~~

可选代码检查为 **ruff check .** 与 **ruff format --check .**。提交前请添加覆盖所修问题的回归测试，确保临时媒体、日志、令牌和构建产物未加入 Git。来自分支的合并请求只执行本地测试及构建。维护者可在 main 分支手动运行 Verify 并选中发布选项，也可在 main 上以单行提交消息 `release: vX.Y.Z` 发起发布，版本须与 common.py 一致。只有验证全部成功，工作流才会将同批制品及校验值附到新版本。

## 代码结构

| 文件 | 职责 |
| --- | --- |
| main.py | GUI 入口、CLI 参数、子进程消息 |
| gui.py 和 design.py | 桌面控件、任务生命周期、队列筛选 |
| common.py | 输入校验、任务数据和文件命名 |
| transfer.py | HTTP 续传、HLS、静态标签、站点解析器安装 |
| media.py | yt-dlp 命令适配、FFprobe 探测与 FFmpeg 输出 |
| build.py | 生成 PYZ、DEB 和源码 ZIP |

## English

Please include reproducible steps, sanitized output and a regression test. Run the commands above before opening a pull request. The default network smoke test serves generated media on loopback. The optional public check contacts MDN. Avoid private URLs, credentials and recorded user data in fixtures.

# TAKE//OVER · 多机位白模预演

[English](README.md) · [下载首个公开测试版](https://github.com/zhw123456789/takeover/releases/tag/v0.1.0-alpha.1) · [镜头手法目录](skills/moves/INDEX.md)

同一场追车，正面看是两辆车擦身而过，换到空中就能看清它们之间的距离。下面两个机位取自同一个故事帧。你可以自己摆机位、改剪辑，也可以把其中一镜交给 AI 提方案，预览改动后再决定是否采用。

<img src="projects/chase/out/C_Close/keys/000020.png" alt="会车正面机位" width="49%"> <img src="projects/chase/out/C_Reverse__S2s1/keys/000020.png" alt="同帧俯拍" width="49%">

## 一分钟打开片场

在 macOS 上解压源码，在项目根目录运行以下命令。示例预览只需 Python 3.9+ 和支持 WebGL 2 的浏览器。无需安装 Blender、下载模型或填写 API 密钥。

~~~sh
python3 -B tools/studio.py 8777
~~~

1. 打开[项目库](http://127.0.0.1:8777/)，点击「打开分屏剪辑」，或[直接看会车分屏](http://127.0.0.1:8777/cut?p=chase&play=cut&frame=75)。
2. 拖动时间线，或用左右键逐帧看第 4、10 段。点[调度](http://127.0.0.1:8777/build?p=chase)查看车辆的相对位置。故事中的 13 秒经过慢动作处理后，银幕上共有 15 秒、360 帧。
3. 在剪辑台选中一个镜头，打开 AI 助手，复制上下文交给模型。粘贴返回的操作，核对预览，再选择是否应用。应用修改可能触发重算或渲染，请先按下文配置环境。只把可分享的内容交给外部服务。

项目库还有《客栈打斗》和《夜街追捕》。手写追车示例保留固定走位。想从故事搭建新场景，请从「新建项目」开始。端口被占用时可替换命令和链接中的 8777。

## 编辑与离线渲染

在可写的副本中操作，保存会更新本地文件。安装 Blender（制作环境为 4.5）、macOS Swift 工具链和以下依赖。可用 BLENDER_BIN 指定 Blender 可执行文件。预览用于判断构图和时序，离线渲染包含完整灯光、调色和转场。

~~~sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python tools/director.py check projects/chase
.venv/bin/python tools/director.py sample projects/chase --name preview --res 960x540 --samples 16
~~~

检查会更新报告。渲染结果写入 projects/chase/out/styles/sample_preview.mp4。一次运行一个渲染任务。要让网页编辑使用已安装的依赖，可用 .venv/bin/python tools/studio.py 8778 启动并访问对应端口。

## 版本范围

本地 macOS Alpha，界面为中文。仅在本机使用，勿转发服务端口。只打开可信项目并检查导入操作。MP4 编码依赖 AVFoundation，其他系统未验证。仓库提供基础追车剪辑和预演工具，宣传盲测用的两份独立剪辑、付费重绘和工作记录未收录。AI 接入采用手动复制粘贴，不自动调用视频生成服务。

项目使用 [MIT 许可](LICENSE)。详见[第三方说明](THIRD_PARTY.md)。

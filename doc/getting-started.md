# 在 Mac 上运行惠惠

[返回首页](../README.md) · [桌宠签名与权限](../Megumin_Desktop_Pet/README.md) · [测试与复验](progress/README.md)

建议先在浏览器里试音，确认角色能显示、能说话，再启动桌宠。以下命令都从仓库根目录执行。

## 准备本地资源

公开仓库提供代码和工具。完整体验还需要 Apple Silicon Mac、可用的 Metal 环境和有权使用的本地资源。只克隆仓库无法直接还原角色和声音。

| 组件 | 需要准备什么 |
| --- | --- |
| Live2D | 将匹配项目目录结构的角色资源放在 `classified/Megumin/`。默认校服目录为 `02_Casual_Seasonal/Megumin_School_Outfit/`。 |
| 中文语音 | 在 `Megumin_Live_Playground/.venv_qwen/` 准备 Python 3.12 环境，依赖见 [req_qwen.txt](../Megumin_Live_Playground/req_qwen.txt)。默认权重目录为 `models/qwen3_tts_megumin_ep4_8bit/`。 |
| 日语语音 | 默认使用 SBV2 JP-Extra 的 `e100`。需要另备训练权重，再按[日语安装说明](progress/2026-12-17-sbv2-jp.md#安装和启动)准备推理环境。不可用时回退到 Qwen3-TTS。 |
| 无字幕陪看 | 视频转写需要额外的本地语音识别模型。参阅[视频音频接入记录](progress/2026-12-25-l3-video-audio-implemented.md)和[当前限制](progress/2026-12-26-l3-acceptance.md)。 |

换一台 Mac 时，先核对 [Qwen 语音进程](../Megumin_Live_Playground/worker_qwen.py) 顶部的 `MODELS_DIR`。它使用开发机的固定路径，需与本机 `models/` 目录对应。工作台的「示例试音」播放预置音频。要验证语音模型是否加载成功，请在「直接配音」里合成一句新台词。

首次安装 Qwen 依赖时，确认已安装 Python 3.12 并且目标虚拟环境尚不存在。

```bash
python3.12 -m venv Megumin_Live_Playground/.venv_qwen
Megumin_Live_Playground/.venv_qwen/bin/python -m pip install -r Megumin_Live_Playground/req_qwen.txt
```

按[首页的快速启动](../README.md#快速启动)试用。模拟模式只替换对话模型，试音和角色显示仍使用本地资源。测试记忆保存在 Studio 的 `data/mock.sqlite3`，再次试用时会沿用。

## 在线对话

先在自己启动模拟模式的终端按 `Ctrl+C`。首次配置时从[模板](../Megumin_Live2D_Studio/.env.example)创建本机配置，已有文件会保留。

```bash
test -f Megumin_Live2D_Studio/.env || cp Megumin_Live2D_Studio/.env.example Megumin_Live2D_Studio/.env
chmod 600 Megumin_Live2D_Studio/.env
```

用本机编辑器打开 `Megumin_Live2D_Studio/.env`，只填写所用服务的 `DEEPSEEK_API_KEY`、`GEMINI_API_KEY` 或 `OPENAI_API_KEY`。保存后启动工作台。

```bash
./Megumin_Live2D_Studio/start.sh
```

在[工作台](http://127.0.0.1:8790/)或桌宠右键菜单的「对话模型」里选择对应服务。在线请求可能产生费用。启用陪看后，选中的模型可能收到授权范围内的画面和本地识别出的对白。

## 启动桌宠

首次构建需要 Xcode 和本机签名身份，先阅读[签名与权限说明](../Megumin_Desktop_Pet/README.md)。已有应用时可直接打开。

```bash
open Megumin_Desktop_Pet/build/MeguminDesktopPet.app
```

## 排查启动问题

- **打不开工作台**　检查终端打印的地址。网关默认使用 `8790`，Qwen 使用 `18761`，SBV2 使用 `18762`。端口被占用时先确认已有服务的用途。
- **想延后加载语音模型**　运行 `./Megumin_Live2D_Studio/start.sh --no-preload`，将 Qwen 加载推迟到首次合成。
- **想更换端口**　例如 `STUDIO_PORT=8791 SBV2_PORT=18772 ./Megumin_Live2D_Studio/start.sh --worker-port 18771`。访问新端口时也要调整桌宠的连接设置。

## 目录与读写边界

- [Studio](../Megumin_Live2D_Studio/) 负责网关、模型调用、记忆和 Live2D 演出。[桌宠](../Megumin_Desktop_Pet/) 负责 macOS 窗口、菜单与系统授权。
- [项目配置](project-config.md)记录开发和测试边界。[交接目录](handoffs/README.md)保留历史任务与验收记录。[校服 3D](3d-school/README.md)是独立研究，运行桌宠不需要它。
- `Megumin_Live_Playground/`、`models/`、`classified/`、原始语料、参考素材及历史修补工具按只读依赖管理。请勿提交本机密钥、记忆数据库、备份或录音。

# 2026-12-26 同步说明

本页汇总上次 Task 14 归档后的进度。各日期的验收记录反映当时的模型、设备和版本，复验时应以当前代码为准。公开版省略了原始交互记录、私人目录、录音和本机归档。

## 从哪里开始

| 功能 | 实现与验收 |
|---|---|
| 桌宠与菜单 | [启动、模型和权限](../../Megumin_Desktop_Pet/README.md) |
| 语音 | [JP-Extra 安装与推理](2026-12-17-sbv2-jp.md) · [音频质量检查](2026-12-17-sbv2-qa.md) · [复核工具](../../tools/tts_phase3_relabel/) |
| 多模型 | [视觉模型选择](2026-12-24-selected-vision.md) · [DeepSeek](2026-12-24-deepseek-direct.md) · [OpenAI](2026-12-24-openai.md) |
| 活动记忆 | [跨章节检索](2026-12-24-activity-memory.md) · [角色图库](2026-12-24-activity-library.md) |
| 看视频 | [问题复核](2026-12-26-l3-video-review.md) · [R01–R27](2026-12-26-l3-video-implemented.md) · [三语首轮](2026-12-26-l3-speech-implemented.md) · [后半句、首声与 Chrome](2026-12-26-l3-acceptance.md) |
| 校服 3D | [设计依据与阶段验收](../3d-school/README.md) · [参数索引](../3d-school/school-inventory.json) |

## 使用边界

- 在仓库根目录运行以下命令。历史记录中的 `$HOME/codex_project/Megumin_Live2D` 是示例目录。外部模型、角色资产、授权素材、语料和训练数据需要另行准备。安装说明见[项目首页](../../README.md)。
- 本轮同步复跑 Swift 206 项、Node 60 项、Python 3.12 与 3.14 各 92 项、日语音频边界 1 项。Python 为选定回归，未运行需要正式数据库的用例。部分历史摘要和角色资源校验依赖本机材料。
- 桌宠切换窗口后可以播完已开始的自主发言，来源失效会停止采集。停止与主动打断仍应生效。见[窗口切换回归](../../Megumin_Live2D_Studio/tests/l3_window_finish.mjs)。
- [三语复验](2026-12-26-l3-acceptance.md)仍属部分通过。后半句送达改善不能代表真实首声，困难口语尤其是日语和英语仍有漏识别。独立正式 Chrome 全屏音频尚待实播确认。同步期间未重新采集或请求云模型。
- 3D 工具和标注脚本保存了各阶段的处理方法。部分输入、远程服务、生成的复核页面和渲染结果只在本机保留。

## 本轮回归命令

需要 Apple Silicon、Xcode、Node 和项目原有的本地 Python 环境。使用临时 HOME，并将模型服务设为离线。

```bash
set -e
swift test --package-path Megumin_Desktop_Pet
(
  cd Megumin_SBV2_JP
  ../Megumin_Live2D_Studio/.venv_sbv2/bin/python -B -m unittest suite_sbv2_audio.Boundaries
)
cd Megumin_Live2D_Studio
node --test tests/l3_window_finish.mjs tests/playback_repair.mjs tests/l3_early_voice.mjs
for py in ../Megumin_Live_Playground/.venv_qwen/bin/python "$HOME/.local/bin/python3"
do
  scratch=$(mktemp -d)
  env -i HOME="$scratch" TMPDIR="$scratch" PATH="$PATH" HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 LLM_ENV_FILE=/dev/null PYTHONPATH=.:tests \
    "$py" -B -m unittest suite_dispatch_repair suite_l3_stream suite_l3_play \
    suite_l3_low_latency suite_l3_prefetch suite_l3_voice_overlap suite_asr_repair \
    suite_privacy_repair suite_adaptive_l3 suite_activity_continuity \
    suite_l3_video_audio.TestL3VideoAudioBackendFusionAndMemory \
    test_task8_long_term_memory.TestAC01BackupAstJscAndStaticContracts.test_ac01_strict_ast_whitelist_8_jsc_zero_xss_id_closure_and_locked_shas
done
```

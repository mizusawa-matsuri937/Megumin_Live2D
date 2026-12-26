<p align="center">
  <img src="https://cdn.jsdelivr.net/gh/mizusawa-matsuri937/Megumin_Live2D@62a8ffb4010afb59d7a21e6dadd97913e04eae71/doc/assets/megumin.svg" alt="Megumin Live2D">
</p>

<p align="center">
  <strong>住在 Mac 桌面上的惠惠</strong><br>
  聊聊天，换套衣服，一起看下一集。
</p>

<p align="center">
  <a href="doc/getting-started.md">初次配置</a> ·
  <a href="Megumin_Desktop_Pet/README.md">桌宠与权限</a> ·
  <a href="doc/progress/README.md">开发进度</a> ·
  <a href="doc/handoffs/README.md">历史记录</a>
</p>

## 和惠惠一起

- **聊天**　听她用中文或日语回应，看口型、表情和动作跟着声音变化。
- **陪看**　授权 L3 后，她会结合画面和对白理解剧情。开启活动记忆，还能接着聊上一集。
- **演出**　在工作台换装、试音，或给一句台词配上动作。[查看服装预览](Megumin_Live2D_Studio/data/task6_review/overview_14.png)

## 快速启动

需要 **Apple Silicon Mac**。公开仓库不含角色模型和语音权重，请先按[配置指南](doc/getting-started.md)准备本地资源。

在仓库根目录运行以下命令，用模拟回复体验工作台。无需 API Key，记忆写入独立的测试库。

```bash
LLM_PROVIDER=mock \
LLM_ENV_FILE=/dev/null \
LLM_MEMORY_DB_PATH=data/mock.sqlite3 \
./Megumin_Live2D_Studio/start.sh
```

打开 [本地工作台](http://127.0.0.1:8790/)，点「示例试音」检查声音和口型。接下来可以[接入对话模型](doc/getting-started.md#在线对话)，或[启动悬浮桌宠](Megumin_Desktop_Pet/README.md)。

> **陪看进度**　嘈杂时日语、英语仍会漏听，Chrome 全屏音频待复验。[三语实测](doc/progress/2026-12-26-l3-acceptance.md)

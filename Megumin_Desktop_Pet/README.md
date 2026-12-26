# 惠惠桌宠本机升级

先从桌宠菜单正常退出，再在仓库根目录执行

```bash
./Megumin_Desktop_Pet/scripts/build_app.sh && open Megumin_Desktop_Pet/build/MeguminDesktopPet.app
```

正式包使用固定标识 `com.megumin.desktop-pet` 和登录钥匙串中的签名身份。请保留这台 Mac 上的 `Megumin Local Dev`。构建脚本在 `~/Library/Application Support/com.megumin.desktop-pet/signing.sha1` 记录公开证书指纹，并对比新旧应用的指定要求。代码哈希会随更新变化，指定要求应保持一致。更新成功前保留当前应用，并将上一版备份到 `build/previous.zip`。

- 已配置的 Mac 无需重复安装证书。签名不可用或发生变化时，恢复原钥匙串身份或核对构建环境，避免重新创建同名证书、临时签名或替换正在运行的应用。
- 新 Mac 优先使用已有 Apple Development 身份。没有签名身份时，可在本机一次性运行 `./Megumin_Desktop_Pet/scripts/setup_local_signing.sh`，然后用上面的脚本构建。脚本只在当前用户的登录钥匙串安装本地签名身份，不增加系统根证书信任。首次申请屏幕访问仍由 macOS 向用户确认。
- 用 `.app` 启动桌宠。不要用 `.build` 下的裸二进制判断安装版权限。修改 Studio 的 Python 文件无需重新构建桌宠。

## OpenAI 对话模型

在 Studio 的本机 `.env` 配置 `OPENAI_API_KEY`，三个型号共用。右键桌宠打开「对话模型」，或在工作台点击对应型号。Luna 和 Terra 关闭额外推理，Chat Latest 目前只接受 medium。所有图片均由选定模型直接处理。具体见[速度、价格和两组多轮盲评](../doc/progress/2026-12-24-openai.md)。

## L3 陪玩与评画

看屏、普通聊天、贴图和框选都由当前选择的模型直接读图。选 Gemini 3.8 Flash 就由 Flash 看，选 DeepSeek Flash 就由 DeepSeek 看，只有选 Helium 才会把图交给 Helium。看图失败不会转交其他模型。文字页面也会在本机复核内容变化。画面静止时可能保持安静。[故障与验证记录](../doc/progress/2026-12-24-selected-vision.md)

在「看屏模式」选择 L3 后，可在同一菜单的「自动看图预算」设置长期平均每分钟 2、3 或 6 组。默认 3 组，空闲后可连续发起两组。这个限额只约束自动观察的请求频率。模型可以决定本次安静，也可以建议下次观察的间隔。即使没开口，已经送到模型的图仍有费用。没有强制发言周期。欢迎回来、久坐等独立提醒仍有各自的触发条件。

画面变化时本机最快约 0.5 秒采样，静止时逐渐放慢到约 4 秒。在内存中比较亮度网格和本地脱敏文字，只给选中的模型发送同一窗口内的 1–5 张关键帧。长边上限 896 像素，每张 JPEG 不超过 256 KiB。模型处理时本机可继续观察，自动请求不排队。语音、输入或交互忙碌时避免抢话。预算耗尽、切窗、权限变化或画面稳定都可能推迟或取消本次观察。

自动截图无文件缓存，窗口变化、锁屏、撤权和切换模型会使旧画面失效。开启长期记忆时，L3 通过有效性检查的观察即使没有发言，也可将有价值的线索写入本机活动库。角色图库默认开启，只保存经本机裁剪、遮罩和缩小的虚构角色参考图。匹配到同一作品的新窗口时，最多带两张参考图给当前选择的模型。工作台「长期记忆画像 → 活动记忆」可查看、删除或关闭。详见[跨天活动记忆及局限](../doc/progress/2026-12-24-activity-library.md)。手动贴图和按需看图不降精度。见[自适应 L3 验收与测量](../doc/progress/2026-12-24-adaptive-l3.md)。

跨集时，L3 可在原看图请求里提取作品、人物特征和事件，后续看屏与聊天共同检索。新线索留在内存中，清会话、重启或连续 6 小时无关联观察后失效。已发布内容沿用原有长期记忆流程。见[跨章节验收和局限](../doc/progress/2026-12-24-activity-memory.md)。

运行期间可在浏览器打开 [用量统计](http://127.0.0.1:8790/api/llm/usage) 或在终端查看。仅统计本次 Studio 进程中的用量，重启清零。使用非默认端口时请替换 8790。

```bash
curl -fsS http://127.0.0.1:8790/api/llm/usage | python3 -m json.tool
grep -E '\[(L3(Vision|Result|Dispatch)|ScreenRead)\]' /tmp/megumin_pet_studio_8790.log | tail -12
```

`l3` 对应主动看图，`proactive_text` 包含看图后的工具续答和其他主动文字请求，`chat` 对应聊天，`memory_*` 对应后台记忆整理。每类按模型分别累计。`attempts` 是应用层请求数，`reported` 是收到用量的次数，两者有差距时，缺报部分费用未知。`total_tokens` 以服务商回传为准。`image_input_tokens` 和 `cached_input_tokens` 是输入中的明细，不需要再加到总数里。

桌宠自行启动 Studio 时才有上述日志。`frames` 是实际发出的图片数，`distinct` 是其中字节不同的张数，`span_s` 是首尾间隔。`L3Vision` 的 `elapsed_ms` 计到模型返回，`L3Dispatch` 则从触发接口开始计到发布或跳过。`ScreenRead` 的 `inline` 表示按需截图已交给当前聊天请求。统计行不含截图、窗口标题、识别文本或台词。[对照数据和费用估算](../doc/progress/2026-12-24-watch-performance.md)

## 验证录屏

在仓库根目录执行以下自检。通过 LaunchServices 单独启动同一应用，跳过日常桌宠、联网和语音流程。已获授权时只抓一帧，在内存中检查亮度变化；不会保存截图、上传内容或调用系统授权申请。

```bash
result="$(mktemp -d)"
open -n -g -W --stdout "$result/status" Megumin_Desktop_Pet/build/MeguminDesktopPet.app --args --check-screen-access
cat "$result/status"
```

`captured` 表示实际取到帧，`varied=true` 表示缩小后的画面亮度有变化。纯色桌面可能得到 `varied=false`。`permission_required` 或 `permission_denied` 时，先检查当前运行版本是否已完全重启，以及 macOS「隐私与安全性 → 屏幕与系统音频录制」的授权。可以用 `codesign -d -r- Megumin_Desktop_Pet/build/MeguminDesktopPet.app` 查看指定要求。本机签名应包含应用标识和证书指纹。仅有 `cdhash` 表示用了临时签名，需要先恢复原签名的安装包。

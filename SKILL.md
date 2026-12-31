---
name: letter-masked-portrait-cuts
description: 将用户上传的 1 段人像/舞蹈/街拍短视频（推荐，呈现字母内动态人像快切）或 1 张清晰照片（单素材输入，不用于多图拼接）离线渲染为 4:3「字母里的人像快切」动态英文排版短片（1088×816、30fps、8.13 秒 H.264 MP4，默认纯英文画面文案）。在温暖亮黄纸纹与柔和暗角底面上，超粗大写英文块状字母跨 4 个节拍硬切展开，字母笔画作为锐利遮罩透出高反差黑白半调人像动态画面（竖屏人像自动保真构图，避免过度放大裁切五官，并于节拍点自然切景），片尾第 229–243 帧硬切为居中极简深黑日期或英文短句落款。不用于多图拼接、纯静态海报或交互网页。
license: "MIT"
---

# 字母里的人像快切 · Letter-Masked Portrait Cuts

**看画面定 4 组短词与结尾落款 → 投放素材与完整 Skill 包至沙箱工作区 → 执行唯一固定脚本生成 MP4 → 私下审阅 6 帧联系表 → 仅发布唯一最终 MP4。**

**输入媒体类型说明**：仅支持单素材输入——**支持 1 段视频（推荐，呈现字母内动态人像快切）或 1 张清晰照片（自动附加柔和推拉动效；不用于多图拼接）**。脚本内置竖屏/横屏自适应构图，9:16 竖屏人像也会完整保留面部、双眼与上半身形态，绝不过度放大成特写局部。

本 Skill 100% 离线运行（仅依赖 Python 标准库、`Pillow`、`NumPy` 与本地 `ffmpeg`，零联网、零额外装包），支持 `.mp4/.mov/.mkv/.webm` 视频（短于 8.13 秒时自动平滑循环）与 `.jpg/.png/.webp` 静态照片双输入，输出 1088×816、30fps、244 帧（8.133 秒）高清 H.264 `yuv420p` MP4。音频默认采用 `"reference"` 模式（优先封装随包参考音轨或本地 `bgm_path`；传 `"original"` 可保留视频原声；无可用音轨时输出干净无声 MP4，绝不合成怪异电子音效）。

---

## 执行流程

1. **查看上传素材并定制场景契合的 5 组文案（必做）**
   - 必填 **1 段视频（推荐）或 1 张清晰照片**作为 `source`（单素材输入，不用于多图拼接）；若仅安装 Skill 或未提供素材，先请用户上传视频或照片，不执行渲染。
   - **画面文字语言铁律**：画面内文字严格默认保持纯英文（与原片英文排版美学一致）：哪怕用户用中文发指令，画面里生成的全部文案也必须写自然、克制、贴合画面的英文，切勿自行写成中文以免违和；仅当用户明确要求「文字改成中文」或亲自给出指定中文词句时，才可使用中文。
   - **5 组短词（4 组主体块状大字 `words` + 1 组片尾落款 `end_text`）必须贴合上传画面真实内容，严禁照抄模板示例词 `I JUST GOT HERE`、严禁胡编画面里没有的天气或元素、严禁使用幼稚直白标签**：必须先观察上传视频/照片中的真实主体、光线氛围与动作状态，定制直接、克制、契合画面的英文短词（每词 1–6 个大写英文字母，笔画越粗壮遮罩内人像越清晰）：
     - 暗调近景人像自拍 → `words: ["I", "STAY", "HERE", "NOW"]`、`end_text: "QUIET FRAME"` 或当日日期
     - 室内排练/街舞片段 → `words: ["MOVE", "FAST", "HOLD", "BEAT"]`、`end_text: "STUDIO CUT"`
     - 户外街拍/旅途行走 → `words: ["WALK", "PAST", "CITY", "LINE"]`、`end_text: "STREET ROLL"`
   - 若用户明确指定了文案或日期，严格原样填入 `words` 与 `end_text`。详见[参数与字段说明](references/params.md)。

2. **投放素材与完整 Skill 包至沙箱工作区**
   - 将用户视频/照片（及可选本地 `bgm_path`）与本 Skill 完整目录（含 `scripts/render.py` 与 `assets/fonts/`）投放到**沙箱工作区**，后续只使用返回的真实相对路径。
   - 严禁传入外部 URL、绝对路径、`..` 路径或内部素材代号。

3. **执行唯一固定渲染命令**
   - 在沙箱工作区根目录直接执行唯一固定命令，所有参数通过 `--config-json` 一次直传：

```text
python3 '<包相对路径>/scripts/render.py' --out '<工作区内本次输出目录>' --config-json '{"source":"<素材相对路径>","words":["I","STAY","HERE","NOW"],"end_text":"12 · 30 · 26"}'
```

   - **单引号转义规则**：Bash 外层使用单引号包裹路径与 JSON，JSON 内统一双引号；若文案含英文撇号 `'`，在 Shell 层必须转义为 `'\''`。
   - **硬性执行边界**：严禁现场编写或修改 Python/HTML/JS 脚本、严禁另写临时 `.json` 文件、严禁联网下载依赖或字体、严禁交付交互 HTML 页面或静态图代替唯一 MP4 视频。

4. **按 stdout JSON 状态推进与私下视觉验收**
   - 退出码 `0` 时，`stdout` 返回单个 JSON，包含 `artifact.relative_path`（`outputs/final.mp4`）与 `qa.keyframes_relative_path`（`work/qa_keyframes.png` 6 帧 2×3 联系表）。
   - **私下质检与发布严格隔离**：先用宿主文件查看能力**仅私下读取** `qa.keyframes_relative_path` 验收，严禁将质检图发给用户。
   - **视觉验收门槛**：
     - 亮黄纸纹与柔和暗角质感自然饱满，无平涂发死或脏污色块；
     - 4 组超粗大写字母边缘锐利、居中饱满无裁边，字母笔画内的高反差黑白半调人像五官或身姿辨识清晰，且第 35 帧与第 176 帧取景切换自然；
     - 末帧（f229–243）干净硬切为亮黄纸纹上的居中极简深黑日期/落款，无重影、乱码或截断；
     - 编码符合 1088×816、30fps、8.133 秒 H.264 `yuv420p` `+faststart`。
   - 若人物面部偏离字母笔画主区或焦点偏低，全任务最多进行 **1 次**有明确依据的 JSON 修正（如调整 `focus` 或精简过长单词）并重跑同一命令，重新私下验收；退出码 `1` 时按 `error.remedy` 最多修正 1 次，严禁循环重试。

5. **仅发布唯一最终 MP4 并收尾**
   - 质检通过后，**仅发布唯一最终**视频成品 `artifact.relative_path`（`outputs/final.mp4`）。
   - 若宿主工具将**读取列表与发布列表分开**，务必将最终 MP4 相对路径同时原样填入两者，**严禁**将 `work/qa_keyframes.png` 混入发布列表。
   - 确认发布成功后用简洁自然的简体中文简短收尾，绝不暴露沙箱路径、错误码或脚本文件名。

---

## stdout 状态机与常见定制示例

| `status` | 退出码 | 关键返回字段 | 下一步动作 |
| :--- | :---: | :--- | :--- |
| `"success"` | `0` | `artifact.relative_path`、`qa.keyframes_relative_path`、`checks.words_rendered` | 私下审阅 6 帧联系表并确认达标后，仅发布唯一最终 MP4。 |
| `"failed"` | `1` | `error.code`、`error.message`、`error.remedy` | 按提示做全任务最多 1 次有依据的 JSON 修正并重跑，不循环重试。 |

```text
# 1. 视频人像快切（自定义 4 词 + 结尾日期，偏上焦点锁定人物眼睛）
python3 '<包相对路径>/scripts/render.py' --out 'outputs/letter_cuts' --config-json '{"source":"inputs/clip.mp4","words":["I","STAY","HERE","NOW"],"end_text":"12 · 30 · 26","focus":[0.50,0.34]}'

# 2. 静态照片输入（保留原片柔和推拉 + 自定义本地配乐）
python3 '<包相对路径>/scripts/render.py' --out 'outputs/letter_cuts' --config-json '{"source":"inputs/portrait.jpg","words":["MOVE","FAST","HOLD","BEAT"],"end_text":"STUDIO CUT","bgm_path":"inputs/bgm.m4a"}'
```

- **保留原视频音频或静音**：默认 `"audio_mode":"reference"` 在无配乐时输出干净无声 MP4；传入 `"audio_mode":"original"` 可直接封装原视频自带音轨，传入 `"audio_mode":"mute"` 强制静音。
- **自定义纸纹与黑白反差**：可通过 `paper_color`、`contrast`、`halftone_strength` 微调亮黄纸底与半调网点质感，无需修改包内脚本。

---

## 随包资源

- `scripts/render.py`：亮黄纸纹生成、超粗字形遮罩、黑白半调合成与 `ffmpeg` 音视频管线固定脚本。
- `references/params.md`：完整 JSON 参数表、244 帧节拍说明与错误码指南。
- `assets/fonts/ArchivoBlack-Regular.ttf`：主体超粗块状大写字母遮罩字体。
- `assets/fonts/Oswald-Bold.ttf`：片尾居中深黑日期/落款紧凑无衬线字体。
- `assets/fonts/NotoSansSC-Bold.ttf`：仅在用户明确指定中文文案时的字形兜底。
- `assets/fonts/OFL.txt`：随包字体 SIL Open Font License 授权文本。

---

## 停止准则

- 修正达到 1 次上限后仍不满足视觉验收、环境缺少 `ffmpeg` 或发布受阻时，立即停止并如实告知用户，**绝不发布缺陷视频**。

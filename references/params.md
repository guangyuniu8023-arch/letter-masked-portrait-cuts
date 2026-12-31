# 参数与字段说明 · letter-masked-portrait-cuts

## 固定输出规格

- **画幅与分辨率**：`1088 × 816`（4:3 横版）
- **帧率与时长**：`30 fps`，共 `244` 帧，`8.133` 秒
- **视觉节拍与取景切换**：
  - `f0–34`：第 1 组粗黑大字遮罩（画面内高反差黑白半调人像，竖屏人像自动保真构图以完整呈现眼睛/面部/上半身，取景缩放 `1.02×`）
  - `f35–89`：第 2 组大字硬切，第 35 帧同步触发取景切换（`1.00×` 左移）
  - `f90–139`：第 3 组大字硬切（`1.05×` 右移）
  - `f140–228`：第 4 组大字硬切，第 176 帧同步触发近景推进切景（`1.10×`）
  - `f229–243`：硬切至纯亮黄纸纹底 + 居中极简深黑日期/落款行
- **视频编码**：H.264（`libx264`）、`yuv420p`、`+faststart`、默认 `crf=18`
- **音频策略**：默认 `"reference"`（优先封装随包参考音轨或 `bgm_path`；传 `"original"` 可保留原视频音轨；无可用音轨或传 `"mute"` 时输出干净无声 MP4，不添加程序合成音效）
- **质检产物**：`<out>/work/qa_keyframes.png`（6 帧 2×3 联系表，仅内部质检，严禁对外发布）

## JSON 配置字段

| 字段 | 类型 | 默认值 | 说明 |
| :--- | :--- | :--- | :--- |
| `source` | `string` | 必填 | 用户视频（`.mp4/.mov/.mkv/.webm`）或照片（`.jpg/.png/.webp`）沙箱相对路径（兼容 `video`/`photo`/`photos[0]`） |
| `words` | `string[]` | `["THIS","IS","MY","FRAME"]` | 1–6 组硬切大字文案（建议 4 组，默认纯英文，每词 1–6 个大写字母越短遮罩越饱满；仅用户明确要求时支持中文兜底） |
| `end_text` | `string` | `"12 · 30 · 26"` | `f229–243` 结尾居中深黑日期或极简英文落款短句（默认纯英文，仅用户明确要求时支持中文兜底） |
| `text` | `string[]` | 同 `words` + `end_text` | 兼容合并写法：传 5 项时前 4 项为大字、第 5 项为结尾落款 |
| `focus` | `[number, number]` | `[0.50, 0.36]` | 构图归一化焦点 `[fx, fy]`（竖屏人像自动保真保留 ≥75% 垂直视野，避免过度放大只剩局部五官） |
| `paper_color` | `string` | `"#e0b71c"` | 亮黄纸纹中心主色 HEX |
| `paper_edge_color` | `string` | `"#c8a61b"` | 亮黄纸纹边缘过渡色 HEX |
| `ink_color` | `string` | `"#080605"` | 黑白字内深墨色与片尾小字色 HEX |
| `contrast` | `number` | `1.48` | 字内黑白对比度倍率（`0.8–2.4`） |
| `halftone_strength` | `number` | `0.28` | 字内半调网点纹理混合强度（`0.0–0.7`） |
| `audio_mode` | `string` | `"reference"` | `"reference"` / `"original"`（保留视频原声）/ `"mute"`（静音） |
| `bgm_path` | `string` | 无 | 可选本地音频相对路径（自动循环/裁剪对齐 8.133 秒封装 AAC 128k） |
| `crf` | `integer` | `18` | H.264 压缩质量（`14–28`） |
| `seed` | `integer` | `49` | 纸纹噪点随机种子 |

## stdout 返回结构

```json
{
  "status": "success",
  "artifact": {
    "relative_path": "outputs/final.mp4",
    "format": "mp4",
    "width": 1088,
    "height": 816,
    "fps": 30,
    "frames": 244,
    "duration": 8.133,
    "audio": "mute"
  },
  "qa": {
    "keyframes_relative_path": "work/qa_keyframes.png",
    "sampled_frames": [5, 44, 92, 146, 192, 235]
  },
  "checks": {
    "input_kind": "video",
    "words_rendered": ["I", "STAY", "HERE", "NOW"],
    "end_text": "12 · 30 · 26",
    "framing_shift_frames": [35, 176],
    "glyph_coverage": "ok",
    "external_network_urls": 0
  },
  "visual_review": "not_performed"
}
```

## 常见错误码与处置

- `INVALID_JSON` / `INVALID_CONFIG`：检查 `--config-json` 是否合法且撇号已正确转义。
- `SOURCE_NOT_FOUND` / `UNSUPPORTED_FORMAT` / `VIDEO_DECODE_FAILED`：核对视频或照片相对路径与格式可读性。
- `FFMPEG_MISSING` / `FFMPEG_ENCODE_FAILED`：环境缺少 `ffmpeg` 时立即停止并如实告知用户。

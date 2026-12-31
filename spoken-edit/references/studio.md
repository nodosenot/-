# 本机审稿台

在技能目录运行，使用 Python 3.9+、FFmpeg 和 ffprobe。配乐另需 NumPy。程序优先查找 PATH，在 macOS 也会尝试即梦随附的 FFmpeg。项目和素材放在独立目录。已有审稿项目可以直接启动。

```sh
python3 -B scripts/studio.py "/项目/口播审稿" --open
python3 -B scripts/studio.py "/项目/口播审稿" --tables
```

首条命令开启本机页面，默认端口 47841，可用 --port 另选。第二条刷新 CSV 与可用的 SRT，适合无界面工作。交接和回传见[时间线交换](exchange.md)。

## 从原片准备项目

根据核听结果建立 UTF-8 清单，示例如下。替换 root、相对路径、时间和文案，再运行准备命令。

```json
{
  "title": "试吃采访",
  "root": "/素材目录",
  "sources": {"A": {"path": "采访/主机.mov", "cam": "A"}},
  "rows": [
    {"id": "a01", "source": "A", "start": 1200, "end": 3100, "speaker": "主厨",
     "text": "呢块皮好脆。", "kind": "推荐", "group": "口感"}
  ],
  "captions": {"a01": [[1200, 3100, "这块皮很脆。"]]},
  "orders": {"精简版": ["a01"], "完整版": ["a01"]},
  "tracks": []
}
```

```sh
python3 -B scripts/prepare.py "/项目/清单.json" "/项目/新审稿目录"
```

- 时间以每个原文件起点为零，整数毫秒，入点含、出点不含。相机时码另记。源编号用英文、数字、下划线或横线。程序从媒体读取帧率和时长，生成回听代理与 project.json。无声机位可先同步主收音。
- sources 中可加 alt 指向副机编号，offset 是副机时间减主机时间的毫秒数。channel 从 0 起选声道。当前审稿器按不重叠、至少 100 毫秒的独立句段工作。需要重复使用、重叠对白或细剪时可在外部时间线实现。
- 普通话字幕.json 可在项目里覆盖 captions，沿用同一字典结构和文件名，内容可换成其他语言。字幕文本逐行计时，留空隐藏。已有审稿记录时保留清单与编号，变更结构前另存并迁移记录。
- tracks 可列出 name 与 file，file 相对清单目录。可选 food、room 分别按源编号列原片毫秒区间，例如 {"A":[[1800,2100]]}。分轨按时间划分，同一时刻重叠的声源可能仍在一起。
- 审稿台用 30 fps 回听与混音。选句导出可独立选帧率。纯口播、配乐与完整预剪的入口按已有文件显示。导出选句时间线可直接使用当前顺序。
- 登记精剪时，在当前 version 子目录的「完整预剪」中放同名 MP4、SRT、CSV 和 review.json。按 scripts/picture.py 与 assets/desk.js 中的审片字段核对名称、帧率、帧数、镜头起止帧、来源及对应的 order、approved、captionEdits 快照。

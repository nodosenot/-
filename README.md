# 口播剪辑 1.1 · spoken-edit

用原片时间码选句，在本机审稿台调整顺序、修改字幕和试听配乐。随时导出当前选句，在达芬奇、Premiere Pro 或剪映里继续剪辑。交接流程无需连接特定软件的 MCP。

## 安装与使用

下载仓库并解压。macOS 可双击同目录的「安装口播剪辑.command」，已有版本会备份到 `~/.agents/skill-backups/`。也可把整个 `spoken-edit` 文件夹装到工具使用的技能目录。手动更新前建议留存之前的定制版本。

审稿程序需要 Python 3.9+、FFmpeg 和 ffprobe，配乐功能另需 NumPy。安装后在新对话中使用 `$spoken-edit`，例如「把当前选句交给达芬奇剪原片，另做一份剪映可用的独立片段，保留已改字幕」。

- [工作流程与可调整的创作偏好](spoken-edit/SKILL.md)
- [新建或打开审稿项目](spoken-edit/references/studio.md)
- [时间线导出、软件交接与修订回传](spoken-edit/references/exchange.md)

## 可交换的内容

| 交接内容 | 方式 |
| --- | --- |
| 达芬奇、PR 的口播主轨 | FCP 7 XML 引用原片，字幕与可用的 WAV 分轨另附 |
| 剪映及其他编辑器 | 按序编号的独立 MP4、SRT 和可用的 WAV 分轨 |
| 外部改动 | 单视频轨 XML 的整句调序或删除，等时码单行 SRT 的改字，回传另建审稿项目 |
| 扩展开发 | JSON 时间线、CSV 剪辑表及 Python 读写器 |

交接范围以口播选句为主。调色、叠层、花字、特效和外部混音等保留在各自工程中。版本兼容性可先用短样确认。新格式的测试可在仓库根目录执行 `python3 -B -m unittest discover -s spoken-edit/tests -v`。

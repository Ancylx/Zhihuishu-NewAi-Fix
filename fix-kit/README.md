# AutovisorFix

对智慧树 AI 课程（Autovisor v3.19.0 by loory 发行版）在实际运行中出现的问题所做的诊断、修复与验证记录。

> 本仓库**不包含** Autovisor 本体、第三方运行时（Python、Playwright、numpy、OpenCV）及其打包资源。  
> 仅包含诊断脚本、修复工具与问题分析文档。

## 背景

- 目标程序：`Autovisor.exe`（PyInstaller 打包，Python 3.13，Playwright + Edge）
- 使用场景：智慧树「AI 新形态课程」（`ai-smart-course-student-pro.zhihuishu.com`，`singleCourse/knowledgeStudy` / `learnPage`）
- 原始发行版在依赖安装、课程解析与视频完成判定上均存在与当前站点/运行环境不兼容的问题，表现为：装不上依赖、跑不起来、视频播完不打勾、长时间静默无响应。

## 已定位并修复的问题

| # | 现象 | 根因 | 处理 |
|---|---|---|---|
| 1 | 依赖安装失败：`numpy.core.multiarray failed to import`，随后 4 个镜像源全部 `WinError 5` | 安装器把 `opencv-python` 版本规范化为 3 段（`4.10.0.84 → 4.10.0`），与实际写盘版本比对后误选 numpy 1.x 时代的 `4.10.0.82`；失败的 `cv2.pyd` 留在进程内被占用，后续覆盖全部失败 | 将 numpy 2 兼容的 `opencv-python 4.10.0.84` 完整装入 `packages/` |
| 2 | `ai-smart 课程大纲为空, 未找到可学习的子项目` | 站点改版：知识点单元层被压平（`conlist-sub-content` 改为 `conlist-content`），原选择器与提取 JS 失效 | 替换 `modules.ai_smart` 中的选择器常量与大纲提取 JS |
| 3 | 视频播完提示「尚未标记资源完成」，学时始终记不上 | 站点按**真实墙钟时间**累计学习时长；1.8 倍速播到视频时间终点即停，只积累了约 55% 时长，之后视频结束、计时不再增长，永远达不到完成线 | 播放倍速改为 `1.0`（`config.ini: limitSpeed`） |
| 4 | 长时间（约 60 分钟）无日志、进程 CPU 为 0 | `wait_until_verification_hidden()` 为无日志、无超时死等：检测到人机验证后静默暂停，直到验证消失 | 改为显式提示、每 60 秒提醒、15 分钟兜底 |
| 5 | 个别条目「未找到子项目」（页面其实已 100%） | 页面异步渲染，`_load_home` 仅等 `.knowledge-content` 出现便去查条目，条目列表尚未渲染 | 查找前等待条目渲染，并重选模块页签重试（最多 5 轮） |
| 6 | 超长视频（如 1:56:08）每轮等到 12 分钟即放弃，永远补不完 | 等待上限硬编码 12 分钟，长于该时长的视频无法在单轮内完成 | 等待上限按视频时长自动放宽（时长 + 10 分钟，上限约 200 分钟），并保留 60 秒无进度即放弃 |
| 7 | 同名资源只有部分完成时被误判为已完成 | 完成判断按标题匹配，同名资源（如两个 `xx 00:19:33` / `xx 00:19:51`）中第一个已完成即被当作完成 | 记录为已知限制；本次对剩余资源单独补播 |

详细分析见 [`docs/root-cause.md`](docs/root-cause.md)。

## 目录结构

```
scripts/
  patch_exe.py        对 PyInstaller 产物做函数级替换并重建 PYZ / CArchive
  replacements.py     被替换的函数源码（新实现）
  install_opencv.py   安装与目标版本一致的 opencv-python 到 packages/
tools/
  check_progress.js   读取课程大纲，统计已完成 / 未完成条目
  inspect_item.js     查看某一课程条目的资源列表与完成状态
  targeted_play.js    对指定资源按指定倍速补播至完成
  watchdog.ps1        日志停更自动重启的看门狗
docs/
  root-cause.md       问题定位过程与证据
```

## 使用

### 1. 修复依赖（opencv）

```powershell
python scripts/install_opencv.py --app "D:\path\to\Autovisor by loory"
```

将 `opencv-python 4.10.0.84` 解压到 `<app>\packages\`，并清理旧的 `cv2` 目录与 `opencv_python-4.10.0.82.dist-info`。

### 2. 重新生成修复版 exe

需要 Python 3.13 与 PyInstaller（仅用于读取/重建归档）。

```powershell
python scripts/patch_exe.py --exe "D:\path\to\Autovisor.exe" --out "D:\path\to\Autovisor.fixed.exe"
```

脚本只替换 `modules.ai_smart`、`modules.tasks` 中的指定函数，其余 PYZ 条目逐字节保持不变。

### 3. 运行时设置

`config.ini`：

```ini
[course-option]
limitSpeed = 1.0
```

> 倍速超过 1.0 不会加速学时记录，只会让视频在时长未记满时结束，导致资源无法完成。

### 4. 诊断

```powershell
node tools/check_progress.js        # 统计剩余未完成条目
node tools/inspect_item.js "模块名" "条目名"   # 查看条目内资源完成情况
```

## 已知限制

- 站点前端结构会持续变化，选择器与字段可能再次漂移。
- 同名资源按标题判定完成存在误判，需人工确认或单独补播。
- 长时间运行仍可能遇到浏览器/Playwright 偶发挂起，建议配合 `tools/watchdog.ps1` 使用。

## 免责声明

本项目仅用于学习与技术研究，记录的是对第三方程序运行问题的分析与修复方法。请勿用于任何违反平台服务条款的用途。

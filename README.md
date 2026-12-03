## Autovisor

**作者：** loory

> 本仓库是 [`lllzzzyyyan-gif/Zhihuishu-NewAi`](https://github.com/lllzzzyyyan-gif/Zhihuishu-NewAi) 的私有修改版（v3.19.0，MIT），
> 在源码层修复了实际运行中遇到的若干问题，其余功能与上游一致。

### 本仓库相对上游的修改

| 文件 | 修改内容 | 解决的问题 |
|---|---|---|
| `modules/installer.py` | wheel 版本按**完整版本号**匹配；`is_installed()` 优先读 dist-info，不再 import 坏版本的 `cv2` | 误下 opencv 4.10.0.82（numpy 1.x 构建），报 `numpy.core.multiarray failed to import`，随后覆盖 `cv2.pyd` 报 `WinError 5` |
| `modules/ai_smart.py` | 大纲选择器与提取 JS 适配新版页面（单元层压平为 `conlist-content`） | `ai-smart 课程大纲为空, 未找到可学习的子项目` |
| `modules/ai_smart.py` | `_load_home()` 增加重试与「知识学习」页签兜底；`_find_target_item()` 等待条目渲染并重试 5 轮 | 页面慢时误报「未找到子项目」 |
| `modules/ai_smart.py` | `activate_resource()` 先解除 `.el-loading-mask` 的指针拦截再点击 | 点击资源时报 `el-loading-mask intercepts pointer events` |
| `modules/ai_smart.py` | `_wait_until_completed()` 等待上限按**视频时长**放宽，并保留无进度/已结束的防挂死判断 | 超长视频（如 1:56:08）每轮 12 分钟即被掐断，永远补不完 |
| `modules/tasks.py` | `wait_until_verification_hidden()` 增加提示、定期提醒与 15 分钟兜底 | 检测到人机验证时静默暂停数十分钟 |
| `modules/tasks.py` | `is_expected_polling_error()` 扩大可忽略的页面切换异常 | 后台任务因页面导航异常直接退出 |

### 重要：播放倍速

站点按**真实经过时间**累计学习时长。把倍速调到 1.0 以上不会加速计入，反而会在视频时间结束时只积累部分时长，导致资源永远无法完成。请保持：

```ini
[course-option]
limitSpeed = 1.0
```

### 配套补丁工具 fix-kit/

`fix-kit/` 是面向**已打包 exe** 的二进制补丁工具集（诊断脚本、看门狗、exe 重建工具），
用于无法重新构建源码时直接修复发行版，详见 [`fix-kit/README.md`](fix-kit/README.md)。

------
#### 2026/11/29 Autovisor-3.19.0 更新

**本次更新:**

- 完整支持**智慧树新版 AI 界面**下运行:
  - 新增 **新版融合 AI 学习页** (`fusioncourseh5.zhihuishu.com/stuStudy/aiStudy`) 支持: 自动关闭启动提醒/广告弹窗, 自动跳过不可点章节与已完成课时, 依次完成视频播放与 PPT/文档翻页, 实时输出总进度与剩余时限.
  - 整合 **AI 智慧课 / AI 新形态课程** (`ai-smart-course-student-pro.zhihuishu.com`) 自动化支持: 支持填写 `singleCourse/knowledgeStudy` 或 `learnPage` 地址, 自动完成视频播放、按知识点补齐"必学资源", 并支持自动刷取知识点掌握度 (带本地答案缓存 `data/mastery_answers.json`, 支持 `enableMastery` / `masteryTarget` 配置).
- 优化新版 SPA 课程页目录加载等待超时及融合/智慧慕课折叠目录自动展开.
- 精简运行结束流程, 移除赞赏码弹窗与相关图片资源.

------
#### 一、程序介绍

**项目简介:**

这是一个可无人监督的智慧树自动化学习程序, 基于微软的 Playwright 框架, 由 Python 和 JavaScript 编写而成. 核心原理是使用浏览器模拟用户操作.

**程序功能:**

- **全面支持新版 AI 界面** (新版融合 AI 学习页 `/stuStudy/aiStudy`、AI 智慧课、智慧慕课、融合共享课、智慧共享课、翻转课)
- **Windows 版支持 `.exe` 一键启动** (打包即用, 运行界面与窗口标题已统一标识)
- **支持自动登录** (登录后自动保存本地 Cookies, 下次免密登录)
- **自动通过登录滑块验证(可选)**
- **自动播放、静音、设置指定倍速与切换下一集**
- **自动跳过弹窗、弹题并处理 PPT/文档翻页**
- **自动检测暂停并自动续播, 实时显示总进度与剩余时间**
- **支持隐藏窗口后台刷课**
- **macOS 支持源码运行**
- **支持多种自定义配置与命令行诊断模式**

#### 二、发行版运行 (Windows exe 启动)

1. 请确保系统为 Windows 10 及以上.

2. 发行版文件夹内自带 **config.ini** (可能没显示 `.ini` 后缀名), 使用 **文本编辑器** 打开.

3. 根据文件内的注释填写配置文件:

   ```ini
   [user-account]
   ;配置账号密码，留空则打开网页后需手动登录
   username =
   password =

   [browser-option]
   ;配置浏览器,可选 Edge 或 Chrome
   driver = Edge
   ;指定浏览器所在路径,不填则使用默认路径
   EXE_PATH =

   [script-option]
   ;是否自动过登录时的滑块验证(默认:True)
   enableAutoCaptcha = True
   ;是否自动隐藏浏览器窗口(默认:False)
   enableHideWindow = False

   [course-option]
   ;限制每门课程刷课时长/min (不限制:0)
   limitMaxTime = 30
   ;限定播放倍速 (最高:1.8)
   limitSpeed = 1.0
   ;设置是否静音播放 (默认:True)
   soundOff = True
   ;AI智慧课: 视频刷完后是否继续把知识点掌握度(题目)刷满 (默认:True)
   enableMastery = True
   ;掌握度目标百分比 (1-100, 默认:100)
   masteryTarget = 100

   [course-url]
   ;配置要学习的课程链接,支持(智慧)共享课、翻转课、融合共享课、新版融合AI学习页(/stuStudy/aiStudy)、AI智慧课
   ;新版融合AI学习页填写 fusioncourseh5.zhihuishu.com/stuStudy/aiStudy/... 地址即可
   ;AI智慧课填写 singleCourse/knowledgeStudy 或 learnPage 地址即可, 会自动先刷视频再刷掌握度
   ;可继续添加多个课程链接
   URL1 =
   URL2 =
   ```

   - 默认启动系统自带的 Edge 浏览器;
   - 文件里的 **EXE_PATH 项** 用于自定义浏览器路径, 需要精确到**浏览器可执行文件的位置**, 可以保持默认不填;
   - 不知道浏览器的安装路径? 见下方 **四、常见问题**.
   - 确认 **保存修改** 后再退出.

4. 注意事项

   - **`config.ini` 配置项不需要加引号.**
   - **如果需要修改下载镜像源, 请编辑 `data/mirrors.json`.**

5. 双击运行 **Autovisor.exe**, 会自动打开浏览器, 进入网课界面后就能自动刷课了!

   (如果未设置 `enableAutoCaptcha = True`, 则需要**手动完成**登录时的滑块验证)

**发行版目录说明:**

- `Autovisor.exe`: 主程序可执行文件 (请勿单独移动 `.exe`, 如需迁移请拷贝整个发行目录).
- `internal/`: 内嵌 Python 运行时与 Playwright 依赖.
- `resources/`: 脚本等程序资源 (`stealth.min.js`).
- `packages/`: 自动下载的 NumPy、OpenCV 等运行时依赖.
- `data/`: 登录 Cookies、镜像源配置 (`mirrors.json`) 与 AI 智慧课答题缓存 (`mastery_answers.json`).
- `logs/`: 运行日志输出目录.

#### 三、源码运行与自行打包 exe

**1. Windows 源码运行与打包:**

需要 Python 3.10 ~ 3.13 与 [uv](https://docs.astral.sh/uv/):

```powershell
# 同步依赖环境
uv sync

# 复制配置模板并填写课程链接
copy config.ini.example config.ini

# 源码启动主程序 (或运行 GUI: uv run --extra gui python GUI.py)
uv run python Autovisor.py

# 自行打包生成 dist/Autovisor/Autovisor.exe
uv run --with pyinstaller python build.py
```

**2. macOS 源码运行:**

需要 macOS 11 (Big Sur) 及以上 (Apple Silicon / Intel 均可) 和系统 Chrome 浏览器. 先复制模板并填写配置:

```bash
cp config.macos.ini.example config.macos.ini
```

打开 `config.macos.ini`, 填入课程链接 (账号密码可留空, 用浏览器手动登录), 然后运行:

```bash
./run_macos.sh
```

首次运行会自动部署环境 (安装 `uv`、依赖和必要的浏览器), 之后直接启动. 环境或配置变化时会自动重新部署, 也可用 `./run_macos.sh --setup` 强制重建.

**3. 常用命令行诊断参数:**

```powershell
Autovisor.exe --help                   # 查看命令行参数帮助
Autovisor.exe --check-browser          # 仅测试浏览器启动与智慧树登录状态
Autovisor.exe --check-course "课程URL" # 阻止进度上报, 仅检查课程目录识别
Autovisor.exe --config "配置文件路径"  # 指定其他 config.ini 路径
Autovisor.exe --import-cookies "路径"  # 从 CookieJar JSON 导入智慧树 Cookie
```

#### 四、常见问题

1. 解压后没有 `Autovisor.exe` / 提示缺少依赖文件?

   - 多为杀毒软件误杀: 加入信任区后重新解压; 若使用源码请先执行 `build.py` 打包.

2. 第一次启动很久没反应 / 依赖下载失败?

   - 首次启用自动滑块时会检查并下载运行时依赖 (numpy、opencv-python), 等后台日志跑完即可; 下载失败会自动换用 `data/mirrors.json` 里的下一个镜像.
   - 报 `ModuleNotFoundError` / `ImportError: numpy...` 时, 删掉 `packages/` 目录重新运行.

3. 提示 **未检测到有效网址** / 一直 **等待登录完成**?

   - `[course-url]` 要填**课程学习/播放页**的地址, 不要填平台选课首页, 且不要加引号.
   - 未填写的空占位 (如 `URL2 = `) 启动时会提示忽略该网址, 属于正常现象.

4. 登录时还是要手动过滑块?

   - 只有 `enableAutoCaptcha = True` 才会自动过滑块, 否则需要手动完成.

5. 只出现命令行窗口, 没有浏览器界面?

   - 命令行是程序后台, 可以查看运行状态; 浏览器加载需要时间, 后台没异常退出就不必担心. 报错通常是浏览器路径配置有误.
   - 找浏览器路径: 打开 Edge 或 Chrome, 地址栏输入 `edge://version` 或 `chrome://version`, 其中的"可执行文件路径"就是.

6. 看不到浏览器窗口 / 想后台刷课 / 报 `MoveWindow 无效的窗口句柄`?

   - 最小化会让浏览器暂停渲染, 进度不增加, 也会影响弹题检测. 想后台刷课请用 `enableHideWindow = True`, 程序会把窗口移出屏幕.
   - 若报窗口句柄错误, 改回 `enableHideWindow = False`.

7. 新版 AI 界面该填什么链接?

   - **新版融合 AI 学习页**: 直接填写 `https://fusioncourseh5.zhihuishu.com/stuStudy/aiStudy/...` 形式的页面地址, 程序会自动跳过已学课时并处理视频与 PPT 翻页.
   - **AI 智慧课 / AI 新形态课程**: 填写 `.../singleCourse/knowledgeStudy/...` 或 `/learnPage/...` 地址, 程序会自动先刷视频、补齐必学资源, 再刷取知识点掌握度.

8. 弹题关不掉 / 程序卡住?

   - 弹题随时可能出现, 而检测不是实时的, 所以无法完全消除; 页面长时间无响应时, 先确认浏览器没有被最小化.

9. 遇到传统课程的非视频章节会卡住?

   - 新版融合 AI 学习页与 AI 智慧课已支持文档/PPT 资源处理; 传统旧版课程仍以视频课时为主, 若遇纯文档章节可手动切换至下一视频课时.

------
#### 已知问题

- **长时间挂机**有概率弹出人机验证, 程序检测到后会暂停操作, 直到手动验证完成;
- 浏览器窗口若**最小化**可能导致视频播放进度不增加;
- 若出现其他异常崩溃, 请附上 `logs/` 目录下的最新日志文件进行排查.

#### 写在最后

如果这个整理版对你有帮助, 欢迎点亮 Star ⭐ 支持!

#### 参考与致谢

本项目基于以下两位作者的开源工作整合与适配, 特此致谢:

1. **CXRunfree**（原作者 / 上游核心框架）: [https://github.com/CXRunfree/Autovisor](https://github.com/CXRunfree/Autovisor)
2. **LoMoCatAp**（AI 智慧课模块及拓展功能参考）: [https://github.com/LoMoCatAp/Autovisor](https://github.com/LoMoCatAp/Autovisor)（`feat/ai-smart-course` 分支: [https://github.com/LoMoCatAp/Autovisor/tree/feat/ai-smart-course](https://github.com/LoMoCatAp/Autovisor/tree/feat/ai-smart-course)）

**声明：本程序只可用于学习和研究计算机原理, 请于 24h 内删除所有存档！**

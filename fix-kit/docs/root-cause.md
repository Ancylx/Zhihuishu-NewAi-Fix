# 问题定位记录

环境：Windows 10 19045 / Python 3.13（打包）/ Playwright 1.61 / Edge 158。  
目标：Autovisor v3.19.0（by loory），课程为智慧树 AI 新形态课程。

---

## 1. 依赖安装失败

**现象**

```
[INFO] numpy-2.1.3 已安装！
[INFO] opencv-python-4.10.0.84 未安装，开始下载...
[ERROR] opencv-python-4.10.0.84 使用 Huawei 镜像源失败：numpy.core.multiarray failed to import
[ERROR] opencv-python-4.10.0.84 使用 Aliyun 镜像源失败：[WinError 5] 拒绝访问。: packages\cv2\cv2.pyd
（Tsinghua / Official 同样 WinError 5）
```

**根因**

1. `normalize_version()` 对 `opencv-python` 只保留三段（`4.10.0.84 → 4.10.0`），`is_compatible_wheel()` 用同一规则比较，于是索引页上的 `4.10.0.82` 被当作目标版本，且直接取第一个匹配项。
2. `4.10.0.82` 是针对 numpy 1.x 构建的，与已安装的 numpy 2.1.3 不兼容，导入时报 `numpy.core.multiarray failed to import`。
3. `is_installed()` 通过 `import cv2` 探测，失败的 `cv2.pyd` 会留在进程内被加载；之后每次重试覆盖该文件都得到 `WinError 5`，程序无法自愈。

**处理**

把与 numpy 2 兼容的 `opencv-python 4.10.0.84` 完整解压到 `packages/`（包含此前缺失的 `cv2/config.py` 等），删除半损的 `cv2` 目录、`opencv_python-4.10.0.82.dist-info` 与残留的 0 字节 whl。

---

## 2. AI 智慧课大纲为空

**现象**

```
ai-smart 课程大纲 | 子项目=0 进度未满=0 待核对=0
ai-smart 课程大纲为空, 未找到可学习的子项目.
```

**取证**

用同 Cookie 的独立 Playwright 打开课程页，页面里实际存在 18 个 `div[id^='knowledgeItem-']`、91 个条目；但页面结构已变为：

```
div#knowledgeItem-X
  div.content-list-title > .title-left-text        ← 模块标题
  div.content-list
    div.conlist-content                             ← 新的中间层
      div.conlist-content-box > .item-content
```

原代码期待 `:scope > .content-list > .conlist-sub-content` 与 `.title-left-sub-text`，两者在页面上均不存在，导致模块能匹配、单元层为空，最终子项目数为 0。

**处理**

替换 `modules.ai_smart` 中三处：

- `UNIT_ITEM`：`:scope > .content-list > .conlist-sub-content` → `:scope > .content-list > .conlist-content`
- 单元标题选择器：`:scope > .content-list-title .title-left-sub-text` → `:scope > .conlist-content-box .item-content .item-title`
- `extract_outline` 的提取 JS：按新层级生成 `{module: {units: [{title, items}]}}`

---

## 3. 视频播完不标记完成

**现象**

视频播到分段终点后提示：

```
视频分段已播完, 但页面尚未标记资源完成.
视频已结束但页面未标记完成, 停止等待该资源.
```

即使等待 60 分钟也不会变为已完成；课程条目的「学习进度」长期停在 0%–95%。

**取证**

同一账号、同一视频、同一知识点的 A/B 测试（读取页面 `studyRecord` 相关接口）：

| 播放方式 | 墙钟耗时 | 服务端记录的观看时长增量 |
|---|---|---|
| 1.8 倍速 | 60 s | +60 s（视频时间前进 110 s） |
| 1.0 倍速 | 45 s | +40~45 s |

结论：站点按**真实经过时间**累计学习时长，不按视频进度。

1.8 倍速下，程序播到“视频时间终点”就停止，此时实际只积累了约 1/1.8 ≈ 55% 的时长；视频已经结束、计时不再增长，因此永远达不到完成线。

**处理**

`config.ini` 中 `limitSpeed` 改为 `1.0`。  
改为 1.0 后，同一批视频在播完后被站点标记为「已完成」，实测「函数定义」「类的定义与使用」等条目全部转为已完成。

---

## 4. 长时间静默无响应

**现象**

日志在播放中途突然停止，进程 CPU 为 0，持续数十分钟；恢复后第一条日志是「视频连续 120 秒未推进」。

**根因**

`_wait_for_verification()` 在检测到人机验证时调用 `wait_until_verification_hidden()`，后者是：

```python
while has_visible_verification(page):
    await asyncio.sleep(0.5)
```

无日志、无超时。浏览器窗口被控制台或其它窗口遮挡时，用户看不到验证弹窗，程序就一直静默暂停。

**处理**

将其替换为：检测到验证时打印明确提示、每 60 秒提醒一次、最长等待 15 分钟后继续。

---

## 5. 条目“未找到子项目”

**现象**

部分条目（如「图形编程」「语音识别」）报：

```
未找到子项目: 多媒体编程 / 图形编程 / 图形编程
```

但站点侧这些条目其实是 100% 完成。

**根因**

`_load_home()` 只等待 `.knowledge-content` 出现，随后 `_find_target_item()` 立即查找条目；此时条目列表尚未渲染（页面异步渲染），查找返回空。

**处理**

`_find_target_item()` 改为：先等待 `.conlist-content-box > .item-content` 渲染（最长 12 秒），找不到则重选模块页签并重试，最多 5 轮。

---

## 6. 超长视频永远补不完

**现象**

`数据分析模块pandas`（总长 1:56:08）每次运行都在等待约 12 分钟后报「等待资源完成超时 / 资源未完成」，进度长期停在 92%。

**根因**

等待上限被固定为 12 分钟，短于视频时长；而该资源没有可解析的知识点分段，程序只能“边播边轮询已完成”，到点即放弃。

**处理**

等待上限改为按视频实际时长计算：`时长 + 10 分钟`，上限约 200 分钟；同时保留“视频 60 秒无进度 / 无视频元素”即放弃的防挂死逻辑。

---

## 7. 同名资源误判

**现象**

`网络程序设计 / 网页内容读取与网页爬虫` 长期停在 75%。

**取证**

该条目下有两条同名视频：

- `网页内容读取与域名处理基础知识 00:19:33` — 已完成
- `网页内容读取与域名处理基础知识 00:19:51` — 30%

**根因**

资源完成判断按标题匹配，第一个同名资源已完成即被认为完成，第二条视频被跳过。

**处理**

本次对第二条视频单独按 1.0 倍速补播至 `1191/1191`，随后卡片变为「已完成」，全课程复核 `TOTAL 91 DONE 91 PENDING 0`。  
代码层面未改（需改动完成判定为“按具体卡片元素”），列为已知限制。

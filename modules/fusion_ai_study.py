# encoding=utf-8
"""智慧树新版融合 AI 学习页 (/stuStudy/aiStudy) 自动化模块.

覆盖页面特征 (fusioncourseh5.zhihuishu.com/stuStudy/aiStudy):
- 启动广告/提醒弹窗: .el-dialog__wrapper.courseRemind / .courseRemindAd
- 左侧目录: li.clearfix.video (不可点章节带 .forbidClick, 当前节点带 .activeNode,
  进度位于 .el-progress[aria-valuenow] 或 .resource-text 的 "必学 X/Y")
- 右侧资源卡片: .resources-item (完成带 .isFinsh / "已完成", 激活带 .active,
  类型通过 .file-type.file-video / .file-ppt 与 .video-time / .file-name 区分)
- 视频播放器: Video.js (#vjs_container_html5_api / video.vjs-tech)
- PPT 阅读器: .ppt-preview-container (.page-current / .page-total / .next-page-btn / .page-show)
"""
import asyncio
import re
import time
from urllib.parse import urlparse

from playwright.async_api import Locator, Page, TimeoutError
from playwright._impl._errors import TargetClosedError

from modules.course_playback import elapsed_minutes
from modules.course_runner import CourseOutcome
from modules.fusion_adapter import FusionAdapter
from modules.lesson_navigation import has_class, parse_progress_value
from modules.progress import format_clock, show_overall_progress
from modules.tasks import (
    has_visible_element,
    has_visible_verification,
    wait_until_verification_hidden,
)
from modules.video_state import (
    COURSE_VIDEO_SELECTOR,
    has_valid_duration,
    tail_retry_time,
    video_at_end,
)

FUSION_AI_STUDY_HOST = "fusioncourseh5.zhihuishu.com"
FUSION_AI_STUDY_PATH = "/stustudy/aistudy"

LESSON_SELECTOR = "li.clearfix.video:not(.forbidClick)"
LESSON_ACTIVE_CLASS = "activeNode"
RESOURCE_ITEM_SELECTOR = ".resources-item"

CATALOG_WAIT_TIMEOUT_SECONDS = 45
LESSON_CLICK_TIMEOUT_MS = 10_000
LESSON_ACTIVE_TIMEOUT_MS = 8_000
RESOURCE_LIST_TIMEOUT_MS = 10_000
RESOURCE_ACTIVE_TIMEOUT_MS = 8_000
VIDEO_READY_TIMEOUT_SECONDS = 30
STALL_TIMEOUT_SECONDS = 120

_DISMISS_POPUPS_JS = """() => {
    const clicked = [];
    const skipSelector = '.ai-class-exercise-dialog, .yidun_modal, .yidun_popup, [id^="tcaptcha_transform"], .topic-title';
    const labels = new Set(['下次再说', '我知道了', '知道了', '不再提示', '暂不提醒', '关闭', '取消']);
    const wrappers = document.querySelectorAll('.el-dialog__wrapper, .ss2077-custom-modal');
    for (const dlg of wrappers) {
        const style = getComputedStyle(dlg);
        if (style.display === 'none' || style.visibility === 'hidden' || dlg.offsetWidth === 0) {
            continue;
        }
        if (dlg.querySelector(skipSelector) || dlg.querySelector('.el-scrollbar__view .topic-item')) {
            continue;
        }
        const cand = [...dlg.querySelectorAll('button, div, span, a')].find(
            (el) => el.children.length === 0 && labels.has((el.innerText || '').trim())
        );
        if (cand) {
            cand.click();
            clicked.push('text:' + (cand.innerText || '').trim());
            continue;
        }
        const closeBtn = dlg.querySelector(
            '.el-dialog__headerbtn, .el-dialog__close, .el-icon-error, .iconguanbi, .ss2077-custom-title > img.icon'
        );
        if (closeBtn) {
            closeBtn.click();
            clicked.push('close:' + (closeBtn.className || closeBtn.tagName));
        }
    }
    return clicked;
}"""


def is_fusion_ai_study_url(url: str | None) -> bool:
    if not url:
        return False
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    hostname = (parsed.hostname or "").lower()
    path = (parsed.path or "").lower()
    return hostname == FUSION_AI_STUDY_HOST and FUSION_AI_STUDY_PATH in path


def parse_resource_text_progress(text: str | None) -> int | None:
    matched = re.search(r"(\d+)\s*/\s*(\d+)", text or "")
    if not matched:
        return None
    done = int(matched.group(1))
    total = int(matched.group(2))
    if total <= 0:
        return 100
    return max(0, min(int(done * 100 / total), 100))


def parse_video_clock(text: str | None) -> int | None:
    parts = [part.strip() for part in (text or "").split(":")]
    if len(parts) not in (2, 3) or not all(part.isdigit() for part in parts):
        return None
    numbers = [int(part) for part in parts]
    if len(numbers) == 2:
        minutes, seconds = numbers
        return minutes * 60 + seconds
    hours, minutes, seconds = numbers
    return hours * 3600 + minutes * 60 + seconds


def classify_resource_kind(
    file_type_class: str | None,
    file_name: str | None = "",
    video_time: str | None = "",
) -> str:
    cls = (file_type_class or "").lower()
    name = (file_name or "").strip().lower()
    if "file-video" in cls or name.endswith((".mp4", ".m3u8", ".mov", ".flv", ".webm")):
        return "video"
    parsed_time = parse_video_clock(video_time)
    if parsed_time is not None and parsed_time > 0:
        return "video"
    if "file-ppt" in cls or name.endswith((".ppt", ".pptx")):
        return "ppt"
    return "doc"


async def dismiss_ai_study_popups(page: Page, logger=None) -> list[str]:
    try:
        clicked = await page.evaluate(_DISMISS_POPUPS_JS) or []
    except TargetClosedError:
        raise
    except Exception as exc:
        if logger:
            logger.debug_throttled(
                "ai_study:popup",
                f"关闭页面弹窗跳过: {logger.summarize_exception(exc)}",
            )
        return []
    if clicked:
        if logger:
            logger.debug(f"已关闭页面弹窗: {', '.join(clicked)}")
        await page.wait_for_timeout(400)
    return clicked


async def get_ai_study_lesson_progress(lesson: Locator) -> int:
    progress = lesson.locator(".el-progress[aria-valuenow]").first
    if await progress.count() > 0:
        value = await progress.get_attribute("aria-valuenow")
        return parse_progress_value(value)
    res_text = lesson.locator(".resource-text").first
    if await res_text.count() > 0:
        parsed = parse_resource_text_progress(await res_text.text_content())
        if parsed is not None:
            return parsed
    return 0


async def get_ai_study_lesson_title(lesson: Locator) -> str:
    hour = ""
    hour_el = lesson.locator(".hour").first
    if await hour_el.count() > 0:
        hour = " ".join((await hour_el.text_content() or "").split())
    title = ""
    title_el = lesson.locator(".catalogue_title").first
    if await title_el.count() > 0:
        title = await title_el.get_attribute("title") or ""
        if not title.strip():
            title = await title_el.text_content() or ""
        title = " ".join(title.split())
    combined = " ".join(part for part in (hour, title) if part)
    return combined or "当前课时"


async def collect_ai_study_lessons(page: Page) -> list[dict]:
    rows = await page.locator(LESSON_SELECTOR).evaluate_all(
        """(items) => items.map((el, index) => {
            const hour = (el.querySelector('.hour')?.textContent || '').replace(/\\s+/g, ' ').trim();
            const titleEl = el.querySelector('.catalogue_title');
            const rawTitle = (titleEl?.getAttribute('title') || titleEl?.textContent || '').replace(/\\s+/g, ' ').trim();
            const progEl = el.querySelector('.el-progress[aria-valuenow]');
            const rawProg = progEl ? progEl.getAttribute('aria-valuenow') : null;
            const resText = (el.querySelector('.resource-text')?.textContent || '').replace(/\\s+/g, ' ').trim();
            const active = (el.className || '').split(/\\s+/).includes('activeNode');
            return { index, hour, title: rawTitle, rawProg, resText, active };
        })"""
    )
    lessons = []
    for row in rows or []:
        if row.get("rawProg") is not None:
            progress = parse_progress_value(row.get("rawProg"))
        else:
            parsed = parse_resource_text_progress(row.get("resText"))
            progress = parsed if parsed is not None else 0
        hour = row.get("hour") or ""
        title = row.get("title") or ""
        label = " ".join(part for part in (hour, title) if part) or f"课时 {row['index'] + 1}"
        lessons.append(
            {
                "index": row["index"],
                "hour": hour,
                "title": title,
                "label": label,
                "progress": progress,
                "res_text": row.get("resText") or "",
                "active": bool(row.get("active")),
            }
        )
    return lessons


async def _wait_for_lesson_catalog(page: Page) -> None:
    deadline = time.monotonic() + CATALOG_WAIT_TIMEOUT_SECONDS
    while True:
        if await has_visible_verification(page):
            await wait_until_verification_hidden(page)
            deadline = time.monotonic() + CATALOG_WAIT_TIMEOUT_SECONDS
        remaining_ms = int(max(0, deadline - time.monotonic()) * 1000)
        if remaining_ms <= 0:
            raise RuntimeError("fusion-ai-study 课程目录加载超时")
        try:
            await page.wait_for_selector(
                LESSON_SELECTOR, state="attached", timeout=min(1500, remaining_ms)
            )
            return
        except TimeoutError:
            await dismiss_ai_study_popups(page)


async def _wait_lesson_active(
    page: Page, lesson_index: int, timeout_ms: int = LESSON_ACTIVE_TIMEOUT_MS
) -> bool:
    deadline = asyncio.get_running_loop().time() + timeout_ms / 1000
    while asyncio.get_running_loop().time() < deadline:
        cls = await page.locator(LESSON_SELECTOR).nth(lesson_index).get_attribute("class")
        if has_class(cls, LESSON_ACTIVE_CLASS):
            return True
        await asyncio.sleep(0.2)
    return False


async def _resource_signature(page: Page) -> list[str]:
    try:
        return await page.locator(RESOURCE_ITEM_SELECTOR).evaluate_all(
            """(rows) => rows.map((el) => {
                const card = el.querySelector('.basic-info-video-card-container');
                const id = card ? (card.getAttribute('data') || '') : '';
                const name = (el.querySelector('.file-name')?.textContent || '').trim();
                return `${id}:${name}`;
            })"""
        )
    except Exception:
        return []


async def select_ai_study_lesson(
    page: Page,
    index: int,
    logger=None,
    timeout_ms: int = LESSON_ACTIVE_TIMEOUT_MS,
) -> bool:
    lesson = page.locator(LESSON_SELECTOR).nth(index)
    was_active = has_class(await lesson.get_attribute("class"), LESSON_ACTIVE_CLASS)
    prev_sig = [] if was_active else await _resource_signature(page)

    for attempt in range(2):
        await dismiss_ai_study_popups(page, logger)
        lesson = page.locator(LESSON_SELECTOR).nth(index)
        await lesson.scroll_into_view_if_needed(timeout=LESSON_CLICK_TIMEOUT_MS)
        try:
            await lesson.click(timeout=LESSON_CLICK_TIMEOUT_MS)
        except TimeoutError:
            await dismiss_ai_study_popups(page, logger)
            await lesson.click(timeout=LESSON_CLICK_TIMEOUT_MS)
        if await _wait_lesson_active(page, index, timeout_ms=timeout_ms):
            break
        if attempt == 0 and logger:
            logger.warn("课时切换超时, 正在重试一次.", shift=True)
    else:
        return False

    try:
        await page.wait_for_selector(
            RESOURCE_ITEM_SELECTOR, state="attached", timeout=RESOURCE_LIST_TIMEOUT_MS
        )
    except TimeoutError:
        return True

    if not was_active and prev_sig:
        deadline = asyncio.get_running_loop().time() + 5.0
        while asyncio.get_running_loop().time() < deadline:
            cur_sig = await _resource_signature(page)
            if cur_sig and cur_sig != prev_sig:
                break
            await asyncio.sleep(0.2)
    await page.wait_for_timeout(600)

    try:
        tabs = page.locator(".label-name")
        for i in range(await tabs.count()):
            tab = tabs.nth(i)
            text = " ".join((await tab.text_content() or "").split())
            if text.startswith("全部") and not has_class(
                await tab.get_attribute("class"), "active"
            ):
                await tab.click(timeout=3000)
                await page.wait_for_timeout(400)
                break
    except Exception:
        pass
    return True


async def get_lesson_progress_by_index(page: Page, lesson_index: int) -> int:
    locator = page.locator(LESSON_SELECTOR)
    if lesson_index >= await locator.count():
        return 0
    return await get_ai_study_lesson_progress(locator.nth(lesson_index))


async def list_ai_study_resources(page: Page) -> list[dict]:
    items = await page.locator(RESOURCE_ITEM_SELECTOR).evaluate_all(
        """(rows) => rows.map((el, index) => {
            const card = el.querySelector('.basic-info-video-card-container');
            const dataId = card ? (card.getAttribute('data') || '') : '';
            const name = (el.querySelector('.file-name')?.textContent || '').replace(/\\s+/g, ' ').trim();
            const fileType = el.querySelector('.file-type')?.className || '';
            const videoTime = (el.querySelector('.video-time')?.textContent || '').replace(/\\s+/g, ' ').trim();
            const finished = Boolean(el.querySelector('.isFinsh')) || (el.innerText || '').includes('已完成');
            const active = (el.className || '').split(/\\s+/).includes('active');
            return { index, dataId, name, fileType, videoTime, finished, active };
        })"""
    )
    resources = []
    for item in items or []:
        name = item.get("name") or f"资源 {item['index'] + 1}"
        file_type = item.get("fileType") or ""
        video_time = item.get("videoTime") or ""
        resources.append(
            {
                "index": item["index"],
                "data_id": item.get("dataId") or "",
                "name": name,
                "file_type": file_type,
                "video_time": video_time,
                "duration_seconds": parse_video_clock(video_time),
                "finished": bool(item.get("finished")),
                "active": bool(item.get("active")),
                "kind": classify_resource_kind(file_type, name, video_time),
            }
        )
    return resources


async def is_ai_study_resource_finished(
    page: Page, res_index: int, data_id: str = ""
) -> bool:
    if data_id:
        by_id = page.locator(f"{RESOURCE_ITEM_SELECTOR}:has([data='{data_id}'])")
        if await by_id.count() > 0:
            res = by_id.first
            try:
                return bool(
                    await res.evaluate(
                        """(el) => Boolean(el.querySelector('.isFinsh')) || (el.innerText || '').includes('已完成')"""
                    )
                )
            except TargetClosedError:
                raise
            except Exception:
                return False

    locator = page.locator(RESOURCE_ITEM_SELECTOR)
    if res_index >= await locator.count():
        return False
    res = locator.nth(res_index)
    try:
        return bool(
            await res.evaluate(
                """(el) => Boolean(el.querySelector('.isFinsh')) || (el.innerText || '').includes('已完成')"""
            )
        )
    except TargetClosedError:
        raise
    except Exception:
        return False


async def activate_ai_study_resource(
    page: Page,
    res_index: int,
    logger=None,
    timeout_ms: int = RESOURCE_ACTIVE_TIMEOUT_MS,
) -> bool:
    for _ in range(2):
        await dismiss_ai_study_popups(page, logger)
        res = page.locator(RESOURCE_ITEM_SELECTOR).nth(res_index)
        await res.scroll_into_view_if_needed(timeout=LESSON_CLICK_TIMEOUT_MS)
        await res.click(timeout=LESSON_CLICK_TIMEOUT_MS)
        deadline = asyncio.get_running_loop().time() + timeout_ms / 1000
        while asyncio.get_running_loop().time() < deadline:
            cls = await page.locator(RESOURCE_ITEM_SELECTOR).nth(res_index).get_attribute("class")
            if has_class(cls, "active"):
                return True
            await asyncio.sleep(0.2)
    return False


async def _wait_for_resource_finished_poll(
    page: Page, res_index: int, timeout_ms: int = 8_000, data_id: str = ""
) -> bool:
    deadline = asyncio.get_running_loop().time() + timeout_ms / 1000
    while asyncio.get_running_loop().time() < deadline:
        if await is_ai_study_resource_finished(page, res_index, data_id=data_id):
            return True
        await asyncio.sleep(0.3)
    return False


async def complete_ai_study_document(
    page: Page,
    res_index: int,
    title: str,
    logger,
    data_id: str = "",
    completed_lessons: int = 0,
    total_lessons: int = 0,
) -> bool:
    await page.wait_for_timeout(1500)
    if await is_ai_study_resource_finished(page, res_index, data_id=data_id):
        return True

    page_total = 0
    try:
        total_text = await page.locator(".page-total").first.text_content(timeout=1500)
        if total_text and total_text.strip().isdigit():
            page_total = int(total_text.strip())
    except Exception:
        page_total = 0

    max_steps = max(page_total + 2, 12)
    next_page = page.locator(".little-btn.next-page-btn").first
    next_step = page.locator(".little-btn.next-step-btn").first
    has_next_page = await next_page.count() > 0
    has_next_step = await next_step.count() > 0

    if has_next_page or has_next_step:
        for step in range(1, max_steps + 1):
            if await is_ai_study_resource_finished(page, res_index, data_id=data_id):
                if total_lessons > 0:
                    show_overall_progress(completed_lessons, total_lessons, 100, label="文档")
                return True
            if total_lessons > 0:
                doc_pct = int(step * 100 // max_steps)
                detail = f"{min(step, page_total)}/{page_total}页" if page_total > 0 else ""
                show_overall_progress(completed_lessons, total_lessons, doc_pct, label="文档", detail=detail)
            await dismiss_ai_study_popups(page, logger)
            btn = next_page if has_next_page else next_step
            try:
                await btn.click(timeout=2000)
            except Exception:
                pass
            await page.wait_for_timeout(450)
            if page_total > 0:
                try:
                    cur_text = await page.locator(".page-current").first.text_content(timeout=800)
                    if cur_text and cur_text.strip().isdigit() and int(cur_text.strip()) >= page_total:
                        break
                except Exception:
                    pass

        if not await is_ai_study_resource_finished(page, res_index, data_id=data_id):
            thumbs = page.locator(".page-show")
            thumb_count = await thumbs.count()
            if thumb_count > 0:
                for idx in range(thumb_count):
                    if await is_ai_study_resource_finished(page, res_index, data_id=data_id):
                        return True
                    try:
                        await thumbs.nth(idx).click(timeout=1500)
                        await page.wait_for_timeout(250)
                    except Exception:
                        pass
    else:
        for step in range(1, 7):
            if await is_ai_study_resource_finished(page, res_index, data_id=data_id):
                return True
            if total_lessons > 0:
                show_overall_progress(completed_lessons, total_lessons, int(step * 100 // 6), label="文档")
            await page.evaluate(
                """() => {
                    for (const el of document.querySelectorAll('.preview-warp, .pdf-container, .doc-container, .ppt-box')) {
                        el.scrollTop = el.scrollHeight;
                    }
                }"""
            )
            try:
                await page.keyboard.press("PageDown")
                await page.wait_for_timeout(200)
                await page.keyboard.press("ArrowRight")
                await page.wait_for_timeout(200)
                await page.mouse.wheel(0, 1200)
            except Exception:
                pass
            await page.wait_for_timeout(500)

    if await _wait_for_resource_finished_poll(
        page, res_index, timeout_ms=8_000, data_id=data_id
    ):
        if total_lessons > 0:
            show_overall_progress(completed_lessons, total_lessons, 100, label="文档")
        return True
    logger.warn(f"文档/PPT 资源未确认完成: {title}", shift=True)
    return False


async def _wait_for_video_ready(page: Page) -> float | None:
    deadline = time.monotonic() + VIDEO_READY_TIMEOUT_SECONDS
    while time.monotonic() < deadline and not page.is_closed():
        if await has_visible_verification(page):
            wait_start = time.monotonic()
            await wait_until_verification_hidden(page)
            deadline += time.monotonic() - wait_start
            continue
        try:
            await page.wait_for_selector(
                COURSE_VIDEO_SELECTOR, state="attached", timeout=1000
            )
            duration = await page.evaluate(
                """(sel) => {
                    const v = document.querySelector(sel);
                    return v && Number.isFinite(v.duration) ? v.duration : null;
                }""",
                COURSE_VIDEO_SELECTOR,
            )
            if has_valid_duration(duration):
                return float(duration)
        except TimeoutError:
            pass
        await asyncio.sleep(0.5)
    return None


async def _apply_video_controls(page: Page, config, force_play: bool = False) -> dict | None:
    return await page.evaluate(
        """(opts) => {
            const v = document.querySelector(opts.selector);
            if (!v) return null;
            if (opts.soundOff) {
                if (!v.muted) v.muted = true;
                if (v.volume !== 0) v.volume = 0;
            }
            if (opts.speed && Math.abs(v.playbackRate - opts.speed) > 0.01) {
                v.playbackRate = opts.speed;
            }
            if (opts.forcePlay && v.paused && !v.ended) {
                v.play().catch(() => {});
            }
            return {
                paused: Boolean(v.paused),
                ended: Boolean(v.ended),
                currentTime: Number(v.currentTime || 0),
                duration: Number.isFinite(v.duration) ? Number(v.duration) : 0,
            };
        }""",
        {
            "selector": COURSE_VIDEO_SELECTOR,
            "soundOff": bool(config.soundOff),
            "speed": float(config.limitSpeed),
            "forcePlay": force_play,
        },
    )


async def _try_start_video(page: Page, config) -> None:
    state = await _apply_video_controls(page, config, force_play=True)
    if state and not state.get("paused"):
        return
    for sel in (".vjs-big-play-button", ".vjs-play-control", COURSE_VIDEO_SELECTOR):
        try:
            loc = page.locator(sel).first
            if await loc.count() and await loc.is_visible():
                await loc.click(timeout=2000)
                await page.wait_for_timeout(300)
                state = await _apply_video_controls(page, config, force_play=True)
                if state and not state.get("paused"):
                    return
        except Exception:
            continue


async def watch_ai_study_video(
    page: Page,
    lesson_index: int,
    res_index: int,
    title: str,
    fallback_seconds: int | None,
    config,
    logger,
    started_at: float,
    paused_before: float,
    playback_enabled: asyncio.Event,
    data_id: str = "",
    completed_lessons: int = 0,
    total_lessons: int = 0,
) -> tuple[float, bool, bool]:
    paused_time = 0.0
    total_time = await _wait_for_video_ready(page)
    if not has_valid_duration(total_time):
        if fallback_seconds and fallback_seconds > 0:
            total_time = float(fallback_seconds)
        else:
            logger.warn(f"视频元数据加载超时, 停止当前资源: {title}", shift=True)
            return paused_time, False, False

    playback_enabled.set()
    try:
        await dismiss_ai_study_popups(page, logger)
        await _try_start_video(page, config)
        logger.event("视频元数据", 资源=title, 时长=f"{total_time:.1f}s")

        retry_count = 0
        last_video_time = -1.0
        last_activity = time.monotonic()

        while True:
            if 0 < config.limitMaxTime <= elapsed_minutes(
                started_at, paused_before + paused_time
            ):
                return paused_time, False, True

            if await has_visible_verification(page):
                wait_start = time.time()
                await wait_until_verification_hidden(page)
                waited = time.time() - wait_start
                paused_time += waited
                logger.event("安全验证等待", 模块="fusion-ai-study", 耗时=f"{waited:.1f}s")
                last_activity = time.monotonic()
                continue

            if await has_visible_element(page, (".topic-title",)):
                wait_start = time.time()
                while await has_visible_element(page, (".topic-title",)):
                    await asyncio.sleep(0.5)
                waited = time.time() - wait_start
                paused_time += waited
                logger.event("课中弹题等待", 模块="fusion-ai-study", 耗时=f"{waited:.1f}s")
                last_activity = time.monotonic()
                continue

            if await FusionAdapter.skip_ai_exercise(page):
                last_activity = time.monotonic()
                continue

            await dismiss_ai_study_popups(page, logger)

            if await is_ai_study_resource_finished(page, res_index, data_id=data_id):
                if total_lessons > 0:
                    show_overall_progress(completed_lessons, total_lessons, 100, label="视频")
                logger.event("资源完成", 资源=title, 暂停=f"{paused_time:.1f}s")
                return paused_time, True, False

            lesson_prog = await get_lesson_progress_by_index(page, lesson_index)
            if lesson_prog >= 100:
                if total_lessons > 0:
                    show_overall_progress(completed_lessons, total_lessons, 100, label="视频")
                logger.event("课时完成", 平台进度=f"{lesson_prog}%", 暂停=f"{paused_time:.1f}s")
                return paused_time, True, False

            state = await _apply_video_controls(page, config, force_play=True)
            if state is None:
                await asyncio.sleep(1)
                continue

            duration = state["duration"] if has_valid_duration(state["duration"]) else total_time
            current_time = state["currentTime"]
            if state.get("paused") and not state.get("ended"):
                await _try_start_video(page, config)

            if current_time > last_video_time + 0.25:
                last_video_time = current_time
                last_activity = time.monotonic()

            if total_lessons > 0:
                video_pct = int(current_time * 100 / duration) if has_valid_duration(duration) else 0
                limit_left = (
                    max(0.0, config.limitMaxTime - elapsed_minutes(started_at, paused_before + paused_time))
                    if config.limitMaxTime > 0
                    else None
                )
                show_overall_progress(
                    completed_lessons,
                    total_lessons,
                    video_pct,
                    label="视频",
                    detail=f"{format_clock(current_time)}/{format_clock(duration)}",
                    limit_left=limit_left,
                )

            logger.event(
                "播放状态",
                interval=60,
                资源=title,
                已学=f"{elapsed_minutes(started_at, paused_before + paused_time):.1f}min",
                课时进度=f"{lesson_prog}%",
                播放器=f"{current_time:.0f}s",
                总时长=f"{duration:.0f}s",
                重试次数=retry_count,
            )

            if time.monotonic() - last_activity >= STALL_TIMEOUT_SECONDS:
                logger.warn(f"视频连续 {STALL_TIMEOUT_SECONDS} 秒未推进, 停止当前资源.", shift=True)
                return paused_time, False, False

            if state.get("ended") or video_at_end(current_time, duration):
                if await _wait_for_resource_finished_poll(
                    page, res_index, timeout_ms=5_000, data_id=data_id
                ):
                    logger.event("资源完成", 资源=title, 暂停=f"{paused_time:.1f}s")
                    return paused_time, True, False
                lesson_prog = await get_lesson_progress_by_index(page, lesson_index)
                if lesson_prog >= 100:
                    return paused_time, True, False
                if retry_count >= 2:
                    logger.warn(f"视频已播完但资源尚未标记完成: {title}", shift=True)
                    return paused_time, False, False
                retry_time = tail_retry_time(duration, tail_seconds=max(10.0, min(30.0, duration * 0.1)))
                logger.warn(f"视频已结束但平台未确认完成, 回退至 {retry_time:.0f}s 重试上报.", shift=True)
                await page.evaluate(
                    """(opts) => {
                        const v = document.querySelector(opts.selector);
                        if (!v) return;
                        v.currentTime = opts.time;
                        v.play().catch(() => {});
                    }""",
                    {"selector": COURSE_VIDEO_SELECTOR, "time": retry_time},
                )
                retry_count += 1
                last_video_time = retry_time
                last_activity = time.monotonic()
                await asyncio.sleep(1)
                continue

            await asyncio.sleep(1)
    finally:
        playback_enabled.clear()


async def run_fusion_ai_study_course(
    page: Page,
    config,
    logger,
    playback_enabled: asyncio.Event,
) -> CourseOutcome:
    page.set_default_timeout(10_000)
    await _wait_for_lesson_catalog(page)
    await dismiss_ai_study_popups(page, logger)
    try:
        await page.wait_for_selector(
            RESOURCE_ITEM_SELECTOR, state="attached", timeout=5_000
        )
        await page.wait_for_timeout(500)
    except TimeoutError:
        pass

    lessons = await collect_ai_study_lessons(page)
    total_count = len(lessons)
    pending = [lesson for lesson in lessons if lesson["progress"] < 100]
    completed_count = total_count - len(pending)
    overall_pct = int(completed_count * 100 // total_count) if total_count else 0
    logger.event(
        "目录筛选",
        目录类型="fusion-ai-study",
        总课时=total_count,
        待学课时=len(pending),
        已完成课时=completed_count,
    )
    if not lessons:
        logger.error("课程目录中没有可学习的课时.")
        return CourseOutcome.FAILED
    logger.info(
        f"课程总进度: 已完成 {completed_count}/{total_count} 课时 ({overall_pct}%), 待学习 {len(pending)} 课时"
    )
    if not pending:
        logger.info("已学完本课程全部内容!", shift=True)
        return CourseOutcome.COMPLETED

    start_time = time.time()
    paused_time = 0.0
    failed_lessons = []
    consecutive_failures = 0

    for seq, lesson in enumerate(pending, 1):
        position = f"{seq}/{len(pending)}"
        if 0 < config.limitMaxTime <= elapsed_minutes(start_time, paused_time):
            logger.info(f"当前课程已达时限:{config.limitMaxTime}min", shift=True)
            return CourseOutcome.TIME_LIMIT

        live_prog = await get_lesson_progress_by_index(page, lesson["index"])
        if live_prog >= 100:
            latest_lessons = await collect_ai_study_lessons(page)
            if latest_lessons:
                completed_count = sum(1 for item in latest_lessons if item["progress"] >= 100)
            else:
                completed_count = min(total_count, completed_count + 1)
            logger.info(
                f'跳过已完成课时: {lesson["label"]} (总进度: {completed_count}/{total_count})',
                shift=True,
            )
            consecutive_failures = 0
            continue

        playback_enabled.clear()
        logger.info(f"正在学习 ({position}): {lesson['label']}", shift=True)
        logger.context(课时序号=position, 课时名称=lesson["label"])

        if not await select_ai_study_lesson(page, lesson["index"], logger):
            logger.error(f"无法选中课时: {lesson['label']}")
            failed_lessons.append(lesson["label"])
            consecutive_failures += 1
            if consecutive_failures >= 3:
                return CourseOutcome.FAILED
            continue

        resources = await list_ai_study_resources(page)
        unfinished = [res for res in resources if not res["finished"]]
        logger.event(
            "课时资源",
            序号=position,
            标题=lesson["label"],
            总资源=len(resources),
            待完成=len(unfinished),
        )
        if not unfinished:
            consecutive_failures = 0
            continue

        lesson_ok = True
        for res in unfinished:
            if 0 < config.limitMaxTime <= elapsed_minutes(start_time, paused_time):
                return CourseOutcome.TIME_LIMIT
            data_id = res.get("data_id", "")
            if await is_ai_study_resource_finished(page, res["index"], data_id=data_id):
                continue
            logger.info(f"正在学习资源: {res['name']} ({res['kind']})", shift=True)
            if not await activate_ai_study_resource(page, res["index"], logger):
                logger.warn(f"资源无法激活: {res['name']}", shift=True)
                lesson_ok = False
                break

            if res["kind"] == "video":
                added_pause, completed, reached_limit = await watch_ai_study_video(
                    page,
                    lesson["index"],
                    res["index"],
                    res["name"],
                    res["duration_seconds"],
                    config,
                    logger,
                    start_time,
                    paused_time,
                    playback_enabled,
                    data_id=data_id,
                    completed_lessons=completed_count,
                    total_lessons=total_count,
                )
                paused_time += added_pause
                if reached_limit:
                    logger.info(f"当前课程已达时限:{config.limitMaxTime}min", shift=True)
                    return CourseOutcome.TIME_LIMIT
                if not completed:
                    lesson_ok = False
                    break
            else:
                if not await complete_ai_study_document(
                    page,
                    res["index"],
                    res["name"],
                    logger,
                    data_id=data_id,
                    completed_lessons=completed_count,
                    total_lessons=total_count,
                ):
                    lesson_ok = False
                    break

        if lesson_ok:
            consecutive_failures = 0
            latest_lessons = await collect_ai_study_lessons(page)
            if latest_lessons:
                completed_count = sum(1 for item in latest_lessons if item["progress"] >= 100)
            else:
                completed_count = min(total_count, completed_count + 1)
            pct = int(completed_count * 100 // total_count) if total_count else 100
            logger.info(
                f'"{lesson["label"]}" 已完成! (总进度: {completed_count}/{total_count}, {pct}%)',
                shift=True,
            )
        else:
            failed_lessons.append(lesson["label"])
            consecutive_failures += 1
            if consecutive_failures >= 3:
                logger.warn("连续 3 个课时未确认完成, 停止本轮运行.", shift=True)
                return CourseOutcome.FAILED

    if failed_lessons:
        logger.warn(f"仍有 {len(failed_lessons)} 个课时未确认完成.", shift=True)
        return CourseOutcome.FAILED
    logger.info("已学完本课程全部内容!", shift=True)
    return CourseOutcome.COMPLETED

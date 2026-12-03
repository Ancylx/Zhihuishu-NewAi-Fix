REPLACEMENTS = r'''
async def _load_home(page, home_url):
    for attempt in range(3):
        try:
            await page.goto(home_url, wait_until='domcontentloaded', timeout=45000)
        except Exception:
            pass
        try:
            await page.wait_for_selector(KNOWLEDGE_CONTENT, state='attached', timeout=45000)
            return
        except Exception:
            pass
        try:
            tab = page.locator('.tab-name').filter(has_text='知识学习').first
            if await tab.count() > 0:
                await tab.click(timeout=5000)
                await page.wait_for_selector(KNOWLEDGE_CONTENT, state='attached', timeout=20000)
                return
        except Exception:
            pass
        try:
            await page.wait_for_timeout(1500)
        except Exception:
            pass
    return


async def _find_target_item(page, target):
    wanted_module = normalize_text(getattr(target, 'module', ''))
    wanted_title = normalize_text(getattr(target, 'title', ''))
    for attempt in range(5):
        try:
            await page.wait_for_selector('.conlist-content-box > .item-content', state='attached', timeout=12000)
        except Exception:
            pass
        modules = await page.locator(MODULE_ITEM).all()
        for module in modules:
            try:
                module_title = normalize_text(await module.locator(':scope > .content-list-title .title-left-text').first.text_content())
            except Exception:
                module_title = ''
            if wanted_module and module_title != wanted_module:
                continue
            items = await module.locator('.conlist-content-box > .item-content').all()
            for item in items:
                try:
                    item_title = normalize_text(await item.locator('.item-title').first.text_content())
                except Exception:
                    continue
                if item_title == wanted_title:
                    return item
        items = await page.locator('.conlist-content-box > .item-content').all()
        for item in items:
            try:
                item_title = normalize_text(await item.locator('.item-title').first.text_content())
            except Exception:
                continue
            if item_title == wanted_title:
                return item
        try:
            await _select_module_tab(page, getattr(target, 'module', ''))
        except Exception:
            pass
        try:
            await page.wait_for_timeout(1500)
        except Exception:
            pass
    return None


async def activate_resource(page, resource):
    try:
        await resource.scroll_into_view_if_needed(timeout=5000)
    except Exception:
        pass
    try:
        await page.evaluate("() => { document.querySelectorAll('.el-loading-mask').forEach(function (el) { el.style.pointerEvents = 'none'; }); }")
    except Exception:
        pass
    clicked = False
    for _ in range(2):
        try:
            await resource.click(timeout=8000)
            clicked = True
            break
        except Exception:
            try:
                await page.wait_for_timeout(600)
            except Exception:
                pass
    if not clicked:
        try:
            await resource.click(force=True, timeout=5000)
        except Exception:
            pass
    return await wait_for_resource_active(page, resource)


async def _wait_until_completed(page, resource, logger, config, started_at, title='', max_minutes=60.0):
    limit = 12.0
    try:
        if max_minutes and 0 < max_minutes < limit:
            limit = max_minutes
    except Exception:
        pass
    try:
        duration = await asyncio.wait_for(
            page.evaluate("() => { const v = document.querySelector('video'); return v && isFinite(v.duration) && v.duration > 0 ? v.duration : null; }"),
            timeout=15,
        )
    except Exception:
        duration = None
    try:
        if duration and duration > 0:
            needed = duration / 60.0 + 10.0
            if needed > limit:
                limit = min(200.0, needed)
    except Exception:
        pass
    deadline = time.monotonic() + limit * 60
    last_report = 0.0
    last_position = -1.0
    stall = 0
    while time.monotonic() < deadline:
        try:
            if _time_limit_reached(config, started_at):
                return (False, True)
        except Exception:
            pass
        try:
            if await asyncio.wait_for(is_resource_completed(resource), timeout=15):
                return (True, False)
        except Exception:
            pass
        if title:
            try:
                if await asyncio.wait_for(is_completed_by_title(page, title), timeout=15):
                    return (True, False)
            except Exception:
                pass
        try:
            state = await asyncio.wait_for(
                page.evaluate("() => { const v = document.querySelector('video'); return v ? { t: v.currentTime, e: v.ended, p: v.paused } : null; }"),
                timeout=15,
            )
        except Exception:
            state = None
        if state is None:
            stall += 1
            if stall >= 8:
                try:
                    logger.warn('未找到视频元素, 停止等待该资源.', shift=True)
                except Exception:
                    pass
                return (False, False)
            await asyncio.sleep(5)
            continue
        if state.get('e'):
            stall += 1
            if stall >= 6:
                try:
                    logger.warn('视频已结束但页面未标记完成, 停止等待该资源.', shift=True)
                except Exception:
                    pass
                return (False, False)
        else:
            position = state.get('t', -1.0)
            if abs(position - last_position) < 0.2:
                stall += 1
            else:
                stall = 0
            last_position = position
            if stall >= 12:
                try:
                    logger.warn('视频长时间无进度, 停止等待该资源.', shift=True)
                except Exception:
                    pass
                return (False, False)
            try:
                await asyncio.wait_for(_play_if_paused(page), timeout=15)
            except Exception:
                pass
        now = time.monotonic()
        if now - last_report >= 60:
            last_report = now
            try:
                logger.info('仍在等待资源完成: ' + (title or '当前资源'))
            except Exception:
                pass
        await asyncio.sleep(5)
    try:
        logger.warn('等待资源完成超时.', shift=True)
    except Exception:
        pass
    return (False, False)


def is_expected_polling_error(exc):
    if isinstance(exc, TimeoutError):
        return True
    message = str(exc)
    signals = (
        'waiting for locator',
        'waiting for selector',
        'ElementHandle.press',
        'ElementHandle.query_selector',
        'No node found for selector',
        'Execution context was destroyed',
        'Cannot find context',
        'Target closed',
        'Target page, context or browser has been closed',
        'Protocol error',
        'frame was detached',
        'Navigating frame was detached',
    )
    for signal in signals:
        if signal in message:
            return True
    return False

async def wait_until_verification_hidden(page):
    import time as _time

    try:
        visible = await has_visible_verification(page)
    except Exception:
        return
    if not visible:
        return
    try:
        logger.warn('检测到人机验证, 已暂停自动操作. 请切换到浏览器窗口完成验证, 完成后会自动继续.', shift=True)
    except Exception:
        pass
    deadline = _time.monotonic() + 900.0
    last_notice = _time.monotonic()
    while True:
        try:
            if not await has_visible_verification(page):
                try:
                    logger.info('人机验证已完成, 继续运行.')
                except Exception:
                    pass
                return
        except Exception:
            return
        now = _time.monotonic()
        if now - last_notice >= 60.0:
            last_notice = now
            try:
                logger.warn('仍在等待人机验证, 请到浏览器窗口完成滑块/点选验证.')
            except Exception:
                pass
        if now >= deadline:
            try:
                logger.warn('等待人机验证超过 15 分钟, 先继续尝试后续操作.', shift=True)
            except Exception:
                pass
            return
        await asyncio.sleep(0.5)
'''

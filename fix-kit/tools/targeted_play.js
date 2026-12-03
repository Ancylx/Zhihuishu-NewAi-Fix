const fs = require('fs');
const PW = 'D:/Files/SoftWare/Tools/Zhihuishu-NewAi-v1.0-win64/Autovisor by loory/internal/playwright/driver/package/index.js';
const { chromium } = require(PW);
const APP = process.env.AV_APP || 'D:/Files/SoftWare/Tools/Zhihuishu-NewAi-v1.0-win64/Autovisor by loory';
const HOME = 'https://ai-smart-course-student-pro.zhihuishu.com/singleCourse/knowledgeStudy/2093694869871222784/245029';
const MODULE = process.argv[2] || '网络程序设计';
const ITEM = process.argv[3] || '网页内容读取与网页爬虫';
const TITLE = process.argv[4] || '网页内容读取与域名处理基础知识';

(async () => {
  const cookies = JSON.parse(fs.readFileSync(APP + '/data/cookies.json', 'utf8'));
  const browser = await chromium.launch({ channel: 'msedge', headless: false });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  await ctx.addCookies(cookies);
  const page = await ctx.newPage();

  await page.goto(HOME, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForSelector('.knowledge-content', { timeout: 45000 });
  await page.waitForTimeout(2500);
  const moduleEl = page.locator(".knowledge-content > div[id^='knowledgeItem-']", { hasText: MODULE }).first();
  await moduleEl.locator('.item-content', { hasText: ITEM }).first().click();
  await page.waitForSelector('.resources-section', { timeout: 30000 });
  await page.waitForTimeout(4000);

  const cards = page.locator('.basic-info-video-card-container', { hasText: TITLE });
  const n = await cards.count();
  console.log('matching cards:', n);
  let idx = -1;
  for (let i = 0; i < n; i++) {
    const t = (await cards.nth(i).innerText()).replace(/\s+/g, ' ');
    console.log('card', i, t.slice(0, 80));
    if (!t.includes('已完成')) idx = i;
  }
  if (idx < 0) { console.log('NOTHING TO PLAY'); await browser.close(); return; }

  await cards.nth(idx).click();
  await page.waitForSelector('video', { timeout: 40000 });
  await page.waitForTimeout(3000);
  const st = await page.evaluate(() => { const v = document.querySelector('video'); return { t: v && v.currentTime, d: v && Math.round(v.duration) }; });
  console.log('video', JSON.stringify(st));
  await page.evaluate(() => { const v = document.querySelector('video'); v.muted = true; v.playbackRate = 1; v.play().catch(() => {}); });

  for (let i = 0; i < 70; i++) {
    await page.waitForTimeout(30000);
    const t = (await cards.nth(idx).innerText().catch(() => '')).replace(/\s+/g, ' ');
    const vs = await page.evaluate(() => { const v = document.querySelector('video'); return v ? Math.round(v.currentTime) + '/' + Math.round(v.duration) : 'no-video'; }).catch(() => 'err');
    console.log(`[${i}] ${vs} | ${t.slice(0, 70)}`);
    if (t.includes('已完成')) { console.log('COMPLETED'); break; }
  }
  await browser.close();
})().catch(e => { console.error('FATAL', e.message); process.exit(1); });

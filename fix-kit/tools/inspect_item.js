const fs = require('fs');
const PW = 'D:/Files/SoftWare/Tools/Zhihuishu-NewAi-v1.0-win64/Autovisor by loory/internal/playwright/driver/package/index.js';
const { chromium } = require(PW);
const APP = process.env.AV_APP || 'D:/Files/SoftWare/Tools/Zhihuishu-NewAi-v1.0-win64/Autovisor by loory';
const HOME = 'https://ai-smart-course-student-pro.zhihuishu.com/singleCourse/knowledgeStudy/2093694869871222784/245029';
const MODULE = process.argv[2] || '函数的设计和使用';
const ITEM = process.argv[3] || '函数定义';

(async () => {
  const cookies = JSON.parse(fs.readFileSync(APP + '/data/cookies.json', 'utf8'));
  const browser = await chromium.launch({ channel: 'msedge', headless: false });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await ctx.addCookies(cookies);
  const page = await ctx.newPage();
  let times = null;
  page.on('response', async r => {
    if (r.url().includes('get-knowledge-video-time')) { try { times = (await r.json()).data; } catch (e) {} }
  });

  await page.goto(HOME, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForSelector('.knowledge-content', { timeout: 45000 });
  await page.waitForTimeout(2000);

  const moduleEl = page.locator(".knowledge-content > div[id^='knowledgeItem-']", { hasText: MODULE }).first();
  await moduleEl.locator('.item-content', { hasText: ITEM }).first().click();
  await page.waitForSelector('.resources-section', { timeout: 30000 });
  await page.waitForTimeout(5000);

  const cards = await page.evaluate(() => [...document.querySelectorAll('.basic-info-video-card-container')]
    .map(el => ({ t: (el.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 90), cls: el.className })));
  console.log('CARDS', JSON.stringify(cards, null, 1));
  console.log('TIMES', JSON.stringify(times));
  await browser.close();
})().catch(e => { console.error('FATAL', e.message); process.exit(1); });

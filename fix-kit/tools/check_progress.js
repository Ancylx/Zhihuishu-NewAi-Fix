const fs = require('fs');
const PW = 'D:/Files/SoftWare/Tools/Zhihuishu-NewAi-v1.0-win64/Autovisor by loory/internal/playwright/driver/package/index.js';
const { chromium } = require(PW);
const APP = process.env.AV_APP || 'D:/Files/SoftWare/Tools/Zhihuishu-NewAi-v1.0-win64/Autovisor by loory';
const HOME = 'https://ai-smart-course-student-pro.zhihuishu.com/singleCourse/knowledgeStudy/2093694869871222784/245029';

(async () => {
  const cookies = JSON.parse(fs.readFileSync(APP + '/data/cookies.json', 'utf8'));
  const browser = await chromium.launch({ channel: 'msedge', headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  await ctx.addCookies(cookies);
  const page = await ctx.newPage();
  await page.goto(HOME, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForSelector('.knowledge-content', { timeout: 45000 });
  await page.waitForTimeout(3000);

  const rows = await page.evaluate(() => {
    const norm = s => (s || '').replace(/\s+/g, ' ').trim();
    return [...document.querySelectorAll('.knowledge-content > div[id^="knowledgeItem-"]')].map(m => {
      const mt = norm(m.querySelector(':scope > .content-list-title .title-left-text')?.textContent);
      const items = [...m.querySelectorAll('.conlist-content-box > .item-content')].map(el => {
        const t = norm(el.querySelector('.item-title')?.textContent);
        const inner = norm(el.innerText);
        const p = inner.match(/学习进度\s*(\d+(?:\.\d+)?)\s*%/);
        return { title: t, progress: p ? Number(p[1]) : null };
      });
      return { module: mt, items };
    });
  });

  let total = 0, done = 0;
  const pending = [];
  for (const m of rows) for (const it of m.items) {
    if (it.progress === null) continue;
    total++;
    if (it.progress >= 100) done++;
    else pending.push(`${m.module} / ${it.title} -> ${it.progress}%`);
  }
  console.log('TOTAL', total, 'DONE', done, 'PENDING', pending.length);
  pending.forEach(p => console.log('  -', p));
  await browser.close();
})().catch(e => { console.error('FATAL', e.message); process.exit(1); });

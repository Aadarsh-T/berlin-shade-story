// Export story/index.html to story/shade-where-it-is-needed.pdf and a screenshot (needs: npm i playwright, or a preinstalled Playwright)
const { chromium } = require('playwright');
const path = require('path');
(async () => {
  const story = path.resolve(__dirname, '..', 'story');
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 900, height: 1200 }, deviceScaleFactor: 2 });
  await p.goto('file://' + path.join(story, 'index.html'));
  await p.evaluate(() => document.querySelectorAll('details').forEach(d => d.open = false));
  await p.pdf({ path: path.join(story, 'shade-where-it-is-needed.pdf'), format: 'A4', printBackground: true,
               margin: { top: '12mm', bottom: '12mm', left: '10mm', right: '10mm' } });
  await p.screenshot({ path: path.join(story, 'screenshot.png') });
  await b.close();
})();

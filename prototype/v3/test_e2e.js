const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  b.on("disconnected",()=>{});
  const errs = [];
  const V='/tmp/claude-0/s/443427491454/scratchpad/vendor/node_modules/';
  const out='/tmp/claude-0/s/443427491454/scratchpad/shots3/';
  async function open(vw, vh, hash) {
    const p = await b.newPage({ viewport: { width: vw, height: vh }, deviceScaleFactor: 1 });
    p.on('console', m => { if (m.type() === 'error') errs.push('console: ' + m.text().slice(0,200)); });
    p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0,300)));
    await p.route('**/*', r => { const u=r.request().url();
      if(u.includes('react.production.min.js')) return r.fulfill({path:V+'react/umd/react.production.min.js',contentType:'text/javascript'});
      if(u.includes('react-dom.production.min.js')) return r.fulfill({path:V+'react-dom/umd/react-dom.production.min.js',contentType:'text/javascript'});
      if(u.includes('babel.min.js')) return r.fulfill({path:V+'@babel/standalone/babel.min.js',contentType:'text/javascript'});
      if(u.startsWith('http')) return r.abort();
      return r.continue(); });
    await p.goto('file:///tmp/claude-0/s/443427491454/scratchpad/ceeledger-v3/index.html#' + hash);
    p.setDefaultTimeout(6000);
    await p.waitForSelector(".shell", { timeout: 30000 }).catch(() => errs.push('NO shell'));
    await p.waitForTimeout(600);
    return p;
  }
  let p = await open(1440, 900, 'today');
  await p.screenshot({ path: out + '01-today.png' });
  console.log('logo natural', await p.evaluate(() => { const i=document.querySelector('.tile img'); return [i.naturalWidth,i.naturalHeight,i.complete]; }));
  await p.click('.nav a:has-text("Review queue")'); await p.waitForTimeout(300);
  await p.screenshot({ path: out + '02-review.png' });
  console.log('queue items', await p.locator('.queue li').count());
  // resolve everything via the UI
  for (let n = 0; n < 12; n++) {
    const cnt = await p.locator('.queue li button').count();
    if (!cnt) break;
    const link = p.locator('button:has-text("Link this")').first();
    if (await link.count()) { await link.click(); await p.waitForTimeout(150); continue; }
    const biz = p.locator('button:has-text("Business expense")').first();
    if (await biz.count()) { await biz.click(); await p.waitForTimeout(150); continue; }
    const q = p.locator('button:has-text("Use the Quidax rate")').first();
    if (await q.count()) { await q.click(); await p.waitForTimeout(150); continue; }
    const stay = p.locator('button:has-text("Proceeds stayed")').first();
    if (await stay.count()) { await stay.click(); await p.waitForTimeout(150); continue; }
    const ev = p.locator('.card input[type=checkbox]');
    if (await ev.count()) { for (let i = await ev.count(); i > 0; i--) { await ev.first().click(); await p.waitForTimeout(100);} continue; }
    // rules item: owner cannot clear, select next
    break;
  }
  console.log('left after resolving', await p.locator('.queue li button').count(), await p.locator('.queue li button').allInnerTexts());
  await p.screenshot({ path: out + '03-review-after.png' });
  await p.click('.nav a:has-text("Filing pack")'); await p.waitForTimeout(500);
  await p.screenshot({ path: out + '04-pack-owner.png' });
  console.log('prepare enabled', await p.locator('button:has-text("Prepare the pack")').isEnabled());
  await p.click('button:has-text("Prepare the pack")'); await p.waitForTimeout(500);
  console.log('fp', await p.locator('.cmd code').innerText());
  // switch to accountant
  await p.click('.roleseg button:has-text("Accountant")'); await p.waitForTimeout(400);
  console.log('acc landing', await p.locator('h1').innerText());
  await p.screenshot({ path: out + '05-clients.png' });
  await p.click('.nav a:has-text("Sign-off")'); await p.waitForTimeout(400);
  console.log('approve enabled before rules', await p.locator('button:has-text("Approve the pack")').isEnabled());
  await p.click('.nav a:has-text("Rules in use")'); await p.waitForTimeout(300);
  await p.screenshot({ path: out + '06-rules.png', fullPage: true });
  await p.click('button:has-text("Confirm I have reviewed the rules")'); await p.waitForTimeout(300);
  await p.click('.nav a:has-text("Sign-off")'); await p.waitForTimeout(400);
  console.log('approve enabled after rules', await p.locator('button:has-text("Approve the pack")').isEnabled());
  await p.click('button:has-text("Approve the pack")'); await p.waitForTimeout(400);
  await p.screenshot({ path: out + '07-signoff-approved.png', fullPage: true });
  // locked edit attempt
  await p.click('.nav a:has-text("Reconcile")'); await p.waitForTimeout(300);
  await p.click('.nav a:has-text("Review queue")'); await p.waitForTimeout(300);
  // audit
  await p.click('.nav a:has-text("Access and audit")'); await p.waitForTimeout(700);
  await p.click('button:has-text("Check the chain")'); await p.waitForTimeout(500);
  console.log('chain msg', await p.locator('[role=status].note').first().innerText().catch(()=> 'none'));
  await p.screenshot({ path: out + '08-audit.png', fullPage: true });
  // back to owner: tamper then verify
  await p.click('.roleseg button:has-text("Owner")'); await p.waitForTimeout(300);
  await p.click('.nav a:has-text("Accountant")'); await p.waitForTimeout(500);
  await p.click('button:has-text("Demo: edit an old entry")'); await p.waitForTimeout(300);
  await p.click('button:has-text("Check the chain")'); await p.waitForTimeout(500);
  console.log('tamper msg', await p.locator('[role=status].note').first().innerText().catch(()=> 'none'));
  // owner export step-up
  await p.click('.nav a:has-text("Filing pack")'); await p.waitForTimeout(300);
  await p.click('button:has-text("Download transactions")'); await p.waitForTimeout(200);
  await p.screenshot({ path: out + '09-stepup.png' });
  await p.close();
  p = await open(390, 844, 'review');
  await p.screenshot({ path: out + '10-mobile-review.png' });
  console.log('overflow review', await p.evaluate(() => document.documentElement.scrollWidth > innerWidth));
  for (const h of ['rules','pack','accountant','today']) { await p.evaluate(h2 => location.hash = h2, h); await p.waitForTimeout(300); console.log('overflow', h, await p.evaluate(() => document.documentElement.scrollWidth > innerWidth)); }
  console.log('ERRS', JSON.stringify(errs));
  await b.close();
})();

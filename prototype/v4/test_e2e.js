// Run: NODE_PATH=$(npm root -g) VENDOR=<dir with react, react-dom, @babel/standalone> OUT=<screenshot dir> node prototype/v4/test_e2e.js
// The page loads React and Babel from a CDN; this test serves local copies instead.
const { chromium } = require('playwright');
const path = require('path');
const assert = require('assert');
const V = (process.env.VENDOR || '/tmp/claude-0/s/443427491454/scratchpad/vendor/node_modules') + '/';
const OUT = (process.env.OUT || '/tmp/claude-0/s/443427491454/scratchpad/shots4') + '/';
const FILE = 'file://' + path.resolve(__dirname, 'index.html');
(async () => {
  const b = await chromium.launch();
  const errs = [];
  async function open(vw, vh, hash) {
    const p = await b.newPage({ viewport: { width: vw, height: vh }, deviceScaleFactor: 1 });
    p.on('console', m => { if (m.type() === 'error') errs.push('console: ' + m.text().slice(0, 200)); });
    p.on('pageerror', e => errs.push('pageerror: ' + e.message.slice(0, 300)));
    await p.route('**/*', r => { const u = r.request().url();
      if (u.includes('react.production.min.js')) return r.fulfill({ path: V + 'react/umd/react.production.min.js', contentType: 'text/javascript' });
      if (u.includes('react-dom.production.min.js')) return r.fulfill({ path: V + 'react-dom/umd/react-dom.production.min.js', contentType: 'text/javascript' });
      if (u.includes('babel.min.js')) return r.fulfill({ path: V + '@babel/standalone/babel.min.js', contentType: 'text/javascript' });
      if (u.startsWith('http')) return r.abort();
      return r.continue(); });
    await p.goto(FILE + '#' + hash);
    p.setDefaultTimeout(6000);
    await p.waitForSelector('.shell', { timeout: 30000 }).catch(() => errs.push('NO shell'));
    await p.waitForTimeout(600);
    return p;
  }
  const t = (p, sel) => p.locator(sel).first().innerText();
  let p = await open(1440, 900, 'review');
  await p.screenshot({ path: OUT + '01-review.png' });

  // ── batch bar ──
  const before = await p.locator('.queue li.qrow').count();
  console.log('queue rows', before, 'selectable boxes', await p.locator('.queue .pick input').count());
  assert(await p.locator('.batch').count() === 0, 'no bar before selection');
  await p.locator('.selrow input').check(); await p.waitForTimeout(200);
  const bar = await t(p, '.batch');
  console.log('BATCH BAR:', bar.replace(/\n/g, ' | '));
  await p.click('.batch button:has-text("Why this total")'); await p.waitForTimeout(200);
  console.log('WHY:', (await t(p, '.batch .why')).replace(/\n/g, ' | ').slice(0, 500));
  await p.screenshot({ path: OUT + '02-batch.png' });
  await p.click('.batch button:has-text("Link")'); await p.waitForTimeout(300);
  console.log('toast', await t(p, '.toast'));
  const after = await p.locator('.queue li.qrow').count();
  console.log('rows after link', after);
  assert(after < before, 'linking removed rows');
  await p.screenshot({ path: OUT + '03-after-link.png' });
  await p.click('.toast button:has-text("Undo")'); await p.waitForTimeout(300);
  assert(await p.locator('.queue li.qrow').count() === before, 'undo restored the rows');
  console.log('undo ok');
  // keyboard x on current item
  await p.locator('.queue li.qrow button[aria-pressed]').first().focus();
  await p.locator('body').click({ position: { x: 5, y: 5 } });
  await p.keyboard.press('x'); await p.waitForTimeout(150);
  console.log('x key selected', await p.locator('.batch').count());
  await p.click('.batch button:has-text("Clear selection")');

  // ── balance proof (owner) ──
  await p.click('.nav a:has-text("Balance proof")'); await p.waitForTimeout(300);
  console.log('PROOF:', (await t(p, '.tablewrap')).replace(/\s+/g, ' ').slice(0, 600));
  await p.screenshot({ path: OUT + '04-proof.png', fullPage: true });
  await p.click('button:has-text("Opay")'); await p.waitForTimeout(200);
  await p.screenshot({ path: OUT + '05-proof-open.png', fullPage: true });
  await p.click('button:has-text("Record the reason")'); await p.waitForTimeout(200);
  console.log('after reason:', (await t(p, '.tablewrap')).replace(/\s+/g, ' ').match(/Differs, reason recorded/) ? 'explained' : 'NOT explained');
  // owner edits statement: breaks explanation (diff changes) and logs
  await p.fill('#st-Opay', '875,892.00'); await p.click('button:has-text("Update statement balance")'); await p.waitForTimeout(200);
  console.log('after statement edit:', (await t(p, '.tablewrap')).replace(/\s+/g, ' ').match(/Opay[^A-Z]*₦[\d,.]+/)?.[0]);
  await p.fill('#st-Opay', 'abc'); await p.click('button:has-text("Update statement balance")'); await p.waitForTimeout(200);
  console.log('bad input toast:', await t(p, '.toast'));

  // ── accountant attests ──
  await p.click('.roleseg button:has-text("Accountant")'); await p.waitForTimeout(300);
  await p.click('.nav a:has-text("Balance proof")'); await p.waitForTimeout(300);
  await p.screenshot({ path: OUT + '06-proof-acc.png', fullPage: true });
  const attBtn = p.locator('button:has-text("Attest")').last();
  console.log('attest-all text', await p.locator('.card button.gold:has-text("Attest")').last().innerText());
  await p.locator('.card button.gold:has-text("Attest")').last().click(); await p.waitForTimeout(300);
  console.log('after attest:', (await t(p, '.tablewrap')).replace(/\s+/g, ' ').match(/Attested by \w+/g));
  // owner changes statement → stale
  await p.click('.roleseg button:has-text("Owner")'); await p.waitForTimeout(300);
  await p.click('.nav a:has-text("Balance proof")'); await p.waitForTimeout(300);
  await p.click('button:has-text("GTBank")'); await p.waitForTimeout(150);
  await p.fill('#st-GTBank', '1,999,999.00'); await p.click('button:has-text("Update statement balance")'); await p.waitForTimeout(250);
  console.log('stale check:', (await t(p, '.tablewrap')).replace(/\s+/g, ' ').includes('Out of date'));
  await p.screenshot({ path: OUT + '07-proof-stale.png', fullPage: true });
  await p.fill('#st-GTBank', '2,000,000.00'); await p.click('button:has-text("Update statement balance")'); await p.waitForTimeout(250);

  // ── lineage + demo gap ──
  await p.click('.nav a:has-text("Gains and tax")'); await p.waitForTimeout(300);
  console.log('LINEAGE:', (await t(p, '.card:has(h2:has-text("Where each coin came from")) .tablewrap')).replace(/\s+/g, ' ').slice(0, 700));
  await p.screenshot({ path: OUT + '08-lineage.png', fullPage: true });
  await p.click('button:has-text("Demo: remove the 3 Sep purchase")'); await p.waitForTimeout(300);
  console.log('gap alert:', await t(p, '[role=alert]'));
  await p.screenshot({ path: OUT + '09-gap.png', fullPage: true });
  await p.click('.nav a:has-text("Review queue")'); await p.waitForTimeout(300);
  console.log('basis item present', await p.locator('.queue:has-text("Missing purchase")').count());
  await p.click('.queue button:has-text("Missing purchase")'); await p.waitForTimeout(200);
  await p.screenshot({ path: OUT + '10-basis.png' });
  await p.click('button:has-text("Demo: restore the 3 Sep purchase")'); await p.waitForTimeout(300);

  // ── reopen with reason ──
  await p.click('.nav a:has-text("Filing pack")'); await p.waitForTimeout(300);
  // clear everything fast: select all, link, categorise, rate
  await p.click('.nav a:has-text("Review queue")'); await p.waitForTimeout(200);
  for (let n = 0; n < 10; n++) {
    if (await p.locator('.batch').count() === 0) { const sa = p.locator('.selrow input'); if (await sa.count()) await sa.check(); }
    await p.waitForTimeout(100);
    const btns = ['Link', 'Mark', 'Use the Quidax'];
    let did = false;
    for (const x of btns) { const l = p.locator('.batch button:has-text("' + x + '")'); if (await l.count() && await l.first().isEnabled()) { await l.first().click(); did = true; await p.waitForTimeout(250); break; } }
    if (!did) { if (await p.locator('.batch').count()) await p.click('.batch button:has-text("Clear selection")'); break; }
  }
  console.log('queue after batches:', await p.locator('.queue li.qrow button[aria-pressed]').allInnerTexts().then(a => a.map(s => s.replace(/\n/g, ' '))));
  await p.screenshot({ path: OUT + '11-after-batches.png' });
  // ── finish the queue by hand, then the sign-off and the reopen reason ──
  for (let n = 0; n < 14; n++) {
    const link = p.locator('button:has-text("Link this")').first();
    if (await link.count()) { await link.click(); await p.waitForTimeout(150); continue; }
    const q = p.locator('button:has-text("Use the Quidax rate")').first();
    if (await q.count()) { await q.click(); await p.waitForTimeout(150); continue; }
    const stay = p.locator('button:has-text("Proceeds stayed")').first();
    if (await stay.count()) { await stay.click(); await p.waitForTimeout(150); continue; }
    const ev = p.locator('.card input[type=checkbox]');
    if (await ev.count()) { for (let i = await ev.count(); i > 0; i--) { await ev.first().click(); await p.waitForTimeout(100); } continue; }
    break;
  }
  await p.click('.nav a:has-text("Filing pack")'); await p.waitForTimeout(400);
  await p.screenshot({ path: OUT + '13-pack.png', fullPage: true });
  console.log('checklist:', (await t(p, '.card:has(h2:has-text("Period close checklist")) ul')).replace(/\n+/g, ' | '));
  await p.click('button:has-text("Prepare the pack")'); await p.waitForTimeout(400);
  await p.click('.roleseg button:has-text("Accountant")'); await p.waitForTimeout(300);
  await p.click('.nav a:has-text("Rules in use")'); await p.waitForTimeout(300);
  await p.screenshot({ path: OUT + '14-rules.png', fullPage: true });
  await p.click('button:has-text("Confirm I have reviewed the rules")'); await p.waitForTimeout(300);
  await p.click('.nav a:has-text("Sign-off")'); await p.waitForTimeout(300);
  await p.click('button:has-text("Approve the pack")'); await p.waitForTimeout(400);
  console.log('locked:', (await t(p, '.card:has(h2:has-text("Two-person sign-off"))')).includes('Approved by'));
  await p.click('button:has-text("Reopen sign-off")'); await p.waitForTimeout(300);
  console.log('reason dialog open', await p.locator('[role=dialog] textarea').count(), 'confirm enabled', await p.locator('[role=dialog] button:has-text("Reopen the sign-off")').isEnabled());
  await p.fill('#rsn', 'Late bank charge found'); await p.screenshot({ path: OUT + '15-reopen.png' });
  await p.click('[role=dialog] button:has-text("Reopen the sign-off")'); await p.waitForTimeout(400);
  await p.click('.nav a:has-text("Access and audit")'); await p.waitForTimeout(500);
  await p.click('button:has-text("Check the chain")'); await p.waitForTimeout(500);
  console.log('audit top rows:', (await t(p, '.tablewrap')).split('\n').slice(0, 14).join(' | ').slice(0, 700));
  console.log('chain msg', await p.locator('[role=status].note').first().innerText().catch(() => 'none'));
  await p.close();

  // ── mobile ──
  p = await open(390, 844, 'attest');
  await p.screenshot({ path: OUT + '12-mobile-proof.png' });
  for (const h of ['attest', 'review', 'gains', 'rules', 'today']) { await p.evaluate(h2 => location.hash = h2, h); await p.waitForTimeout(300); console.log('overflow', h, await p.evaluate(() => document.documentElement.scrollWidth > innerWidth)); }
  await p.close();
  console.log('ERRS', JSON.stringify(errs));
  await b.close();
})().catch(e => { console.error('TEST FAILED', e.message); process.exit(1); });

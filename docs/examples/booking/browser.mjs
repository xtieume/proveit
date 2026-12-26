import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { chromium } from 'playwright';

const [url, output, mode] = process.argv.slice(2);
const hold = { date: '2027-01-01', people: 1 };
async function post(action, guest = 0, extra = {}, id = randomUUID()) {
    const response = await fetch(url + '/api/event', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ guest, action, id, ...extra }),
    });
    return [response.status, await response.json()];
}
const outsideJanuary = () => post('hold', 0, { ...hold, date: '2027-02-01' });
if (mode === '--api-mutant') {
    const [status] = await outsideJanuary();
    assert.equal(status, 200, 'boundary mutant must bypass the expected 400');
    console.log('API upper-bound mutant detected: expected 400, observed 200');
} else {
    await checkBrowser();
}
function sql(input) {
    const [program, ...args] = JSON.parse(process.env.BOOKING_DB_COMMAND);
    return execFileSync(program, args, { input, encoding: 'utf8', timeout: 10000 }).trim();
}
function reset() {
    sql("TRUNCATE requests; UPDATE room SET clock=0; UPDATE orders SET phase='new',deadline=0,intent='none',intent_identity=NULL,captured=0,refunded=0;");
}
async function state(page, guest, phase, captured = 0, refunded = 0) {
    const response = await fetch(url + '/api/booking');
    const data = await response.json();
    const active = data.orders.filter(item => ['held', 'booked'].includes(item.phase)).length;
    assert.ok(active <= 1, 'overbooking');
    assert.deepEqual([data.orders[guest].phase, data.orders[guest].captured,
        data.orders[guest].refunded], [phase, captured, refunded]);
    assert.equal(sql(`SELECT phase,captured,refunded FROM orders WHERE guest=${guest};`),
        `${phase}|${captured}|${refunded}`);
    await page.getByText(new RegExp(`Status: ${phase}\\..*Captured: ${captured}¢. Refunded: ${refunded}¢`)).waitFor();
}
async function fits(page) {
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth) <= page.viewportSize().width,
        'horizontal overflow');
}
async function checkBrowser() {
    const browser = await chromium.launch({
        headless: true, executablePath: process.env.BOOKING_CHROME || undefined,
    });
    try {
        for (const [profile, viewport] of [
            ['desktop', { width: 1280, height: 900 }],
            ['mobile', { width: 390, height: 844 }],
        ]) {
            const context = await browser.newContext({ viewport, isMobile: profile === 'mobile',
                hasTouch: profile === 'mobile' });
            const page = await context.newPage();
            const stale = await context.newPage();
            page.setDefaultTimeout(5000);
            stale.setDefaultTimeout(5000);
            try {
                reset();
                await page.route('**/api/booking', async route => {
                    await new Promise(resolve => setTimeout(resolve, 250));
                    await route.continue();
                }, { times: 1 });
                await page.goto(url, { waitUntil: 'domcontentloaded' });
                await page.getByText('Loading availability…').waitFor();
                await page.getByText('1 room available').waitFor();
                await fits(page);
                await page.screenshot({ path: path.join(output, `${profile}-available.png`), fullPage: true });
                await stale.goto(url + '?guest=1');
                await stale.getByText('1 room available').waitFor();
                await page.keyboard.press('Tab');
                const arrival = page.getByLabel('Arrival date');
                const people = page.getByLabel('Guests');
                assert.equal(await arrival.evaluate(node => node === document.activeElement), true);
                await arrival.fill('2026-12-31');
                await page.getByRole('button', { name: 'Hold room' }).click();
                await page.getByText('Choose a January 2027 arrival.').waitFor();
                assert.equal(await arrival.evaluate(node => node === document.activeElement), true);
                await arrival.fill('2027-01-31');
                await people.fill('3');
                await page.getByRole('button', { name: 'Hold room' }).click();
                await page.getByText('Choose one or two guests.').waitFor();
                assert.equal(await people.evaluate(node => node === document.activeElement), true);
                await people.fill('2');
                assert.equal((await outsideJanuary())[0], 400);
                assert.equal((await post('hold', 0, { ...hold, people: 0 }))[0], 400);
                assert.equal((await post('capture'))[0], 409);
                assert.equal(sql("SELECT count(*) FROM orders WHERE phase='held';"), '0');

                let submitted = 0;
                await page.route('**/api/event', async route => {
                    submitted += 1;
                    const committed = await route.fetch();
                    assert.equal(committed.status(), 200);
                    await route.abort();
                }, { times: 1 });
                await page.getByRole('button', { name: 'Hold room' }).evaluate(button => {
                    button.click(); button.click();
                });
                await page.getByText('Response lost. Retry the same request.').waitFor();
                assert.equal(submitted, 1);
                assert.equal(sql("SELECT count(*) FROM requests WHERE action='hold';"), '1');
                await page.getByRole('button', { name: 'Retry request' }).click();
                await page.getByText('Reservation updated.').waitFor();
                assert.equal(sql("SELECT count(*) FROM requests WHERE action='hold';"), '1');
                await state(page, 0, 'held');
                await stale.getByRole('button', { name: 'Hold room' }).click();
                await stale.getByText('Action unavailable.').waitFor();
                await stale.getByText('No rooms available').waitFor();

                await page.reload();
                await state(page, 0, 'held');
                await page.goto(url + '?guest=1');
                await page.goBack();
                await state(page, 0, 'held');
                const tickId = randomUUID();
                assert.equal((await post('tick', 0, {}, tickId))[0], 200);
                assert.equal((await post('tick', 0, {}, tickId))[0], 200);
                assert.equal(sql('SELECT clock FROM room;'), '1');
                assert.equal((await post('cancel', 0, {}, tickId))[0], 409);
                await page.getByRole('button', { name: 'Extend hold' }).click();
                await page.getByText('Hold: 2 ticks.', { exact: false }).waitFor();
                await page.getByRole('button', { name: 'Pay', exact: true }).click();
                await page.getByText('Reservation updated.').waitFor();
                assert.equal((await post('retry'))[0], 200);
                assert.equal((await post('tick'))[0], 200);
                assert.equal((await post('tick'))[0], 200);
                await page.getByRole('button', { name: 'Refresh' }).click();
                await state(page, 0, 'closed');
                await stale.getByRole('button', { name: 'Hold room' }).click();
                await stale.getByText('Reservation updated.').waitFor();

                assert.equal((await post('refund'))[0], 409);
                assert.equal((await post('capture'))[0], 200);
                assert.equal((await post('capture'))[0], 409);
                assert.equal((await post('refund'))[0], 200);
                assert.equal((await post('refund'))[0], 409);
                await page.getByRole('button', { name: 'Refresh' }).click();
                await state(page, 0, 'closed', 100, 100);
                await page.screenshot({ path: path.join(output, `${profile}-refunded.png`), fullPage: true });
                await stale.getByRole('button', { name: 'Cancel reservation' }).click();
                await stale.getByText('1 room available').waitFor();

                reset();
                assert.equal(sql("BEGIN; SELECT booking_event(0,'hold'); ROLLBACK;"), 't');
                assert.equal(sql('SELECT phase FROM orders WHERE guest=0;'), 'new');
                assert.equal((await post('hold', 1, hold))[0], 200);
                assert.equal(sql('SELECT phase FROM orders WHERE guest=1;'), 'held');
                const mutantCss = await page.addStyleTag({ content: 'main { min-width: 200vw !important; }' });
                await assert.rejects(() => fits(page), /horizontal overflow/);
                await mutantCss.evaluate(node => node.remove());
                await fits(page);
                console.log(`${profile}: UI, inventory, payment, rollback and CSS negative control passed`);
            } finally {
                await context.close();
            }
        }
    } finally {
        await browser.close();
    }
}

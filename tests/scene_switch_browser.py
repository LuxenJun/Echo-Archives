"""After pnpm build, run with --evidence DIR for the 3.5 review."""
import argparse
import json
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread

from playwright.sync_api import expect, sync_playwright
from home_browser import contrast
from navigation_browser import ROOT, SIZES, StaticHandler

# 2.5 compare.cjs 的原画碟缘取样，闭合后按边插值。
RIM = [(819,382),(825,356),(848,318),(883,279),(928,238),(966,208),(1020,171),
       (1060,147),(1100,123),(1140,101),(1180,83),(1220,69),(1242,66),(1260,69),
       (1267,82),(1261,108),(1240,139),(1220,165),(1200,187),(1180,207),(1140,242),
       (1100,274),(1060,302),(1020,328),(980,351),(940,371),(900,388),(860,399),
       (839,398),(824,393)]


class ScanHandler(StaticHandler):
    def do_GET(self):
        if '/station-scan.' in self.path:
            self.server.gate.wait(8)
            if self.server.fail:
                self.send_error(503)
                return
        super().do_GET()


def layout(page):
    return page.evaluate("""() => {
        const box = s => {
            const el = document.querySelector(s);
            const text = document.createRange();
            text.selectNodeContents(el);
            const {x,y,width,height} = (s === 'h1' ? text : el).getBoundingClientRect();
            return [x,y,width,height];
        };
        return {scroll:scrollY, control:box('.switch'), art:box('.photo-bounds'),
                targets:['h1','.copy a','#archive','.frame', ...['train','dish'].map(id =>
                    '[data-id="'+id+'"] circle')].map(box),
                overflow:document.documentElement.scrollWidth>innerWidth};
    }""")


def clearance(info):
    x, y, w, h = info['control']
    left, top, width, height = info['art']
    gap = float('inf')
    for a, b in zip(RIM, RIM[1:] + RIM[:1]):
        for i in range(20):
            px = left + (a[0] + (b[0]-a[0])*i/20)*width/1536
            py = top + (a[1] + (b[1]-a[1])*i/20)*height/1024
            gap = min(gap, max(x-px, px-x-w, y-py, py-y-h))
    return round(gap, 2)


def check(browser, server, output):
    url = f'http://127.0.0.1:{server.server_port}/'
    errors, rows, requests = [], [], []
    page = browser.new_page(has_touch=True, reduced_motion='reduce')
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('request', lambda r: requests.append(r.url) if '/station-scan.' in r.url else None)
    page.goto(url, wait_until='networkidle')
    assert not requests
    photo = page.get_by_role('button', name='实景')
    scan = page.get_by_role('button', name='点云')
    status = page.locator('.switch [role=status]')
    ruler = page.locator('.ruler')
    key = page.keyboard.press

    def capture(name):
        if output:
            page.screenshot(path=output / (name + '.png'))

    def state(active):
        expect(active).to_have_attribute('aria-pressed', 'true')
        expect(photo if active == scan else scan).to_have_attribute('aria-pressed', 'false')
        expect(active).to_have_css('background-color', 'rgb(255, 203, 89)')
        bg = page.locator('.frame').evaluate('el => getComputedStyle(el).backgroundImage')
        assert ('station-scan.' if active == scan else 'station-b.') in bg, bg

    state(photo)
    # 阻塞第一张点云图片，先取消，再检查迟到的结果不会覆盖实景。
    with page.expect_request('**/station-scan.*') as req:
        scan.click()
    expect(status).to_contain_text('加载')
    photo.click()
    server.gate.set()
    req.value.response().finished()
    page.wait_for_load_state('networkidle')
    state(photo)
    expect(status).to_be_empty()
    sizes = SIZES + [(1440, 800), (1366, 768), (1920, 1080), (320, 504), (375, 480),
                     (390, 540), (768, 520), (1024, 520), (667, 375), (844, 390),
                     (320, 320), (320, 559), (370, 584), (500, 390), (768, 519),
                     (1276, 825), (1275, 825), (1280, 720), (390, 390), (390, 500)]
    for w, h in sizes:
        page.set_viewport_size({'width': w, 'height': h})
        page.evaluate('window.scrollTo(0,0)')
        page.evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
        state(photo)
        before = layout(page)
        assert not before['overflow']
        x, y, width, height = before['control']
        for tx, ty, tw, th in before['targets'][:2]:
            assert x >= tx + tw or tx >= x + width or y >= ty + th or ty >= y + height, (w, h, before)
        for button in [photo, scan]:
            assert min(button.bounding_box()[k] for k in ('width', 'height')) >= 44
        if (w,h) in [(1440,940),(390,844),(320,568)]:
            capture(f'photo-{w}')
        if w < 768:
            scan.tap()
        else:
            scan.click()
        state(scan)
        assert layout(page) == before, (w, h, 'jump')
        if w == 1440:
            expect(ruler).to_be_visible()
            expect(ruler.locator('b')).to_have_text(['运输线 44.9%', '阵列 71.9%'] if h == 940
                                                   else ['运输线 53.1%', '阵列 76.1%'])
        elif w < 1024:
            expect(ruler).to_be_hidden()
        capture(f'scan-{w}-{h}')
        ratios = contrast(page) if (w,h) in [(1440,940),(768,1024),(390,844),(320,568),(320,320),(390,540)] else None
        rows.append({'size':[w,h], 'rimGap':clearance(before), 'contrast':ratios, 'control':before['control']})
        photo.tap() if w < 768 else photo.click()
        state(photo)
        assert layout(page) == before
    print('gaps', [(r['size'], r['rimGap']) for r in rows], flush=True)
    page.set_viewport_size({'width':1440, 'height':940})
    page.locator('.copy a').focus()
    key('Tab')
    expect(photo).to_be_focused()
    key('Tab')
    expect(scan).to_be_focused()
    expect(scan).to_have_css('outline-width', '2px')
    page.evaluate('window.scrollTo(0,32)')
    before = layout(page)
    assert before['scroll'] == 32
    key('Enter')
    state(scan)
    expect(scan).to_be_focused()
    assert layout(page) == before
    capture('keyboard')
    key('Shift+Tab')
    key('Space')
    state(photo)
    assert layout(page) == before
    scan.click()
    for w,h in [(768,1024),(320,568),(390,844),(1440,940)]:
        page.set_viewport_size({'width': w, 'height': h})
        state(scan)
        if w < 1440:
            expect(ruler).to_be_hidden()
        else:
            expect(ruler).to_be_visible()
    photo.click()
    page.evaluate('window.scrollTo(0,32)')
    before = layout(page)
    for _ in range(4):
        scan.click()
        photo.click()
    state(photo)
    assert layout(page) == before
    page.close()

    page = browser.new_page(viewport={'width':390,'height':844}, is_mobile=True, has_touch=True)
    page.on('pageerror', lambda e: errors.append(str(e)))
    server.fail = True
    page.goto(url, wait_until='networkidle')
    photo = page.get_by_role('button', name='实景')
    scan = page.get_by_role('button', name='点云')
    status = page.locator('.switch [role=status]')
    with page.expect_response('**/station-scan.*') as response:
        scan.tap()
    assert response.value.status == 503
    expect(status).to_contain_text('失败')
    state(photo)
    capture('unavailable')
    server.fail = False
    scan.tap()
    state(scan)
    expect(status).to_be_empty()
    page.locator('.copy a').tap()
    expect(page.locator('#archive')).to_be_focused()
    page.close()

    page = browser.new_page(java_script_enabled=False)
    page.goto(url)
    expect(page.locator('.switch')).to_be_hidden()
    page.locator('.copy a').click()
    expect(page.locator('#archive')).to_be_focused()
    page.close()
    assert not errors, errors
    if output:
        (output/'results.json').write_text(json.dumps({
            'chrome':browser.version, 'views':rows, 'pageErrors':errors, 'scrollY':32,
            'checks':['lazy','cancel','mouse','keyboard','touch','reduced motion','repeat','503 retry','no script']
        }, indent=2), encoding='utf-8')
    assert min(row['rimGap'] for row in rows) > 3
    for row in rows:
        ratios = row['contrast']
        if ratios:
            assert ratios[0] >= 3 and ratios[1] >= 4.5, row
    print('PASS',len(rows),'viewports, keyboard, touch, slow loading, retry, no script')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path)
    args = parser.parse_args()
    if args.evidence:
        args.evidence.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(ScanHandler, directory=str(ROOT/'dist'))) as server:
        server.gate, server.fail = Event(), False
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                chrome = p.chromium.launch(channel='chrome', headless=True)
                check(chrome, server, args.evidence)
                chrome.close()
        finally:
            server.gate.set()
            server.shutdown()

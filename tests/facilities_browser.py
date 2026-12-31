"""After pnpm build, use --evidence DIR to save facility checks."""
import argparse
import json
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from navigation_browser import ROOT, StaticHandler


class FacilityHandler(StaticHandler):
    def do_GET(self):
        if self.server.no_image and self.path.endswith('.webp'):
            self.send_error(503)
            return
        super().do_GET()


def check(browser, server, output):
    url = f'http://127.0.0.1:{server.server_port}'
    errors, rows = [], []
    page = browser.new_page(viewport={'width': 1440, 'height': 940})
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(url, wait_until='networkidle')
    expect(page.locator('.marker span')).to_have_text(['接收阵列', '跨谷运输线'])
    expect(page.locator('.facilities')).to_have_css('pointer-events', 'none')
    scene = page.locator('.scene')
    ruler = page.locator('.ruler')
    expect(ruler).to_be_hidden()

    def capture(name):
        if output:
            page.screenshot(path=output / (name + '.png'))

    def measure(w, h):
        page.set_viewport_size({'width': w, 'height': h})
        data = page.evaluate("""async () => {
            await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
            const rect = el => el.getBoundingClientRect();
            const view = rect(document.querySelector('.scene'));
            const marker = el => {
                const c = rect(el.querySelector('circle'));
                const label = el.querySelector('span');
                const visible = c.width > 0 && getComputedStyle(label).visibility === 'visible';
                const box = rect(label);
                const tick = document.querySelector('[data-for=' + el.dataset.id + ']');
                return {visible, x:visible ? c.x+c.width/2-view.x : parseFloat(el.style.left),
                        y:visible ? c.y+c.height/2-view.y : parseFloat(el.style.top),
                        fits:box.right<=view.right && box.top>=view.top,
                        percent:parseFloat(tick.textContent.split(' ')[1])};
            };
            return {width:view.width, height:view.height, markers:[...document.querySelectorAll('.marker')].map(marker),
                    overflow:document.documentElement.scrollWidth>innerWidth};
        }""")
        width, height = data['width'], data['height']
        assert not data['overflow']
        # 2.4 原图投影，用独立的视口尺寸和取景规则核对 DOM 实际端点。
        if w < 370 and h >= 560:
            scaled, offset, top = 612, width - 612, height - 408
        elif w < 768 and h >= 500:
            scaled = max(width, 1.5 * height)
            offset, top = min(0, width - scaled + height / 64), 0
        else:
            scaled = min(width, 2.0333 * height)
            offset, top = width - scaled, -0.0454 * height
        for (x, y), marker in zip([(1104, 365), (690, 709)], data['markers']):
            dx = abs(marker['x'] - (offset + x * scaled / 1536))
            dy = abs(marker['y'] - (top + y * scaled / 1536))
            assert max(dx, dy) < 0.15, (w, h, marker, dx, dy)
            assert abs(marker['percent'] - marker['x'] / width * 100) < 0.06
            if marker['visible']:
                assert marker['fits'] and w >= 768
        data['viewport'] = [w, h]
        rows.append(data)
        return [m['visible'] for m in data['markers']]

    for w, h, count, name in [
        (1440, 940, 2, 'desktop'), (1440, 768, 2, 'wide'), (1024, 768, 2, 'laptop'),
        (768, 1024, 1, 'tablet'), (768, 330, 0, 'short'), (767, 620, 0, 'compact'),
        (390, 844, 0, 'mobile'), (320, 568, 0, 'narrow'), (1440, 940, 2, 'restored')
    ]:
        assert measure(w, h) == [count >= 1, count == 2], (name, rows[-1])
        expect(ruler).to_be_hidden()
        capture(name)
    assert rows[0] == rows[-1]
    assert [m['percent'] for m in rows[0]['markers']] == [71.9, 44.9]
    # 仅临时显示位置尺，未加载点云图或实现模式开关。
    scene.evaluate("el => el.dataset.view = 'scan'")
    for w, h, name in [(1440, 940, 'ruler'), (1440, 800, 'ruler-cropped'), (1440, 768, 'ruler-short'),
                       (1920, 800, None), (768, 1024, None), (390, 844, None)]:
        measure(w, h)
        if name:
            expect(ruler).to_be_visible()
            boxes = [tick.bounding_box() for tick in ruler.locator('b').all()]
            assert boxes[0]['x'] + boxes[0]['width'] < boxes[1]['x'], boxes
            action = page.locator('.copy a').bounding_box()
            assert action['y'] + action['height'] < ruler.bounding_box()['y']
            capture(name)
        else:
            expect(ruler).to_be_hidden()
    scene.evaluate("el => delete el.dataset.view")
    widths = sorted(set(range(320, 1441, 20)) | {369, 370, 767, 768, 979, 980, 1023, 1024})
    for w in widths[::-1] + widths:
        measure(w, 940)
    page.get_by_role('link', name='查看最新记录').click()
    expect(page.locator('#archive')).to_be_focused()
    page.close()
    page = browser.new_page(viewport={'width': 1440, 'height': 940})
    page.on('pageerror', lambda error: errors.append(str(error)))
    failures = []
    page.on('response', lambda res: failures.append(res.status) if '.webp' in res.url else None)
    server.no_image = True
    page.goto(url, wait_until='networkidle')
    assert failures and set(failures) == {503}, failures
    expect(page.locator('.marker:not([hidden])')).to_have_count(0)
    expect(page.locator('.ruler')).to_be_hidden()
    capture('no-image')
    page.get_by_role('link', name='查看最新记录').click()
    expect(page.locator('#archive')).to_be_focused()
    assert not errors, errors
    page.close()
    if output:
        report = {'chrome': browser.version, 'viewports': rows, 'errors': errors, 'imageFailure': failures}
        (output / 'results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('PASS', len(rows), 'layouts, resize, scale, archive, blocked image')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path)
    args = parser.parse_args()
    if args.evidence:
        args.evidence.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(FacilityHandler, directory=str(ROOT / 'dist'))) as server:
        server.no_image = False
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                chrome = p.chromium.launch(channel='chrome', headless=True)
                check(chrome, server, args.evidence)
                chrome.close()
        finally:
            server.shutdown()

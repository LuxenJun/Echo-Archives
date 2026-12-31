"""Run after pnpm build. Use --evidence DIR for 3.3 screenshots."""
import argparse
import base64
import json
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from navigation_browser import ROOT, SIZES, StaticHandler


def contrast(page):
    """Compare background luminance beneath glyphs with at least 50% coverage."""
    def capture():
        return base64.b64encode(page.screenshot()).decode()

    style = page.add_style_tag(content='.copy h1, .copy p { color: white !important }')
    light = capture()
    style.evaluate("el => el.textContent = '.copy h1, .copy p { color: black !important }'")
    dark = capture()
    style.evaluate("el => el.textContent = '.copy h1, .copy p { visibility: hidden }'")
    background = capture()
    style.evaluate('el => el.remove()')
    return page.evaluate("""async ([light, dark, bg]) => {
        const read = async data => {
            const img = new Image();
            img.src = 'data:image/png;base64,' + data;
            await img.decode();
            const ctx = new OffscreenCanvas(innerWidth, innerHeight).getContext('2d');
            ctx.drawImage(img, 0, 0);
            return ctx.getImageData(0, 0, innerWidth, innerHeight).data;
        };
        const bright = await read(light), black = await read(dark), back = await read(bg);
        const linear = n => n <= 10 ? n / 3294.6 : ((n / 255 + .055) / 1.055) ** 2.4;
        const lum = (r,g,b) => .2126*linear(r) + .7152*linear(g) + .0722*linear(b);
        const white = lum(237,243,245);
        return [...document.querySelectorAll('.copy h1, .copy p')].filter(e => e.offsetHeight).map(el => {
            const rect = el.getBoundingClientRect();
            let peak = -1;
            for (let y=Math.floor(rect.top); y<rect.bottom; y++) {
                for (let x=Math.floor(rect.left); x<rect.right; x++) {
                    const i = (y*innerWidth+x)*4;
                    if (bright[i+1] - black[i+1] >= 128)
                        peak = Math.max(peak, lum(back[i],back[i+1],back[i+2]));
                }
            }
            if (peak < 0) throw Error('No glyphs sampled');
            return +((white+.05)/(peak+.05)).toFixed(2);
        });
    }""", [light, dark, background])


def check(browser, url, output):
    errors, results = [], []
    page = browser.new_page(has_touch=True)
    page.on('pageerror', lambda error: errors.append(str(error)))
    loaded = []
    page.on('response', lambda res: loaded.append(res.status) if '.webp' in res.url else None)
    button = page.get_by_role('link', name='查看最新记录')
    archive = page.locator('#archive')

    def capture(name):
        if output:
            page.screenshot(path=output / (name + '.png'))

    def fits():
        expect(page.locator('h1')).to_have_text('回声档案局')
        expect(button).to_be_in_viewport(ratio=1)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        box = button.bounding_box()
        assert box['height'] >= 44 and box['y'] >= 56
        return box

    def landed():
        expect(page).to_have_url(url + '/#archive')
        expect(archive).to_be_focused()
        expect(archive).to_be_in_viewport(ratio=1)
        assert archive.bounding_box()['y'] >= (64 if page.viewport_size['width'] >= 768 else 0)

    for w, h in SIZES + [(1366, 520), (390, 568), (390, 540), (390, 560), (320, 504), (375, 480)]:
        page.set_viewport_size({'width': w, 'height': h})
        page.goto(url, wait_until='networkidle')
        await_image = """async el => {
            const img = new Image();
            img.src = getComputedStyle(el).backgroundImage.slice(5, -2);
            await img.decode();
            return [img.naturalWidth, img.naturalHeight];
        }"""
        assert page.locator('.frame').evaluate(await_image) == [1536, 1024]
        results.append({'size': [w, h], 'button': fits(), 'scene': page.locator('.frame').bounding_box(),
                        'titleIntroContrast': contrast(page)})
        capture(f'home-{w}-{h}')
        if w == 390:
            button.tap()
        elif w == 1440:
            page.locator('.archive-link').focus()
            page.keyboard.press('Tab')
            expect(button).to_be_focused()
            expect(button).to_have_css('outline-width', '2px')
            capture('focus')
            page.keyboard.press('Enter')
        else:
            button.click()
        landed()
    assert 200 in loaded and set(loaded) <= {200, 304}, loaded
    page.goto(url)
    gaps = []
    for font in ('default', 'fallback'):
        if font == 'fallback':
            page.add_style_tag(content='.hero { font-family: MissingTestFont, SimSun, serif }')
        for w in range(370, 421):
            page.set_viewport_size({'width': w, 'height': 844})
            fits()
            top = page.locator('.scene').bounding_box()['y']
            title = page.locator('h1').bounding_box()
            intro = page.locator('.short').bounding_box()
            # 2.3 手机稿检修车可见区域，场景内 y=303..321。
            gap = [top + 303 - title['y'] - title['height'], intro['y'] - top - 322]
            assert min(gap) >= 3, (w, font, gap)
            gaps.append(gap)
            if w == 390:
                capture(font)
    page.close()
    page = browser.new_page(java_script_enabled=False)
    blocked = []

    def fail_image(route):
        blocked.append(route.request.url.split('/')[-1])
        route.abort()

    page.route('**/*.webp', fail_image)
    button = page.get_by_role('link', name='查看最新记录')
    archive = page.locator('#archive')
    for w, h in [(1440, 940), (390, 844)]:
        page.set_viewport_size({'width': w, 'height': h})
        page.goto(url, wait_until='networkidle')
        expect(button).to_be_visible()
        capture(f'no-image-{w}')
        button.click()
        landed()
    assert len(blocked) >= 2 and not errors, (blocked, errors)
    data = {'chrome': browser.version, 'viewports': results, 'widths': [370, 420],
            'fontSamples': len(gaps), 'minGaps': list(map(min, zip(*gaps))),
            'blockedWithoutScript': blocked, 'pageErrors': errors}
    if output:
        (output / 'results.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
    for sample in results:
        title_ratio, intro_ratio = sample['titleIntroContrast']
        assert title_ratio >= 3 and intro_ratio >= 4.5, sample
    print('PASS', browser.version, len(results), len(gaps), data['minGaps'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path)
    args = parser.parse_args()
    if args.evidence:
        args.evidence.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticHandler, directory=str(ROOT / 'dist'))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                chrome = p.chromium.launch(channel='chrome', headless=True)
                check(chrome, f'http://127.0.0.1:{server.server_port}', args.evidence)
                chrome.close()
        finally:
            server.shutdown()

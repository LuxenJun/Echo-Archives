"""4.4 浏览器实测，运行前先构建首页。"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright, expect
from home_combined_browser import offline
from feedback_browser import prepare_preview, scene_image
from navigation_browser import ROOT
from works_browser import serve


def verify(browser, url, out):
    errors = []
    page = browser.new_page(viewport=dict(width=1440, height=940))
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url, wait_until='networkidle')
    layer = page.locator('.weather')
    expect(layer).to_be_visible()
    page.mouse.move(1436, 68)
    expect(page.locator('.scene canvas')).to_be_visible()
    page.evaluate("""() => {
        window.samples = [];
        const rect = s => document.querySelector(s).getBoundingClientRect();
        const start = performance.now();
        function sample(now) {
            const box = rect('.equipment'), car = rect('.car'), pin = rect('[data-id=train] circle');
            const s = box.width/1536;
            const x = car.x + car.width/2, y = car.y + car.height*29/68;
            const px = (x-box.x)/s, py = (y-box.y)/s;
            const rail = 494.5 + (2240-px)*.1555;
            const wheel = py + (494.5 + 1550*.1555 - 709)*car.width/(112*s);
            samples.push([now-start,px,py,Math.abs(wheel-rail),
                Math.hypot(x-pin.x-pin.width/2,y-pin.y-pin.height/2),
                ...['.mist','.lamp','.dust'].map(q=>+getComputedStyle(document.querySelector(q)).opacity)]);
            if (now-start < 12500) requestAnimationFrame(sample);
        }
        requestAnimationFrame(sample);
    }""")
    page.wait_for_function('samples.some(a => a[1]>812)')
    page.screenshot(path=out/'bridge.png')
    page.wait_for_function('samples.at(-1)[0]>=12500')
    rows = page.evaluate('samples')
    xs = [r[1] for r in rows]
    assert min(xs) < 691 and max(xs) > 817
    assert all(abs(a[1]-b[1]) <= .034*(b[0]-a[0])+.1 for a,b in zip(rows, rows[1:]))
    assert all(max(r[i] for r in rows)-min(r[i] for r in rows) > .25 for i in (5,6,7))
    info = dict(chrome=browser.version, frames=len(rows), x=[min(xs),max(xs)],
                rail=max(r[3] for r in rows), marker=max(r[4] for r in rows))
    print(info, flush=True)
    assert info['rail'] < .1 and info['marker'] < .1
    for _ in range(3):
        page.locator('[data-mode=scan]').click()
        expect(layer).to_be_hidden()
        assert layer.evaluate('el=>el.getAnimations({subtree:true}).length') == 0
        page.locator('[data-mode=photo]').click()
        expect(layer).to_be_visible()
    page.emulate_media(reduced_motion='reduce')
    expect(layer).to_be_hidden()
    page.screenshot(path=out/'reduced.png')
    page.emulate_media(reduced_motion='no-preference')
    expect(layer).to_be_visible()
    page.set_viewport_size(dict(width=390,height=844))
    page.screenshot(path=out/'mobile.png')
    page.evaluate("document.body.style.minHeight='300vh'")
    page.evaluate('scrollTo(0,1400)')
    expect(layer).to_be_hidden()
    page.evaluate('scrollTo(0,0)')
    expect(layer).to_be_visible()
    page.route('**/rail-car.*',lambda r:r.abort())
    page.reload(wait_until='networkidle')
    expect(layer).to_be_hidden()
    expect(page.locator('.copy a')).to_be_visible()
    scene_image(page)
    page.screenshot(path=out/'fallback.png')
    page.unroute_all()
    page.goto(url+'dev/', wait_until='networkidle')
    expect(layer).to_have_count(0)
    with TemporaryDirectory() as tmp:
        offline(ROOT/'dist', Path(tmp))
        prepare_preview(Path(tmp),out/'preview')
    page.goto((out/'preview/index.html').resolve().as_uri(),wait_until='networkidle')
    scene_image(page)
    expect(layer).to_be_visible()
    assert not errors, errors
    page.close()
    info.update(checks=['scan x3','reduced','offscreen','failed car','dev','offline'], errors=errors)
    (out/'results.json').write_text(json.dumps(info,indent=2),encoding='utf-8')
    (out/'frames.json').write_text(json.dumps(rows),encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence',type=Path,required=True)
    out = parser.parse_args().evidence
    out.mkdir(exist_ok=True,parents=True)
    with serve(ROOT) as server, sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome',headless=True)
        try:
            verify(browser,f'http://127.0.0.1:{server.server_port}/',out)
        finally:
            browser.close()

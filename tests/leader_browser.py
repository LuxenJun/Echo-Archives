"""4.5 Run after pnpm build with --evidence DIR."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from playwright.sync_api import expect, sync_playwright
from feedback_browser import prepare_preview, scene_image
from home_combined_browser import offline, ready
from navigation_browser import ROOT
from works_browser import serve


def verify(browser, url, out):
    report = dict(chrome=browser.version, steps={}, errors=[], alignment=[])
    page = browser.new_page(viewport=dict(width=1440, height=940))
    page.on('pageerror', lambda error: report['errors'].append(str(error)))
    page.add_init_script("""
        window.lines = [];
        const animate = Element.prototype.animate;
        Element.prototype.animate = function (...args) {
            const animation = animate.apply(this,args);
            if (this.closest('.marker')) {
                animation.pause();
                lines.push(animation);
            }
            return animation;
        };
    """)

    def start():
        page.goto(url, wait_until='networkidle')
        scene_image(page)
        assert page.evaluate('lines.length') == 6

    def seek(ms):
        page.evaluate('ms => lines.forEach(a => a.currentTime = ms)', ms)
        ready(page)

    def alignment():
        ready(page)
        error = page.evaluate("""() => {
            const box = q => document.querySelector(q).getBoundingClientRect();
            const art = box('.equipment'), car = box('.car');
            const gap = (id,x,y) => {
                const p = box('[data-id='+id+'] circle');
                return Math.hypot(p.x+p.width/2-x,p.y+p.height/2-y);
            };
            return Math.max(gap('dish',art.x+art.width*1104/1536,art.y+art.height*365/1024),
                            gap('train',car.x+car.width/2,car.y+car.height*29/68));
        }""")
        assert error < .1, error
        report['alignment'].append(error)

    def settled():
        ready(page)
        assert page.evaluate("""() => [...document.querySelectorAll('.marker')].every(m =>
            !m.getAnimations({subtree:true}).length &&
            getComputedStyle(m.querySelector('path')).strokeDasharray === 'none' &&
            getComputedStyle(m.querySelector('span')).opacity === '1')""")

    start()
    for ms in [80, 210, 450, 530]:
        seek(ms)
        values = page.locator('.marker').evaluate_all("""markers => markers.map(m => {
            const p = m.querySelector('path');
            return [+getComputedStyle(m.querySelector('svg')).opacity,
                    1-parseFloat(getComputedStyle(p).strokeDashoffset)/p.getTotalLength(),
                    +getComputedStyle(m.querySelector('span')).opacity];
        })""")
        for dot,line,label in values:
            if ms == 80:
                assert 0 < dot < 1 and abs(line) < .001 and label == 0
            if ms == 210:
                assert dot == 1 and 0 < line < 1 and label == 0
            if ms == 450:
                assert line == 1 and 0 < label < 1
            if ms == 530:
                assert dot == line == label == 1
        report['steps'][ms] = values
        page.screenshot(path=out/f'step-{ms}.png')
        alignment()
    seek(210)
    for width in [1280, 1440]:
        page.set_viewport_size(dict(width=width,height=940))
        alignment()
    page.mouse.move(1437,68)
    expect(page.locator('.scene canvas')).to_be_visible()
    alignment()
    page.locator('[data-mode=scan]').click()
    expect(page.locator('.scene')).to_have_attribute('data-view','scan')
    settled()
    for _ in range(3):
        for mode in ['photo','scan']:
            page.locator('[data-mode='+mode+']').click()
            settled()
    page.reload(wait_until='networkidle')
    assert page.evaluate('lines.length') == 0
    settled()
    page.evaluate('sessionStorage.clear()')
    start()
    seek(200)
    page.emulate_media(reduced_motion='reduce')
    settled()
    page.evaluate('sessionStorage.clear()')
    page.reload(wait_until='networkidle')
    assert page.evaluate('lines.length') == 0
    settled()
    page.emulate_media(reduced_motion='no-preference')
    expect(page.locator('.weather')).to_be_visible()
    page.set_viewport_size(dict(width=390,height=844))
    page.reload(wait_until='networkidle')
    expect(page.locator('.marker:visible')).to_have_count(0)
    page.set_viewport_size(dict(width=1440,height=940))
    ready(page)
    page.wait_for_load_state('networkidle')
    page.route('**/station-b.*',lambda r:r.abort())
    page.reload(wait_until='networkidle')
    expect(page.locator('.marker:visible')).to_have_count(0)
    expect(page.locator('.copy a')).to_be_visible()
    page.close()
    with TemporaryDirectory() as tmp:
        offline(ROOT/'dist', Path(tmp))
        prepare_preview(Path(tmp), out/'preview')
    page = browser.new_page(viewport=dict(width=1440,height=940))
    page.on('pageerror', lambda error: report['errors'].append(str(error)))
    page.add_init_script("""window.played = 0;
        const animate = Element.prototype.animate;
        Element.prototype.animate = function (...args) {
            if (this.closest('.marker')) window.played++;
            return animate.apply(this,args);
        };""")
    page.goto((out/'preview/index.html').resolve().as_uri(),wait_until='networkidle')
    scene_image(page)
    assert page.evaluate('played') == 6
    page.wait_for_function("document.querySelector('.facilities').getAnimations({subtree:true}).length===0")
    settled()
    alignment()
    page.close()
    assert not report['errors'], report
    (out/'results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', type=Path, required=True)
    out = parser.parse_args().evidence
    out.mkdir(parents=True, exist_ok=True)
    with serve(ROOT) as server, sync_playwright() as pw:
        chrome = pw.chromium.launch(channel='chrome',headless=True)
        try:
            verify(chrome,f'http://127.0.0.1:{server.server_port}/',out)
        finally:
            chrome.close()

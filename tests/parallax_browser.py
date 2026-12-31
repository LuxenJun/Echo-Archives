"""4.3 场景视差。构建后传入 --evidence 指定证据目录。"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright
from feedback_browser import prepare_preview, scene_image
from home_combined_browser import offline, ready
from navigation_browser import ROOT
from scene_switch_browser import clearance, layout
from works_browser import serve

CORNERS = [('tl', -1, -1), ('tr', 1, -1), ('bl', -1, 1), ('br', 1, 1)]
SIZES = [(1440, 940), (1440, 800), (1920, 1080), (1366, 768), (1276, 825),
         (1275, 825), (1280, 720), (1024, 768), (1023, 768), (768, 1024),
         (768, 520), (844, 390), (768, 330)]


def move(page, u, v):
    box = page.locator('.hero').bounding_box()
    page.mouse.move(box['x'] + box['width']/2 + u*(box['width']/2-2),
                    box['y'] + box['height']/2 + v*(box['height']/2-2))
    ready(page)


def measure(page, base, u=0, v=0):
    now = layout(page)
    assert not now['overflow'] and now['targets'][:4] == base['targets'][:4]
    for key in ('control', 'scroll', 'art'):
        assert now[key] == base[key], (key, now[key], base[key], u, v)
    art = now['art']
    art[0] += 3*u*art[2]/1536
    art[1] += 2*v*art[3]/1024
    error = 0
    for (x,y,w,h),(px,py) in zip(now['targets'][4:], [(690,709),(1104,365)]):
        if w:
            error = max(error, abs(x+w/2-art[0]-px*art[2]/1536), abs(y+h/2-art[1]-py*art[3]/1024))
    gap = clearance(now)
    assert gap > 3 and error < .06, (gap, error, now)
    return dict(rimGap=gap, maxError=round(error,4))


def pixels(canvas, u, v):
    return canvas.evaluate('''async (canvas, [u,v]) => {
        const expected = document.createElement('canvas');
        expected.width = 1536; expected.height = 1024;
        const ctx = expected.getContext('2d');
        const urls = JSON.parse(canvas.dataset.layers);
        for (const [i,dx,dy] of [[0,0,0],[1,3,2],[2,7,4]]) {
            const img = new Image(); img.src = urls[i]; await img.decode();
            ctx.drawImage(img,12-dx*u,12-dy*v,1536,1024,0,0,1536,1024);
        }
        const read = c => new Uint32Array(c.getImageData(0,0,1536,1024).data.buffer);
        const a = read(canvas.getContext('2d')), b = read(ctx);
        let mismatch=0, holes=0;
        for (let i=0;i<a.length;i++) {
            if (a[i] !== b[i]) mismatch++;
            if (a[i] >>> 24 !== 255) holes++;
        }
        return {mismatch,holes};
    }''', [u,v])


def run(browser, url, out):
    report = dict(chrome=browser.version, corners=[], static=[], errors=[])

    def home(width=1440, height=940, address=url, **options):
        page = browser.new_page(viewport=dict(width=width,height=height), **options)
        page.set_default_timeout(5000)
        page.on('pageerror', lambda e: report['errors'].append(str(e)))
        requests = []
        page.on('request', lambda r: requests.append(r.url) if '/parallax-' in r.url else None)
        page.goto(address, wait_until='networkidle')
        # 4.3 单独验证设施坐标，随车位移由 4.4 逐帧检查。
        page.add_style_tag(content='.marker[data-id=train] { transform: none !important }')
        scene_image(page)
        assert not requests
        return page, page.locator('.photo-bounds canvas'), requests

    page, canvas, requests = home()
    for w,h in SIZES:
        page.mouse.move(0,0)
        page.set_viewport_size(dict(width=w,height=h))
        ready(page)
        base = layout(page)
        if (w,h) == SIZES[0]:
            page.screenshot(path=out/'center.png')
        for name,u,v in CORNERS:
            move(page,u,v)
            expect(canvas).to_be_visible()
            row = dict(width=w,height=h,corner=name,**measure(page,base,u,v))
            if (w,h) == SIZES[0]:
                row.update(pixels(canvas,u,v))
                assert row['holes'] == row['mismatch'] == 0, row
                page.screenshot(path=out/(name+'.png'))
            report['corners'].append(row)
        move(page,0,0)
        expect(canvas).to_be_hidden()
        measure(page,base)
    assert len(requests) == 3, requests
    page.set_viewport_size(dict(width=1440,height=940))
    ready(page)
    base = layout(page)
    scan = page.locator('[data-mode=scan]')
    for _ in range(3):
        move(page,1,1)
        expect(canvas).to_be_visible()
        scan.press('Enter')
        expect(scan).to_have_attribute('aria-pressed','true')
        for _,u,v in CORNERS:
            move(page,u,v)
            expect(canvas).to_be_hidden()
            measure(page,base)
        page.locator('[data-mode=photo]').press('Enter')
        expect(canvas).to_be_hidden()
    for event in ['pointercancel','blur','scroll','leave','resize','reduce']:
        move(page,-1,1)
        expect(canvas).to_be_visible()
        if event == 'leave':
            page.mouse.move(0,0)
        elif event == 'resize':
            page.set_viewport_size(dict(width=1366,height=768))
        elif event == 'reduce':
            page.emulate_media(reduced_motion='reduce')
        elif event == 'pointercancel':
            page.locator('.hero').dispatch_event(event)
        else:
            page.evaluate('name => window.dispatchEvent(new Event(name))',event)
        expect(canvas).to_be_hidden()
        report['static'].append(event)
    page.close()

    for w,h,options in [(390,844,dict(has_touch=True)),(320,568,dict(has_touch=True)),
                        (1440,940,dict(has_touch=True)),(1440,940,dict(reduced_motion='reduce')),
                        (767,620,{})]:
        page,canvas,requests = home(w,h,**options)
        base = layout(page)
        for _,u,v in CORNERS:
            move(page,u,v)
            expect(canvas).to_be_hidden()
            measure(page,base)
        if options.get('has_touch'):
            page.locator('[data-mode=scan]').tap()
            expect(page.locator('.scene')).to_have_attribute('data-view','scan')
            page.locator('[data-mode=photo]').tap()
            measure(page,base)
        assert not requests
        case = str(w)+'-'+('touch' if options.get('has_touch') else 'static')
        page.screenshot(path=out/(case+'.png'))
        report['static'].append(case)
        page.close()

    for mode in ['scan','failure','late-failure']:
        page,canvas,requests = home()
        blocked = []
        page.route('**/parallax-station.*',lambda route: blocked.append(route))
        base = layout(page)
        with page.expect_request('**/parallax-station.*'):
            move(page,1,-1)
        expect(canvas).to_be_hidden()
        if mode == 'scan':
            page.locator('[data-mode=scan]').press('Enter')
            expect(page.locator('.scene')).to_have_attribute('data-view','scan')
            blocked[0].continue_()
        else:
            if mode == 'late-failure':
                page.mouse.move(0,0)
            blocked[0].fulfill(status=503,body='unavailable')
        page.wait_for_load_state('networkidle')
        ready(page)
        expect(canvas).to_be_hidden()
        measure(page,base)
        expect(page.locator('.copy a')).to_be_visible()
        if mode == 'scan':
            page.locator('[data-mode=photo]').press('Enter')
        elif mode == 'failure':
            scene_image(page)
            page.screenshot(path=out/'fallback.png')
            page.mouse.move(0,0)
        page.unroute_all()
        move(page,-1,1)
        expect(canvas).to_be_visible()
        measure(page,base,-1,1)
        report['static'].append(mode)
        page.close()

    with TemporaryDirectory() as tmp:
        offline(ROOT/'dist', Path(tmp))
        prepare_preview(Path(tmp),out/'preview')
    page,canvas,requests = home(address=(out/'preview/index.html').resolve().as_uri())
    move(page,1,1)
    expect(canvas).to_be_visible()
    page.locator('[data-mode=scan]').click()
    expect(page.locator('.scene')).to_have_attribute('data-view','scan')
    scene_image(page,'scan')
    expect(canvas).to_be_hidden()
    page.close()
    assert not report['errors'], report['errors']
    report['offline'] = True
    (out/'results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('PASS', len(report['corners']), 'corners', min(r['rimGap'] for r in report['corners']),
          'min gap, max error', max(r['maxError'] for r in report['corners']), report['static'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    output = parser.parse_args().evidence
    output.mkdir(parents=True,exist_ok=True)
    with serve(ROOT) as server, sync_playwright() as pw:
        chrome = pw.chromium.launch(channel='chrome', headless=True)
        try:
            run(chrome, f'http://127.0.0.1:{server.server_port}/', output)
        finally:
            chrome.close()

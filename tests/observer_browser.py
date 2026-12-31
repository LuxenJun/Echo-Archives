"""4.6 Run after pnpm build with --evidence DIR."""
import argparse
import base64
import json
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
from navigation_browser import ROOT
from works_browser import serve
from home_combined_browser import ready


def verify(browser, url, out, mobile):
    width, height = (390,844) if mobile else (1440,940)
    page = browser.new_page(viewport=dict(width=width,height=height),has_touch=mobile,
                            reduced_motion='reduce' if mobile else 'no-preference')
    page.set_default_timeout(6500)
    errors, assets = [], []
    page.on('pageerror', lambda e:errors.append(str(e)))
    page.on('request',lambda r:assets.append(r.url) if '/viewer.' in r.url or '.bin' in r.url else None)
    page.on('console',lambda msg:print(msg.location.get('url'),msg.text[:100]) if msg.type=='error' else None)
    page.goto(url,wait_until='networkidle')
    assert not assets
    page.evaluate("document.body.style.minHeight='200vh';scrollTo(0,44)")
    entry = page.locator('.observe')
    modal = page.locator('dialog')
    stage = modal.locator('canvas')
    slider = modal.locator('input[type=range]')
    state = modal.locator('.state')
    pins = modal.locator('.pin:visible')
    solo = modal.locator('.solo')
    report = dict(width=width, pixels={}, errors=errors)
    page.screenshot(path=out/f'home-{width}.png')

    def check_home(mode):
        expect(modal).not_to_be_visible()
        expect(entry).to_be_focused()
        expect(page.locator(f'[data-mode={mode}]')).to_have_attribute('aria-pressed','true')
        assert page.evaluate('scrollY') == 44

    def angle(n):
        slider.fill(str(n))
        expect(modal.locator('output')).to_have_text(str(n)+'°')
        ready(page)

    def capture(name):
        page.screenshot(path=out/f'{name}-{width}.png')
        data = base64.b64encode(stage.screenshot()).decode()
        stats = page.evaluate("""async data => {
            const image = new Image();
            image.src = 'data:image/png;base64,'+data;
            await image.decode();
            const canvas = document.createElement('canvas');
            const w = canvas.width = image.width, h = canvas.height = image.height;
            const ctx = canvas.getContext('2d');
            ctx.drawImage(image,0,0);
            const raw = ctx.getImageData(0,0,w,h).data;
            let n=0,x0=w,y0=h,x1=0,y1=0;
            for (let i=0;i<w*h;i++) {
                if(raw[4*i+2]<65) continue;
                n++;
                const x=i%w,y=Math.floor(i/w);
                x0=Math.min(x,x0); x1=Math.max(x,x1); y0=Math.min(y,y0); y1=Math.max(y,y1);
            }
            return {n,x0,y0,x1,y1,w,h};
        }""",data)
        print(name,width,stats,flush=True)
        assert stats['n']>1000 and stats['y1']-stats['y0']>100
        report['pixels'][name] = stats

    if mobile:
        entry.tap()
    else:
        entry.click()
    expect(state).to_have_text('全景')
    assert len(assets)>=2
    expect(pins).to_have_count(2)
    capture('front')
    slider.press('ArrowRight')
    expect(modal.locator('output')).to_have_text('1°')
    for n in (25,26,90,180,-26):
        angle(n)
        expect(state).to_have_text('自动隔离' if abs(n)>25 else '全景')
        expect(pins).to_have_count(0 if abs(n)>25 else 2)
        if n in (90,180):
            capture(str(n))
        angle(0)
        expect(pins).to_have_count(2)
        expect(state).to_have_text('全景')
        angle(n)
        modal.locator('.reset').click()
        expect(pins).to_have_count(2)
        expect(state).to_have_text('全景')
    modal.locator('.anchors').uncheck()
    angle(180)
    angle(0)
    expect(pins).to_have_count(0)
    solo.check()
    angle(90)
    modal.locator('.reset').click()
    expect(state).to_have_text('仅模型')
    expect(solo).to_be_checked()
    solo.uncheck()
    expect(pins).to_have_count(0)
    modal.locator('.anchors').check()
    expect(pins).to_have_count(2)
    box = stage.bounding_box()
    x,y = box['x']+box['width']/2, box['y']+box['height']/2
    page.mouse.move(x,y)
    page.mouse.down()
    page.mouse.move(x+box['width']/4,y,steps=4)
    page.mouse.up()
    expect(state).to_have_text('自动隔离')
    page.keyboard.press('Escape')
    check_home('photo')
    page.locator('[data-mode=scan]').click()
    expect(page.locator('.scene')).to_have_attribute('data-view','scan')
    entry.click()
    expect(state).to_have_text('全景')
    modal.locator('.exit').click()
    check_home('scan')
    page.route('**/*.bin',lambda r:r.fulfill(status=503,body='unavailable'))
    entry.click()
    expect(page.locator('.failure')).to_contain_text('加载失败')
    check_home('scan')
    page.unroute_all()
    pending = []
    page.route('**/*.bin',lambda r:pending.append(r))
    with page.expect_request('**/*.bin'):
        entry.click()
    page.keyboard.press('Escape')
    check_home('scan')
    page.unroute_all()
    entry.click()
    expect(state).to_have_text('全景')
    modal.locator('.exit').click()
    check_home('scan')
    assert not errors,errors
    if mobile:
        for w,h in [(320,320),(375,375),(390,390),(320,568),(568,320),(768,520)]:
            page.set_viewport_size(dict(width=w,height=h))
            page.evaluate('scrollTo(0,0)')
            ready(page)
            assert page.evaluate("""() => {
                const el = document.querySelector('.observe');
                const a = el.getBoundingClientRect();
                return a.right <= innerWidth && a.top >= 0 &&
                  document.elementFromPoint(a.x+a.width/2,a.y+a.height/2).closest('button') === el &&
                  ['.copy a','.switch','h1','.short'].every(q=>{
                      const b=document.querySelector(q).getBoundingClientRect();
                      return !b.width || a.right<=b.left || b.right<=a.left || a.top>=b.bottom || a.bottom<=b.top;
                  });
            }"""), (w,h)
        report['layoutChecks'] = 6
    else:
        page.add_init_script("""const get = HTMLCanvasElement.prototype.getContext;
            HTMLCanvasElement.prototype.getContext = function(type,...args) {
                return type === 'webgl2' ? null : get.call(this,type,...args);
            }""")
        page.reload(wait_until='networkidle')
        page.evaluate("document.body.style.minHeight='200vh';scrollTo(0,44)")
        entry.click()
        expect(page.locator('.failure')).to_contain_text('WebGL 2')
        check_home('photo')
        report['noWebGL'] = True
    page.close()
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence',type=Path,required=True)
    out = parser.parse_args().evidence
    out.mkdir(parents=True,exist_ok=True)
    with serve(ROOT) as server, sync_playwright() as p:
        chrome = p.chromium.launch(channel='chrome',headless=True)
        try:
            url = f'http://127.0.0.1:{server.server_port}/'
            result = dict(chrome=chrome.version, cases=[verify(chrome,url,out,m) for m in (False,True)])
            (out/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        finally:
            chrome.close()

"""4.7 Run after pnpm build. Use --evidence DIR and optionally --url URL."""
import argparse
import base64
import json
import subprocess
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from navigation_browser import ROOT
from scene_switch_browser import layout
from works_browser import serve


def record(page, out, action):
    ffmpeg = subprocess.check_output(['python','-B','-c',
        'import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())'],text=True).strip()
    session = page.context.new_cdp_session(page)
    frames = []

    def receive(event):
        frames.append((event['metadata']['timestamp'], base64.b64decode(event['data'])))
        session.send('Page.screencastFrameAck', dict(sessionId=event['sessionId']))

    session.on('Page.screencastFrame',receive)
    session.send('Page.startScreencast',dict(format='jpeg',quality=90))
    page.wait_for_timeout(250)
    action()
    page.wait_for_timeout(400)
    session.send('Page.stopScreencast')
    session.detach()
    assert len(frames)>30
    fps = 30
    with subprocess.Popen([ffmpeg,'-loglevel','error','-y','-f','image2pipe','-framerate',
                           str(fps),'-i','-','-c:v','libx264','-pix_fmt','yuv420p','-crf','18',
                           '-movflags','+faststart',str(out/'switch.mp4')], stdin=subprocess.PIPE) as proc:
        i = 0
        duration = frames[-1][0]-frames[0][0]
        for n in range(round(duration*fps)):
            while i+1<len(frames) and frames[i+1][0]-frames[0][0] <= n/fps:
                i += 1
            proc.stdin.write(frames[i][1])
        proc.stdin.close()
        assert proc.wait()==0
    return dict(seconds=duration,captured=len(frames))


def run(browser,url,out):
    report = dict(chrome=browser.version,errors=[],pixels=[],anchors=[])
    pattern = '**/station-samples*.bin'

    def home(w,h,**options):
        p = browser.new_page(viewport=dict(width=w,height=h),**options)
        p.set_default_timeout(5000)
        requests = []
        p.on('pageerror',lambda e:report['errors'].append(str(e)))
        p.on('request',lambda req:requests.append(req.url) if req.url.endswith('.bin') else None)
        p.goto(url,wait_until='networkidle')
        assert not requests
        return p,requests

    page, requests = home(1440,940)
    scan = page.locator('[data-mode=scan]')
    photo = page.locator('[data-mode=photo]')
    canvas = page.locator('.scan-pass')
    status = page.locator('.switch [role=status]')
    page.evaluate("document.body.style.minHeight='200vh';scrollTo(0,32)")
    base = layout(page)

    def fixed():
        current = layout(page)
        assert current['targets'][:4]==base['targets'][:4] and current['scroll']==32
        assert current['art']==base['art'] and current['control']==base['control']
        if canvas.count():
            left,top,w,h = current['art']
            for (x,y,cw,ch),(px,py) in zip(current['targets'][4:],[(690,709),(1104,365)]):
                err = max(abs(x+cw/2-left-px*w/1536),abs(y+ch/2-top-py*h/1024))
                assert err < .1,err
                report['anchors'].append(err)

    def settled(mode):
        expect(page.locator('[data-mode='+mode+']')).to_have_attribute('aria-pressed','true')
        expect(canvas).to_have_count(0)
        expect(page.locator('.scene')).to_have_attribute('data-view',mode)
        fixed()

    def sequence():
        scan.click()
        expect(canvas).to_be_visible()
        for i in range(3):
            page.wait_for_timeout(300)
            fixed()
            report['pixels'].append(canvas.evaluate("""c=>{
                const d=c.getContext('2d').getImageData(0,0,1536,1024).data;
                let count=0;
                for(let i=0;i<d.length;i+=16) if(d[i+2]>90) count++;
                return count;
            }"""))
        settled('scan')
        page.wait_for_timeout(350)
        photo.click()
        expect(canvas).to_be_visible()
        page.wait_for_timeout(500)
        fixed()
        settled('photo')
        page.wait_for_timeout(300)
        for button, delay in [(scan,580),(photo,200),(scan,320),(photo,250),(scan,120)]:
            button.click()
            page.wait_for_timeout(delay)
            assert canvas.count()==1
            fixed()
        settled('scan')

    report['video'] = record(page,out,sequence)
    assert len(set(report['pixels']))==3 and min(report['pixels'])>100
    assert len(requests)==1,requests
    photo.click()
    expect(canvas).to_be_visible()
    page.emulate_media(reduced_motion='reduce')
    settled('photo')
    page.close()

    page,requests = home(390,844,has_touch=True,reduced_motion='reduce')
    page.locator('[data-mode=scan]').tap()
    expect(page.locator('.scene')).to_have_attribute('data-view','scan')
    assert not requests and not page.locator('.scan-pass').count()
    page.locator('[data-mode=photo]').tap()
    page.emulate_media(reduced_motion='no-preference')
    page.locator('[data-mode=scan]').tap()
    expect(page.locator('.scan-pass')).to_be_visible()
    page.wait_for_timeout(650)
    page.screenshot(path=out/'mobile.png')
    page.set_viewport_size(dict(width=320,height=568))
    expect(page.locator('.scan-pass')).to_have_count(0)
    expect(page.locator('.scene')).to_have_attribute('data-view','scan')
    page.close()

    page,requests = home(1440,940)
    scan = page.locator('[data-mode=scan]')
    photo = page.locator('[data-mode=photo]')
    status = page.locator('.switch [role=status]')
    for route in ['**/station-scan*.webp',pattern]:
        blocked = []
        page.route(route,lambda r:blocked.append(r))
        with page.expect_request(route):
            scan.click()
        photo.click()
        expect(status).to_be_empty()
        page.unroute_all()
        page.wait_for_load_state('networkidle')
        expect(page.locator('.scene')).to_have_attribute('data-view','photo')
    page.route(pattern,lambda r:r.fulfill(status=503,body='failed'))
    scan.press('Enter')
    expect(status).to_contain_text('失败')
    expect(scan).to_be_focused()
    expect(page.locator('.scene')).to_have_attribute('data-view','photo')
    page.screenshot(path=out/'failed.png')
    page.unroute_all()
    scan.press('Enter')
    expect(page.locator('.scan-pass')).to_be_visible()
    expect(page.locator('.scan-pass')).to_have_count(0)
    expect(status).to_be_empty()
    expect(page.locator('.scene')).to_have_attribute('data-view','scan')
    page.close()
    assert not report['errors'],report
    report['passed'] = ['roundtrip','reverse','last click','resize','touch','reduce',
                        'cancel image','cancel samples','503','keyboard retry']
    print(report)
    (out/'results.json').write_text(json.dumps(report,indent=2),encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence',type=Path,required=True)
    parser.add_argument('--url')
    args = parser.parse_args()
    args.evidence.mkdir(exist_ok=True,parents=True)
    with serve(ROOT) as server, sync_playwright() as pw:
        chrome = pw.chromium.launch(channel='chrome',headless=True)
        try:
            run(chrome,args.url or f'http://127.0.0.1:{server.server_port}/',args.evidence)
        finally:
            chrome.close()

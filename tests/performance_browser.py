"""Measure equivalent home paths with full and reduced motion in Chrome."""
import argparse
import json
import subprocess
import time
import shutil
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1] / 'dist'


class Handler(__import__('http.server').server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def measure(page, label):
    return page.evaluate('''label => {
      const memory = performance.memory;
      const resources = performance.getEntriesByType('resource');
      const longTasks = window.__longTaskCount ?? null;
      return {label, at:Math.round(performance.now()), heapUsed:memory?.usedJSHeapSize ?? null,
        heapTotal:memory?.totalJSHeapSize ?? null, resourceCount:resources.length,
        transferBytes:resources.reduce((n,r)=>n+(r.transferSize||0),0),
        resourceBytes:resources.reduce((n,r)=>n+(r.decodedBodySize||0),0), longTasks};
    }''', label)


def frame_start(page):
    page.evaluate('''() => { window.__frameDeltas=[]; let last=0, end=performance.now()+1200;
      function sample(now){ if(last) window.__frameDeltas.push(now-last); last=now;
        if(now<end) requestAnimationFrame(sample); }
      requestAnimationFrame(sample); }''')


def frame_result(page):
    return page.evaluate('''() => { const a=window.__frameDeltas||[]; const s=[...a].sort((x,y)=>x-y);
      return {frames:a.length, medianMs:s.length?s[Math.floor(s.length*.5)]:null,
        p95Ms:s.length?s[Math.floor(s.length*.95)]:null, over33ms:a.filter(x=>x>33.3).length,
        maxMs:s.length?s[s.length-1]:null}; }''')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', type=Path, required=True)
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(ROOT)))
    Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    report = {'browser': None, 'device': 'Windows desktop, same Chrome process, 1440x940 CSS px, DPR 1', 'cases': []}
    try:
      with sync_playwright() as p:
        browser = p.chromium.launch(channel='chrome', headless=True, args=['--enable-precise-memory-info'])
        report['browser'] = browser.version
        for reduced in (False, True):
          context = browser.new_context(viewport={'width':1440,'height':940}, reduced_motion='reduce' if reduced else 'no-preference')
          page = context.new_page()
          page.add_init_script("""window.__longTaskCount=0;
            try { new PerformanceObserver(list => window.__longTaskCount += list.getEntries().length)
              .observe({type:'longtask'}); } catch {}""")
          page.goto(base+'/', wait_until='networkidle')
          expect(page.locator('.hero')).to_be_visible()
          case = {'mode':'reduce' if reduced else 'full', 'samples':[]}
          frame_start(page)
          page.wait_for_timeout(1300)
          case['homeFrameIntervals']=frame_result(page)
          case['samples'].append(measure(page,'home settled'))
          if not reduced:
            hero = page.locator('.hero')
            box = hero.bounding_box()
            page.mouse.move(box['x']+box['width']*.9, box['y']+box['height']*.9)
            page.wait_for_function("document.querySelector('.hero canvas').hidden === false")
            case['samples'].append(measure(page,'parallax active'))
            page.mouse.move(2,2)
            expect(page.locator('.hero .photo-bounds canvas')).to_be_hidden()
            scan = page.get_by_role('button',name='点云')
            photo = page.get_by_role('button',name='实景')
            before = len(page.evaluate("performance.getEntriesByType('resource').filter(x=>x.name.includes('station-samples')).map(x=>x.name)"))
            frame_start(page)
            t0=time.perf_counter(); scan.click(); page.wait_for_function("!document.querySelector('.scan-pass') && document.querySelector('.scene').dataset.view==='scan'")
            case['scanForwardMs']=round((time.perf_counter()-t0)*1000,1)
            case['scanTransitionFrameIntervals']=frame_result(page)
            case['samples'].append(measure(page,'scan settled'))
            t0=time.perf_counter(); photo.click(); page.wait_for_function("!document.querySelector('.scan-pass') && document.querySelector('.scene').dataset.view==='photo'")
            case['scanBackwardMs']=round((time.perf_counter()-t0)*1000,1)
            case['samples'].append(measure(page,'photo restored'))
            expect(scan).to_have_attribute('aria-pressed','false')
            case['sampleRequests']=len(page.evaluate("performance.getEntriesByType('resource').filter(x=>x.name.includes('station-samples')).map(x=>x.name)"))-before
            page.evaluate('window.scrollTo(0,document.body.scrollHeight)')
            page.wait_for_timeout(1800)
            case['samples'].append(measure(page,'hero offscreen'))
            page.evaluate('window.scrollTo(0,0)')
            page.wait_for_timeout(250)
            page.mouse.move(2,2)
            case['samples'].append(measure(page,'hero returned'))
            page.screenshot(path=str(args.evidence/'desktop-full.png'),full_page=True)
            page.evaluate('window.scrollTo(0,0)')
            scan.click()
            page.wait_for_selector('.scan-pass')
            page.evaluate('window.scrollTo(0,document.body.scrollHeight)')
            expect(page.locator('.scan-pass')).to_have_count(0)
            expect(page.locator('.scene')).to_have_attribute('data-view','scan')
            case['offscreenMidTransition']={'canvasRemoved':page.locator('.scan-pass').count()==0,
              'view':page.locator('.scene').get_attribute('data-view')}
            page.evaluate('window.scrollTo(0,0)')
            photo.click()
            expect(page.locator('.scene')).to_have_attribute('data-view','photo')
            case['samples'].append(measure(page,'after offscreen transition return'))
          else:
            scan = page.get_by_role('button',name='点云'); photo=page.get_by_role('button',name='实景')
            start=time.perf_counter(); scan.click(); expect(page.locator('.scene')).to_have_attribute('data-view','scan')
            case['reducedScanMs']=round((time.perf_counter()-start)*1000,1)
            case['scanCanvasCount']=page.locator('.scan-pass').count()
            case['samples'].append(measure(page,'reduced scan static'))
            photo.click(); expect(page.locator('.scene')).to_have_attribute('data-view','photo')
            case['samples'].append(measure(page,'reduced photo restored'))
            case['scanFrameIntervals']=frame_result(page)
            page.screenshot(path=str(args.evidence/'desktop-reduced.png'),full_page=True)
          report['cases'].append(case)
          context.close()
        browser.close()
      # A separately built temporary site confirms reading pages do not request the home viewer.
      with TemporaryDirectory(dir=Path(__file__).resolve().parents[1]/'.cache') as temporary:
        from archive_browser import write_post
        isolated=Path(temporary)
        project=Path(__file__).resolve().parents[1]
        for name in ('src','astro.config.mjs','package.json','tsconfig.json'):
          source=project/name; target=isolated/name
          shutil.copytree(source,target) if source.is_dir() else shutil.copy2(source,target)
        write_post(isolated,'perf-reading','dev','2024-01-01','性能阅读校验')
        subprocess.run(['node',str(project/'node_modules/astro/bin/astro.mjs'),'build','--silent'],cwd=isolated,check=True)
        read_server=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory=str(isolated/'dist')))
        Thread(target=read_server.serve_forever,daemon=True).start()
        try:
          with sync_playwright() as p:
            browser=p.chromium.launch(channel='chrome',headless=True)
            page=browser.new_page()
            requests=[]
            page.add_init_script("""window.__longTaskCount=0;
              try { new PerformanceObserver(list => window.__longTaskCount += list.getEntries().length)
                .observe({type:'longtask'}); } catch {}""")
            page.on('request',lambda req:requests.append(req.url))
            page.goto(f'http://127.0.0.1:{read_server.server_port}/posts/perf-reading/',wait_until='networkidle')
            expect(page.locator('article h1')).to_have_text('性能阅读校验')
            report['readingPath']={'title':'性能阅读校验','viewerOrSampleRequests':[u for u in requests if '/viewer.' in u or '.bin' in u]}
            browser.close()
        finally:
          read_server.shutdown();read_server.server_close()
    finally:
      server.shutdown(); server.server_close()
    (args.evidence/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()

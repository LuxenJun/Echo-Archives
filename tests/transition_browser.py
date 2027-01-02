"""4.8 production navigation checks. Run after pnpm build."""
import argparse
import base64
import json
import shutil
import subprocess
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from archive_browser import write_post


def record_transition(page, output, action):
    import imageio_ffmpeg
    session = page.context.new_cdp_session(page)
    frames = []
    def receive(event):
        frames.append((event['metadata']['timestamp'], base64.b64decode(event['data'])))
        session.send('Page.screencastFrameAck', {'sessionId': event['sessionId']})
    session.on('Page.screencastFrame', receive)
    session.send('Page.startScreencast', {'format': 'jpeg', 'quality': 90})
    page.wait_for_timeout(250)
    action()
    page.wait_for_timeout(450)
    session.send('Page.stopScreencast')
    session.detach()
    assert len(frames) > 10, len(frames)
    fps = 30
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    with subprocess.Popen([ffmpeg, '-loglevel', 'error', '-y', '-f', 'image2pipe', '-framerate', str(fps), '-i', '-', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', str(output)], stdin=subprocess.PIPE) as process:
        duration = frames[-1][0] - frames[0][0]
        index = 0
        for frame_index in range(round(duration * fps)):
            while index + 1 < len(frames) and frames[index + 1][0] - frames[0][0] <= frame_index / fps:
                index += 1
            process.stdin.write(frames[index][1])
        process.stdin.close()
        assert process.wait() == 0
    return {'capturedFrames': len(frames), 'durationSeconds': round(duration, 3)}

ROOT = Path(__file__).resolve().parents[1] / 'dist'
PROJECT = Path(__file__).resolve().parents[1]
ROUTES = [('/', '首页'), ('/dev/', '开发记录'), ('/life/', '生活随笔'),
          ('/works/', '作品展示'), ('/about/', '关于我')]


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', type=Path, required=True)
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(ROOT)))
    Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    report = {'browser': None, 'checks': [], 'errors': []}
    try:
        detail_root = Path(__file__).resolve().parents[1] / '.cache' / 'transition-details'
        detail_root.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=detail_root) as temporary, sync_playwright() as p:
            isolated = Path(temporary)
            for name in ('src', 'astro.config.mjs', 'package.json', 'tsconfig.json'):
                source = PROJECT / name
                target = isolated / name
                shutil.copytree(source, target) if source.is_dir() else shutil.copy2(source, target)
            write_post(isolated, 'transition-detail', 'dev', '2024-01-01', '转场详情校验')
            work_dir = isolated / 'content/works'
            work_dir.mkdir(parents=True)
            (work_dir / 'transition-work.md').write_text('---\nslug: transition-work\ntitle: 转场作品校验\npurpose: 验证作品详情不参加转场\nupdatedAt: "2024-01-01T00:00:00+08:00"\ndraft: false\n---\n详情正文', encoding='utf-8')
            subprocess.run(['node', str(PROJECT / 'node_modules/astro/bin/astro.mjs'), 'build', '--silent'], cwd=isolated, check=True)
            detail_dist = isolated / 'dist'
            browser = p.chromium.launch(channel='chrome', headless=True)
            report['browser'] = browser.version
            page = browser.new_page(viewport={'width': 1440, 'height': 940})
            page.on('pageerror', lambda error: report['errors'].append(str(error)))
            page.add_init_script("""window.__transitionEvents = [];
              addEventListener('pagereveal', event => {
                const transition = event.viewTransition;
                if (!transition) return;
                requestAnimationFrame(() => requestAnimationFrame(() => {
                  window.__transitionEvents.push({types: [...transition.types], animations:
                    document.getAnimations().map(animation => ({
                      pseudo: animation.effect?.pseudoElement,
                      duration: animation.effect?.getTiming().duration,
                      keyframes: animation.effect?.getKeyframes().map(frame => frame.transform || '')
                    }))});
                }));
              });""")
            page.goto(base + '/', wait_until='networkidle')
            expect(page.locator('html')).to_have_attribute('data-section-page', '')
            nav = page.get_by_role('navigation', name='主导航')
            topbar = page.locator('.topbar')
            stable = (nav.bounding_box(), topbar.bounding_box())
            links = nav.locator('#sections a')
            for i in range(1, len(ROUTES)):
                links.nth(i).click()
                expect(page).to_have_url(base + ROUTES[i][0])
                expect(page.locator('h1')).to_have_text(ROUTES[i][1])
                page.wait_for_timeout(230)
                assert (nav.bounding_box(), topbar.bounding_box()) == stable
                detail = page.evaluate('window.__transitionEvents.at(-1)')
                assert detail and detail['types'] == ['section-forward'], detail
                motion = [item for item in detail['animations'] if item['pseudo'] == '::view-transition-new(section-content)']
                assert motion and motion[-1]['duration'] == 180, detail
                assert motion[-1]['keyframes'][0] == 'translate(36px)', motion
                report['checks'].append(f'forward {ROUTES[i][0]}')
            for i in range(len(ROUTES) - 2, -1, -1):
                links.nth(i).click()
                expect(page).to_have_url(base + ROUTES[i][0])
                page.wait_for_timeout(220)
                assert (nav.bounding_box(), topbar.bounding_box()) == stable
                detail = page.evaluate('window.__transitionEvents.at(-1)')
                assert detail and detail['types'] == ['section-backward'], detail
                motion = [item for item in detail['animations'] if item['pseudo'] == '::view-transition-new(section-content)']
                assert motion and motion[-1]['duration'] == 180, detail
                assert motion[-1]['keyframes'][0] == 'translate(-36px)', motion
                report['checks'].append(f'backward {ROUTES[i][0]}')
            links.nth(1).click()
            expect(page).to_have_url(base + '/dev/')
            page.wait_for_timeout(300)
            page.go_back()
            expect(page).to_have_url(base + '/')
            page.wait_for_timeout(300)
            assert page.evaluate('window.__transitionEvents.at(-1)?.types') == ['section-backward']
            page.go_forward()
            expect(page).to_have_url(base + '/dev/')
            page.wait_for_timeout(300)
            assert page.evaluate('window.__transitionEvents.at(-1)?.types') == ['section-forward']
            report['checks'].append('browser history back/forward')
            page.goto(base + '/', wait_until='networkidle')
            page.keyboard.press('Tab')
            expect(nav.get_by_role('link', name='首页')).to_be_focused()
            page.keyboard.press('Tab')
            expect(nav.get_by_role('link', name='开发记录')).to_be_focused()
            page.keyboard.press('Enter')
            expect(page).to_have_url(base + '/dev/')
            page.wait_for_timeout(250)
            expect(nav.get_by_role('link', name='开发记录')).to_be_focused()
            report['checks'].append('keyboard activation and focus retained')
            detail_server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(detail_dist)))
            Thread(target=detail_server.serve_forever, daemon=True).start()
            detail_base = f'http://127.0.0.1:{detail_server.server_port}'
            try:
                for route, title in (('/posts/transition-detail/', '转场详情校验'), ('/works/transition-work/', '转场作品校验')):
                    page.goto(detail_base + '/', wait_until='networkidle')
                    page.locator(f'a[href="{route.rstrip("/")}"]').first.click()
                    expect(page).to_have_url(detail_base + route)
                    page.wait_for_timeout(300)
                    expect(page.locator('article h1')).to_have_text(title)
                    assert page.locator('html[data-section-page]').count() == 0
                    detail_events = page.evaluate('window.__transitionEvents')
                    assert not detail_events, detail_events
                    page.locator('#sections a[href="/"]').click()
                    expect(page).to_have_url(detail_base + '/')
                    page.wait_for_timeout(300)
                    assert not page.evaluate('window.__transitionEvents')
                report['checks'].append('real post and work details exclude section transitions')
            finally:
                detail_server.shutdown()
                detail_server.server_close()
            page.goto(base + '/')
            page.add_init_script("""addEventListener('pagereveal', event => {
              if (location.pathname === '/dev/' && event.viewTransition) {
                window.__skipObserved = true;
                event.viewTransition.finished.catch(() => {});
                event.viewTransition.skipTransition();
              }
            });""")
            page.locator('#sections a[href="/dev"]').click()
            expect(page).to_have_url(base + '/dev/')
            page.wait_for_function('window.__skipObserved', timeout=3000)
            expect(page.locator('h1')).to_have_text('开发记录')
            report['checks'].append('skipped transition and detail exclusion keep ordinary navigation')
            page.goto(base + '/works/', wait_until='networkidle')
            expect(page.locator('h1')).to_have_text('作品展示')
            page.reload(wait_until='networkidle')
            expect(page.locator('h1')).to_have_text('作品展示')
            report['checks'].append('direct entry and reload')
            page.set_viewport_size({'width': 390, 'height': 844})
            page.emulate_media(reduced_motion='no-preference')
            page.goto(base + '/', wait_until='networkidle')
            toggle = page.get_by_role('button', name='栏目菜单')
            toggle.click()
            expect(toggle).to_have_attribute('aria-expanded', 'true')
            page.get_by_role('link', name='生活随笔').click()
            expect(page).to_have_url(base + '/life/')
            expect(toggle).to_have_attribute('aria-expanded', 'false')
            report['checks'].append('mobile menu navigation')
            page.wait_for_timeout(300)
            toggle.press('Enter')
            links.nth(3).press('Enter')
            expect(page).to_have_url(base + '/works/')
            expect(toggle).to_be_focused()
            report['checks'].append('mobile keyboard focus returns to menu button')
            page.wait_for_timeout(300)
            page.emulate_media(reduced_motion='reduce')
            toggle.click()
            links.nth(2).click()
            expect(page).to_have_url(base + '/life/')
            page.wait_for_timeout(300)
            assert not page.evaluate('window.__transitionEvents')
            assert page.locator('main').evaluate("el => getComputedStyle(el).viewTransitionName") == 'none'
            report['checks'].append('reduced motion disables named transition')
            page.emulate_media(reduced_motion='no-preference')
            page.goto(base + '/', wait_until='networkidle')
            record_nav = page.locator('#sections a[href="/dev"]')
            if page.locator('#site-nav button').is_visible():
                page.locator('#site-nav button').click()
            report['recording'] = record_transition(page, args.evidence / 'switch.mp4', lambda: record_nav.click())
            expect(page).to_have_url(base + '/dev/')
            expect(page.locator('h1')).to_have_text('开发记录')
            report['checks'].append('transition recording captured with final destination verified')
            page.screenshot(path=str(args.evidence / 'mobile-life.png'), full_page=True)
            page.close()

            unsupported = browser.new_page()
            unsupported.add_init_script("delete window.navigation; Object.defineProperty(document, 'startViewTransition', {value: undefined})")
            unsupported.goto(base + '/', wait_until='networkidle')
            unsupported.get_by_role('link', name='开发记录').click()
            expect(unsupported).to_have_url(base + '/dev/')
            expect(unsupported.locator('h1')).to_have_text('开发记录')
            report['checks'].append('unsupported API ordinary navigation')
            unsupported.close()
            browser.close()
        (args.evidence / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        assert not report['errors'], report['errors']
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        server.shutdown()
        server.server_close()


if __name__ == '__main__':
    main()

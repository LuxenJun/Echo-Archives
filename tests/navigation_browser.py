"""Run after pnpm build. Pass --evidence <directory> to save screenshots and results."""
import argparse
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ROUTES = {'/': '首页', '/dev': '开发记录', '/life': '生活随笔', '/works': '作品展示', '/about': '关于我'}
SIZES = [(1440, 940), (1024, 768), (1023, 768), (768, 1024), (768, 330),
         (767, 620), (390, 844), (320, 568), (568, 320)]


class StaticHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def run(browser, url, output):
    errors, results = [], []
    page = browser.new_page(reduced_motion='reduce')
    page.on('pageerror', lambda error: errors.append(str(error)))
    nav = page.get_by_role('navigation', name='主导航')
    links = nav.locator('a')
    button = nav.get_by_role('button', name='栏目菜单')
    current = nav.locator('[aria-current="page"]')
    key = page.keyboard.press

    def capture(name):
        if output:
            page.screenshot(path=output / (name + '.png'))

    def closed():
        expect(button).to_have_attribute('aria-expanded', 'false')
        expect(links.first).to_be_hidden()
        expect(button).to_be_focused()

    def fits():
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert nav.evaluate('el => el.scrollWidth <= el.clientWidth')

    for w, h in SIZES:
        page.set_viewport_size({'width': w, 'height': h})
        page.goto(url, wait_until='networkidle')
        expect(links).to_have_count(5)
        expect(current).to_have_count(1)
        fits()
        if w < 768:
            expect(links.first).to_be_hidden()
            assert min(button.bounding_box()[k] for k in ('width', 'height')) >= 44
            if w == 390:
                capture('closed')
            key('Tab')
            expect(button).to_be_focused()
            key('Enter')
            expect(button).to_have_attribute('aria-expanded', 'true')
            if w == 390:
                capture('menu')
        else:
            expect(button).to_be_hidden()
            assert nav.bounding_box()['width'] == (96 if w >= 1024 else 80)
            expect(nav).to_have_css('position', 'fixed')
            if h >= 900:
                capture('desktop' if w == 1440 else 'tablet')
        fits()
        sizes = []
        for i, (path, label) in enumerate(ROUTES.items()):
            link = links.nth(i)
            expect(link).to_have_accessible_name(label)
            expect(link).to_have_attribute('href', path)
            key('Tab')
            expect(link).to_be_focused()
            expect(link).to_be_in_viewport(ratio=0.99)
            expect(link).to_have_css('outline-width', '2px')
            box = link.bounding_box()
            assert min(box['width'], box['height']) >= 44
            sizes.append([box['width'], box['height']])
            if i == 0:
                expect(current).to_be_focused()
                expect(link).to_have_css('color', 'rgb(255, 203, 89)')
                expect(link).to_have_css('isolation', 'isolate')
                assert link.evaluate('''el => {
                    const style = getComputedStyle(el, '::before');
                    return style.backgroundColor === 'rgb(30, 44, 52)' && style.borderLeftWidth === '4px';
                }''')
                if w in (1440, 320):
                    capture(f'focus-{w}')
        if w < 768:
            key('Escape')
            closed()
            key('Space')
            button.click()
            closed()
        print('passed:', w, h, flush=True)
        results.append({'viewport': [w, h], 'targets': sizes, 'tabOrder': list(ROUTES.values())})

    page.set_viewport_size({'width': 1440, 'height': 940})
    for path, label in ROUTES.items():
        page.goto(url + path + '?from=nav', wait_until='domcontentloaded')
        expect(current).to_have_count(1)
        expect(current).to_have_accessible_name(label)
        expect(page.locator('h1')).to_have_text(label)
    page.goto(url)
    key('Tab')
    key('Tab')
    key('Enter')
    expect(current).to_have_accessible_name('开发记录')
    page.go_back()
    expect(current).to_have_accessible_name('首页')
    page.go_forward()
    expect(current).to_have_accessible_name('开发记录')
    current.focus()
    page.set_viewport_size({'width': 767, 'height': 650})
    closed()
    page.set_viewport_size({'width': 768, 'height': 650})
    expect(current).to_be_focused()
    page.set_viewport_size({'width': 390, 'height': 844})
    closed()
    key('Enter')
    key('Tab')
    key('Shift+Tab')
    expect(button).to_be_focused()
    page.mouse.click(100, 700)
    expect(links.first).to_be_hidden()
    button.click()
    page.set_viewport_size({'width': 768, 'height': 650})
    expect(links.first).to_be_visible()
    page.set_viewport_size({'width': 390, 'height': 844})
    expect(links.first).to_be_hidden()
    page.close()

    touch = browser.new_page(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
    touch.on('pageerror', lambda error: errors.append(str(error)))
    touch.goto(url, wait_until='networkidle')
    toggle = touch.get_by_role('button', name='栏目菜单')
    for label in ROUTES.values():
        toggle.tap()
        touch.get_by_role('link', name=label, exact=True).tap()
        expect(touch.locator('h1')).to_have_text(label)
        expect(toggle).to_have_attribute('aria-expanded', 'false')
        expect(touch.locator('nav a').first).to_be_hidden()
        toggle.tap()
        expect(touch.locator('[aria-current]')).to_have_accessible_name(label)
        toggle.tap()
        expect(toggle).to_be_focused()
    touch.close()
    fallback = browser.new_page(java_script_enabled=False, viewport={'width': 320, 'height': 568})
    fallback.goto(url)
    expect(fallback.get_by_role('link')).to_have_count(5)
    fallback.get_by_role('link', name='作品展示').click()
    expect(fallback.locator('h1')).to_have_text('作品展示')
    fallback.close()
    assert not errors, errors
    if output:
        report = {'chrome': browser.version, 'keyboard': results, 'directAndTouch': ROUTES,
                  'history': 'passed', 'breakpointFocus': 'passed', 'noScript': 'passed', 'pageErrors': errors}
        (output / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('PASS: keyboard, direct routes, history, resize, touch, no script', browser.version)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path)
    args = parser.parse_args()
    if args.evidence:
        args.evidence.mkdir(parents=True, exist_ok=True)
    assert (ROOT / 'dist/index.html').is_file(), 'Run pnpm build first'
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticHandler, directory=str(ROOT / 'dist'))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as p:
                chrome = p.chromium.launch(channel='chrome', headless=True)
                run(chrome, f'http://127.0.0.1:{server.server_port}', args.evidence)
                chrome.close()
        finally:
            server.shutdown()

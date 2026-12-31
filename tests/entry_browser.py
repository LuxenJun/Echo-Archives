"""Validate the 4.1 first-entry and return behavior after pnpm build."""
import argparse
import json
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from navigation_browser import ROOT, StaticHandler


def open_home(page, url):
    page.goto(url, wait_until='domcontentloaded')
    return page.locator('.hero .copy a')


def assert_static(page):
    expect(page.locator('.hero.entry-initial')).to_have_count(0)
    assert page.locator('.scene').evaluate('el => el.getAnimations().length') == 0


def main(output):
    output.mkdir(parents=True, exist_ok=True)
    report = {}
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticHandler, directory=str(ROOT / 'dist')))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{server.server_port}/'
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome', headless=True)
        report['browser'] = browser.version
        errors = []
        try:
            for width, height, touch in [(1440, 940, False), (390, 844, True)]:
                page = browser.new_page(viewport={'width': width, 'height': height}, has_touch=touch)
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.add_init_script('''
                    document.addEventListener('animationstart', ({target}) => {
                        if (!target.matches('.hero .scene')) return;
                        const [entry] = target.getAnimations();
                        entry.pause();
                        entry.currentTime = 80;
                    });
                ''')
                action = open_home(page, url)
                page.wait_for_function("document.querySelector('.scene').getAnimations()[0]?.playState === 'paused'")
                expect(action).to_be_in_viewport(ratio=1)
                target = action.get_attribute('href')
                page.screenshot(path=output / f'entry-{width}.png')
                if touch:
                    action.tap()
                else:
                    action.focus()
                    expect(action).to_be_focused()
                    page.keyboard.press('Enter')
                page.wait_for_url(lambda actual: urlsplit(actual).path.rstrip('/') == target.rstrip('/'))
                page.go_back(wait_until='domcontentloaded')
                assert_static(page)
                expect(action).to_be_visible()
                page.goto(url + 'dev/', wait_until='domcontentloaded')
                page.get_by_role('link', name='回声档案局，返回首页').click()
                expect(page).to_have_url(url)
                assert_static(page)
                page.reload(wait_until='domcontentloaded')
                assert_static(page)
                page.screenshot(path=output / f'return-{width}.png')
                report[str(width)] = ['active entry', 'history return', 'brand return', 'refresh']
                page.close()

            normal = browser.new_page()
            open_home(normal, url)
            normal.wait_for_function("sessionStorage.getItem('echo-archives:home-intro-seen') === '1'")
            expect(normal.locator('.hero.entry-initial')).to_have_count(0)
            assert_static(normal)
            normal.close()
            report['cleanup'] = 'intro class removed after completion'

            for label, options in [('reduced-motion', {'reduced_motion': 'reduce'}),
                                   ('no-script', {'java_script_enabled': False})]:
                page = browser.new_page(**options)
                action = open_home(page, url)
                assert_static(page)
                expect(action).to_be_visible()
                expect(action).to_be_enabled()
                page.close()
                report[label] = 'static home with visible entry'
            assert not errors, errors
        finally:
            server.shutdown()
            thread.join(timeout=2)
            browser.close()
    (output / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', required=True, type=Path)
    main(parser.parse_args().evidence)

"""Build isolated Markdown cases after pnpm build. Use --evidence to save results."""
import argparse
import json
import shutil
import subprocess
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from navigation_browser import ROOT, SIZES, StaticHandler


def article(root, slug, hour, category='dev', project='', draft='false'):
    path = root / 'content' / category / (slug + '.md')
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ['---', 'title: TEST-' + slug, 'slug: ' + slug, 'category: ' + category,
              f'publishedAt: "2026-12-28T{hour}:00:00+08:00"']
    if project:
        fields.append('project: ' + json.dumps(project))
    if draft:
        fields.append('draft: ' + draft)
    path.write_text('\n'.join(fields + ['---', 'TEST-BODY-' + slug]), encoding='utf-8')


def check_output(folder, forbidden):
    for path in folder.rglob('*'):
        if path.suffix in ('.html', '.js', '.json', '.css'):
            text = path.read_text(encoding='utf-8')
            for value in forbidden:
                assert value not in text, (path, value)


def run(browser, root, url, output):
    errors, cases = [], {}
    page = browser.new_page(has_touch=True)
    page.on('pageerror', lambda error: errors.append(str(error)))
    band = page.locator('dl[aria-label="更新索引"]')
    link = page.get_by_role('link', name='全部作品', exact=True)
    heading = page.locator('#archive')

    def capture(name):
        if output:
            page.screenshot(path=output / (name + '.png'))

    def load(name, values):
        subprocess.run(['node', str(ROOT / 'node_modules/astro/bin/astro.mjs'), 'build', '--silent'],
                       cwd=root, check=True)
        check_output(root / 'dist', ['DRAFT-HIDDEN', 'UNAPPROVED', 'TEST-BODY-secret', 'TEST-BODY-pending'])
        assert 'TEST-BODY-' not in (root / 'dist/index.html').read_text(encoding='utf-8')
        page.set_viewport_size({'width': 1440, 'height': 940})
        page.goto(url, wait_until='networkidle')
        expect(link).to_have_count(1)
        expect(link).to_have_attribute('href', '/works')
        expect(band).to_have_count(int(bool(values)))
        if values:
            expect(band.locator('dd')).to_have_text(values)
            expect(band.locator('dt')).to_have_count(len(values))
            expect(band.locator('time')).to_have_attribute('datetime', values[0])
            expect(band.locator('a')).to_have_count(0)
            expect(page.get_by_text('暂无公开文章')).to_have_count(0)
        else:
            expect(page.get_by_text('暂无公开文章')).to_be_visible()
            assert abs(link.bounding_box()['y'] - heading.bounding_box()['y']) < 12
        cases[name] = band.locator('dd').all_text_contents()
        capture(name)

    def fits():
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        box = link.bounding_box()
        assert min(box['height'], box['width']) >= 44
        if page.viewport_size['width'] < 768:
            expect(band).to_be_hidden()
            title = heading.bounding_box()
            assert title['x'] + title['width'] < box['x'] and abs(title['y'] - box['y']) < 12
        else:
            expect(band).to_be_visible()
            info = band.bounding_box()
            assert info['x'] + info['width'] < box['x'] and abs(info['y'] - box['y']) < info['height']
            assert band.locator('dd').evaluate_all('els => els.every(e => e.scrollWidth <= e.clientWidth)')

    article(root, 'secret', '15', project='DRAFT-HIDDEN', draft='true')
    article(root, 'pending', '14', project='UNAPPROVED', draft=None)
    article(root, 'old', '08', category='life')
    article(root, 'demo', '09', project='RsMark')
    load('desktop', ['2026-12-28', '开发记录', 'RsMark'])
    for w, h in SIZES:
        page.set_viewport_size({'width': w, 'height': h})
        fits()
        if (w, h) in [(768, 1024), (390, 844), (320, 568)]:
            capture('width-' + str(w))
    page.set_viewport_size({'width': 1440, 'height': 940})
    before = band.bounding_box()
    scan = page.get_by_role('button', name='点云')
    scan.click()
    expect(scan).to_have_attribute('aria-pressed', 'true')
    assert band.bounding_box() == before
    page.keyboard.press('Tab')
    expect(link).to_be_focused()
    expect(link).to_have_css('outline-width', '2px')
    capture('keyboard')
    page.keyboard.press('Enter')
    expect(page).to_have_url(url + '/works/')
    page.set_viewport_size({'width': 390, 'height': 844})
    page.goto(url, wait_until='networkidle')
    link.tap()
    expect(page).to_have_url(url + '/works/')
    fallback = browser.new_page(java_script_enabled=False, viewport={'width': 1440, 'height': 940})
    fallback.goto(url, wait_until='networkidle')
    expect(fallback.locator('dd')).to_have_text(cases['desktop'])
    fallback.get_by_role('link', name='全部作品').click()
    expect(fallback).to_have_url(url + '/works/')
    fallback.close()

    article(root, 'new', '10', category='life')
    load('life', ['2026-12-28', '生活随笔'])
    expect(page.get_by_text('关联作品')).to_have_count(0)
    article(root, 'newer', '11', project='   ')
    load('unlinked', ['2026-12-28', '开发记录'])
    long_name = 'Example' * 15
    article(root, 'newer', '11', project=long_name)
    load('long', ['2026-12-28', '开发记录', long_name])
    page.set_viewport_size({'width': 768, 'height': 1024})
    fits()
    expect(band.locator('.project')).to_have_attribute('title', long_name)
    assert band.locator('.project').bounding_box()['height'] <= 46
    capture('long-tablet')
    for file in (root / 'content').glob('*/*.md'):
        if file.stem not in ('secret', 'pending'):
            file.unlink()
    load('withdrawn', [])
    check_output(root / 'dist', ['RsMark', long_name])
    page.close()
    assert not errors, errors
    data = dict(chrome=browser.version, viewports=SIZES, cases=cases, pageErrors=errors,
                keyboard=True, touch=True, withoutScript=True, scanStable=True, privateExcluded=True)
    if output:
        (output / 'results.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    print('PASS', browser.version, len(SIZES), 'viewports, cases:', list(cases))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', type=Path)
    output = parser.parse_args().evidence
    if output:
        output.mkdir(parents=True, exist_ok=True)
    assert (ROOT / 'dist/index.html').is_file(), 'Run pnpm build first'
    check_output(ROOT / 'dist', ['DRAFT-HIDDEN', 'UNAPPROVED', 'TEST-BODY-', 'Example' * 15])
    cache = ROOT / '.cache'
    cache.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=cache) as folder:
        root = Path(folder)
        shutil.copytree(ROOT / 'src', root / 'src')
        for name in ('astro.config.mjs', 'package.json', 'tsconfig.json'):
            shutil.copyfile(ROOT / name, root / name)
        with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticHandler, directory=str(root / 'dist'))) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel='chrome', headless=True)
                run(browser, root, f'http://127.0.0.1:{server.server_port}', output)
                browser.close()
            server.shutdown()

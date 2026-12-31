"""Build isolated homepage cases. Add --regression to rerun 3.3–3.5 with published posts."""
import argparse
import json
import shutil
import subprocess
from contextlib import contextmanager
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

from playwright.sync_api import expect, sync_playwright
from archive_browser import TITLES, YEAR, write_post
from navigation_browser import ROOT, SIZES, StaticHandler
from update_index_browser import check_output


@contextmanager
def serve(root, handler=StaticHandler):
    with ThreadingHTTPServer(('127.0.0.1', 0), partial(handler, directory=str(root / 'dist'))) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server
        finally:
            server.shutdown()


def regression(browser, root, url):
    import home_browser
    import facilities_browser
    import scene_switch_browser
    home_browser.check(browser, url, None)
    with serve(root, facilities_browser.FacilityHandler) as server:
        server.no_image = False
        facilities_browser.check(browser, server, None)
    with serve(root, scene_switch_browser.ScanHandler) as server:
        server.gate, server.fail = Event(), False
        try:
            scene_switch_browser.check(browser, server, None)
        finally:
            server.gate.set()


def run(browser, root, url, args):
    out = args.evidence
    works = root / 'content/works'
    works.mkdir(parents=True)
    page = browser.new_page(has_touch=True, reduced_motion='reduce')
    page.set_default_timeout(5000)
    errors, cases, sizes = [], {}, []
    page.on('pageerror', lambda error: errors.append(str(error)))
    card = page.locator('.featured a')
    all_works = page.get_by_role('link', name='全部作品', exact=True)
    action = page.locator('.hero .copy a')
    results = page.locator('.results')
    build_cmd = ['node', str(ROOT / 'node_modules/astro/bin/astro.mjs'), 'build', '--silent']

    def capture(name):
        if out:
            page.screenshot(path=out / (name + '.png'))

    def work(slug, title, day, extra='', draft='false'):
        fields = ['---', 'slug: ' + slug, 'title: ' + title, 'purpose: 按日期和栏目浏览文章，快速找到最近的开发记录。',
                  f'updatedAt: "{day}T00:00:00+08:00"']
        if draft:
            fields.append('draft: ' + draft)
        (works / (slug + '.md')).write_text('\n'.join(fields + [extra, '---', '详情校验 **' + slug + '**']), encoding='utf-8')

    def home():
        page.goto(url + '/', wait_until='networkidle')

    def build(name, public, target, label):
        subprocess.run(build_cmd, cwd=root, check=True)
        dist = root / 'dist'
        check_output(dist, ['hidden-draft', 'hidden-default', 'hidden-future'])
        assert sorted(p.parent.name for p in (dist / 'works').glob('*/index.html')) == sorted(public)
        assert '详情校验' not in (dist / 'index.html').read_text(encoding='utf-8')
        page.set_viewport_size(dict(width=1440, height=940))
        home()
        expect(action).to_have_attribute('href', target)
        expect(action).to_have_accessible_name(label)
        expect(all_works).to_have_count(1)
        expect(all_works).to_have_attribute('href', '/works')
        expect(card).to_have_count(int(bool(public)))
        if public:
            expect(card).to_have_attribute('href', '/works/' + public[0])
        else:
            expect(page.locator('.featured')).to_have_count(0)
            assert results.evaluate('el => el.offsetWidth === el.parentElement.clientWidth - 112')
        cases[name] = dict(action=target, pages=public, featured=card.get_attribute('href') if public else None,
                           archiveWidth=results.bounding_box()['width'])
        print(name, cases[name], flush=True)

    work('hidden-draft', 'hidden-draft', '2020-01-01', 'featured: true', 'true')
    work('hidden-default', 'hidden-default', '2020-01-01', 'featured: true', None)
    work('hidden-future', 'hidden-future', '2099-01-01', 'featured: true')
    build('empty', [], '/about', '关于我')
    capture('empty')
    action.click()
    expect(page).to_have_url(url + '/about/')
    work('recent', '随身索引', '2024-10-01')
    build('only-work', ['recent'], '/works', '查看作品')
    expect(card.locator('.fallback')).to_be_visible()
    page.locator('.archive').evaluate('el => el.scrollIntoView()')
    capture('no-cover')
    action.click()
    expect(page).to_have_url(url + '/works/')
    for i in range(6):
        write_post(root, f'item-{i:02}', 'dev' if i % 2 == 0 else 'life', f'{YEAR-1}-12-{31-i}', TITLES[i])
    work('archive', '回声档案局', '2023-01-01')
    build('latest', ['recent', 'archive'], '#archive', '查看最新记录')
    # 屏幕截图来自同一临时站点，不使用正式作品或外部图片。
    page.set_viewport_size(dict(width=1280, height=720))
    page.screenshot(path=works / 'screen.png')
    image = 'featured: true\ncover: ./screen.png\ncoverAlt: 回声档案局首页的雪山场景与内容索引'
    work('archive', '回声档案局', '2023-01-01', image)
    build('manual', ['archive', 'recent'], '#archive', '查看最新记录')
    expect(card.locator('h3')).to_have_text('回声档案局')
    expect(card.locator('img')).to_have_attribute('alt', '回声档案局首页的雪山场景与内容索引')
    card.locator('img').evaluate('el => el.decode()')
    action.click()
    expect(page.locator('#archive')).to_be_focused()
    for w, h in SIZES:
        page.set_viewport_size(dict(width=w, height=h))
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        expect(results.locator('li:visible .category:visible')).to_have_count(6)
        left, right = results.bounding_box(), page.locator('.featured').bounding_box()
        if w >= 1024:
            assert left['x'] + left['width'] < right['x'], (left, right)
            assert abs(left['y'] - right['y'] - 44) < 2, (left, right)
            controls = page.locator('.filters').bounding_box()
            assert controls['x'] + controls['width'] <= left['x'] + left['width'] + 1, (w, controls, left)
        else:
            assert left['y'] + left['height'] <= right['y'], (left, right)
        sizes.append(dict(size=[w, h], archive=left, featured=right))
        if w in (1440, 1024, 390) or (w, h) == (768, 1024):
            page.locator('.archive').evaluate('el => window.scrollTo(0, el.offsetTop - (innerWidth >= 768 ? 64 : 0))')
            if w == 390:
                card.scroll_into_view_if_needed()
            capture('width-' + str(w))
    page.set_viewport_size(dict(width=1440, height=940))
    home()
    page.locator('.filters').get_by_label('生活随笔', exact=True).click()
    expect(results.locator('li:visible')).to_have_count(3)
    expect(card).to_be_visible()
    results.locator('li:visible a').last.focus()
    page.keyboard.press('Tab')
    expect(card).to_be_focused()
    expect(card).to_have_css('outline-width', '2px')
    capture('keyboard')
    page.keyboard.press('Enter')
    expect(page.locator('article strong')).to_have_text('archive')
    expect(page.locator('#sections [aria-current]')).to_have_attribute('href', '/works')
    page.go_back(wait_until='networkidle')
    expect(card).to_be_focused()
    for selector in ('img', 'h3', '#work-action'):
        home()
        card.locator(selector).click()
        expect(page).to_have_url(url + '/works/archive/')
        expect(page.locator('article h1')).to_have_text('回声档案局')
    capture('detail')
    page.set_viewport_size(dict(width=390, height=844))
    home()
    card.locator('img').tap()
    expect(page.locator('article strong')).to_have_text('archive')
    home()
    all_works.tap()
    expect(page).to_have_url(url + '/works/')
    fallback = browser.new_page(java_script_enabled=False)
    fallback.route('**/*.png', lambda route: route.abort())
    fallback.goto(url, wait_until='networkidle')
    fallback.locator('.featured h3').click()
    expect(fallback.locator('article strong')).to_have_text('archive')
    fallback.close()
    work('archive', '回声档案局', '2023-01-01', image, 'true')
    work('recent', '随身索引', '2024-10-01', draft='true')
    build('withdrawn', [], '#archive', '查看最新记录')
    assert cases['manual']['archiveWidth'] < cases['withdrawn']['archiveWidth']
    page.locator('.archive').evaluate('el => window.scrollTo(0, el.offsetTop - 64)')
    capture('withdrawn')
    page.close()
    assert not errors, errors
    if args.regression:
        regression(browser, root, url)
    if out:
        data = dict(chrome=browser.version, cases=cases, layouts=sizes, pageErrors=errors,
                    keyboard=True, touch=True, noScriptWithoutImage=True, regression=args.regression)
        (out / 'results.json').write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    print('PASS', browser.version, len(cases), 'builds,', len(sizes), 'layouts, keyboard, touch, no script')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path)
    parser.add_argument('--regression', action='store_true')
    args = parser.parse_args()
    if args.evidence:
        args.evidence.mkdir(parents=True, exist_ok=True)
    cache = ROOT / '.cache'
    cache.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=cache) as folder:
        root = Path(folder)
        shutil.copytree(ROOT / 'src', root / 'src')
        for name in ('astro.config.mjs', 'package.json', 'tsconfig.json'):
            shutil.copyfile(ROOT / name, root / name)
        with serve(root) as server, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel='chrome', headless=True)
            try:
                run(browser, root, f'http://127.0.0.1:{server.server_port}', args)
            finally:
                browser.close()

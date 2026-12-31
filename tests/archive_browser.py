"""Verify the homepage archive using temporary Markdown. Pass --evidence DIR to save results."""
import argparse
import json
import shutil
import subprocess
from datetime import date
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from navigation_browser import ROOT, SIZES, StaticHandler
from update_index_browser import check_output


YEAR = date.today().year
# Prior December gives a deterministic cross-year boundary even on January 1.
TITLES = ['连续保存时，旧内容为什么会覆盖新内容？', '夜班结束，灯还亮着', '为什么给编辑器留了三栏',
          '雨后的站台', '从一次窗口缩放说起', '山路尽头的雪', '给命令面板加上键盘导航', '散步经过河边',
          '记录一次排版实验', '在冬天等一班车', '让阅读位置跟着文章走', '傍晚六点的广场', '更早的开发记录', '更早的随笔']


def write_post(root, slug, category, day, title, draft='false'):
    path = root / 'content' / category / (slug + '.md')
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ['---', 'slug: ' + slug, 'category: ' + category, 'title: ' + json.dumps(title, ensure_ascii=False),
              f'publishedAt: "{day}T00:00:00+08:00"']
    if draft:
        fields.append('draft: ' + draft)
    if slug == 'item-00':
        fields.append('project: RsMark')
    path.write_text('\n'.join(fields + ['---', '正文校验 **' + slug + '**']), encoding='utf-8')


def run(browser, root, url, output):
    errors, results = [], {}
    page = browser.new_page(has_touch=True, reduced_motion='reduce')
    page.on('pageerror', lambda error: errors.append(str(error)))
    group = page.get_by_role('group', name='文章分类')
    rows = page.locator('.results li:visible a')
    archive = page.locator('#archive')

    def capture(name):
        if output:
            page.screenshot(path=output / (name + '.png'))

    def build(expected):
        subprocess.run(['node', str(ROOT / 'node_modules/astro/bin/astro.mjs'), 'build', '--silent'], cwd=root, check=True)
        dist = root / 'dist'
        assert {path.parent.name for path in (dist / 'posts').glob('*/index.html')} == set(expected)
        check_output(dist, ['private-draft', 'private-future', 'private-pending'])
        assert '正文校验' not in (dist / 'index.html').read_text(encoding='utf-8')
        page.set_viewport_size({'width': 1440, 'height': 940})
        page.goto(url + '/', wait_until='networkidle')

    def record(name, indices):
        expected = [f'/posts/item-{i:02}' for i in indices]
        links = rows.evaluate_all('els => els.map(el => el.getAttribute("href"))')
        assert links == expected, (name, links)
        results[name] = links
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')

    write_post(root, 'private-draft', 'dev', '2020-01-01', 'private-draft', 'true')
    write_post(root, 'private-pending', 'life', '2020-01-01', 'private-pending', None)
    write_post(root, 'private-future', 'dev', '2099-01-01', 'private-future')
    build([])
    record('empty', [])
    expect(page.get_by_text('暂无公开文章')).to_be_visible()
    expect(group).to_have_count(0)
    capture('empty')
    write_post(root, 'item-00', 'dev', f'{YEAR}-01-01', TITLES[0])
    build(['item-00'])
    record('single', [0])
    expect(rows.locator('time')).to_have_text('01.01')
    group.get_by_label('生活随笔').click()
    record('empty-life', [])
    expect(page.get_by_text('还没有发布随笔')).to_be_visible()
    capture('empty-life')
    group.get_by_label('全部', exact=True).click()
    record('restored', [0])
    for i in range(1, 14):
        day = f'{YEAR - 1}-12-{32 - i:02}'
        write_post(root, f'item-{i:02}', 'life' if i % 2 else 'dev', day, TITLES[i])
    build([f'item-{i:02}' for i in range(14)])
    record('all', range(6))
    expect(rows.nth(1).locator('time')).to_have_text(f'{YEAR - 1}.12.31')
    expect(page.locator('.results li a')).to_have_count(12)
    expect(page.locator('.updates time')).to_have_attribute('datetime', f'{YEAR}-01-01')
    capture('desktop')
    page.get_by_role('link', name='查看最新记录').click()
    expect(archive).to_be_focused()
    page.mouse.move(0, 0)
    capture('all')
    page.keyboard.press('Tab')
    expect(group.get_by_label('全部', exact=True)).to_be_focused()
    page.keyboard.press('ArrowRight')
    expect(group.get_by_label('开发记录')).to_be_checked()
    record('dev', range(0, 12, 2))
    capture('keyboard')
    group.get_by_label('生活随笔').click()
    record('life', range(1, 12, 2))
    capture('life')
    for w, h in SIZES:
        page.set_viewport_size({'width': w, 'height': h})
        record(str(w) + 'x' + str(h), range(6) if w < 768 else range(1, 12, 2))
        if w < 768:
            expect(group).to_be_hidden()
            expect(page.get_by_role('link', name='全部作品')).to_be_visible()
        else:
            expect(group).to_be_visible()
            assert group.bounding_box()['x'] > archive.bounding_box()['x'] + 170
    page.set_viewport_size({'width': 1440, 'height': 940})
    rows.last.focus()
    before = page.evaluate('scrollY')
    page.keyboard.press('Enter')
    expect(page.locator('article h1')).to_have_text(TITLES[11])
    expect(page.locator('article strong')).to_have_text('item-11')
    expect(page.locator('#sections [aria-current]')).to_have_attribute('href', '/life')
    page.go_back(wait_until='networkidle')
    record('back', range(1, 12, 2))
    returned = dict(before=before, after=page.evaluate('scrollY'), focused=rows.last.evaluate('el => el === document.activeElement'))
    print('back', returned, flush=True)
    assert returned['before'] == returned['after'] and returned['focused'], returned
    capture('back')
    page.set_viewport_size({'width': 390, 'height': 844})
    page.goto(url + '/', wait_until='networkidle')
    capture('mobile')
    page.get_by_role('link', name='查看最新记录').tap()
    expect(archive).to_be_focused()
    capture('mobile-list')
    rows.first.tap()
    expect(page.locator('article strong')).to_have_text('item-00')
    expect(page.locator('#sections [aria-current]')).to_have_attribute('href', '/dev')
    page.close()

    page = browser.new_page(java_script_enabled=False)
    page.goto(url + '/#archive', wait_until='networkidle')
    page.get_by_label('开发记录', exact=True).click()
    rows = page.locator('.results li:visible a')
    record('no-script', range(0, 12, 2))
    for i in range(12):
        page.goto(url + f'/posts/item-{i:02}/')
        expect(page.locator('article h1')).to_have_text(TITLES[i])
        expect(page.locator('article strong')).to_have_text(f'item-{i:02}')
    page.close()
    page = browser.new_page()
    page.on('pageerror', lambda error: errors.append(str(error)))
    write_post(root, 'item-00', 'dev', f'{YEAR}-01-01', '超长标题' + 'Markdown' * 20)
    write_post(root, '春日', 'life', f'{YEAR}-01-01', '春日')
    build([f'item-{i:02}' for i in range(14)] + ['春日'])
    page.goto(url + '/#archive', wait_until='networkidle')
    for w, h in [(1440, 940), (768, 1024), (320, 568)]:
        page.set_viewport_size({'width': w, 'height': h})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert page.locator('.results strong').first.evaluate('el => el.scrollHeight <= el.clientHeight + 1')
        capture('long-' + str(w))
    page.get_by_text('春日', exact=True).click()
    expect(page.locator('article strong')).to_have_text('春日')
    page.close()
    assert not errors, errors
    if output:
        data = dict(chrome=browser.version, year=YEAR, visibleLinks=results, pageErrors=errors,
                    directReads=12, privateExcluded=True, touch=True, noScript=True, history=returned, chineseSlug=True)
        (output / 'results.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
    print('PASS', browser.version, len(SIZES), 'sizes, 12 direct reads, keyboard, touch, history, no script')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', type=Path)
    output = parser.parse_args().evidence
    if output:
        output.mkdir(parents=True, exist_ok=True)
    cache = ROOT / '.cache'
    cache.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=cache) as folder:
        root = Path(folder)
        shutil.copytree(ROOT / 'src', root / 'src')
        for name in ('astro.config.mjs', 'package.json', 'tsconfig.json'):
            shutil.copyfile(ROOT / name, root / name)
        with ThreadingHTTPServer(('127.0.0.1', 0), partial(StaticHandler, directory=str(root / 'dist'))) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(channel='chrome', headless=True)
                    run(browser, root, f'http://127.0.0.1:{server.server_port}', output)
                    browser.close()
            finally:
                server.shutdown()

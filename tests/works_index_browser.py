"""Build and check 7.1 using isolated content under .cache."""
import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from PIL import Image
from playwright.sync_api import expect, sync_playwright
from navigation_browser import ROOT, SIZES
from update_index_browser import check_output
from works_browser import serve


REFERENCE = ROOT.parent / 'docs/views/echo-v4/works.png'
HIDDEN = ['works-index-draft', 'works-index-future', 'works-index-default']
ORDER = ['archive', 'layout', 'methods', 'clip', 'portrait', 'tools', 'page']
TITLES = ['回声档案局', 'RsMark', '开发笔记索引', '专注计时', '随身记录', '图片整理', '离线阅读']


def prepare(root):
    shutil.copytree(ROOT / 'src', root / 'src')
    for name in ('package.json', 'astro.config.mjs', 'tsconfig.json'):
        shutil.copyfile(ROOT / name, root / name)


def astro(root, command):
    subprocess.run(['node', str(ROOT / 'node_modules/astro/bin/astro.mjs'), command], cwd=root,
                   env={**os.environ, 'ASTRO_TELEMETRY_DISABLED': '1'}, check=True)


def write(folder, slug, title, *, purpose='浏览与管理本地内容。', **fields):
    data = dict(slug=slug, title=title, purpose=purpose, draft=False)
    data.update(fields)
    if data['draft'] is None:
        del data['draft']
    front = '\n'.join(f'{key}: {json.dumps(value, ensure_ascii=False)}' for key, value in data.items())
    (folder / f'{slug}.md').write_text(f'---\n{front}\n---\n\n专项预览样例。\n', encoding='utf-8')


def fixture(root, empty, browser, count):
    folder = root / 'content/works'
    folder.mkdir(parents=True)
    with Image.open(REFERENCE) as reference:
        reference.crop((228, 420, 872, 778)).save(folder / 'design.png')
    cover = dict(cover='./design.png', coverAlt='RsMark 三栏编辑界面设计稿', coverKind='design')
    write(folder, HIDDEN[0], HIDDEN[0], draft=True, featured=True)
    write(folder, HIDDEN[1], HIDDEN[1], updatedAt='2099-12-01T10:00:00+08:00')
    write(folder, HIDDEN[2], HIDDEN[2], draft=None)
    if count == 1:
        write(folder, 'layout', 'RsMark', purpose='本地 Markdown 编辑器', status='in-development',
              summary='把文件、正文和大纲放在同一扇窗口里。', **cover)
    else:
        with serve(empty) as server:
            page = browser.new_page(viewport=dict(width=1280, height=720), reduced_motion='reduce')
            page.goto(f'http://127.0.0.1:{server.server_port}/', wait_until='networkidle')
            page.screenshot(path=folder / 'site.png')
            page.set_viewport_size(dict(width=390, height=844))
            page.screenshot(path=folder / 'mobile.png')
            page.close()
        write(folder, 'archive', TITLES[0], purpose='浏览开发记录、随笔和作品。',
              summary='把项目和开发过程整理成可交叉浏览的档案。', featured=True, status='available',
              updatedAt='2020-01-01T10:00:00+08:00', cover='./site.png',
              coverAlt='回声档案局实际运行的首页', coverKind='screenshot')
        write(folder, 'layout', TITLES[1], purpose='本地 Markdown 编辑器', status='in-development',
              updatedAt='2025-12-06T10:00:00+08:00', **cover)
        write(folder, 'methods', TITLES[2], summary='排版测试长说明。' * 12,
              updatedAt='2025-12-05T10:00:00+08:00')
        write(folder, 'clip', TITLES[3], status='archived', updatedAt='2025-12-04T10:00:00+08:00')
        write(folder, 'portrait', TITLES[4], cover='./mobile.png', coverAlt='竖向预览测试图',
              updatedAt='2025-12-03T10:00:00+08:00')
        write(folder, 'tools', TITLES[5], updatedAt='2025-12-02T10:00:00+08:00')
        write(folder, 'page', TITLES[6], updatedAt='2025-12-01T10:00:00+08:00')
    astro(root, 'build')
    check_output(root / 'dist', HIDDEN)


def empty_case(browser, base, out):
    page = browser.new_page(viewport=dict(width=1440, height=960), reduced_motion='reduce')
    page.goto(base + '/works/', wait_until='networkidle')
    expect(page.locator('h1')).to_have_text('作品展示')
    expect(page.locator('.works-empty p')).to_have_text('还没有公开作品。')
    expect(page.locator('.works-list, .works-pager, .works-index img')).to_have_count(0)
    page.screenshot(path=out / 'empty.png')
    page.get_by_role('link', name='返回首页', exact=True).click()
    expect(page).to_have_url(base + '/')
    page.close()
    return {'cards': 0, 'pager': False, 'returnHome': True}


def observer(page):
    errors, requests = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: requests.append(request.url))
    return errors, requests


def check_requests(errors, requests):
    assert not errors, errors
    assert not any(token in url for url in requests for token in
                   ('station-', 'viewer.', 'three.', '.bin', '/dev/records.json')), requests


def single_case(browser, base, out):
    page = browser.new_page(viewport=dict(width=1440, height=960), reduced_motion='reduce', has_touch=True)
    errors, requests = observer(page)
    first = base + '/works/'
    page.goto(first, wait_until='networkidle')
    card = page.get_by_role('link', name='RsMark', exact=True)
    expect(card).to_have_count(1)
    expect(card.locator('h2')).to_have_text('RsMark')
    expect(card.locator('figcaption')).to_have_text('界面设计稿')
    expect(card.locator('img')).to_have_attribute('alt', 'RsMark 三栏编辑界面设计稿')
    expect(card.locator('.work-meta')).to_contain_text('开发中')
    expect(page.locator('.works-pager')).to_have_count(0)
    image = card.locator('img').bounding_box()
    title = card.locator('h2').bounding_box()
    assert image['x'] + image['width'] < title['x']
    assert abs(image['width'] / image['height'] - 16 / 9) < .02
    page.screenshot(path=out / 'single-desktop.png')
    for w, h in SIZES:
        page.set_viewport_size(dict(width=w, height=h))
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (w, h)
        if w == 390:
            assert card.locator('h2').bounding_box()['y'] < card.locator('img').bounding_box()['y']
            page.screenshot(path=out / 'single-mobile.png')
    page.set_viewport_size(dict(width=1440, height=960))
    check_requests(errors, requests)
    for selector in ('img', 'h2', '.work-action'):
        page.goto(first, wait_until='networkidle')
        card.locator(selector).click()
        expect(page).to_have_url(base + '/works/layout/')
        expect(page.locator('h1')).to_have_text('RsMark')
    page.route('**/*', lambda route: route.abort() if route.request.resource_type == 'image' else route.continue_())
    page.goto(first, wait_until='networkidle')
    expect(card.locator('.work-media')).to_be_hidden()
    expect(card.locator('h2')).to_be_visible()
    page.screenshot(path=out / 'image-failure.png')
    card.locator('.work-action').click()
    expect(page).to_have_url(base + '/works/layout/')
    assert not errors, errors
    page.close()
    with Image.open(REFERENCE) as expected, Image.open(out / 'single-desktop.png') as actual:
        assert expected.size == actual.size == (1440, 960)
        compare = Image.new('RGB', (2880, 960))
        compare.paste(expected, (0, 0))
        compare.paste(actual, (1440, 0))
        compare.save(out / 'single-compare.png')
    return {'cards': 1, 'pager': False, 'designLabel': True, 'sameLink': True, 'imageFailure': True,
            'desktopMedia': image, 'desktopTitle': title, 'viewports': SIZES}


def many_case(browser, base, out):
    page = browser.new_page(viewport=dict(width=1440, height=960), reduced_motion='reduce', has_touch=True)
    errors, requests = observer(page)
    first, second = base + '/works/', base + '/works/page/2/'
    cards = page.locator('.work-card')
    pager = page.locator('.works-pager')
    urls = lambda: cards.evaluate_all('links => links.map(link => link.pathname)')
    expected = [f'/works/{slug}/' for slug in ORDER]
    page.goto(first, wait_until='networkidle')
    assert urls() == expected[:6]
    expect(cards.first.locator('figcaption')).to_have_text('产品截图')
    expect(cards.first.locator('.work-meta')).to_contain_text('推荐作品')
    expect(cards.nth(1).locator('figcaption')).to_have_text('界面设计稿')
    expect(cards.nth(2).locator('figure')).to_have_count(0)
    expect(cards.nth(4).locator('figcaption')).to_have_text('作品预览')
    expect(pager.get_by_text('上一页')).to_have_attribute('aria-disabled', 'true')
    assert cards.first.bounding_box()['x'] < cards.nth(1).bounding_box()['x']
    page.screenshot(path=out / 'many-desktop.png')
    for w, h in SIZES:
        page.set_viewport_size(dict(width=w, height=h))
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (w, h)
        columns = page.locator('.works-list').evaluate('el => getComputedStyle(el).gridTemplateColumns.split(" ").length')
        assert columns == (2 if w >= 768 else 1), (w, columns)
        if w == 390:
            page.screenshot(path=out / 'many-mobile.png')
    page.set_viewport_size(dict(width=390, height=844))
    pager.get_by_role('link', name='下一页').tap()
    expect(page).to_have_url(second)
    expect(page.locator('h1')).to_be_focused()
    expect(page.locator('#sections [aria-current="page"]')).to_have_attribute('href', '/works')
    expect(pager.get_by_text('下一页')).to_have_attribute('aria-disabled', 'true')
    assert urls() == expected[6:]
    page.screenshot(path=out / 'second.png')
    check_requests(errors, requests)
    page.reload(wait_until='networkidle')
    assert urls() == expected[6:]
    cards.first.tap()
    expect(page).to_have_url(base + expected[6])
    expect(page.locator('h1')).to_have_text(TITLES[6])
    page.go_back(wait_until='networkidle')
    expect(page).to_have_url(second)
    expect(cards.first).to_be_focused()
    pager.get_by_role('link', name='上一页').click()
    expect(page.locator('h1')).to_be_focused()
    page.keyboard.press('Tab')
    expect(cards.first).to_be_focused()
    page.keyboard.press('Tab')
    expect(cards.nth(1)).to_be_focused()
    cards.last.focus()
    before = page.evaluate('scrollY')
    page.keyboard.press('Enter')
    expect(page).to_have_url(base + expected[5])
    page.go_back(wait_until='networkidle')
    expect(cards.last).to_be_focused()
    after = page.evaluate('scrollY')
    assert before > 0 and abs(after - before) <= 1, (before, after)
    for raw, target in [('abc', first), ('0', first), ('999', second), ('2', second)]:
        page.goto(first + '?page=' + raw, wait_until='networkidle')
        expect(page).to_have_url(target)
    assert page.request.get(base + '/works/page/999/').status == 404
    assert not errors, errors
    page.close()
    nojs = browser.new_page(java_script_enabled=False)
    nojs.goto(second)
    expect(nojs.locator('.work-card h2')).to_have_text(TITLES[6])
    nojs.get_by_role('link', name='上一页').click()
    expect(nojs).to_have_url(first)
    expect(nojs.locator('.work-card')).to_have_count(6)
    nojs.get_by_role('link', name='下一页').click()
    expect(nojs).to_have_url(second)
    nojs.get_by_role('link', name=TITLES[6], exact=True).click()
    expect(nojs.locator('h1')).to_have_text(TITLES[6])
    nojs.close()
    return {'first': expected[:6], 'second': expected[6:], 'historyScroll': [before, after], 'viewports': SIZES,
            'keyboard': True, 'touchEmulation': True, 'direct': True, 'reload': True, 'query': True,
            'noScript': True, 'staticUnknownPage': 404}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', required=True, type=Path)
    parser.add_argument('--preview', action='store_true', help='Keep local isolated previews under .cache.')
    args = parser.parse_args()
    out = args.evidence.resolve()
    cache = ROOT / '.cache'
    for path in (out, cache):
        path.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='works71-', dir=cache) as folder, sync_playwright() as pw:
        root = Path(folder)
        empty, single, many = [root / name for name in ('empty', 'single', 'many')]
        for case in (empty, single, many):
            case.mkdir()
            prepare(case)
        shutil.copytree(ROOT / 'content', empty / 'content')
        astro(empty, 'check')
        astro(empty, 'build')
        browser = pw.chromium.launch(channel='chrome', headless=True)
        results = {'chrome': browser.version}
        for count, case, verify in [(0, empty, empty_case), (1, single, single_case), (7, many, many_case)]:
            if count:
                fixture(case, empty, browser, count)
            with serve(case) as server:
                results[str(count)] = verify(browser, f'http://127.0.0.1:{server.server_port}', out)
        if args.preview:
            preview = Path(mkdtemp(prefix='works71-preview-', dir=cache))
            for case in (empty, single, many):
                shutil.copytree(case / 'dist', preview / case.name)
            print('Preview:', preview, flush=True)
        browser.close()
    (out / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=True))


if __name__ == '__main__':
    main()

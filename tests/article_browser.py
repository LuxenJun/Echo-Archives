"""Build the 5.2 reading fixtures outside the site's content directory."""
import argparse
import json
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from urllib.parse import unquote

from playwright.sync_api import expect, sync_playwright
from dev_browser import fixture
from navigation_browser import ROOT
from update_index_browser import check_output
from works_browser import serve


CODE = 'async function save() {\n    await write("' + '长行保留缩进' * 22 + '");\n}'
BODY = f'''我先保存了第一版，改完最后一句，又按了一次保存。  
关掉编辑器再打开，最后那句话却不见了。

## 复现问题

让第一次保存多等一会儿，第二次保存照常完成。

<dl>
  <dt>00 ms</dt><dd>提交第一版，延迟写入</dd>
  <dt>20 ms</dt><dd>第二版写入完成</dd>
  <dt>80 ms</dt><dd>第一版最后写入，覆盖第二版</dd>
</dl>

## 写入顺序

同一份文件的写入需要排队，先提交的版本先写完。

~~~js
{CODE}
~~~

### 对照记录

| 测试组 | 第一次提交内容 | 第二次提交内容 | 首次写入耗时 | 再次写入耗时 | 最后留下的版本 | 检查结果 |
| --- | --- | --- | --- | --- | --- | --- |
| 并发 | 第一版 | 第二版 | 80 ms | 20 ms | 第一版 | 旧内容覆盖 |
| 排队 | 第一版 | 第二版 | 80 ms | 20 ms | 第二版 | 内容一致 |

## 验证结果

重新打开文件，第二版的最后一句还在。

''' + '\n\n'.join(f'第 {i} 轮，先后提交两个版本，等待队列完成，再检查磁盘内容。' for i in range(1, 13))


def samples(root):
    fixture(root)
    for index, body in [(0, BODY), (3, '## 独立笔记\n\n' + 'LongLink' * 45),
                        (4, '## 标题\n\n一\n\n## 标题\n\n二\n\n' + BODY)]:
        path = root / 'content/dev' / f'sample-{index}.md'
        front = path.read_text(encoding='utf-8').split('\n---\n')[0]
        path.write_text(front + '\n---\n' + body, encoding='utf-8')


def verify(browser, base, out):
    report = dict(chrome=browser.version, errors=[], sizes=[])
    page = browser.new_page(has_touch=True, reduced_motion='reduce', viewport=dict(width=1440, height=960))
    page.set_default_timeout(4500)
    page.on('pageerror', lambda error: report['errors'].append(str(error)))
    requests = []
    page.on('request', lambda req: requests.append(req.url))
    article = base + '/posts/sample-0/'
    page.goto(article, wait_until='networkidle')
    toc = page.locator('#article-toc')
    links = toc.locator('a')
    headings = page.locator('.prose h2')
    current = toc.locator('[aria-current="location"]')
    button = page.get_by_role('button', name='目录', exact=True)
    expect(links).to_have_count(3)
    expect(current).to_contain_text('复现问题')
    expect(page.locator('#sections [aria-current]')).to_have_attribute('href', '/dev')
    expect(page.locator('.meta a')).to_have_attribute('href', '/dev/')
    expect(page.locator('footer nav a')).to_have_count(1)
    expect(page.locator('footer nav a')).to_contain_text('较早一篇')
    assert not any(k in url for url in requests for k in ['viewer.', 'station-', 'parallax-', '.bin', 'records.json'])
    report['requests'] = [u.replace(base, '') for u in requests]
    page.screenshot(path=out / 'desktop.png')
    assert abs(page.locator('.prose').bounding_box()['width'] - 748) <= 2
    assert page.locator('aside').bounding_box()['x'] > page.locator('.prose').bounding_box()['x'] + 748
    links.nth(1).focus()
    page.keyboard.press('Enter')
    expect(headings.nth(1)).to_be_focused()
    expect(current).to_contain_text('写入顺序')
    assert unquote(page.url).endswith('#写入顺序')
    assert 64 <= headings.nth(1).bounding_box()['y'] < 110
    assert abs(page.locator('aside').bounding_box()['y'] - 92) < 1
    page.screenshot(path=out / 'chapter.png')
    page.evaluate('scrollTo(0, document.body.scrollHeight)')
    expect(current).to_contain_text('验证结果')
    assert page.locator('aside').bounding_box()['y'] + page.locator('aside').bounding_box()['height'] <= page.locator('footer').bounding_box()['y']
    page.evaluate('scrollTo(0,0)')
    expect(current).to_contain_text('复现问题')
    page.locator('.related-work a').click()
    expect(page.locator('article h1')).to_have_text('RsMark')
    page.goto(base + '/posts/sample-4/', wait_until='networkidle')
    expect(page.locator('.related-work')).to_have_count(0)
    expect(page.locator('footer nav a')).to_have_count(2)
    links.nth(1).click()
    expect(headings.nth(1)).to_be_focused()
    assert unquote(page.url).endswith('#标题-1')
    page.reload(wait_until='networkidle')
    expect(links.nth(1)).to_have_attribute('aria-current', 'location')
    page.goto(base + '/posts/sample-3/')
    expect(page.locator('aside')).to_have_count(0)
    bounds = page.locator('.prose').bounding_box()
    assert abs(bounds['x'] * 2 + bounds['width'] - 1440 - 96) <= 1
    page.goto(base + '/posts/life-only/')
    expect(page.locator('article h1')).to_have_text('life-only')
    expect(page.locator('.dev-article')).to_have_count(0)
    expect(page.locator('#sections [aria-current]')).to_have_attribute('href', '/life')
    page.goto(article, wait_until='networkidle')
    for w, h in [(1440, 960), (1024, 768), (1023, 768), (768, 1024), (767, 620), (568, 320), (320, 568), (390, 844)]:
        page.set_viewport_size(dict(width=w, height=h))
        page.evaluate('scrollTo(0,0)')
        if w < 768:
            expect(toc).to_be_hidden()
            expect(button).to_be_visible()
            assert page.locator('.related-work').bounding_box()['y'] >= page.locator('.prose').evaluate('el => el.getBoundingClientRect().bottom') - 1
        else:
            expect(toc).to_be_visible()
            if w < 1024:
                assert toc.bounding_box()['y'] < page.locator('.prose').bounding_box()['y']
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), w
        if w in [390, 768]:
            page.screenshot(path=out / ('mobile.png' if w == 390 else 'tablet.png'))
        measures = {}
        for selector in ['.prose pre', '.table-scroll']:
            box = page.locator(selector)
            box.scroll_into_view_if_needed()
            measures[selector] = box.evaluate('el => [el.clientWidth, el.scrollWidth]')
            assert measures[selector][1] > measures[selector][0], (w, measures)
            box.focus()
            expect(box).to_be_focused()
            box.evaluate('el => el.scrollTo({left:0, behavior:"instant"})')
            page.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
            page.keyboard.press('ArrowRight')
            page.wait_for_function('sel => document.querySelector(sel).scrollLeft > 0', arg=selector)
            page.wait_for_function('sel => document.querySelector(sel).scrollLeft >= 35', arg=selector)
            box.evaluate('el => el.scrollLeft = 0')
            assert page.evaluate('scrollX === 0')
        report['sizes'].append([w, h, measures])
    report['escape'] = []
    for w, h in [(320, 568), (767, 620), (390, 844)]:
        page.set_viewport_size(dict(width=w, height=h))
        page.evaluate('scrollTo(0,0)')
        for mode in ('Enter', 'Tab', 'tap'):
            if mode == 'tap':
                button.tap()
            else:
                button.focus()
                page.keyboard.press('Enter')
            expect(toc).to_be_visible()
            expect(button).to_have_attribute('aria-expanded', 'true')
            if mode == 'Tab':
                page.keyboard.press('Tab')
                expect(links.first).to_be_focused()
            else:
                expect(button).to_be_focused()
            if w == 390 and mode == 'Enter':
                page.screenshot(path=out / 'expanded.png')
            page.keyboard.press('Escape')
            expect(toc).to_be_hidden()
            expect(button).to_have_attribute('aria-expanded', 'false')
            expect(button).to_be_focused()
            report['escape'].append(dict(width=w, mode=mode, closed=True, focus='button'))
            if w == 390 and mode == 'Enter':
                page.screenshot(path=out / 'escape.png')

    button.tap()
    menu = page.locator('#site-nav button')
    menu.tap()
    expect(menu).to_have_attribute('aria-expanded', 'true')
    page.keyboard.press('Escape')
    expect(menu).to_have_attribute('aria-expanded', 'false')
    expect(menu).to_be_focused()
    expect(toc).to_be_visible()
    page.set_viewport_size(dict(width=768, height=844))
    expect(button).to_be_hidden()
    links.first.focus()
    page.keyboard.press('Escape')
    expect(toc).to_be_visible()
    expect(links.first).to_be_focused()
    page.set_viewport_size(dict(width=390, height=844))
    expect(toc).to_be_hidden()
    expect(button).to_have_attribute('aria-expanded', 'false')
    page.locator('.prose pre').focus()
    page.keyboard.press('Escape')
    expect(page.locator('.prose pre')).to_be_focused()
    report.update(menuIsolation=True, resize768=True, closedFocus=True)
    button.tap()
    links.nth(1).tap()
    expect(toc).to_be_hidden()
    expect(headings.nth(1)).to_be_focused()
    assert 0 <= headings.nth(1).bounding_box()['y'] <= 30
    copy = page.get_by_role('button', name='复制代码')
    status = page.locator('.code-block [role=status]')
    page.evaluate('''() => Object.defineProperty(navigator, 'clipboard', {configurable:true,
        value:{writeText:async text => {window.copied = text}}})''')
    copy.tap()
    expect(status).to_have_text('已复制')
    assert page.evaluate('window.copied') == CODE
    page.screenshot(path=out / 'copied.png')
    page.evaluate('() => { navigator.clipboard.writeText = async () => {throw new Error("denied")} }')
    copy.tap()
    expect(status).to_contain_text('手动复制')
    assert page.evaluate('getSelection().toString()') == CODE
    page.screenshot(path=out / 'denied.png')
    second = base + '/dev/?project=rsmark&page=2'
    page.goto(second, wait_until='networkidle')
    page.locator('.records h2 a').click()
    expect(page.locator('footer > a')).to_have_attribute('href', '/dev/?project=rsmark&page=2')
    page.locator('footer > a').click()
    expect(page).to_have_url(second)
    expect(page.locator('.records h2')).to_have_count(1)
    page.close()
    plain = browser.new_page(java_script_enabled=False, viewport=dict(width=320, height=568))
    plain.goto(article)
    expect(plain.locator('#article-toc')).to_be_visible()
    plain.locator('#article-toc a').last.click()
    assert unquote(plain.url).endswith('#验证结果')
    assert plain.evaluate('document.documentElement.scrollWidth <= innerWidth')
    plain.close()
    assert not report['errors'], report
    report.update(anchor=True, duplicate=True, sticky=True, scrollHighlight=True, keyboard=True,
                  touch=True, clipboardStub=True, manualSelection=True, noScript=True,
                  work=True, independent=True, life=True, returnToPage=True)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence', type=Path, required=True)
    out = parser.parse_args().evidence.resolve()
    out.mkdir(parents=True, exist_ok=True)
    cache = ROOT / '.cache'
    cache.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=cache) as folder:
        root = Path(folder)
        shutil.copytree(ROOT / 'src', root / 'src')
        for name in ('astro.config.mjs', 'package.json', 'tsconfig.json'):
            shutil.copyfile(ROOT / name, root / name)
        samples(root)
        subprocess.run(['node', str(ROOT / 'node_modules/astro/bin/astro.mjs'), 'build', '--silent'], cwd=root, check=True)
        check_output(root / 'dist', ['hidden-work', 'hidden-draft', 'hidden-future'])
        with sync_playwright() as pw, serve(root) as server:
            browser = pw.chromium.launch(channel='chrome', headless=True)
            try:
                report = verify(browser, f'http://127.0.0.1:{server.server_port}', out)
            finally:
                browser.close()
        preview = Path(mkdtemp(prefix='article52-', dir=cache)) / 'preview'
        shutil.copytree(root / 'dist', preview)
        print('Preview:', preview)
        (out / 'results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(report)


if __name__ == '__main__':
    main()

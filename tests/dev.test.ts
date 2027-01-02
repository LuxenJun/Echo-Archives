import { expect, it } from 'vitest';
import { devPage, listUrl } from '../src/lib/content/dev';
import { devIndex, excerpt } from '../src/lib/content/devIndex';
import { latestPublished } from '../src/lib/content/latest';

const now = Date.parse('2026-01-02T00:00:00Z');
function post(i: number, projectId?: string, project?: string) {
  const slug = String(i).padStart(2, '0');
  return { body: '原稿', data: { slug, title: slug, category: 'dev' as const, draft: false,
    publishedAt: '2026-01-01T08:00:00+08:00', project, projectId } };
}

it.each([0, 1, 10, 11, 21])('同一项目 %i 篇不重复，按时间与短名称排序后筛选再翻页', count => {
  const records = Array.from({ length: count }, (_, i) => post(i * 2, 'rsmark', 'RsMark'));
  const rows = devIndex([...records.reverse(), post(1), post(3, 'other')], [], now);
  const all = [];
  for (let i = 1; i <= Math.max(1, Math.ceil(count / 10)); i++) {
    const { total, items } = devPage(rows, new URL(listUrl('rsmark', i), 'https://example.org').searchParams);
    expect(total).toBe(Math.max(1, Math.ceil(count / 10)));
    expect(items.length).toBeLessThanOrEqual(10);
    all.push(...items.map(item => item.slug));
  }
  expect(all).toEqual(records.reverse().map(p => p.data.slug));
  expect(devPage(rows, new URLSearchParams('notes=1')).items.map(x => x.slug)).toEqual(['01']);
});

it('非法页码回到首页，越界页码回到末页', () => {
  const rows = devIndex(Array.from({ length: 11 }, (_, i) => post(i)), [], now);
  for (const raw of ['0', '-1', '1.5', '2abc', '2e1']) expect(devPage(rows, new URLSearchParams('page=' + raw)).page).toBe(1);
  expect(devPage(rows, new URLSearchParams('page=99')).page).toBe(2);
});

it('旧名称兼容，首页优先展示名称，只有标识时可读，独立笔记与作品不冲突', () => {
  const old = post(3, undefined, 'RsMark');
  const current = post(1, 'rsmark', '编辑器');
  expect(latestPublished([current], now)?.project).toBe('编辑器');
  expect(latestPublished([post(2, 'rsmark')], now)?.project).toBe('rsmark');
  expect(devIndex([old, current], [], now).map(r => [r.projectId, r.label, r.work])).toEqual(Array(2).fill(['rsmark', '编辑器', undefined]));
  expect(listUrl('notes')).not.toBe(listUrl(''));
});

it('摘要取首个文字段落，排除代码、图片地址、链接目标和后文', () => {
  expect(excerpt('<pre><code>x</code></pre><p><img src="/abc"/></p><p>测试 <a href="x">A</a> &amp; B<code>secret</code></p><p>后文</p>')).toBe('测试 A & B');
  expect(excerpt('<p><code>only</code></p>')).toBe('');
});

it('公开索引排除草稿、未来文章和随笔，正文不进入索引', () => {
  const secret = post(1);
  secret.data.draft = true;
  const future = post(2);
  future.data.publishedAt = '2099-01-01T00:00:00Z';
  const life = { body: '随笔', data: { ...post(3).data, category: 'life' as const } };
  const rows = devIndex([secret, future, life, post(4)], [], now);
  expect(rows.map(r => r.slug)).toEqual(['04']);
  expect(rows[0]).not.toHaveProperty('body');
});

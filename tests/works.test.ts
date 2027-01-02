import { expect, it } from 'vitest';
import type { CollectionEntry } from 'astro:content';
import { featuredWork, publicWorks, worksPageRows, worksPages, worksPageUrl, worksQueryPage } from '../src/lib/content/works';

type Work = CollectionEntry<'works'>;
const now = Date.parse('2026-12-31T12:00:00Z');
function work(slug: string, updatedAt?: string, featured = false, draft = false): Work {
  return { id: slug, collection: 'works', filePath: 'works/' + slug + '.md', body: '正文',
    data: { slug, title: slug, purpose: '用途 ' + slug, summary: '概述 ' + slug, updatedAt, featured, draft } };
}

it('显式推荐优先，其他作品按更新时间排序，无日期时按短名称稳定排序', () => {
  const entries = [work('older', '2026-01-01T00:00:00Z'), work('featured', '2025-01-01T00:00:00Z', true),
    work('newer', '2026-12-01T00:00:00Z'), work('beta'), work('alpha')];
  expect(publicWorks(entries, now).map(item => item.data.slug)).toEqual(['featured', 'newer', 'older', 'alpha', 'beta']);
  expect(featuredWork(entries, now)?.data.slug).toBe('featured');
});

it('无显式推荐时选择最近更新作品，并排除草稿和未来作品', () => {
  const entries = [work('old', '2026-01-01T00:00:00Z'), work('new', '2026-12-30T12:00:00Z'),
    work('draft', '2026-12-31T12:00:00Z', true, true), work('future', '2027-01-01T00:00:00Z')];
  expect(featuredWork(entries, now)?.data.slug).toBe('new');
  expect(publicWorks(entries, now).map(item => item.data.slug)).toEqual(['new', 'old']);
  expect(featuredWork([], now)).toBeUndefined();
});

it('相同时刻按标识排列，零时间戳仍优先于未填写日期的作品', () => {
  const entries = [work('a'), work('c', '1970-01-01T00:00:00Z'), work('b', '1970-01-01T08:00:00+08:00')];
  expect(publicWorks(entries, now).map(item => item.data.slug)).toEqual(['b', 'c', 'a']);
});

it('重复短名称、路径、日期、详情正文与推荐条目均会报告错误', () => {
  expect(() => publicWorks([work('same'), work('same')], now)).toThrow(/same.md/);
  expect(() => publicWorks([work('bad/path')], now)).toThrow(/短名称/);
  expect(() => publicWorks([work('bad-date', 'tomorrow')], now)).toThrow(/更新时间无效/);
  expect(() => publicWorks([{ ...work('empty'), body: '' }], now)).toThrow(/缺少详情正文/);
  expect(() => publicWorks([work('one', undefined, true), work('two', undefined, true)], now)).toThrow(/推荐作品重复/);
});

it('零件保留索引页，单件和六件不分页，七件仅有一个末页条目', () => {
  const rows = ['推荐作品', 'A', 'B', 'C', 'D', 'E', 'F'];
  expect([0, 1, 6, 7, 12, 13].map(worksPages)).toEqual([1, 1, 1, 2, 2, 3]);
  expect(worksPageRows([], 1)).toEqual([]);
  expect(worksPageRows(rows.slice(0, 1), 1)).toEqual(['推荐作品']);
  expect(worksPageRows(rows, 1)).toEqual(rows.slice(0, 6));
  expect(worksPageRows(rows, 2)).toEqual(['F']);
  expect(rows).toHaveLength(7);
});

it('分享页码规范化为静态路径，非法取首页，越界取末页', () => {
  expect(['abc', '0', '-1', '1.5', '', '1', '02', '999'].map(raw => worksQueryPage(raw, 2)))
    .toEqual([1, 1, 1, 1, 1, 1, 2, 2]);
  expect(worksPageUrl(1)).toBe('/works/');
  expect(worksPageUrl(2)).toBe('/works/page/2/');
});

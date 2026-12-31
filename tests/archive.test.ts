import { expect, it } from 'vitest';
import { archiveRows } from '../src/lib/content/archive';
import { publishedPosts } from '../src/lib/content/latest';

const now = Date.parse('2026-12-31T12:00:00Z');
function entry(slug: string, category: 'dev' | 'life', publishedAt: string, draft = false) {
  return { body: '正文', data: { slug, title: slug, category, publishedAt, draft } };
}

it('两类分别取六篇，混排仍只展示最新六篇，不重复输出链接', () => {
  const posts = ['dev', 'life'].flatMap(category => Array.from({ length: 7 }, (_, i) =>
    entry(category + i, category === 'dev' ? 'dev' : 'life', '2026-12-2' + i + 'T00:00:00Z')));
  const rows = archiveRows(publishedPosts(posts, now), 2026);
  expect(rows.filter(row => row.mixed).map(row => row.slug)).toEqual(['dev6', 'life6', 'dev5', 'life5', 'dev4', 'life4']);
  expect(rows.filter(row => row.category === 'dev').map(row => row.slug)).toEqual(['dev6', 'dev5', 'dev4', 'dev3', 'dev2', 'dev1']);
  expect(new Set(rows.map(row => row.slug)).size).toBe(12);
});

it('混排前六篇只有开发记录时仍保留随笔，草稿和未到期文章不占名额', () => {
  const posts = Array.from({ length: 7 }, (_, i) => entry('dev' + i, 'dev', '2026-05-01T12:00:00Z'));
  posts.push(entry('life', 'life', '2025-10-01T12:00:00Z'), entry('draft', 'life', '2026-12-30T00:00:00Z', true),
    entry('future', 'dev', '2027-01-01T00:00:00Z'));
  const rows = archiveRows(publishedPosts(posts, now), 2026);
  expect(rows.map(row => row.slug)).toEqual(['dev0', 'dev1', 'dev2', 'dev3', 'dev4', 'dev5', 'life']);
  expect(rows.at(-1)).toMatchObject({ display: '2025.10.01', mixed: false });
});

it('跨年保留作者日历日，按时间点排序，正文不进入行数据', () => {
  const rows = archiveRows(publishedPosts([
    entry('early', 'dev', '2026-01-01T01:00:00+08:00'),
    entry('late', 'life', '2025-12-31T18:00:00Z'),
  ], now), 2026);
  expect(rows.map(row => row.display)).toEqual(['2025.12.31', '01.01']);
  expect(rows[0]).not.toHaveProperty('body');
});

it('无文章、单篇文章和无效短名称', () => {
  expect(archiveRows([], 2026)).toEqual([]);
  const post = entry('春日', 'life', '2026-03-09T12:00:00Z');
  expect(archiveRows(publishedPosts([post], now), 2026)).toEqual([
    { slug: '春日', title: '春日', category: 'life', date: '2026-03-09', display: '03.09', mixed: true },
  ]);
  expect(() => publishedPosts([entry('bad/path', 'life', post.data.publishedAt)], now)).toThrow(/短名称/);
});

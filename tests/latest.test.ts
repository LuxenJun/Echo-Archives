import { expect, it } from 'vitest';
import { latestPublished } from '../src/lib/content/latest';

const now = Date.parse('2026-12-31T12:00:00Z');
const dev = {
  filePath: 'dev/one.md', body: '正文',
  data: { slug: 'one', title: '文章', category: 'dev', draft: false,
    publishedAt: '2026-12-28T01:00:00+08:00', project: 'RsMark' },
} as const;
const life = {
  filePath: 'life/two.md', body: '随笔',
  data: { slug: 'two', title: '随笔', category: 'life', draft: false,
    publishedAt: '2026-12-28T02:00:00+08:00' },
} as const;

it('空集合、草稿与未来文章均不生成索引', () => {
  expect(latestPublished([], now)).toBeUndefined();
  expect(latestPublished([
    { ...dev, data: { ...dev.data, draft: true } },
    { ...life, data: { ...life.data, publishedAt: '2026-12-31T12:00:01Z' } },
  ], now)).toBeUndefined();
});

it('同日按首次发布时间选最新文章，随笔不沿用旧作品', () => {
  expect(latestPublished([life, dev], now)).toEqual({ date: '2026-12-28', category: 'life' });
});

it('时间按时区比较，显示保留作者的日历日期', () => {
  const older = { ...life, data: { ...life.data, publishedAt: '2026-12-27T16:59:59Z' } };
  expect(latestPublished([older, dev], now)).toEqual({ date: '2026-12-28', category: 'dev', project: 'RsMark' });
  const newer = { ...life, data: { ...life.data, publishedAt: '2026-12-27T17:00:01Z' } };
  expect(latestPublished([newer, dev], now)).toEqual({ date: '2026-12-27', category: 'life' });
});

it('同一时刻按短名称升序决定，文件顺序不影响结果', () => {
  const same = { ...life, data: { ...life.data, publishedAt: '2026-12-27T17:00:00Z' } };
  for (const posts of [[same, dev], [dev, same]]) {
    expect(latestPublished(posts, now)?.project).toBe('RsMark');
  }
});

it('重复短名称、无效日期和空正文指出具体文件', () => {
  expect(() => latestPublished([dev, { ...life, data: dev.data }], now)).toThrow(/one.md.*two.md/);
  expect(() => latestPublished([{ ...life, data: { ...life.data, publishedAt: 'abc' } }], now)).toThrow(/two.md/);
  expect(() => latestPublished([{ ...dev, body: ' ' }], now)).toThrow(/one.md/);
});

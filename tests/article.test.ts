import { expect, it } from 'vitest';
import { articleLinks, sections } from '../src/lib/content/article';
import { devIndex } from '../src/lib/content/devIndex';

it('目录沿用渲染器为重复标题分配的锚点，忽略三级标题和空锚点', () => {
  const h = { depth: 2, text: '验证', slug: '验证' };
  const repeated = { ...h, slug: '验证-1' };
  expect(sections([])).toEqual([]);
  expect(sections([h, { ...h, depth: 3 }, { ...h, slug: '' }])).toEqual([]);
  expect(sections([h, { ...h, depth: 3 }, repeated])).toEqual([h, repeated]);
});

it('相邻文章遵循开发索引的时间与同刻短名称顺序，跨项目且排除随笔和草稿', () => {
  function post(slug: string, hour: string, category: 'life' | 'dev' = 'dev') {
    return { body: '正文', data: { slug, title: slug, projectId: slug, category,
      draft: slug === 'draft', publishedAt: '2026-12-01T' + hour + ':00:00Z' } };
  }
  const rows = devIndex([post('b', '09'), post('draft', '10'), post('c', '11'),
    post('life', '10', 'life'), post('a', '09')], [], Date.parse('2026-12-02'));
  const links = articleLinks(rows);
  expect([...links.keys()]).toEqual(['c', 'a', 'b']);
  expect(links.get('a')).toEqual({ current: rows[1], newer: rows[0], older: rows[2] });
  expect(links.get('c')?.newer).toBeUndefined();
  expect(links.get('b')?.older).toBeUndefined();
  expect(articleLinks([rows[0]]).get('c')).toEqual({ current: rows[0] });
  expect(articleLinks([]).size).toBe(0);
});

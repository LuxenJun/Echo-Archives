import { expect, it } from 'vitest';
import { lifeEntries, lifeNeighbors, lifePageRows, lifePages, lifePageUrl } from '../src/lib/content/life';
import { currentSection } from '../src/config/navigation';

it.each([0, 1, 8, 9, 16, 17])('共 %i 篇，首篇计入第一页，翻页不丢不重', total => {
  const ids = Array.from({length: total}, (_, i) => i + 1);
  const pages = lifePages(total);
  expect(pages).toBe(total > 16 ? 3 : total > 8 ? 2 : 1);
  const seen: number[] = [];
  for (let i = 1; i <= pages; i++) {
    const { featured, rows } = lifePageRows(ids, i);
    expect(featured).toBe(i === 1 && total ? 1 : undefined);
    if (featured) seen.push(featured);
    expect(rows.length).toBeLessThanOrEqual(featured ? 7 : 8);
    seen.push(...rows);
    expect(currentSection(lifePageUrl(i))).toBe('life');
  }
  expect(seen).toEqual(ids);
});

it('跨时区同一时刻按短名称排序，隐藏条目和开发文章不参与相邻导航', () => {
  function entry(slug: string, publishedAt = '2026-12-10T04:00:00Z', draft = false) {
    return { body: '正文', data: { slug, title: slug, category: 'life' as const, publishedAt, draft } };
  }
  const posts = [entry('b'), entry('a','2026-12-10T12:00:00+08:00'), entry('draft', undefined, true),
    entry('future','2030-01-01T00:00:00Z'), entry('c','2026-12-10T03:59:59Z'),
    { body: '开发', data: { ...entry('dev').data, category: 'dev' as const } }];
  const rows = lifeEntries(posts, Date.parse('2027-01-01T00:00:00Z'));
  expect(rows.map(p => p.data.slug)).toEqual(['a','b','c']);
  const links = lifeNeighbors(rows);
  expect(links.get('a')?.newer).toBeUndefined();
  expect(links.get('b')?.newer?.slug).toBe('a');
  expect(links.get('b')?.older?.slug).toBe('c');
  expect(links.get('c')?.older).toBeUndefined();
  expect(lifeNeighbors(rows.slice(0, 1)).get('a')).toEqual({ newer: undefined, older: undefined });
});

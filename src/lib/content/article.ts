import type { DevRow } from './dev';

export interface ArticleLinks {
  current: DevRow;
  newer?: DevRow;
  older?: DevRow;
}

// 沿用开发索引的发布时间与短名称顺序，不按展示日期重新排序。
export function articleLinks(rows: DevRow[]) {
  return new Map<string, ArticleLinks>(rows.map((current, i) => [current.slug, {
    current, newer: rows[i - 1], older: rows[i + 1],
  }]));
}

export type Heading = { depth: number; slug: string; text: string };

export function sections(headings: Heading[]) {
  const items = headings.filter(h => h.depth === 2 && h.slug);
  return items.length >= 2 ? items : [];
}

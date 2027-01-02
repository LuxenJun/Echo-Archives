export interface DevRow {
  slug: string;
  title: string;
  date: string;
  summary: string;
  projectId: string;
  label: string;
  work?: string;
}

export const pageSize = 10;

// null 表示全部，空串表示独立笔记。
export function listUrl(projectId: string | null, page = 1) {
  const query = new URLSearchParams();
  if (projectId === '') query.set('notes', '1');
  else if (projectId) query.set('project', projectId);
  if (page > 1) query.set('page', String(page));
  return '/dev/' + (query.size ? '?' + query : '');
}

export function devPage(rows: DevRow[], query: URLSearchParams) {
  const projectId = query.get('project') || (query.get('notes') === '1' ? '' : null);
  const matches = projectId === null ? rows : rows.filter(row => row.projectId === projectId);
  const total = Math.max(1, Math.ceil(matches.length / pageSize));
  const raw = query.get('page') ?? '';
  const page = /^[1-9][0-9]*$/.test(raw) ? Math.min(Number(raw), total) : 1;
  return { projectId, page, total, items: matches.slice((page - 1) * pageSize, page * pageSize) };
}

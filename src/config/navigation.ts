export const navigation = [
  { id: 'home', href: '/', label: '首页' },
  { id: 'dev', href: '/dev', label: '开发记录' },
  { id: 'life', href: '/life', label: '生活随笔' },
  { id: 'works', href: '/works', label: '作品展示' },
  { id: 'about', href: '/about', label: '关于我' },
] as const;

export type Section = (typeof navigation)[number]['id'];

// 文章地址不含栏目名，详情页由构建时的文章分类指定归属。
export function currentSection(pathname: string, category?: 'dev' | 'life'): Section | undefined {
  const path = pathname.replace(/\/+$/, '') || '/';
  if (path.startsWith('/posts/')) return category;
  if (/^\/life\/page\/[1-9]\d*$/.test(path)) return 'life';
  if (path.startsWith('/works/')) return 'works';
  return navigation.find(({ href }) => href === path)?.id;
}

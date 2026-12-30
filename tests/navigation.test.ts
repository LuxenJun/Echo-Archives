import { expect, it } from 'vitest';
import { currentSection, navigation } from '../src/config/navigation';

it('五个入口各自唯一，末尾斜线不影响选中状态', () => {
  expect(new Set(navigation.map(item => item.href)).size).toBe(5);
  for (const { id, href } of navigation) {
    expect(currentSection(href)).toBe(id);
    expect(currentSection(href + '/')).toBe(id);
  }
});

it('详情归属取自作品路径或文章分类', () => {
  expect(currentSection('/works/demo')).toBe('works');
  expect(currentSection('/posts/demo', 'dev')).toBe('dev');
  expect(currentSection('/posts/demo', 'life')).toBe('life');
});

it('缺少分类或路径不匹配时不误选首页或相似栏目', () => {
  expect(currentSection('/posts/demo')).toBeUndefined();
  expect(currentSection('/workshop')).toBeUndefined();
  expect(currentSection('/developer')).toBeUndefined();
});

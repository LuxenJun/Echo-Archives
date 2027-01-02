export function setupLifeArticle(root: HTMLElement) {
  if (document.referrer) {
    const from = new URL(document.referrer);
    if (from.origin === location.origin && /^\/life\/page\/[1-9]\d*\/?$/.test(from.pathname)) {
      for (const link of root.querySelectorAll<HTMLAnchorElement>('a[data-list]')) link.href = from.pathname;
    }
  }
  const dialog = root.querySelector('dialog')!;
  const preview = dialog.querySelector('img')!;
  const caption = dialog.querySelector('p')!;
  let opener: HTMLButtonElement | undefined;
  let position = 0;
  dialog.querySelector('button')!.addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', event => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    preview.removeAttribute('src');
    opener?.focus({ preventScroll: true });
    window.scrollTo(0, position);
    opener = undefined;
  });

  for (const image of root.querySelectorAll<HTMLImageElement>('article img')) {
    const paragraph = image.closest('p');
    let figure = image.closest('figure');
    if (!figure && image.title && paragraph && paragraph.childElementCount === 1 && !paragraph.textContent?.trim() && image.parentElement === paragraph) {
      figure = document.createElement('figure');
      const label = document.createElement('figcaption');
      label.textContent = image.title;
      paragraph.replaceWith(figure);
      figure.append(image, label);
    }
    const label = figure?.querySelector('figcaption')?.textContent || image.title;
    let trigger: HTMLButtonElement | undefined;
    function failed() {
      const text = document.createElement('span');
      text.className = 'photo-error';
      text.textContent = '图片暂时无法显示　' + image.alt;
      (trigger ?? image).replaceWith(text);
    }
    function ready() {
      if (trigger || image.closest('a, button, picture') || !dialog.showModal) return;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'photo-open';
      button.setAttribute('aria-label', '放大图片　' + (image.alt || label || '随笔照片'));
      button.setAttribute('aria-haspopup', 'dialog');
      image.before(button);
      button.append(image);
      trigger = button;
      button.addEventListener('click', () => {
        if (dialog.open) return;
        position = window.scrollY;
        opener = button;
        preview.src = image.currentSrc || image.src;
        preview.alt = image.alt;
        caption.textContent = label;
        dialog.showModal();
      });
    }
    image.addEventListener('error', failed, { once: true });
    if (image.complete) image.naturalWidth ? ready() : failed();
    else image.addEventListener('load', ready, { once: true });
  }
}

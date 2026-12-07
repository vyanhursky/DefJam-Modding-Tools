/* Navigation only: existing gallery data, artwork and browser notes stay owned by the gallery. */
(() => {
  const hub = document.querySelector('#caf-batch-link');
  if (!hub) return;
  const direct = document.createElement('a');
  direct.id = 'caf-revision-link';
  direct.textContent = 'Inspect displayed revision in CAF ↗';
  direct.target = 'caf-inspector';
  direct.rel = 'noopener';
  direct.hidden = true;
  hub.after(direct);
  const update = () => {
    const detail = document.querySelector('#detail');
    const asset = document.querySelector('#resource')?.textContent.match(/\b[a-f0-9]{64}\b/)?.[0];
    const revision = document.querySelector('#revision')?.textContent.match(/\br-[a-f0-9]{16}\b/)?.[0];
    direct.hidden = !detail || detail.hidden || !asset || !revision;
    if (direct.hidden) { direct.removeAttribute('href'); return; }
    const url = new URL('/caf-viewer', hub.href);
    url.searchParams.set('asset', asset);
    url.searchParams.set('revision', revision);
    direct.href = url.href;
  };
  for (const selector of ['#detail', '#resource', '#revision']) {
    const node = document.querySelector(selector);
    if (node) new MutationObserver(update).observe(node, selector === '#detail'
      ? {attributes:true, attributeFilter:['hidden']} : {childList:true, subtree:true, characterData:true});
  }
  update();
})();

/* Interaction additions for General; navigation itself stays in ISS_MEETING. */
(() => {
  const root = document.documentElement;
  const deck = window.ISS_MEETING;
  const scenes = [...document.querySelectorAll('.scene')];
  const focus = document.getElementById('focus-mode');
  const number = document.getElementById('page-number');
  const frameSources = new WeakMap();
  let active = deck.current;

  function syncStage() {
    root.style.setProperty('--general-top', `${document.querySelector('.topbar').offsetHeight}px`);
    root.style.setProperty('--general-bottom', `${document.querySelector('.bottom-bar').offsetHeight}px`);
  }
  new ResizeObserver(() => { syncStage(); requestAnimationFrame(() => deck.realign()); }).observe(document.querySelector('.topbar'));
  new ResizeObserver(() => { syncStage(); requestAnimationFrame(() => deck.realign()); }).observe(document.querySelector('.bottom-bar'));
  syncStage();
  let layoutFrame;
  new ResizeObserver(() => {
    cancelAnimationFrame(layoutFrame);
    layoutFrame = requestAnimationFrame(() => { deck.realign(); fitMedia(); });
  }).observe(document.getElementById('story'));

  function focusMode(value) {
    const current = deck.current;
    root.dataset.focus = String(value);
    focus.setAttribute('aria-expanded', String(!value));
    // Layout changes must not turn the current page into an adjacent page.
    syncStage();
    deck.goTo(current);
  }
  focus.onclick = () => focusMode(root.dataset.focus !== 'true');
  document.querySelectorAll('.chapter-button').forEach(button => button.addEventListener('click', () => {
    if (innerWidth <= 700) focusMode(true);
  }));
  document.getElementById('cases-home').onclick = () => deck.goTo(deck.pages.findIndex(p => p.id === 'r5_case_overview'));
  number.max = deck.pages.length;
  function jump() {
    const target = Number(number.value);
    if (Number.isInteger(target) && target >= 1 && target <= deck.pages.length) {
      deck.goTo(target - 1);
      number.blur();
    } else {
      number.value = deck.current + 1;
    }
  }
  number.addEventListener('change', jump);
  number.addEventListener('keydown', event => {
    if (event.key === 'Enter') { event.preventDefault(); jump(); }
  });
  document.querySelectorAll('a[data-general-route]').forEach(link => link.addEventListener('click', event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || event.button !== 0) return;
    const target = deck.pages.findIndex(page => page.id === link.hash.slice(1));
    if (target >= 0) { event.preventDefault(); deck.goTo(target); }
  }));
  window.addEventListener('hashchange', () => {
    const target = deck.pages.findIndex(page => '#' + page.id === location.hash);
    if (target >= 0) deck.goTo(target);
  });

  // Removing an iframe's document stops embedded narration even across origins.
  // Keep its original URL in memory and restore it only when the user returns.
  function fitMedia() {
    if (innerWidth <= 700) return;
    const scene = scenes[deck.current];
    const media = scene.querySelector('video:not([hidden]), .player-frame');
    if (!media) return;
    const available = innerHeight - document.querySelector('.bottom-bar').offsetHeight - media.getBoundingClientRect().top - 24;
    scene.style.setProperty('--general-media-height', `${Math.max(240, available)}px`);
  }
  new MutationObserver(() => {
    const current = deck.current;
    requestAnimationFrame(() => { if (deck.current === current) deck.goTo(current); fitMedia(); });
  }).observe(root, {attributes: true, attributeFilter: ['data-lang', 'data-theme']});
  window.addEventListener('resize', () => requestAnimationFrame(() => { deck.goTo(deck.current); fitMedia(); }));
  function stopOffstage() {
    scenes.forEach((scene, index) => {
      const onstage = index === deck.current && !scene.hidden;
      if (!onstage) scene.querySelectorAll('video,audio').forEach(player => player.pause());
      scene.querySelectorAll('iframe').forEach(frame => {
        if (!onstage && frame.getAttribute('src') && frame.getAttribute('src') !== 'about:blank') {
          frameSources.set(frame, frame.getAttribute('src'));
          frame.src = 'about:blank';
        } else if (onstage && frameSources.has(frame)) {
          frame.src = frameSources.get(frame);
          frameSources.delete(frame);
        }
      });
    });
  }
  document.addEventListener('general:page', () => {
    if (document.activeElement !== number) number.value = deck.current + 1;
    if (active !== deck.current) { active = deck.current; stopOffstage(); requestAnimationFrame(fitMedia); }
  });
  document.addEventListener('play', event => {
    if (event.target.closest('.scene') !== scenes[deck.current]) event.target.pause();
  }, true);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) document.querySelectorAll('video,audio').forEach(player => player.pause());
  });
  new MutationObserver(() => { stopOffstage(); requestAnimationFrame(fitMedia); }).observe(document.getElementById('story'), { childList: true, subtree: true });
  stopOffstage();
  requestAnimationFrame(fitMedia);
})();

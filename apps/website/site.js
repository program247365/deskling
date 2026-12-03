// Page chrome: the Deskling menu, copy buttons, the clock.
(() => {
  const root = document.documentElement;

  // The menubar item is the app's real menu, and it works on the page's Clawd.
  const button = document.getElementById('clawd-menu-button');
  const panel = document.getElementById('clawd-menu');
  const toggle = document.getElementById('toggle-clawd');
  const sizeButtons = [...panel.querySelectorAll('[data-size]')];

  function setOpen(open) {
    panel.hidden = !open;
    button.setAttribute('aria-expanded', String(open));
  }
  button.addEventListener('click', () => setOpen(panel.hidden));
  document.addEventListener('click', event => {
    if (!panel.hidden && !event.target.closest('.menu')) setOpen(false);
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !panel.hidden) { setOpen(false); button.focus(); }
  });
  panel.querySelector('a').addEventListener('click', () => setOpen(false));

  // The menu names whoever is on the page.
  let characterName = 'Clawd';
  const shown = () => (window.Clawd?.isShown ? window.Clawd.isShown() : !root.hasAttribute('data-hidden'));
  const labelToggle = () => {
    toggle.textContent = `${shown() ? 'Hide' : 'Show'} ${characterName}`;
  };
  toggle.addEventListener('click', () => {
    if (window.Clawd?.toggleVisible) window.Clawd.toggleVisible(); else root.toggleAttribute('data-hidden');
    labelToggle();
    setOpen(false);
  });

  for (const sizeButton of sizeButtons) {
    sizeButton.addEventListener('click', () => {
      root.dataset.size = sizeButton.dataset.size;
      for (const other of sizeButtons) other.setAttribute('aria-pressed', String(other === sizeButton));
      setOpen(false);
    });
  }

  // The menu names whoever is on the page.
  const page = window.Clawd;
  if (page) {
    page.onCharacter(character => {
      characterName = character.name;
      labelToggle();
    });
  }

  // Copy buttons.
  for (const copy of document.querySelectorAll('.copy')) {
    copy.addEventListener('click', async () => {
      const text = document.getElementById(copy.dataset.copy).textContent;
      try {
        await navigator.clipboard.writeText(text);
        copy.textContent = 'Copied';
        copy.dataset.copied = '';
      } catch {
        copy.textContent = 'Select and copy';
      }
      setTimeout(() => { copy.textContent = 'Copy'; delete copy.dataset.copied; }, 2000);
    });
  }

  // Say so plainly when the visitor isn't on a Mac.
  const platform = navigator.userAgentData?.platform || navigator.platform || '';
  const isTouchApple = /iPhone|iPad|iPod/.test(navigator.userAgent) || (/Mac/.test(platform) && navigator.maxTouchPoints > 1);
  if (!/Mac/i.test(platform) || isTouchApple) {
    document.getElementById('platform-note').textContent =
      "You're not on a Mac right now. Deskling is a Mac app and needs macOS 14 or later.";
  }

  // The lock screen clip plays while it's on screen. With reduced motion it waits to be asked.
  const lockVideo = document.getElementById('lock-video');
  if (matchMedia('(prefers-reduced-motion: reduce)').matches || !('IntersectionObserver' in window)) {
    lockVideo.controls = true;
  } else {
    new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) lockVideo.play().catch(() => { lockVideo.controls = true; });
      else lockVideo.pause();
    }, { threshold: 0.4 }).observe(lockVideo);
  }

  const clock = document.getElementById('clock');
  function tick() {
    clock.textContent = new Date().toLocaleString(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' });
  }
  tick();
  setInterval(tick, 30000);
})();

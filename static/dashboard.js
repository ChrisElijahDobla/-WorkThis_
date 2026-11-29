/* WorkThis · dashboard.js
   Moved out of webpages/dashboard.html so the HTML stays short. Loaded with `defer` at the end of <body>. */
(function() {
  const btn = document.getElementById('tpause');
  const tk = document.getElementById('tk-track');
  if (btn && tk) {
    let paused = false;
    btn.addEventListener('click', () => {
      paused = !paused;
      tk.classList.toggle('paused', paused);
      btn.setAttribute('aria-pressed', String(paused));
      btn.firstChild.textContent = paused ? 'Play' : 'Pause';
    });
  }

  const cycler = document.getElementById('wt-meal-cycler');
  const cycleBtn = document.getElementById('wt-meal-cycle-btn');
  const slotEl = document.getElementById('wt-meal-slot');
  const dishEl = document.getElementById('wt-meal-dish');

  if (cycler && cycleBtn && slotEl && dishEl && cycler.dataset.meals) {
    let meals = [];
    try {
      meals = JSON.parse(cycler.dataset.meals);
    } catch (_err) {
      meals = [];
    }

    if (Array.isArray(meals) && meals.length > 1) {
      let idx = 0;
      cycleBtn.addEventListener('click', () => {
        idx = (idx + 1) % meals.length;
        const raw = String(meals[idx] || '');
        const colonIdx = raw.indexOf(':');
        const slot = colonIdx > -1 ? raw.slice(0, colonIdx).trim() : `Meal ${idx + 1}`;
        const dish = colonIdx > -1 ? raw.slice(colonIdx + 1).trim() : raw;

        slotEl.textContent = `${slot} · ${idx + 1}/${meals.length}`;
        dishEl.textContent = dish;
      });
    }
  }

  const achStrip = document.getElementById('wt-ach-strip');
  const achPill = document.getElementById('wt-ach-detail-pill');
  const achDesc = document.getElementById('wt-ach-detail-desc');
  const achProg = document.getElementById('wt-ach-detail-prog');

  if (achStrip && achPill && achDesc && achProg) {
    const badges = achStrip.querySelectorAll('.wt-ach-btn');
    badges.forEach((badge) => {
      badge.addEventListener('click', () => {
        badges.forEach((b) => {
          b.classList.remove('is-selected');
          b.setAttribute('aria-pressed', 'false');
        });
        badge.classList.add('is-selected');
        badge.setAttribute('aria-pressed', 'true');

        const status = badge.dataset.achStatus || 'Locked';
        const title = badge.dataset.achTitle || '';
        const desc = badge.dataset.achDesc || '';
        const prog = badge.dataset.achProg || '';

        achPill.textContent = status;
        achPill.className = status === 'Unlocked' ? 'pill' : 'pill warn';
        achDesc.innerHTML = '';
        const strong = document.createElement('strong');
        strong.textContent = `${title}: `;
        achDesc.appendChild(strong);
        achDesc.appendChild(document.createTextNode(desc));
        achProg.textContent = prog;
      });
    });
  }
})();
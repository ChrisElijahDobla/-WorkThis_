/* WorkThis · profile.js
   Profile badge inspector, 50-badge showcase overlay, indexed pagination, and account confirmation modal. */
(function() {
  // 1. Interactive badge selection for featured & overlay grids
  function bindBadgeInspector(containerEl, pillEl, descEl, progEl) {
    if (!containerEl || !pillEl || !descEl || !progEl) return;
    const badges = containerEl.querySelectorAll('.wt-ach-btn');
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

        pillEl.textContent = status;
        pillEl.className = status === 'Unlocked' ? 'pill' : 'pill warn';
        descEl.innerHTML = '';
        const strong = document.createElement('strong');
        strong.textContent = `${title}: `;
        descEl.appendChild(strong);
        descEl.appendChild(document.createTextNode(desc));
        progEl.textContent = prog;
      });
    });
  }

  bindBadgeInspector(
    document.getElementById('wt-prof-badge-grid'),
    document.getElementById('wt-prof-badge-pill'),
    document.getElementById('wt-prof-badge-desc'),
    document.getElementById('wt-prof-badge-prog')
  );

  bindBadgeInspector(
    document.getElementById('wt-all-badges-grid'),
    document.getElementById('wt-ov-bdg-pill'),
    document.getElementById('wt-ov-bdg-desc'),
    document.getElementById('wt-ov-bdg-prog')
  );

  // 2. 50-Badge Showcase Overlay open/close & filtering
  const badgesModal = document.getElementById('all-badges-modal');
  const openBadgesBtn = document.getElementById('btn-open-all-badges');
  const closeBadgesBtn = document.getElementById('bdg-ov-close');
  const filterGroup = document.getElementById('wt-bdg-filters');
  const searchInput = document.getElementById('wt-bdg-search');
  const allGrid = document.getElementById('wt-all-badges-grid');
  const emptyMsg = document.getElementById('wt-bdg-empty');

  let activeFilter = 'all';

  function applyBadgeFilters() {
    if (!allGrid) return;
    const query = (searchInput ? searchInput.value : '').trim().toLowerCase();
    let visibleCount = 0;

    allGrid.querySelectorAll('.wt-ach-btn').forEach((card) => {
      const status = card.dataset.status || '';
      const cat = card.dataset.cat || '';
      const text = `${card.dataset.achTitle || ''} ${card.dataset.achDesc || ''} ${cat}`.toLowerCase();

      const matchesFilter =
        activeFilter === 'all' ||
        activeFilter === status ||
        activeFilter === cat;
      const matchesQuery = !query || text.includes(query);

      const show = matchesFilter && matchesQuery;
      card.hidden = !show;
      if (show) visibleCount++;
    });

    if (emptyMsg) emptyMsg.hidden = visibleCount > 0;
  }

  if (openBadgesBtn && badgesModal) {
    openBadgesBtn.addEventListener('click', () => {
      badgesModal.showModal();
      requestAnimationFrame(() => badgesModal.classList.add('is-open'));
    });
  }

  function closeBadgesModal() {
    if (!badgesModal) return;
    badgesModal.classList.remove('is-open');
    badgesModal.close();
  }

  if (closeBadgesBtn) {
    closeBadgesBtn.addEventListener('click', closeBadgesModal);
  }

  if (badgesModal) {
    badgesModal.addEventListener('click', (e) => {
      if (e.target === badgesModal) closeBadgesModal();
    });
    badgesModal.addEventListener('close', () => {
      badgesModal.classList.remove('is-open');
    });
  }

  if (filterGroup) {
    filterGroup.querySelectorAll('.wt-bdg-filter').forEach((btn) => {
      btn.addEventListener('click', () => {
        filterGroup.querySelectorAll('.wt-bdg-filter').forEach((b) => b.classList.remove('is-active'));
        btn.classList.add('is-active');
        activeFilter = btn.dataset.filter || 'all';
        applyBadgeFilters();
      });
    });
  }

  if (searchInput) {
    searchInput.addEventListener('input', applyBadgeFilters);
  }

  // 3. Indexed pagination for History and Saved Plans
  function buildPageTokens(totalPages, current) {
    if (totalPages <= 7) {
      return Array.from({ length: totalPages }, (_, i) => i + 1);
    }
    const pages = new Set([1, totalPages, current - 1, current, current + 1]);
    const sorted = Array.from(pages)
      .filter((p) => p >= 1 && p <= totalPages)
      .sort((a, b) => a - b);

    const tokens = [];
    for (let i = 0; i < sorted.length; i++) {
      if (i > 0 && sorted[i] - sorted[i - 1] > 1) tokens.push('...');
      tokens.push(sorted[i]);
    }
    return tokens;
  }

  function initIndexedSection({ items, barEl, anchorEl, pageSize }) {
    if (!barEl || !items.length || items.length <= pageSize) return;

    const totalPages = Math.ceil(items.length / pageSize);
    let currentPage = 1;
    barEl.hidden = false;

    function render(scrollIntoView) {
      const start = (currentPage - 1) * pageSize;
      const end = Math.min(start + pageSize, items.length);

      items.forEach((el, idx) => {
        el.hidden = idx < start || idx >= end;
      });

      barEl.innerHTML = '';

      const info = document.createElement('span');
      info.className = 'wt-index-info';
      info.textContent = `Showing ${start + 1}–${end} of ${items.length}`;
      barEl.appendChild(info);

      const controls = document.createElement('div');
      controls.className = 'wt-index-pages';

      const prevBtn = document.createElement('button');
      prevBtn.type = 'button';
      prevBtn.className = 'wt-idx-btn';
      prevBtn.textContent = '← Prev';
      prevBtn.disabled = currentPage === 1;
      prevBtn.addEventListener('click', () => {
        if (currentPage > 1) {
          currentPage--;
          render(true);
        }
      });
      controls.appendChild(prevBtn);

      buildPageTokens(totalPages, currentPage).forEach((token) => {
        if (token === '...') {
          const dots = document.createElement('span');
          dots.className = 'wt-idx-ellipsis';
          dots.textContent = '…';
          controls.appendChild(dots);
          return;
        }
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'wt-idx-btn' + (token === currentPage ? ' is-active' : '');
        btn.textContent = String(token);
        btn.setAttribute('aria-label', `Page ${token}`);
        if (token === currentPage) btn.setAttribute('aria-current', 'page');
        btn.addEventListener('click', () => {
          if (currentPage !== token) {
            currentPage = token;
            render(true);
          }
        });
        controls.appendChild(btn);
      });

      const nextBtn = document.createElement('button');
      nextBtn.type = 'button';
      nextBtn.className = 'wt-idx-btn';
      nextBtn.textContent = 'Next →';
      nextBtn.disabled = currentPage === totalPages;
      nextBtn.addEventListener('click', () => {
        if (currentPage < totalPages) {
          currentPage++;
          render(true);
        }
      });
      controls.appendChild(nextBtn);

      barEl.appendChild(controls);

      if (scrollIntoView && anchorEl) {
        const rect = anchorEl.getBoundingClientRect();
        if (rect.top < 72) {
          anchorEl.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
      }
    }

    render(false);
  }

  initIndexedSection({
    items: Array.from(document.querySelectorAll('#history-table tbody tr')),
    barEl: document.getElementById('history-index'),
    anchorEl: document.getElementById('h-history'),
    pageSize: 5
  });

  initIndexedSection({
    items: Array.from(document.querySelectorAll('#saved-plans-list > li[data-saved-plan]')),
    barEl: document.getElementById('plans-index'),
    anchorEl: document.getElementById('h-saved-plans'),
    pageSize: 3
  });

  // 4. Account & Data Management confirmation dialog
  const dialog = document.getElementById('confirm-dialog');
  const form = document.getElementById('confirm-form');
  const titleEl = document.getElementById('modal-title');
  const descEl = document.getElementById('modal-desc');
  const keywordEl = document.getElementById('modal-keyword');
  const wordInput = document.getElementById('modal-word-input');
  const pwInput = document.getElementById('modal-pw-input');
  const submitBtn = document.getElementById('modal-submit');
  const cancelBtn = document.getElementById('modal-cancel');
  const clearBtn = document.getElementById('btn-open-clear');
  const deleteBtn = document.getElementById('btn-open-delete');

  if (dialog && form && titleEl && descEl && keywordEl && wordInput && pwInput && submitBtn && cancelBtn) {
    let expectedWord = '';

    function syncSubmitState() {
      const wordMatches = wordInput.value.trim().toUpperCase() === expectedWord;
      const hasPassword = pwInput.value.length > 0;
      submitBtn.disabled = !(wordMatches && hasPassword);
    }

    function openConfirmModal(config) {
      expectedWord = config.keyword;
      form.action = config.action;
      titleEl.textContent = config.title;
      descEl.textContent = config.desc;
      keywordEl.textContent = config.keyword;
      wordInput.placeholder = config.keyword;
      wordInput.value = '';
      pwInput.value = '';
      submitBtn.textContent = config.btnText;
      submitBtn.disabled = true;
      dialog.showModal();
      wordInput.focus();
    }

    if (clearBtn) {
      clearBtn.addEventListener('click', () => {
        openConfirmModal({
          action: clearBtn.dataset.action || '',
          title: 'Clear All Fitness Data?',
          desc: 'This will permanently erase all BMI check-ins, weight logs, saved plans, and progressive steps. Your login credentials will be kept.',
          keyword: 'CLEAR',
          btnText: 'Permanently Clear Data'
        });
      });
    }

    if (deleteBtn) {
      deleteBtn.addEventListener('click', () => {
        openConfirmModal({
          action: deleteBtn.dataset.action || '',
          title: 'Delete Account Permanently?',
          desc: 'This will permanently delete your account, profile details, and all fitness history. This cannot be undone.',
          keyword: 'DELETE',
          btnText: 'Delete Account Forever'
        });
      });
    }

    wordInput.addEventListener('input', syncSubmitState);
    pwInput.addEventListener('input', syncSubmitState);
    cancelBtn.addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', (e) => {
      if (e.target === dialog) dialog.close();
    });
  }
})();
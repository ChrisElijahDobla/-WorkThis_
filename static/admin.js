/* WorkThis · admin.js
   Handles user metric log filtering + pagination and one-click fallback template editing. */
(function () {
  const search = document.getElementById("usearch");
  const tbody = document.getElementById("utbody");
  const barEl = document.getElementById("logs-index");
  const anchorEl = document.getElementById("h-metric-logs");
  const emptyRow = document.getElementById("logs-empty-row");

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
      if (i > 0 && sorted[i] - sorted[i - 1] > 1) tokens.push("...");
      tokens.push(sorted[i]);
    }
    return tokens;
  }

  if (tbody) {
    const pageSize = 10;
    const allRows = Array.from(tbody.querySelectorAll("tr")).filter(
      (tr) => tr.id !== "logs-empty-row"
    );
    let filteredRows = allRows.slice();
    let currentPage = 1;

    function renderLogs(scrollIntoView) {
      const total = filteredRows.length;
      const totalPages = Math.max(1, Math.ceil(total / pageSize));
      if (currentPage > totalPages) currentPage = totalPages;

      allRows.forEach((tr) => {
        tr.hidden = true;
      });

      if (emptyRow) {
        emptyRow.hidden = total > 0;
      }

      if (total === 0) {
        if (barEl) barEl.hidden = true;
        return;
      }

      const start = (currentPage - 1) * pageSize;
      const end = Math.min(start + pageSize, total);
      filteredRows.slice(start, end).forEach((tr) => {
        tr.hidden = false;
      });

      if (!barEl) return;

      const isFiltered = search && search.value.trim().length > 0;
      if (!isFiltered && allRows.length <= pageSize) {
        barEl.hidden = true;
        return;
      }

      barEl.hidden = false;
      barEl.innerHTML = "";

      const info = document.createElement("span");
      info.className = "wt-index-info";
      info.textContent = isFiltered
        ? `Showing ${start + 1}–${end} of ${total} matching logs`
        : `Showing ${start + 1}–${end} of ${total}`;
      barEl.appendChild(info);

      if (totalPages > 1) {
        const controls = document.createElement("div");
        controls.className = "wt-index-pages";

        const prevBtn = document.createElement("button");
        prevBtn.type = "button";
        prevBtn.className = "wt-idx-btn";
        prevBtn.textContent = "← Prev";
        prevBtn.disabled = currentPage === 1;
        prevBtn.addEventListener("click", () => {
          if (currentPage > 1) {
            currentPage--;
            renderLogs(true);
          }
        });
        controls.appendChild(prevBtn);

        buildPageTokens(totalPages, currentPage).forEach((token) => {
          if (token === "...") {
            const dots = document.createElement("span");
            dots.className = "wt-idx-ellipsis";
            dots.textContent = "…";
            controls.appendChild(dots);
            return;
          }
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "wt-idx-btn" + (token === currentPage ? " is-active" : "");
          btn.textContent = String(token);
          btn.setAttribute("aria-label", `Page ${token}`);
          if (token === currentPage) btn.setAttribute("aria-current", "page");
          btn.addEventListener("click", () => {
            if (currentPage !== token) {
              currentPage = token;
              renderLogs(true);
            }
          });
          controls.appendChild(btn);
        });

        const nextBtn = document.createElement("button");
        nextBtn.type = "button";
        nextBtn.className = "wt-idx-btn";
        nextBtn.textContent = "Next →";
        nextBtn.disabled = currentPage === totalPages;
        nextBtn.addEventListener("click", () => {
          if (currentPage < totalPages) {
            currentPage++;
            renderLogs(true);
          }
        });
        controls.appendChild(nextBtn);

        barEl.appendChild(controls);
      }

      if (scrollIntoView && anchorEl) {
        const rect = anchorEl.getBoundingClientRect();
        if (rect.top < 72) {
          anchorEl.scrollIntoView({ behavior: "smooth", block: "nearest" });
        }
      }
    }

    if (search) {
      const applyFilter = () => {
        const q = search.value.trim().toLowerCase();
        filteredRows = q
          ? allRows.filter((tr) => tr.textContent.toLowerCase().includes(q))
          : allRows.slice();
        currentPage = 1;
        renderLogs(false);
      };
      search.addEventListener("input", applyFilter);
      search.addEventListener("search", applyFilter);
    }

    renderLogs(false);
  }

  const idInput = document.getElementById("tpl-id");
  const goalSelect = document.getElementById("tpl-goal");
  const routinesArea = document.getElementById("tpl-routines");
  const resetBtn = document.getElementById("btn-reset-template");
  const editorCard = document.getElementById("template-editor-card");

  document.querySelectorAll("[data-edit-template]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (idInput) idInput.value = btn.dataset.id || "";
      if (goalSelect && btn.dataset.goal) goalSelect.value = btn.dataset.goal;
      if (routinesArea) {
        try {
          const lines = JSON.parse(btn.dataset.routines || "[]");
          routinesArea.value = Array.isArray(lines) ? lines.join("\n") : "";
        } catch (_err) {
          routinesArea.value = "";
        }
      }
      if (editorCard) {
        editorCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
      if (routinesArea) routinesArea.focus();
    });
  });

  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      if (idInput) idInput.value = "";
      if (goalSelect) goalSelect.selectedIndex = 0;
      if (routinesArea) routinesArea.value = "";
    });
  }
})();
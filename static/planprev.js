(function () {
  "use strict";

  const modal = document.getElementById("day-preview-modal");
  if (!modal) return;

  const contextEl = document.getElementById("wt-ov-context");
  const titleEl = document.getElementById("wt-ov-title");
  const subEl = document.getElementById("wt-ov-sub");
  const closeBtn = document.getElementById("wt-ov-close");
  const doneBtn = document.getElementById("wt-ov-done");
  const prevBtn = document.getElementById("wt-ov-prev");
  const nextBtn = document.getElementById("wt-ov-next");
  const learnMoreOverlayBtn = document.getElementById("wt-ov-learn-more");

  const workoutCard = document.getElementById("wt-ov-workout-card");
  const mealCard = document.getElementById("wt-ov-meal-card");
  const wCue = document.getElementById("wt-ov-w-cue");
  const mCue = document.getElementById("wt-ov-m-cue");
  const wCountEl = document.getElementById("wt-ov-w-count");
  const mCountEl = document.getElementById("wt-ov-m-count");

  const wHeading = document.getElementById("wt-ov-w-heading");
  const wMeta = document.getElementById("wt-ov-w-meta");
  const wSkel = document.getElementById("wt-ov-w-skel");
  const wImg = document.getElementById("wt-ov-w-img");
  const wFallback = document.getElementById("wt-ov-w-fallback");

  const mHeading = document.getElementById("wt-ov-m-heading");
  const mMeta = document.getElementById("wt-ov-m-meta");
  const mSkel = document.getElementById("wt-ov-m-skel");
  const mImg = document.getElementById("wt-ov-m-img");
  const mFallback = document.getElementById("wt-ov-m-fallback");

  // Specifics / Recipe panel elements
  const detailPanel = document.getElementById("wt-ov-detail-panel");
  const detailBadge = document.getElementById("wt-ov-detail-badge");
  const detailTitle = document.getElementById("wt-ov-detail-title");
  const detailClose = document.getElementById("wt-ov-detail-close");
  const detailPills = document.getElementById("wt-ov-detail-pills");
  const col1Label = document.getElementById("wt-ov-col1-label");
  const col1List = document.getElementById("wt-ov-col1-list");
  const col2Label = document.getElementById("wt-ov-col2-label");
  const col2List = document.getElementById("wt-ov-col2-list");

  // Client-side memory cache so day switching is instantaneous after first fetch
  const clientCache = new Map();

  let activePlan = null;
  let activeDayIdx = 0;
  let activeWorkoutSlotIdx = 0;
  let activeMealSlotIdx = 0;
  let activeRequestId = 0;
  let lastFocusedTrigger = null;
  let currentDayData = null;
  let activeDetailTab = null; // "workout" | "meal" | null

  let workoutSlotsEl = document.getElementById("wt-ov-workout-slots");
  if (!workoutSlotsEl && wMeta && wMeta.parentNode) {
    workoutSlotsEl = document.createElement("div");
    workoutSlotsEl.id = "wt-ov-workout-slots";
    workoutSlotsEl.className = "wt-ov-meal-slots";
    wMeta.insertAdjacentElement("afterend", workoutSlotsEl);
  }

  let mealSlotsEl = document.getElementById("wt-ov-meal-slots");
  if (!mealSlotsEl && mMeta && mMeta.parentNode) {
    mealSlotsEl = document.createElement("div");
    mealSlotsEl.id = "wt-ov-meal-slots";
    mealSlotsEl.className = "wt-ov-meal-slots";
    mMeta.insertAdjacentElement("afterend", mealSlotsEl);
  }

  function parsePlanPayload(el) {
    if (!el || !el.dataset.planPayload) return null;
    try {
      return JSON.parse(el.dataset.planPayload);
    } catch (_err) {
      return null;
    }
  }

  function formatWorkoutCount(items) {
    const list = Array.isArray(items) ? items : [];
    const firstLabel = typeof list[0] === "string" ? list[0] : (list[0] && list[0].name) || "";
    if (list.length === 1 && /\brest\b/i.test(firstLabel)) {
      return "Active Recovery";
    }
    return `${list.length} ${list.length === 1 ? "Exercise" : "Exercises"}`;
  }

  function formatMealCount(items) {
    const count = Array.isArray(items) ? items.length : 0;
    return `${count} ${count === 1 ? "Meal" : "Meals"}`;
  }

  function setMediaLoading(skelEl, imgEl, fallbackEl) {
    skelEl.hidden = false;
    imgEl.hidden = true;
    imgEl.removeAttribute("src");
    fallbackEl.hidden = true;
  }

  function resolveMedia(url, altText, skelEl, imgEl, fallbackEl) {
    if (!url) {
      skelEl.hidden = true;
      imgEl.hidden = true;
      fallbackEl.hidden = false;
      return;
    }

    const probe = new Image();
    probe.onload = function () {
      imgEl.src = url;
      imgEl.alt = altText;
      skelEl.hidden = true;
      fallbackEl.hidden = true;
      imgEl.hidden = false;
    };
    probe.onerror = function () {
      skelEl.hidden = true;
      imgEl.hidden = true;
      fallbackEl.hidden = false;
    };
    probe.src = url;
  }

  function addPill(text, isDiet) {
    const span = document.createElement("span");
    span.className = isDiet ? "pill" : "pill warn";
    span.textContent = text;
    detailPills.appendChild(span);
  }

  function renderDetailPanel(tab) {
    if (!tab || !currentDayData) {
      activeDetailTab = null;
      detailPanel.hidden = true;
      workoutCard.classList.remove("is-selected");
      mealCard.classList.remove("is-selected");
      workoutCard.setAttribute("aria-expanded", "false");
      mealCard.setAttribute("aria-expanded", "false");
      wCue.innerHTML = "Workout Specifics &darr;";
      mCue.innerHTML = "View Specific Recipe &darr;";
      return;
    }

    activeDetailTab = tab;
    const isWorkout = tab === "workout";

    workoutCard.classList.toggle("is-selected", isWorkout);
    mealCard.classList.toggle("is-selected", !isWorkout);
    workoutCard.setAttribute("aria-expanded", String(isWorkout));
    mealCard.setAttribute("aria-expanded", String(!isWorkout));
    wCue.innerHTML = isWorkout ? "Viewing Specifics &uarr;" : "Workout Specifics &darr;";
    mCue.innerHTML = !isWorkout ? "Viewing Recipe &uarr;" : "View Specific Recipe &darr;";

    detailPills.innerHTML = "";
    col1List.innerHTML = "";
    col2List.innerHTML = "";

    if (isWorkout) {
      const workoutsArr = Array.isArray(currentDayData.workouts) && currentDayData.workouts.length > 0
        ? currentDayData.workouts
        : (currentDayData.workout ? [currentDayData.workout] : []);
      const w = workoutsArr[activeWorkoutSlotIdx] || workoutsArr[0] || {};
      const d = w.details || {};
      detailBadge.textContent = "Workout Specifics";
      detailBadge.classList.remove("diet");
      detailTitle.textContent = d.matched_exercise || w.name || "Exercise Details";

      if (d.target) addPill(`Target: ${d.target}`, false);
      if (d.body_part) addPill(`Area: ${d.body_part}`, false);
      if (d.equipment) addPill(`Equipment: ${d.equipment}`, false);

      col1Label.textContent = "Session Parameters";
      const specs = [
        `Prescription: ${d.prescription || w.meta || "3 sets of 10–12 reps"}`,
        `Primary Muscle: ${d.target || "Full Body"}`,
        `Equipment Needed: ${d.equipment || "Bodyweight"}`
      ];
      if (Array.isArray(d.secondary_muscles) && d.secondary_muscles.length > 0) {
        specs.push(`Secondary Muscles: ${d.secondary_muscles.join(", ")}`);
      }
      specs.forEach((line) => {
        const li = document.createElement("li");
        li.textContent = line;
        col1List.appendChild(li);
      });

      col2Label.textContent = "Form & Execution Steps";
      const steps = Array.isArray(d.instructions) && d.instructions.length > 0
        ? d.instructions
        : ["Maintain controlled form throughout each repetition."];
      steps.forEach((step) => {
        const li = document.createElement("li");
        li.textContent = step;
        col2List.appendChild(li);
      });
    } else {
      const mealsArr = Array.isArray(currentDayData.meals) && currentDayData.meals.length > 0
        ? currentDayData.meals
        : (currentDayData.meal ? [currentDayData.meal] : []);
      const m = mealsArr[activeMealSlotIdx] || mealsArr[0] || {};
      const d = m.details || {};
      detailBadge.textContent = "Specific Recipe";
      detailBadge.classList.add("diet");
      detailTitle.textContent = d.recipe_title || m.name || "Meal Recipe";

      if (d.meal_type) addPill(d.meal_type, true);
      if (d.calories) addPill(`~${Number(d.calories).toLocaleString()} kcal`, true);
      if (d.ready_in_minutes) addPill(`Prep: ${d.ready_in_minutes} min`, true);
      if (d.servings) addPill(`${d.servings} serving${d.servings > 1 ? "s" : ""}`, true);

      col1Label.textContent = "Ingredients";
      const ingredients = Array.isArray(d.ingredients) && d.ingredients.length > 0
        ? d.ingredients
        : [`1 serving ${m.name || "Balanced Meal"}`];
      ingredients.forEach((ing) => {
        const li = document.createElement("li");
        li.textContent = ing;
        col1List.appendChild(li);
      });

      col2Label.textContent = "Preparation Steps";
      const steps = Array.isArray(d.instructions) && d.instructions.length > 0
        ? d.instructions
        : ["Prepare and portion ingredients cleanly to match your daily macro targets."];
      steps.forEach((step) => {
        const li = document.createElement("li");
        li.textContent = step;
        col2List.appendChild(li);
      });
    }

    detailPanel.hidden = false;
    detailPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function toggleDetailTab(tab) {
    if (activeDetailTab === tab && !detailPanel.hidden) {
      renderDetailPanel(null);
    } else {
      renderDetailPanel(tab);
    }
  }

  workoutCard.addEventListener("click", () => toggleDetailTab("workout"));
  workoutCard.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      toggleDetailTab("workout");
    }
  });

  mealCard.addEventListener("click", () => toggleDetailTab("meal"));
  mealCard.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      toggleDetailTab("meal");
    }
  });

  detailClose.addEventListener("click", () => renderDetailPanel(null));

  function closeModal() {
    if (!modal.open) return;
    renderDetailPanel(null);
    modal.classList.remove("is-open");
    modal.close();
    if (lastFocusedTrigger && typeof lastFocusedTrigger.focus === "function") {
      lastFocusedTrigger.focus();
    }
  }

  async function renderDay(dayIndex) {
    if (!activePlan || !Array.isArray(activePlan.routines) || activePlan.routines.length === 0) {
      return;
    }

    const isNestedWorkouts = Array.isArray(activePlan.routines[0]);
    const workoutsPerDay = isNestedWorkouts
      ? 1
      : ((activePlan.routines.length > 0 && activePlan.routines.length % 3 === 0) ? 3 : 1);
    const workoutDays = isNestedWorkouts
      ? activePlan.routines.length
      : Math.max(1, Math.ceil(activePlan.routines.length / workoutsPerDay));

    const mealsList = Array.isArray(activePlan.meals) && activePlan.meals.length > 0
      ? activePlan.meals
      : ["Balanced Whole-Food Meal"];
    const mealDays = mealsList.length > 4 ? Math.ceil(mealsList.length / 4) : 1;
    const totalDays = Math.max(workoutDays, mealDays);

    activeDayIdx = ((dayIndex % totalDays) + totalDays) % totalDays;
    activeWorkoutSlotIdx = 0;
    activeMealSlotIdx = 0;

    let rawDayWorkouts;
    if (activeDayIdx < workoutDays) {
      rawDayWorkouts = isNestedWorkouts
        ? activePlan.routines[activeDayIdx]
        : activePlan.routines.slice(activeDayIdx * workoutsPerDay, activeDayIdx * workoutsPerDay + workoutsPerDay);
    } else {
      rawDayWorkouts = ["Rest Day \u2014 Active recovery walk & light stretching, 20 min"];
    }

    const cleanedWorkouts = Array.isArray(rawDayWorkouts) && rawDayWorkouts.length > 0
      ? [...new Set(rawDayWorkouts.map((w) => String(w || "").trim()).filter(Boolean))]
      : ["Active Recovery"];
    const dayWorkouts = cleanedWorkouts.length > 0 ? cleanedWorkouts : ["Active Recovery"];
    const workoutText = dayWorkouts[0];

    const dayMeals = mealsList.length > 4
      ? mealsList.slice(activeDayIdx * 4, activeDayIdx * 4 + 4)
      : mealsList.slice(0, 4);
    const mealText = dayMeals[0] || "Balanced Whole-Food Meal";
    const calories = Number(activePlan.calories || 0);

    // Header & navigation state
    contextEl.textContent = `${activePlan.contextLabel || "Plan Overview"} · Day ${activeDayIdx + 1} of ${totalDays}`;
    titleEl.textContent = `Day ${activeDayIdx + 1} Focus`;
    subEl.textContent = activePlan.subtitle || "";

    if (wCountEl) wCountEl.textContent = formatWorkoutCount(dayWorkouts);
    if (mCountEl) mCountEl.textContent = formatMealCount(dayMeals);

    prevBtn.disabled = totalDays <= 1;
    nextBtn.disabled = totalDays <= 1;

    const showLearnMore = Boolean(activePlan.showLearnMore);
    learnMoreOverlayBtn.hidden = !showLearnMore;
    learnMoreOverlayBtn.style.display = showLearnMore ? "" : "none";

    // Immediate text feedback + shimmer skeletons while media resolves
    wHeading.textContent = workoutText;
    wMeta.textContent = "Fetching exercise preview...";
    mHeading.textContent = mealText;
    mMeta.textContent = "Fetching nutrition preview...";
    if (workoutSlotsEl) workoutSlotsEl.innerHTML = "";
    if (mealSlotsEl) mealSlotsEl.innerHTML = "";

    setMediaLoading(wSkel, wImg, wFallback);
    setMediaLoading(mSkel, mImg, mFallback);

    const reqId = ++activeRequestId;
    const cacheKey = `${dayWorkouts.join("|").toLowerCase()}||${dayMeals.join("|").toLowerCase()}||${calories}`;

    let data = clientCache.get(cacheKey);
    if (!data) {
      try {
        const response = await fetch("/api/day-preview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            workouts: dayWorkouts,
            workout: workoutText,
            meals: dayMeals,
            meal: mealText,
            calories: calories
          })
        });
        if (response.ok) {
          data = await response.json();
          clientCache.set(cacheKey, data);
        }
      } catch (_err) {
        data = null;
      }
    }

    // Ignore stale responses if the user rapidly stepped to another day
    if (reqId !== activeRequestId) return;

    currentDayData = data;

    const renderWorkoutSlots = (workoutsArr) => {
      if (wCountEl) wCountEl.textContent = formatWorkoutCount(workoutsArr);

      const selected = workoutsArr[activeWorkoutSlotIdx] || workoutsArr[0];
      if (!selected) return;

      wHeading.textContent = selected.name || workoutText;
      wMeta.textContent = selected.meta || "Guided Session";
      resolveMedia(
        selected.image_url,
        `${selected.name || workoutText} demonstration`,
        wSkel,
        wImg,
        wFallback
      );

      if (!workoutSlotsEl) return;
      workoutSlotsEl.innerHTML = workoutsArr.map((item, idx) => {
        const d = item.details || {};
        const slotBadge = d.target || `Exercise ${idx + 1}`;
        const setsReps = d.prescription || item.meta || "";
        const activeCls = idx === activeWorkoutSlotIdx ? " is-active" : "";
        return `
          <button type="button" class="wt-ov-meal-slot${activeCls}" data-workout-slot="${idx}">
            <span class="wt-ov-slot-badge">${slotBadge}</span>
            <span class="wt-ov-slot-title">${item.name || ""}</span>
            <span class="wt-ov-slot-kcal">${setsReps}</span>
          </button>`;
      }).join("");

      workoutSlotsEl.querySelectorAll("[data-workout-slot]").forEach((btn) => {
        const activateSlot = (e) => {
          e.stopPropagation();
          activeWorkoutSlotIdx = Number(btn.dataset.workoutSlot || 0);
          renderWorkoutSlots(workoutsArr);
          renderDetailPanel("workout");
        };
        btn.addEventListener("click", activateSlot);
        btn.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            activateSlot(e);
          }
        });
      });
    };

    const renderMealSlots = (mealsArr) => {
      if (mCountEl) mCountEl.textContent = formatMealCount(mealsArr);

      const selected = mealsArr[activeMealSlotIdx] || mealsArr[0];
      if (!selected) return;

      mHeading.textContent = selected.name || mealText;
      mMeta.textContent = selected.tag || "Daily Meal";
      resolveMedia(
        selected.image_url,
        `${selected.name || mealText} dish photo`,
        mSkel,
        mImg,
        mFallback
      );

      if (!mealSlotsEl) return;
      mealSlotsEl.innerHTML = mealsArr.map((item, idx) => {
        const slotType = (item.details && item.details.meal_type) || `Meal ${idx + 1}`;
        const kcal = item.details && item.details.calories ? `~${item.details.calories} kcal` : "";
        const activeCls = idx === activeMealSlotIdx ? " is-active" : "";
        return `
          <button type="button" class="wt-ov-meal-slot${activeCls}" data-meal-slot="${idx}">
            <span class="wt-ov-slot-badge">${slotType}</span>
            <span class="wt-ov-slot-title">${item.name || ""}</span>
            <span class="wt-ov-slot-kcal">${kcal}</span>
          </button>`;
      }).join("");

      mealSlotsEl.querySelectorAll("[data-meal-slot]").forEach((btn) => {
        const activateSlot = (e) => {
          e.stopPropagation();
          activeMealSlotIdx = Number(btn.dataset.mealSlot || 0);
          renderMealSlots(mealsArr);
          renderDetailPanel("meal");
        };
        btn.addEventListener("click", activateSlot);
        btn.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            activateSlot(e);
          }
        });
      });
    };

    const resolvedWorkouts = data && Array.isArray(data.workouts) && data.workouts.length > 0
      ? data.workouts
      : (data && data.workout ? [data.workout] : []);

    const resolvedMeals = data && Array.isArray(data.meals) && data.meals.length > 0
      ? data.meals
      : (data && data.meal ? [data.meal] : []);

    if (resolvedWorkouts.length > 0 && resolvedMeals.length > 0) {
      renderWorkoutSlots(resolvedWorkouts);
      renderMealSlots(resolvedMeals);

      // Keep expanded detail panel synchronized if user steps between days while inspecting
      if (activeDetailTab) {
        renderDetailPanel(activeDetailTab);
      }
    } else {
      wMeta.textContent = "Guided Session";
      mMeta.textContent = "Daily Fuel";
      if (workoutSlotsEl) workoutSlotsEl.innerHTML = "";
      if (mealSlotsEl) mealSlotsEl.innerHTML = "";
      resolveMedia(null, "", wSkel, wImg, wFallback);
      resolveMedia(null, "", mSkel, mImg, mFallback);
    }
  }

  function openDayModal(planData, dayIndex, triggerEl) {
    if (!planData || !Array.isArray(planData.routines) || planData.routines.length === 0) {
      return;
    }
    lastFocusedTrigger = triggerEl || document.activeElement;
    activePlan = planData;
    renderDetailPanel(null);

    if (!modal.open) {
      modal.showModal();
      requestAnimationFrame(() => modal.classList.add("is-open"));
    }
    renderDay(dayIndex);
  }

  // Modal dismissal & keyboard controls
  closeBtn.addEventListener("click", closeModal);
  doneBtn.addEventListener("click", closeModal);

  modal.addEventListener("click", (e) => {
    if (e.target === modal) {
      closeModal();
    }
  });

  modal.addEventListener("cancel", (e) => {
    e.preventDefault();
    closeModal();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && modal.open) {
      closeModal();
    }
  });

  prevBtn.addEventListener("click", () => {
    if (activePlan) renderDay(activeDayIdx - 1);
  });

  nextBtn.addEventListener("click", () => {
    if (activePlan) renderDay(activeDayIdx + 1);
  });

  // 1. Plan Preview, Active Plan & Saved Plan Integration
  const previewRoot = document.getElementById("plan-preview-root");
  const activePlanRoot = document.getElementById("active-plan-root");
  const learnMoreBtn = document.getElementById("btn-learn-more");
  const fullRoutineBox = document.getElementById("preview-full-routine");
  const openDay1Btn = document.getElementById("btn-open-day1");

  function setRoutineExpanded(expanded, scrollIntoView) {
    if (!learnMoreBtn || !fullRoutineBox) return;
    learnMoreBtn.setAttribute("aria-expanded", String(expanded));
    learnMoreBtn.textContent = expanded ? "Show Less" : "Learn More";
    fullRoutineBox.setAttribute("aria-hidden", String(!expanded));
    fullRoutineBox.classList.toggle("is-expanded", expanded);

    if (expanded && scrollIntoView) {
      fullRoutineBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }

  learnMoreOverlayBtn.addEventListener("click", () => {
    const targetUrl = activePlan && activePlan.learnMoreUrl;
    closeModal();

    if (fullRoutineBox) {
      setRoutineExpanded(true, true);
    } else if (activePlanRoot) {
      activePlanRoot.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (targetUrl) {
      window.location.href = targetUrl;
    }
  });

  if (previewRoot) {
    const previewPlan = parsePlanPayload(previewRoot);
    if (previewPlan) {
      previewPlan.showLearnMore = true;

      if (learnMoreBtn) {
        learnMoreBtn.addEventListener("click", () => {
          const isOpen = learnMoreBtn.getAttribute("aria-expanded") === "true";
          setRoutineExpanded(!isOpen, !isOpen);
        });
      }

      if (openDay1Btn) {
        openDay1Btn.addEventListener("click", () => {
          openDayModal(previewPlan, 0, openDay1Btn);
        });
      }

      previewRoot.querySelectorAll("[data-preview-day]").forEach((row) => {
        const idx = Number(row.dataset.previewDay || 0);
        row.addEventListener("click", () => openDayModal(previewPlan, idx, row));
        row.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            openDayModal(previewPlan, idx, row);
          }
        });
      });

      // Automatically open Day 1 focus overlay on initial preview load
      if (previewRoot.dataset.autoOpen === "true") {
        openDayModal(previewPlan, 0, openDay1Btn);
      }
    }
  }

  // 2. Active Plan Page Day Interactivity
  if (activePlanRoot) {
    const activePlanObj = parsePlanPayload(activePlanRoot);
    if (activePlanObj) {
      activePlanObj.showLearnMore = true;
      activePlanRoot.querySelectorAll("[data-plan-day]").forEach((row) => {
        const idx = Number(row.dataset.planDay || 0);
        row.addEventListener("click", () => openDayModal(activePlanObj, idx, row));
        row.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            openDayModal(activePlanObj, idx, row);
          }
        });
      });
    }
  }

  // 3. Existing Plan Index Integration (Profile & Dashboard Saved Plans)
  document.querySelectorAll("[data-saved-plan]").forEach((entry) => {
    const savedPlanObj = parsePlanPayload(entry);
    if (!savedPlanObj) return;
    savedPlanObj.showLearnMore = true;
    savedPlanObj.learnMoreUrl = "/plan";

    entry.querySelectorAll("[data-saved-day]").forEach((chip) => {
      const idx = Number(chip.dataset.savedDay || 0);
      chip.addEventListener("click", () => openDayModal(savedPlanObj, idx, chip));
      chip.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          openDayModal(savedPlanObj, idx, chip);
        }
      });
    });
  });
})();
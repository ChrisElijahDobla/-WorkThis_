/* WorkThis login page. Save as static/login.js (loaded with `defer` from login.html). */
(function () {
  /* ---------- Auth & Sign up logic ---------- */
  const form = document.getElementById('auth');
  const tabLogin = document.getElementById('tab-login');
  const tabRegister = document.getElementById('tab-register');
  const actionInput = document.getElementById('action-input');
  const titleEl = document.getElementById('auth-title');
  const subEl = document.getElementById('auth-sub');
  const nameWrap = document.getElementById('name-wrap');
  const nameInput = document.getElementById('name-input');
  const emailInput = document.getElementById('email-input');
  const pwInput = document.getElementById('pw-input');
  const pwToggle = document.getElementById('pwtoggle');
  const rulesList = document.getElementById('pw-rules');
  const confirmWrap = document.getElementById('confirm-wrap');
  const confirmInput = document.getElementById('confirm-pw-input');
  const confirmToggle = document.getElementById('confirm-pwtoggle');
  const termsWrap = document.getElementById('terms-wrap');
  const agreeTerms = document.getElementById('agree-terms');
  const authFine = document.getElementById('auth-fine');
  const submitBtn = document.getElementById('submit-btn');
  const errBox = document.getElementById('err');
  const forgotRow = document.getElementById('forgot-row');

  const rLen = document.getElementById('r-len');
  const rUp = document.getElementById('r-up');
  const rLow = document.getElementById('r-low');
  const rSpec = document.getElementById('r-spec');

  function checkPasswordRules(val) {
    const checks = {
      len: val.length >= 8,
      up: /[A-Z]/.test(val),
      low: /[a-z]/.test(val),
      spec: /[^A-Za-z0-9]/.test(val)
    };
    rLen.classList.toggle('ok', checks.len);
    rUp.classList.toggle('ok', checks.up);
    rLow.classList.toggle('ok', checks.low);
    rSpec.classList.toggle('ok', checks.spec);
    return checks.len && checks.up && checks.low && checks.spec;
  }

  function syncConfirmLock() {
    const isRegister = actionInput.value === 'register';
    const valid = checkPasswordRules(pwInput.value);
    if (isRegister && valid) {
      confirmInput.disabled = false;
      confirmToggle.disabled = false;
      confirmInput.required = true;
      confirmInput.placeholder = 'Re-enter your password';
    } else {
      confirmInput.disabled = true;
      confirmToggle.disabled = true;
      confirmInput.required = false;
      confirmInput.value = '';
      confirmInput.type = 'password';
      confirmToggle.textContent = 'Show';
      confirmInput.placeholder = 'Meet password rules first';
    }
  }

  function syncSubmitState() {
    const isRegister = actionInput.value === 'register';
    submitBtn.disabled = isRegister && !agreeTerms.checked;
  }

  pwInput.addEventListener('input', syncConfirmLock);
  agreeTerms.addEventListener('change', syncSubmitState);

  function setMode(mode) {
    if (actionInput.value === mode) return;
    const isReg = mode === 'register';
    actionInput.value = mode;

    // Clear all typed inputs and reset visibility toggles on tab switch
    nameInput.value = '';
    emailInput.value = '';
    pwInput.value = '';
    pwInput.type = 'password';
    pwToggle.textContent = 'Show';
    pwToggle.setAttribute('aria-label', 'Show password');
    errBox.textContent = '';

    tabLogin.classList.toggle('on', !isReg);
    tabLogin.setAttribute('aria-pressed', String(!isReg));
    tabRegister.classList.toggle('on', isReg);
    tabRegister.setAttribute('aria-pressed', String(isReg));

    titleEl.textContent = isReg ? 'Join the crew.' : 'Ready to move?';
    subEl.textContent = isReg ? 'Set up your profile to get a plan built around you.' : 'Log in to see your plan and progress.';
    submitBtn.textContent = isReg ? 'Create account' : 'Log in';

    nameWrap.hidden = !isReg;
    nameInput.required = isReg;
    rulesList.hidden = !isReg;
    confirmWrap.hidden = !isReg;
    termsWrap.hidden = !isReg;
    agreeTerms.checked = false;
    agreeTerms.required = isReg;
    if (authFine) authFine.hidden = isReg;
    forgotRow.hidden = isReg;                 // "Forgot password?" only on Log in
    pwInput.autocomplete = isReg ? 'new-password' : 'current-password';
    pwInput.placeholder = isReg ? 'Min 8 chars, upper, lower & symbol' : 'Enter your password';

    syncConfirmLock();
    syncSubmitState();
    [nameWrap, rulesList, confirmWrap, termsWrap, forgotRow, authFine].forEach((e) => {   // fade in whatever just appeared
      if (e && !e.hidden) { e.classList.remove('fadein'); void e.offsetWidth; e.classList.add('fadein'); }
    });
  }

  tabLogin.addEventListener('click', () => setMode('login'));
  tabRegister.addEventListener('click', () => setMode('register'));

  function bindToggle(btn, input) {
    btn.addEventListener('click', () => {
      if (input.disabled) return;
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.textContent = show ? 'Hide' : 'Show';
      btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    });
  }
  bindToggle(pwToggle, pwInput);
  bindToggle(confirmToggle, confirmInput);

  form.addEventListener('submit', (e) => {
    if (actionInput.value === 'register') {
      if (!checkPasswordRules(pwInput.value)) {
        e.preventDefault();
        errBox.textContent = 'Password must be at least 8 characters with 1 uppercase, 1 lowercase, and 1 special character.';
        pwInput.focus();
        return;
      }
      if (pwInput.value !== confirmInput.value) {
        e.preventDefault();
        errBox.textContent = 'Passwords do not match.';
        confirmInput.focus();
        return;
      }
      if (!agreeTerms.checked) {
        e.preventDefault();
        errBox.textContent = 'Please agree to the Terms of Service and Privacy Policy to create an account.';
        agreeTerms.focus();
      }
    }
  });

  syncConfirmLock();
  syncSubmitState();

  /* ---------- Forgot password flow ---------- */
  const resetForm = document.getElementById('reset');
  const resetEmail = document.getElementById('reset-email');
  const resetMsg = document.getElementById('reset-msg');
  const resetBtn = document.getElementById('reset-btn');
  const resetTitle = document.getElementById('reset-title');
  const forgotLink = document.getElementById('forgot-link');
  const backLogin = document.getElementById('back-login');

  function showView(view) {
    const reset = view === 'reset';
    form.hidden = reset;
    resetForm.hidden = !reset;
    const el = reset ? resetForm : form;
    el.classList.remove('enter');
    void el.offsetWidth;                       // restart the fade-in
    el.classList.add('enter');
    if (reset) {
      resetEmail.value = emailInput.value;     // carry over what they typed
      resetMsg.textContent = '';
      resetBtn.textContent = 'Send reset link';
      (resetEmail.value ? resetTitle : resetEmail).focus();
    } else {
      forgotLink.focus();
    }
  }
  forgotLink.addEventListener('click', () => showView('reset'));
  backLogin.addEventListener('click', () => showView('login'));

  /* TODO (backend): add a POST /forgot-password route that emails a reset link,
     then uncomment the fetch below. It should always return 200, whether or not
     the email exists, so the form can't be used to discover accounts. */
  async function requestPasswordReset(email) {
    // const res = await fetch('/forgot-password', {
    //   method: 'POST',
    //   headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    //   body: new URLSearchParams({ email })
    // });
    // return res.ok;
    return true; // placeholder: pretend it worked
  }

  resetForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    resetBtn.disabled = true;
    try {
      const ok = await requestPasswordReset(resetEmail.value.trim());
      resetMsg.textContent = ok
        ? 'If an account exists for ' + resetEmail.value.trim() + ', a reset link is on its way.'
        : 'Could not send the link. Try again in a moment.';
      resetBtn.textContent = ok ? 'Resend link' : 'Send reset link';
    } finally {
      resetBtn.disabled = false;
    }
  });

  /* ---------- Same card height in both modes, so the stage never jumps ----------
     Measures the (taller) Sign up layout on a hidden clone and locks both cards to it (desktop only). */
  const wide = matchMedia('(min-width: 861px)');
  function lockHeight() {
    form.style.minHeight = resetForm.style.minHeight = '';
    if (!wide.matches) return;
    const c = form.cloneNode(true), q = (id) => c.querySelector('#' + id);
    ['name-wrap', 'pw-rules', 'confirm-wrap', 'terms-wrap'].forEach((id) => {
      if (q(id)) q(id).hidden = false;
    });
    q('forgot-row').hidden = true;
    if (q('auth-fine')) q('auth-fine').hidden = true;
    q('auth-title').textContent = 'Join the crew.';
    q('auth-sub').textContent = 'Set up your profile to get a plan built around you.';
    Object.assign(c.style, { position: 'absolute', visibility: 'hidden', left: '-9999px', minHeight: '0', width: form.parentNode.offsetWidth + 'px' });
    form.parentNode.appendChild(c);
    const h = Math.max(c.offsetHeight, form.offsetHeight);
    c.remove();
    form.style.minHeight = resetForm.style.minHeight = h + 'px';
  }
  let lockTimer;
  const relock = (ms) => { clearTimeout(lockTimer); lockTimer = setTimeout(lockHeight, ms); };
  lockHeight();
  if (document.fonts) document.fonts.ready.then(lockHeight);
  addEventListener('resize', () => relock(120));
  new MutationObserver(() => relock(60)).observe(document.documentElement, { attributes: true });   // text size / spacing options

  /* ---------- Social login (GitHub OAuth) ---------- */
  window.handleSocialLogin = function (provider) {
    if (provider !== 'github') return;
    if (actionInput.value === 'register' && !agreeTerms.checked) {
      errBox.textContent = 'Please agree to the Terms of Service and Privacy Policy first.';
      agreeTerms.focus();
      return;
    }
    window.location.href = '/auth/github';
  };
  window.handleSocialAuth = window.handleSocialLogin;   // alias
  document.querySelectorAll('.social [data-provider]').forEach((b) =>
    b.addEventListener('click', () => window.handleSocialLogin(b.dataset.provider))
  );

  /* ---------- Terms of Service & Privacy Policy overlay ---------- */
  const legalModal = document.getElementById('legal-modal');
  const legalTitle = document.getElementById('legal-title');
  const legalBody = document.getElementById('legal-body');
  const legalClose = document.getElementById('legal-close');
  const legalDone = document.getElementById('legal-done');
  const docTerms = document.getElementById('doc-terms');
  const docPrivacy = document.getElementById('doc-privacy');
  const tabTerms = document.getElementById('tab-terms');
  const tabPrivacy = document.getElementById('tab-privacy');
  let lastLegalTrigger = null;

  function setLegalDoc(doc) {
    const isPrivacy = doc === 'privacy';
    legalTitle.textContent = isPrivacy ? 'Privacy Policy' : 'Terms of Service';
    docTerms.hidden = isPrivacy;
    docPrivacy.hidden = !isPrivacy;
    tabTerms.setAttribute('aria-selected', String(!isPrivacy));
    tabPrivacy.setAttribute('aria-selected', String(isPrivacy));
    legalBody.scrollTop = 0;
  }

  function openLegalModal(doc, trigger) {
    lastLegalTrigger = trigger || document.activeElement;
    setLegalDoc(doc);
    legalModal.hidden = false;
    document.body.style.overflow = 'hidden';
    legalTitle.focus();
  }

  function closeLegalModal() {
    if (legalModal.hidden) return;
    legalModal.hidden = true;
    document.body.style.overflow = '';
    if (lastLegalTrigger && typeof lastLegalTrigger.focus === 'function') {
      lastLegalTrigger.focus();
    }
  }

  document.querySelectorAll('.legal-link').forEach((link) => {
    link.addEventListener('click', (e) => {
      e.preventDefault();
      openLegalModal(link.dataset.legal, link);
    });
  });

  tabTerms.addEventListener('click', () => setLegalDoc('terms'));
  tabPrivacy.addEventListener('click', () => setLegalDoc('privacy'));
  legalClose.addEventListener('click', closeLegalModal);
  legalDone.addEventListener('click', closeLegalModal);

  legalModal.addEventListener('click', (e) => {
    if (e.target === legalModal) closeLegalModal();
  });

  document.addEventListener('keydown', (e) => {
    if (legalModal.hidden) return;
    if (e.key === 'Escape') {
      closeLegalModal();
    } else if (e.key === 'Tab') {
      const focusables = [tabTerms, tabPrivacy, legalClose, legalDone];
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    }
  });

  /* ---------- Interactive lifting stage: articulated SVG rig + state machine ----------
     States: entering -> ready -> (lifting) -> lifted <-> (repping) -> (putting) -> (tracking) -> ready
     Each frame, joint angles come from 2-bone IK, so feet stay planted and hands stay on the bar. */
  (function () {
    const $ = (id) => document.getElementById(id), NS = 'http://www.w3.org/2000/svg';
    const stage = $('stage'), btn = $('lift-btn'), man = $('man'), bar = $('bar'), tilt = $('bar-tilt'), arrows = $('arrows'),
      wlabel = $('wlabel'), cueTxt = $('cue-txt'), stats = $('stats'), putdown = $('putdown'), bump = $('bump'), pr = $('prtxt'),
      plates = stage.querySelectorAll('.px');
    const RM = matchMedia('(prefers-reduced-motion: reduce)').matches || document.documentElement.dataset.motion === 'reduce';
    const SP = RM ? 0.2 : 1, BARX = 250, WEIGHTS = [5, 10, 15, 20];
    const say = (m) => window.announce && window.announce(m);

    /* ---- rig: nested <g> joints. Each limb = upper group (rotates at its joint) containing a lower group (rotates at the elbow/knee) ---- */
    const el = (p, t, a) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); p.appendChild(e); return e; };
    function limb(p, l1, l2) { const a = el(p, 'g'); el(a, 'line', { y2: l1 }); const b = el(a, 'g'); el(b, 'line', { y2: l2 }); return { a, b, l1 }; }
    const torso = el(man, 'line', {});
    el(man, 'line', { x1: -7, x2: 7 });                                   // pelvis
    const legW = [el(man, 'g', { transform: 'translate(-7 0)' }), el(man, 'g', { transform: 'translate(7 0)' })];
    const legs = [limb(legW[0], 40, 40), limb(legW[1], 40, 40)];
    const sh = el(man, 'g');
    el(sh, 'line', { x1: -12, x2: 12 });                                  // shoulders
    const armW = [el(sh, 'g', { transform: 'translate(-12 0)' }), el(sh, 'g', { transform: 'translate(12 0)' })];
    const arms = [limb(armW[0], 34, 32), limb(armW[1], 34, 32)];
    const headG = el(sh, 'g'); el(headG, 'line', { y2: -11 }); el(headG, 'circle', { cy: -26, r: 15 });
    const phn = el(arms[1].b, 'g'); el(phn, 'rect', { x: -8, y: 20, width: 16, height: 26, rx: 3 }); el(phn, 'rect', { class: 'scr', x: -5, y: 24, width: 10, height: 16, rx: 1.5 });

    /* 2-bone IK in local space (joint at 0,0). `out` picks the bend side: elbow/knee ends up toward +x (out=1) or -x (out=-1). */
    function ik(tx, ty, a, b, out) {
      let d = Math.hypot(tx, ty); d = Math.min(Math.max(d, Math.abs(a - b) + .1), a + b - .1);
      const base = Math.atan2(ty, tx), A = Math.acos(Math.max(-1, Math.min(1, (a * a + d * d - b * b) / (2 * a * d))));
      const u1 = base - A, u2 = base + A, u = out * Math.cos(u1) > out * Math.cos(u2) ? u1 : u2;
      const ex = a * Math.cos(u), ey = a * Math.sin(u);
      let r = Math.atan2(d * Math.sin(base) - ey, d * Math.cos(base) - ex) - u; r = Math.atan2(Math.sin(r), Math.cos(r));
      return [(u - Math.PI / 2) * 57.2958, r * 57.2958];
    }

    /* ---- poses (numbers get tweened). Feet/hands are offsets from body x; y values are absolute. ---- */
    const P = (b, x) => Object.assign({}, b, x);
    const STAND = { x: 100, hy: 174, tor: 1, lfx: -14, lfy: 252, rfx: 16, rfy: 252, hlx: -26, hly: 184, hrx: 26, hry: 184, grip: 0, nod: 0, phone: 0, tap: 0, walk: 0, breath: 1, wob: 0 };
    const BEHIND = P(STAND, { x: BARX, hy: 170, lfy: 248, rfy: 248, hly: 180, hry: 180 });
    const CROUCH = P(BEHIND, { hy: 210, tor: .7, lfx: -38, rfx: 38, hly: 222, hry: 222, grip: 1, breath: 0 });
    const RACK = P(BEHIND, { hy: 176, lfx: -18, rfx: 18, grip: 1, breath: 0 });
    const OVER = P(RACK, { hy: 174 });
    const DIP = P(RACK, { hy: 190, tor: .97, lfx: -26, rfx: 26 });
    const PHONE = P(BEHIND, { hlx: 6, hly: 150, hrx: 22, hry: 146, nod: 1, phone: 1, tap: 1 });
    const FLOOR_BAR = { bx: BARX, by: 236, br: 0 };
    const S = P(P(STAND, FLOOR_BAR), { x: -110, walk: 1 });

    const eio = (k) => k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
    const eo = (k) => 1 - Math.pow(1 - k, 3);
    const eob = (k) => 1 + 2.7 * Math.pow(k - 1, 3) + 1.7 * Math.pow(k - 1, 2);
    let T = 0, last = null, waits = [];   // virtual clock: only advances on frames the person actually sees
    let tw = null, dirSign = 1, wi = 0, reps = 0, sets = 0, st = 'entering';
    const to = (t, d, e = eio) => new Promise((r) => { const a = {}; for (const k in t) a[k] = S[k]; tw = { a, t, t0: T, d: d * 1000 * SP, e, r }; });
    const wait = (s) => new Promise((r) => waits.push({ t: T + s * 1000 * SP, r }));

    function draw(now) {
      const m = S, w = m.walk, gait = m.x * .11, amp = 1.5 + WEIGHTS[wi] * .3;
      const br = m.br + (RM ? 0 : m.wob * amp * Math.sin(now / 230)), rad = br * Math.PI / 180;
      const hy = m.hy + (RM ? 0 : m.breath * 1.3 * Math.sin(now / 650)) - w * 3 * Math.abs(Math.sin(gait));
      const L = 56 * m.tor;
      man.setAttribute('transform', `translate(${m.x} ${hy})`);
      torso.setAttribute('y2', -L); sh.setAttribute('transform', `translate(0 ${-L})`);
      headG.setAttribute('transform', `translate(0 ${m.nod * 3}) rotate(${m.nod * -12})`);
      [-1, 1].forEach((s, i) => {
        const ph = gait + (s > 0 ? Math.PI : 0);
        const fx = m.x + (s < 0 ? m.lfx : m.rfx) + w * 14 * Math.sin(ph);
        const fy = (s < 0 ? m.lfy : m.rfy) - w * 9 * Math.max(0, Math.cos(ph));
        let [a, b] = ik(fx - m.x - s * 7, fy - hy, 40, 40, w > .3 ? dirSign : s);
        legs[i].a.setAttribute('transform', `rotate(${a})`); legs[i].b.setAttribute('transform', `translate(0 40) rotate(${b})`);
        let hx = m.x + (s < 0 ? m.hlx : m.hrx) - w * 14 * Math.sin(ph), hyy = (s < 0 ? m.hly : m.hry) + (s < 0 ? m.tap * 3 * Math.sin(now / 90) : 0);
        hx += (m.bx + s * 24 * Math.cos(rad) - hx) * m.grip; hyy += (m.by + s * 24 * Math.sin(rad) - hyy) * m.grip;   // blend to the bar grip
        [a, b] = ik(hx - m.x - s * 12, hyy - (hy - L), 34, 32, s);
        arms[i].a.setAttribute('transform', `rotate(${a})`); arms[i].b.setAttribute('transform', `translate(0 34) rotate(${b})`);
      });
      bar.setAttribute('transform', `translate(${m.bx} ${m.by})`); tilt.setAttribute('transform', `rotate(${br})`);
      arrows.style.opacity = m.wob;
      phn.setAttribute('transform', `translate(0 32) scale(${m.phone}) translate(0 -32)`); phn.style.opacity = m.phone;
    }
    function loop(now) {
      T += last == null ? 0 : Math.min(now - last, 50); last = now;
      waits = waits.filter((w) => T < w.t || (w.r(), false));
      if (tw) { const k = Math.min(1, (T - tw.t0) / tw.d), f = tw.e(k); for (const i in tw.t) S[i] = tw.a[i] + (tw.t[i] - tw.a[i]) * f; if (k >= 1) { const r = tw.r; tw = null; r(); } }
      draw(now); requestAnimationFrame(loop);
    }

    /* ---- UI ---- */
    function ui() {
      const w = WEIGHTS[wi], live = st === 'ready' || st === 'lifted';
      stage.dataset.state = st === 'ready' || st === 'lifted' || st === 'entering' ? st : 'busy';
      wlabel.textContent = w + ' kg';
      plates.forEach((p, i) => p.classList.toggle('on', w >= 10 + 5 * i));
      stats.textContent = w + ' kg \u00b7 ' + reps + (reps === 1 ? ' rep' : ' reps');
      cueTxt.textContent = st === 'lifted' ? 'Tap for a rep' : sets ? 'Tap to lift again' : 'Tap to lift';
      btn.setAttribute('aria-disabled', String(!live));
      btn.setAttribute('aria-label', st === 'ready' ? 'Lift the ' + w + ' kilogram barbell' : st === 'lifted' ? 'Do a rep. ' + w + ' kilograms, ' + reps + (reps === 1 ? ' rep' : ' reps') : 'Lifter is moving');
      putdown.hidden = st !== 'lifted'; bump.hidden = !(st === 'ready' && sets && wi < WEIGHTS.length - 1);
    }
    const pop = () => { stats.classList.remove('pop'); void stats.offsetWidth; stats.classList.add('pop'); };

    /* ---- sequences ---- */
    async function enter() {
      if (RM) { Object.assign(S, STAND, { x: 100, walk: 0 }); stage.classList.add('here'); st = 'ready'; ui(); return; }
      await wait(2.5);                                        // empty stage first, then he walks in from the left
      stage.classList.add('here');
      await to(P(STAND, { x: 100, walk: 1 }), 2.2, eo); await to({ walk: 0 }, .3);
      st = 'ready'; ui();
    }
    async function lift() {
      st = 'lifting'; ui();
      if (Math.abs(S.x - BARX) > 2) { await to(P(BEHIND, { x: BARX, walk: 1 }), 1.2); await to({ walk: 0 }, .2); }   // step behind the bar
      await to(P(CROUCH, FLOOR_BAR), .75);                    // deep crouch, hands on the bar
      await to(P(RACK, { by: 126 }), .7);                     // drive up to the chest
      await to(P(OVER, { by: 66 }), .6, eob);                 // press overhead
      reps = 1; st = 'lifted'; ui(); pop(); say('Lifted. ' + WEIGHTS[wi] + ' kilograms, 1 rep.');
      to({ wob: 1 }, .8);
    }
    async function rep() {
      st = 'repping'; ui(); await to({ wob: 0 }, .15);
      await to(P(DIP, { by: 126 }), .45);                     // lower to the rack with knee and elbow flexion
      await to(P(OVER, { by: 66 }), .55, eob);                // press back up
      reps++; st = 'lifted'; ui(); pop(); say(reps + ' reps.');
      to({ wob: 1 }, 1);                                      // wobble settles back in
    }
    async function putDown() {
      st = 'putting'; ui(); btn.focus();
      await to({ wob: 0 }, .2); await to(P(RACK, { by: 126 }), .5);
      await to(P(CROUCH, FLOOR_BAR), .7);                     // lower under control
      await to(P(BEHIND, FLOOR_BAR), .6);                     // let go and stand
      await to(PHONE, .6);                                    // pull out the phone
      pr.classList.remove('show'); void pr.getBoundingClientRect(); pr.classList.add('show');
      st = 'tracking'; say('Tracking your set. New PR?'); await wait(2.6);
      await to(P(BEHIND, { phone: 0, tap: 0, nod: 0 }), .4);
      sets++; reps = 0; dirSign = -1;
      await to(P(STAND, { x: 100, walk: 1 }), 1.2); await to({ walk: 0 }, .25); dirSign = 1;   // walk back beside the bar
      st = 'ready'; ui(); btn.focus();
    }

    btn.addEventListener('click', () => { if (st === 'ready') lift(); else if (st === 'lifted') rep(); });
    putdown.addEventListener('click', () => { if (st === 'lifted') putDown(); });
    bump.addEventListener('click', () => { if (st === 'ready' && wi < WEIGHTS.length - 1) { wi++; ui(); say('Weight set to ' + WEIGHTS[wi] + ' kilograms.'); } });
    ui(); requestAnimationFrame(loop); enter();
  })();
})();
/* WorkThis · calculator.js
   Moved out of webpages/calculator.html so the HTML stays short. Loaded with `defer` at the end of <body>. */
(function() {
  const wIn = document.getElementById('w-in');
  const hIn = document.getElementById('h-in');
  const live = document.getElementById('live');
  const form = document.getElementById('bmi');
  const btn = document.getElementById('calc-btn');

  const getCat = b => b < 18.5 ? 'Underweight' : b < 25 ? 'Normal weight' : b < 30 ? 'Overweight' : 'Obese';

  function updatePreview() {
    const w = parseFloat(wIn.value);
    const h = parseFloat(hIn.value);
    const b = (w > 0 && h > 0) ? w / ((h / 100) ** 2) : null;
    const c = b ? getCat(b) : null;
    live.textContent = b ? `BMI preview: ${b.toFixed(1)} (${c})` : '';
    document.querySelectorAll('.ranges li').forEach(li => {
      const on = li.dataset.cat === c;
      li.classList.toggle('me', on);
      li.querySelector('.you').hidden = !on;
    });
  }

  wIn.addEventListener('input', updatePreview);
  hIn.addEventListener('input', updatePreview);
  form.addEventListener('submit', () => {
    btn.disabled = true;
    btn.textContent = 'Generating preview...';
  });
  updatePreview();
})();

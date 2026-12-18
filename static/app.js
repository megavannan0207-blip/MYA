// Smooth UI helpers (+ phone menu, responsive table labels) (no libraries): reveal, count-up, animated bars, ripple, page fade, tally.
document.addEventListener('DOMContentLoaded', () => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // 0) phone menu + responsive tables (labels shown on small screens)
  const mb = document.querySelector('.menu-btn'), links = document.querySelector('nav .links');
  if (mb && links) {
    const setMenu = open => { links.classList.toggle('open', open); mb.setAttribute('aria-expanded', open); mb.querySelector('.mb-t').textContent = open ? 'Close' : 'Menu'; };
    mb.addEventListener('click', e => { e.stopPropagation(); setMenu(!links.classList.contains('open')); });
    document.addEventListener('click', e => { if (!links.contains(e.target) && !mb.contains(e.target)) setMenu(false); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') setMenu(false); });
    links.addEventListener('click', e => { if (e.target.closest('a')) setMenu(false); });
  }
  document.querySelectorAll('table:not(.cal):not(.tt)').forEach(t => {
    const heads = [...t.querySelectorAll('tr:first-child th')].map(h => h.textContent.trim());
    t.querySelectorAll('tr').forEach(tr => [...tr.children].forEach((td, i) => { if (td.tagName === 'TD') td.dataset.label = heads[i] || ''; }));
    if (!t.parentElement.classList.contains('table-wrap')) {
      const w = document.createElement('div'); w.className = 'table-wrap'; t.parentNode.insertBefore(w, t); w.appendChild(t);
    }
  });

  // 1) cards fade/slide in one after another
  const io = new IntersectionObserver((entries) => {
    entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
  }, { threshold: 0.08 });
  document.querySelectorAll('.card').forEach((el, i) => {
    el.classList.add('reveal'); el.style.transitionDelay = Math.min(i * 70, 350) + 'ms'; io.observe(el);
  });

  // 2) big percentages count up
  document.querySelectorAll('.big').forEach(el => {
    const target = parseFloat(el.textContent); if (isNaN(target) || reduce) return;
    const suffix = el.textContent.replace(/[0-9.\-]/g, ''), t0 = performance.now(), dur = 1100;
    (function tick(t) {
      const p = Math.min((t - t0) / dur, 1), v = target * (1 - Math.pow(1 - p, 3));
      el.textContent = v.toFixed(1) + suffix; if (p < 1) requestAnimationFrame(tick);
    })(t0);
  });

  // 3) progress bars grow from 0
  document.querySelectorAll('.bar > div').forEach(b => {
    const w = b.style.width; b.style.width = '0'; setTimeout(() => b.style.width = w, 250);
  });

  // 4) calendar days pop in
  document.querySelectorAll('.cal td').forEach((td, i) => {
    if (td.textContent.trim()) { td.classList.add('pop'); td.style.animationDelay = (i * 14) + 'ms'; }
  });

  // 5) ripple on buttons
  document.addEventListener('click', e => {
    const b = e.target.closest('button, .btn'); if (!b) return;
    const r = b.getBoundingClientRect(), s = document.createElement('span'), d = Math.max(r.width, r.height);
    s.className = 'ripple'; s.style.cssText = `width:${d}px;height:${d}px;left:${e.clientX - r.left - d / 2}px;top:${e.clientY - r.top - d / 2}px`;
    b.appendChild(s); setTimeout(() => s.remove(), 600);
  });

  // 6) active nav link + fade between pages
  document.querySelectorAll('nav .links a').forEach(a => { const h = a.getAttribute('href'); if (h === location.pathname && !h.includes('#')) a.classList.add('active'); });
  document.addEventListener('click', e => {
    const a = e.target.closest('a[href^="/"]');
    if (!a || e.ctrlKey || e.metaKey || a.target) return;
    if (a.pathname === location.pathname && a.hash) return;   // same-page anchor (e.g. Attendance): just scroll
    e.preventDefault(); document.body.classList.add('leaving'); setTimeout(() => location.href = a.href, 220);
  });
  window.addEventListener('pageshow', () => document.body.classList.remove('leaving'));

  // 7) flash messages fade out
  document.querySelectorAll('.flash').forEach(f => setTimeout(() => { f.classList.add('hide'); setTimeout(() => f.remove(), 600); }, 4500));

  // 8) live Present/Absent tally on the staff attendance sheet
  const tally = document.getElementById('tally');
  if (tally) {
    const upd = () => {
      const c = v => document.querySelectorAll('input[type=radio][value=' + v + ']:checked').length;
      tally.innerHTML = `<span class="chip">Present <b>${c('P')}</b></span><span class="chip">Absent <b>${c('A')}</b></span><span class="chip">Not marked <b>${c('-')}</b></span>`;
    };
    document.addEventListener('change', upd); document.addEventListener('click', () => setTimeout(upd, 0)); upd();
  }

  // 9) loading spinner on submit + show/hide password
  document.addEventListener('submit', e => { if (e.submitter) e.submitter.classList.add('loading'); });
  window.addEventListener('pageshow', () => document.querySelectorAll('.loading').forEach(b => b.classList.remove('loading')));
  const eye = document.querySelector('.eye');
  if (eye) eye.addEventListener('click', () => {
    const p = document.getElementById('p'), show = p.type === 'password';
    p.type = show ? 'text' : 'password'; eye.firstChild.nodeValue = show ? 'Hide' : 'Show';
  });

  // 10) staff attendance sheet: row turns green (Present) / red (Absent) instantly
  const paintRows = () => document.querySelectorAll('table tr').forEach(tr => {
    const r = tr.querySelector('input[type=radio][name^="s_"]:checked'); if (!r) return;
    tr.classList.toggle('yes', r.value === 'P'); tr.classList.toggle('no', r.value === 'A');
  });
  document.addEventListener('change', paintRows); document.addEventListener('click', () => setTimeout(paintRows, 0)); paintRows();
});



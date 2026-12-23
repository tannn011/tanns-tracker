/* Tann's Tracker — small progressive-enhancement layer.
   No framework, no build step. Everything degrades gracefully. */
(function () {
  'use strict';

  var body = document.body;
  var desktop = window.matchMedia('(min-width: 992px)');

  function isTyping(el) {
    if (!el) return false;
    var tag = (el.tagName || '').toLowerCase();
    return tag === 'input' || tag === 'textarea' || tag === 'select' || el.isContentEditable;
  }

  /* ---------- Sidebar ---------- */
  var collapseBtns = document.querySelectorAll('[data-sidebar-collapse]');
  var toggleBtn = document.getElementById('sidebarToggle');
  var overlay = document.querySelector('[data-sidebar-close]');

  if (desktop.matches && localStorage.getItem('tt-sidebar') === 'collapsed') {
    body.classList.add('sidebar-collapsed');
  }

  collapseBtns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      var collapsed = body.classList.toggle('sidebar-collapsed');
      localStorage.setItem('tt-sidebar', collapsed ? 'collapsed' : 'open');
    });
  });

  function setMobileSidebar(open) {
    body.classList.toggle('sidebar-open', open);
    if (toggleBtn) toggleBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  if (toggleBtn) {
    toggleBtn.addEventListener('click', function () {
      setMobileSidebar(!body.classList.contains('sidebar-open'));
    });
  }
  if (overlay) overlay.addEventListener('click', function () { setMobileSidebar(false); });

  document.querySelectorAll('.sidebar .nav-link, .sidebar-promo').forEach(function (link) {
    link.addEventListener('click', function () {
      if (!desktop.matches) setMobileSidebar(false);
    });
  });

  /* ---------- Keyboard shortcuts ---------- */
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') setMobileSidebar(false);

    if (event.key === '/' && !isTyping(event.target)) {
      var search = document.querySelector('.topbar-search input');
      if (search) {
        event.preventDefault();
        search.focus();
        search.select();
      }
    }
  });

  /* ---------- Flash toasts ---------- */
  document.querySelectorAll('.toast-flash').forEach(function (el) {
    if (!window.bootstrap) return;
    var delay = parseInt(el.getAttribute('data-delay') || '5500', 10);
    window.bootstrap.Toast.getOrCreateInstance(el, { delay: delay, autohide: true }).show();
  });

  /* ---------- Confirm destructive actions ---------- */
  document.querySelectorAll('[data-confirm]').forEach(function (el) {
    el.addEventListener('click', function (event) {
      if (!window.confirm(el.getAttribute('data-confirm'))) {
        event.preventDefault();
        event.stopPropagation();
      }
    });
  });

  /* ---------- Demo account fill (login) ---------- */
  document.querySelectorAll('[data-demo-email]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var form = document.querySelector('.auth-form');
      if (!form) return;
      var email = form.querySelector('input[name="email"]');
      var password = form.querySelector('input[name="password"]');
      if (email) email.value = btn.getAttribute('data-demo-email');
      if (password) password.value = btn.getAttribute('data-demo-password') || 'Demo@1234';
      btn.classList.add('is-filled');
      window.setTimeout(function () { btn.classList.remove('is-filled'); }, 900);
      var submit = form.querySelector('button[type="submit"]');
      if (submit) submit.focus();
    });
  });

  /* ---------- Show / hide password ---------- */
  document.querySelectorAll('[data-toggle-password]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var input = btn.closest('.input-icon') && btn.closest('.input-icon').querySelector('input');
      if (!input) return;
      var showing = input.type === 'password';
      input.type = showing ? 'text' : 'password';
      btn.innerHTML = showing ? '<i class="bi bi-eye-slash"></i>' : '<i class="bi bi-eye"></i>';
      btn.setAttribute('aria-label', showing ? 'Hide password' : 'Show password');
    });
  });

  /* ---------- Auto-submit filters ---------- */
  document.querySelectorAll('[data-autosubmit]').forEach(function (el) {
    el.addEventListener('change', function () {
      if (!el.form) return;
      if (el.form.requestSubmit) el.form.requestSubmit();
      else el.form.submit();
    });
  });

  /* ---------- Generic table quick-filter ---------- */
  document.querySelectorAll('[data-table-filter]').forEach(function (input) {
    var scope = input.closest('[data-filter-scope]') || document;
    var rows = Array.prototype.slice.call(scope.querySelectorAll('tbody tr[data-row]'));
    var empty = scope.querySelector('[data-filter-empty]');
    var count = scope.querySelector('[data-filter-count]');
    if (!rows.length) return;

    function apply() {
      var term = input.value.trim().toLowerCase();
      var shown = 0;
      rows.forEach(function (row) {
        var match = !term || row.textContent.toLowerCase().indexOf(term) !== -1;
        row.hidden = !match;
        if (match) shown++;
      });
      if (empty) empty.hidden = shown !== 0;
      if (count) count.textContent = String(shown);
    }

    input.addEventListener('input', apply);
    apply();
  });

  /* ---------- WhatsApp click-to-chat ---------- */
  document.querySelectorAll('[data-wa-compose]').forEach(function (form) {
    form.addEventListener('submit', function (event) {
      event.preventDefault();
      var select = form.querySelector('select[name="contact_id"]');
      var text = form.querySelector('textarea');
      var phone = select && select.selectedOptions[0]
        ? select.selectedOptions[0].getAttribute('data-phone') : '';
      var digits = (phone || '').replace(/\D/g, '');
      if (!digits || !text || !text.value.trim()) {
        window.alert('Choose a contact and write a message first.');
        return;
      }
      window.open('https://wa.me/' + digits + '?text=' + encodeURIComponent(text.value.trim()),
                  '_blank', 'noopener');
    });
  });

  document.querySelectorAll('[data-wa-fill]').forEach(function (select) {
    select.addEventListener('change', function () {
      var opt = select.selectedOptions[0];
      if (!opt) return;
      var name = formField(select, 'contact_name');
      var phone = formField(select, 'phone');
      if (name) name.value = opt.getAttribute('data-name') || '';
      if (phone) phone.value = opt.getAttribute('data-phone') || '';
    });
  });

  function formField(root, name) {
    var form = root.closest('form');
    return form ? form.querySelector('[name="' + name + '"]') : null;
  }

  /* ---------- Chart.js defaults ---------- */
  if (window.Chart) {
    window.Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    window.Chart.defaults.font.size = 11;
    window.Chart.defaults.color = '#8b93a1';
    window.Chart.defaults.plugins.legend.labels.usePointStyle = true;
    window.Chart.defaults.plugins.legend.labels.boxWidth = 8;
    window.Chart.defaults.plugins.legend.labels.boxHeight = 8;
    window.Chart.defaults.plugins.legend.labels.padding = 12;
    window.Chart.defaults.plugins.tooltip.backgroundColor = '#1f2937';
    window.Chart.defaults.plugins.tooltip.padding = 10;
    window.Chart.defaults.plugins.tooltip.cornerRadius = 8;
    window.Chart.defaults.plugins.tooltip.displayColors = false;
  }
})();

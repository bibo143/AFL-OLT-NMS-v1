// Minimal login overlay. Shown when no token is present.
// Exposes window.OLTApp.requireAuth() returning a promise.
(function () {
  const overlay = ensureOverlay();
  const form = overlay.querySelector('form');
  const errEl = overlay.querySelector('.login-error');
  const userEl = overlay.querySelector('input[name="username"]');
  const passEl = overlay.querySelector('input[name="password"]');

  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    errEl.textContent = '';
    try {
      await window.OLTAPI.login(userEl.value.trim(), passEl.value);
      overlay.style.display = 'none';
      window.OLTApp.onAuthed?.();
    } catch (err) {
      errEl.textContent = err.message || 'Login failed';
    }
  });

  function ensureOverlay() {
    let el = document.getElementById('login-overlay');
    if (el) return el;
    el = document.createElement('div');
    el.id = 'login-overlay';
    el.innerHTML = `
      <div class="login-card">
        <h1>OLT NMS</h1>
        <p class="muted">Sign in to continue</p>
        <form>
          <label>Username <input name="username" required autocomplete="username"></label>
          <label>Password <input name="password" type="password" required autocomplete="current-password"></label>
          <button type="submit">Sign in</button>
          <div class="login-error"></div>
        </form>
      </div>`;
    document.body.appendChild(el);
    return el;
  }

  let resolveAuth;
  const ready = new Promise((res) => { resolveAuth = res; });

  window.OLTApp = window.OLTApp || {};
  window.OLTApp.requireAuth = async function () {
    if (window.OLTAPI.session.token) {
      overlay.style.display = 'none';
      resolveAuth(window.OLTAPI.session.user);
      return window.OLTAPI.session.user;
    }
    overlay.style.display = 'flex';
    userEl.focus();
    return ready;
  };
})();

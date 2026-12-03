const $ = (s) => document.querySelector(s);

initSpaceCanvas('#universe', true);

let mode = 'login';

function setMode(nextMode) {
  mode = nextMode === 'register' ? 'register' : 'login';
  const isReg = mode === 'register';
  const nameField = $('#nameField');
  const nameInput = $('#loginName');

  nameField.classList.toggle('hidden', !isReg);
  nameInput.required = isReg;

  $('#loginHeading').textContent = isReg ? 'Register' : 'Login';
  $('#loginSubmitBtn').textContent = isReg ? 'Register' : 'Log in';
  $('#switchPrompt').textContent = isReg ? 'Already have an account?' : "Don't have an account?";
  $('#switchAuthBtn').textContent = isReg ? 'Login' : 'Register';
  $('#loginPassword').autocomplete = isReg ? 'new-password' : 'current-password';
  $('#loginError').textContent = '';
}

const params = new URLSearchParams(window.location.search);
if (window.location.pathname === '/register' || params.get('mode') === 'register') {
  setMode('register');
} else {
  setMode('login');
}

const savedEmail = localStorage.getItem('fp_saved_email');
if (savedEmail && $('#loginEmail')) {
  $('#loginEmail').value = savedEmail;
}

$('#switchAuthBtn').onclick = () => setMode(mode === 'login' ? 'register' : 'login');

$('#togglePwdBtn').onclick = () => {
  const inp = $('#loginPassword');
  inp.type = inp.type === 'password' ? 'text' : 'password';
};

$('#loginForm').onsubmit = async (e) => {
  e.preventDefault();
  const btn = $('#loginSubmitBtn');
  const errBox = $('#loginError');
  errBox.textContent = '';

  const email = $('#loginEmail').value.trim();
  const password = $('#loginPassword').value;
  const name = $('#loginName').value.trim();

  if (mode === 'register' && name.length < 2) {
    errBox.textContent = 'Enter your full name (at least 2 characters).';
    return;
  }
  if (!email || !email.includes('@')) {
    errBox.textContent = 'Enter a valid email address.';
    return;
  }
  if (password.length < 10) {
    errBox.textContent = 'Password must be at least 10 characters.';
    return;
  }

  btn.disabled = true;
  const payload = mode === 'register' ? { name, email, password } : { email, password };

  try {
    const r = await fetch('/api/auth/' + mode, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw Error(d.detail || 'Authentication failed');

    if ($('#rememberMe').checked) localStorage.setItem('fp_saved_email', email);
    else localStorage.removeItem('fp_saved_email');

    localStorage.setItem('fp_token', d.access_token);
    window.location.href = '/';
  } catch (err) {
    errBox.textContent = err.message;
  } finally {
    btn.disabled = false;
  }
};

$('#loginDemoBtn').onclick = async () => {
  const btn = $('#loginDemoBtn');
  const errBox = $('#loginError');
  errBox.textContent = '';
  btn.disabled = true;
  try {
    const r = await fetch('/api/demo/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reset: false }),
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw Error(d.detail || 'Demo login failed');
    localStorage.setItem('fp_token', d.access_token);
    window.location.href = '/';
  } catch (err) {
    errBox.textContent = err.message;
  } finally {
    btn.disabled = false;
  }
};

function login() {
  const role = SS.getItem('enc_role') || 'c', e = SS.getItem('enc_err') || '';
  SS.removeItem('enc_err');
  return `<div class="auth"><div class="art" style="background-image:url(assets/login.jpg)"></div><form id="lf"><h1>${t('login')}</h1>${role=='c'?`<p class="sub">${t('lsub')}</p>`:''}
<div class="seg"><button type="button" data-r="c" class="${role=='c'?'on':''}">${t('cus')}</button><button type="button" data-r="a" class="${role=='a'?'on':''}">${t('adm')}</button></div>
<label>${t('em')}</label><input class="in" name="e" type="email" autocomplete="username"><label>${t('pw')}</label><input class="in" name="p" type="password" autocomplete="current-password">
<div class="rm"><span><input type="checkbox" checked> ${t('rem')}</span><a href="#/forgot">${t('fg')}</a></div><button class="btn" style="width:100%">${t('login')}</button>
${role=='c'?`<div class="or">${t('or')}</div><div class="soc"><button type="button" onclick="toast('Demo only')">Google</button><button type="button" onclick="toast('Demo only')">Apple</button></div>`:''}
${e?`<div class="err">⚠ ${e}</div>`:''}<p class="foot">${t('no')} <a class="lnk" href="#/signup">${t('su')}</a></p></form></div>`
}

function signup() {
  const e = SS.getItem('enc_err') || '';
  SS.removeItem('enc_err');
  return `<div class="auth"><div class="art" style="background-image:url(assets/crowd.jpg)"></div><form id="sf"><h1>${t('reg')}</h1><p class="sub">${t('rsub')}</p>
<label>${t('fn')}</label><input class="in" name="n" placeholder="Nguyễn Văn A"><label>Email</label><input class="in" name="e" placeholder="nguoimua@gmail.com"><label>${t('ph')}</label><input class="in" name="ph" placeholder="0901234567">
<label>${t('pw')}</label><input class="in" name="p" type="password" minlength="8" required><label>${t('cp')}</label><input class="in" name="p2" type="password" minlength="8" required><div id="otpBox" style="display:none"><label>Verification code</label><input class="in" name="otp" inputmode="numeric" maxlength="6" placeholder="6-digit code"></div><br><br><button id="signupSubmit" class="btn" style="width:100%">${t('ca')}</button>
${e?`<div class="err">⚠ ${e}</div>`:''}<p class="foot">${t('has')} <a class="lnk" href="#/login">${t('li')}</a></p></form></div>`
}

function fail(m, su) {
  SS.setItem('enc_err', m);
  route()
}
// Đăng nhập qua API (MySQL). Thành công trả về object user, thất bại ném lỗi.
async function apiLogin(email, password) {
  const res = await fetch('/api/login', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({email, password})
  });
  const json = await res.json().catch(() => ({}));
  if (!res.ok || !json.success) throw new Error(json.message || t('bad'));
  localStorage.setItem('enc_token', json.token);
  const acc = ACCOUNTS.find(a => a.email == json.user.email) || {};
  return {
    email: json.user.email,
    role: json.user.role,
    name: acc.name || json.user.email,
    phone: acc.phone || ''
  };
}

function forgot() {
  return `<div class="auth"><div class="art" style="background-image:url(assets/login.jpg)"></div><form id="ff"><h1>Reset password</h1><p class="sub">Enter your account email. We will send a 6-digit code.</p><label>Email</label><input class="in" name="e" type="email" required><div id="resetBox" style="display:none"><label>Verification code</label><input class="in" name="otp" inputmode="numeric" maxlength="6"><label>New password</label><input class="in" name="p" type="password" minlength="8"></div><br><br><button id="resetSubmit" class="btn" style="width:100%">Send code</button><p class="foot"><a class="lnk" href="#/login">Back to login</a></p></form></div>`
}

async function authPost(url, data) {
  const response = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
  const result = await response.json().catch(() => ({}));
  if (!response.ok || !result.success) throw new Error(result.message || 'Request failed.');
  return result;
}

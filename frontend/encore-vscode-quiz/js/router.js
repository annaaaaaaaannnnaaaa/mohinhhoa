async function route() {
  clearInterval(tmr);
  const h = location.hash.slice(2).split('/');
  const r = h[0] || 'home';
  const A = $('#app');
  const need = ['verify', 'seats', 'checkout', 'success', 'tickets'];
  if (r == 'logout') {
    LS.removeItem('enc_user');
    LS.removeItem('enc_token');
    SS.clear();
    return location.hash = '#/'
  }
  if (r == 'admin') return adRoute(h[1], h[2]);
  holdGuard();
  if (need.includes(r) && !user()) {
    SS.setItem('enc_next', location.hash);
    return location.hash = '#/login'
  }
  try {
    if (['home', 'verify', 'seats', 'checkout', 'success', 'tickets'].includes(r)) await loadPublicConcerts();
    if (r === 'seats' || r === 'checkout') await loadPublicConcertDetail(h[1]);
    A.innerHTML = await ({home, login, signup, forgot, verify, seats, checkout, success, tickets, help}[r] || home)(h[1], h[2]);
    window.scrollTo(0, 0);
    bind(r, h[1])
  } catch (e) {
    console.error(e);
    A.innerHTML = errPage(e)
  }
}

function bind(r, id) {
  if (r == 'home') {
    const go = () => {
      SS.setItem('enc_q', $('#q').value);
      route()
    };
    $('#sq').onclick = go;
    $('#q').onkeydown = e => {
      if (e.key == 'Enter') go()
    }
  }
  if (r == 'login') {
    document.querySelectorAll('.seg button').forEach(b => b.onclick = () => {
      SS.setItem('enc_role', b.dataset.r); route()
    });
    $('#lf').onsubmit = async e => {
     e.preventDefault();
     const f = e.target;
     const previousEmail = user()?.email;
     const role = SS.getItem('enc_role') || 'c';
      let u;
      try {
        u = await apiLogin(f.e.value.trim().toLowerCase(), f.p.value);
      } catch (err) {
        console.error('Login error:', err);
        return fail(err.message || t('bad'));
      }
      if (role == 'c' && u.role != 'Customer') return fail(t('bad'));
      if (role == 'a' && u.role == 'Customer') return fail(t('perm'));
      if (previousEmail !== u.email) {
        SS.removeItem('enc_sel');
      }
      W(LS, 'enc_user', {email: u.email, name: u.name, role: u.role});
            if (u.role === 'Administrator') adLoadConcerts();
      if (u.role != 'Customer') return location.hash = u.role == 'Ticket Checker' ? '#/admin/checkin' : '#/admin';
      const n = SS.getItem('enc_next');
      SS.removeItem('enc_next');
      location.hash = n || '#/'
    }
  }
  if (r == 'signup') {
    let stage = 'details';
    $('#sf').onsubmit = async e => {
      e.preventDefault();
      const f = e.target;
      const em = f.e.value.trim().toLowerCase();
      if (!f.n.value.trim() || !/^\S+@\S+\.\S+$/.test(em) || f.p.value.length < 8) {
      return fail('Check your name, email and password (minimum 8 characters).');
      }
      if (f.p.value !== f.p2.value) return fail(t('mis'));
      const button = $('#signupSubmit'); button.disabled = true;
      try {
        if (stage === 'details') {
          const result = await authPost('/api/auth/register/send-otp', {fullName:f.n.value.trim(), email:em, password:f.p.value});
          stage = 'verify'; $('#otpBox').style.display = 'block'; button.textContent = 'Verify email and create account';
          toast(result.message);
        } else {
          const result = await authPost('/api/auth/register/verify-otp', {email:em, code:f.otp.value.trim()});
          toast(result.message); SS.setItem('enc_role','c'); location.hash = '#/login';
        }
      } catch (err) { toast(err.message); }
      finally { button.disabled = false; }
    };
  }
  if (r == 'forgot') {
    let stage = 'send';
    $('#ff').onsubmit = async e => {
      e.preventDefault(); const f=e.target; const email=f.e.value.trim().toLowerCase(); const button=$('#resetSubmit'); button.disabled=true;
      try {
        if (stage === 'send') {
          const result=await authPost('/api/auth/password/send-otp',{email});
          stage='reset'; $('#resetBox').style.display='block'; button.textContent='Update password'; toast(result.message);
        } else {
          const result=await authPost('/api/auth/password/reset',{email,code:f.otp.value.trim(),newPassword:f.p.value});
          toast(result.message); location.hash='#/login';
        }
      } catch(err) { toast(err.message); }
      finally { button.disabled=false; }
    };
  }
  if (r == 'verify') verifyRun(id);
  if (r == 'seats') stimer();
  if (r == 'checkout') ctimer(id);
  if (r == 'tickets') {
  customerTicketData = null;
  loadCustomerTickets();
 }
  const nz = $('#zoomin');
  if (nz) {
    nz.onclick = () => {
      sv.zoom = Math.min(1.8, sv.zoom+.2);
      drawMap()
    };
    $('#zoomout').onclick = () => {
      sv.zoom = Math.max(.7, sv.zoom-.2);
      drawMap()
    }
  }
}

addEventListener('hashchange', route);
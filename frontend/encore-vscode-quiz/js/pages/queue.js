
// Câu hỏi xác minh: mỗi lần vào trang (hoặc trả lời sai) sẽ ra một phép tính ngẫu nhiên khác
let QZ = {q: '', a: 0};

const rnd = (a, b) => a + Math.floor(Math.random() * (b - a + 1));

const QUIZ_TYPES = [
  () => {
    const a = rnd(100, 999), b = rnd(100, 999);
    return {q: a + ' + ' + b, a: a + b};
  },
  () => {
    const a = rnd(200, 999), b = rnd(50, a - 1);
    return {q: a + ' - ' + b, a: a - b};
  },
  () => {
    const a = rnd(12, 199), b = rnd(3, 9);
    return {q: a + ' x ' + b, a: a * b};
  },
  () => {
    const b = rnd(3, 9), c = rnd(11, 99);
    return {q: (b * c) + ' ÷ ' + b, a: c};
  },
  () => {
    const a = rnd(10, 99), b = rnd(2, 9), c = rnd(2, 9);
    return {q: a + ' + ' + b + ' x ' + c, a: a + b * c};
  },
  () => {
    const a = rnd(10, 60), b = rnd(2, 9), c = rnd(5, 40);
    return {q: '(' + a + ' + ' + c + ') x ' + b, a: (a + c) * b};
  }
];

const newQuiz = () => QZ = QUIZ_TYPES[rnd(0, QUIZ_TYPES.length - 1)]();

async function queue(id) {
  let c = cc(id);

  if (!c) {
    await loadPublicConcerts();
    c = cc(id);
  }

  if (!c) {
    return '<div class="empty">Concert not found.</div>';
  }

  newQuiz();

  return hdr('d') + `<div class="wrap queue">
    <h2>${c.title}</h2>
    <p class="sub">Entry verification</p>
    <div class="panel" id="qb">
      <h3>01 Security verification</h3>
      <p class="sub">Solve the quick check to continue to seat selection.</p>
      <p id="qq" style="font-size:22px;margin:16px">What is ${QZ.q} ?</p>
      <input class="in" id="ans" placeholder="Your answer" style="max-width:240px;text-align:center">
      <br><br>
      <button class="btn" id="vf">Verify &amp; continue</button>
      <p class="ok" id="vm"></p>
    </div>
  </div>`;
}

function qrun(id) {
  if (SS.getItem('enc_q_' + id)) {
    return location.hash = '#/seats/' + id;
  }

  const ans = $('#ans');
  const vf = $('#vf');
  const qq = $('#qq');
  const qb = $('#qb');

  // Tránh lỗi nếu phần tử giao diện chưa được render.
  if (!ans || !vf || !qq || !qb) {
    console.error('Queue verification elements are missing.');
    return;
  }

  ans.onkeydown = e => {
    if (e.key === 'Enter') vf.click();
  };

  vf.onclick = () => {
    if (ans.value.trim() !== String(QZ.a)) {
      newQuiz();
      qq.textContent = 'What is ' + QZ.q + ' ?';
      ans.value = '';
      ans.focus();
      return toast('Wrong answer – here is a new question');
    }

    $('#vm').textContent = 'Verification complete ✓';

    let n = 7;

    qb.innerHTML = `
      <h3>02 Preparing seat selection</h3>
      <p class="sub">CONTINUING IN</p>
      <div class="qn" id="qn">${n}</div>
      <p>SECONDS</p>
      <p class="sub">Keep this page open. Seat selection will open automatically.</p>
      <span class="chip">ACCESS CHECK</span>
      <p class="ok">Verification complete. Redirecting shortly.</p>
    `;

    tmr = setInterval(() => {
      n--;

      if (n < 1) {
        clearInterval(tmr);
        SS.setItem('enc_q_' + id, 1);
        return location.hash = '#/seats/' + id;
      }

      const qn = $('#qn');
      if (qn) qn.textContent = n;
    }, 700);
  };
}

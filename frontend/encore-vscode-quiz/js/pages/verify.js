let VQ = { q: '', a: 0 };

const verifyRnd = (a, b) => a + Math.floor(Math.random() * (b - a + 1));

const VERIFY_TYPES = [
  () => {
    const a = verifyRnd(100, 999), b = verifyRnd(100, 999);
    return { q: `${a} + ${b}`, a: a + b };
  },
  () => {
    const a = verifyRnd(200, 999), b = verifyRnd(50, a - 1);
    return { q: `${a} - ${b}`, a: a - b };
  },
  () => {
    const a = verifyRnd(12, 199), b = verifyRnd(3, 9);
    return { q: `${a} x ${b}`, a: a * b };
  },
  () => {
    const b = verifyRnd(3, 9), c = verifyRnd(11, 99);
    return { q: `${b * c} ÷ ${b}`, a: c };
  },
  () => {
    const a = verifyRnd(10, 99), b = verifyRnd(2, 9), c = verifyRnd(2, 9);
    return { q: `${a} + ${b} x ${c}`, a: a + b * c };
  },
  () => {
    const a = verifyRnd(10, 60), b = verifyRnd(2, 9), c = verifyRnd(5, 40);
    return { q: `(${a} + ${c}) x ${b}`, a: (a + c) * b };
  }
];

function newVerifyQuiz() {
  VQ = VERIFY_TYPES[verifyRnd(0, VERIFY_TYPES.length - 1)]();
}

function verify(id) {
  const c = cc(id);

  if (!c) {
    return '<div class="empty">Concert not found.</div>';
  }

  if (SS.getItem('enc_q_' + id)) {
    location.hash = '#/seats/' + id;
    return '<div class="empty">Opening seat selection...</div>';
  }

  newVerifyQuiz();

  return hdr('d') + `
    <div class="wrap" style="width:100%;max-width:700px;margin-left:auto;margin-right:auto;box-sizing:border-box">
      <h2>${c.title}</h2>
      <p class="sub">Entry verification</p>

      <div id="verifyBox" style="
        background:var(--panel, #151d30);
        border:1px solid var(--line, #303b52);
        border-radius:16px;
        padding:28px;
        margin-top:20px;
        text-align:center;
      ">
        <h3>01 Security verification</h3>
        <p class="sub">Solve the quick math question to continue to seat selection.</p>

        <p id="verifyQuestion" style="font-size:26px;font-weight:700;margin:24px 0">
          What is ${VQ.q}?
        </p>

        <input
          class="in"
          id="verifyAnswer"
          type="number"
          inputmode="numeric"
          placeholder="Your answer"
          style="max-width:240px;text-align:center"
        >

        <br><br>
        <button class="btn" id="verifySubmit">Verify &amp; continue</button>
        <p id="verifyMessage" class="sub" style="margin-top:16px"></p>
      </div>
    </div>
  `;
}

function verifyRun(id) {
  const answer = $('#verifyAnswer');
  const submit = $('#verifySubmit');
  const question = $('#verifyQuestion');
  const box = $('#verifyBox');

  if (!answer || !submit || !question || !box) return;

  answer.focus();

  const checkAnswer = () => {
    if (answer.disabled) return;

    if (answer.value.trim() !== String(VQ.a)) {
      newVerifyQuiz();
      question.textContent = 'What is ' + VQ.q + '?';
      answer.value = '';
      answer.focus();
      return toast('Wrong answer – here is a new question');
    }

    answer.disabled = true;
    submit.disabled = true;

    let n = 7;

    box.innerHTML = `
      <h3>02 Preparing seat selection</h3>
      <p class="sub">CONTINUING IN</p>
      <div id="verifyCountdown" style="
        font-size:64px;
        font-weight:800;
        margin:20px;
      ">${n}</div>
      <p>SECONDS</p>
      <p class="sub">Keep this page open. Seat selection will open automatically.</p>
      <p class="ok">Verification complete. Redirecting shortly.</p>
    `;

    tmr = setInterval(() => {
      n--;

      const counter = $('#verifyCountdown');
      if (counter) counter.textContent = n;

      if (n <= 0) {
        clearInterval(tmr);
        SS.setItem('enc_q_' + id, '1');
        location.hash = '#/seats/' + id;
      }
    }, 1000);
  };

  submit.onclick = checkAnswer;

  answer.onkeydown = e => {
    if (e.key === 'Enter') checkAnswer();
  };
}


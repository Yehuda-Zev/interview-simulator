const $ = id => document.getElementById(id);
const room = $('room');
const LIMIT = 180, WARN = 150;
let turn = JSON.parse(room.dataset.turn);
let stream, recorder, chunks, startedAt, clock, pending, captions, state = 'ready';

// Live captions are a best-effort preview; the saved transcript comes from the server.
// Skipped on phones, where speech recognition can take the mic away from the recorder.
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
function startCaptions() {
  $('live').textContent = '';
  if (!Recognition || /Android|iPhone|iPad/.test(navigator.userAgent)) return;
  const r = captions = new Recognition();
  let kept = '';
  r.lang = 'en-US';
  r.continuous = r.interimResults = true;
  r.onresult = e => {
    let interim = '';
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const text = e.results[i][0].transcript;
      if (e.results[i].isFinal) kept += text + ' '; else interim += text;
    }
    $('live').textContent = kept + interim;
  };
  r.onerror = e => { if (e.error !== 'no-speech') captions = null; };
  r.onend = () => { if (captions === r && state === 'answering') r.start(); };
  try { r.start(); } catch { captions = null; }
}
function stopCaptions() {
  const r = captions;
  captions = null;
  r?.abort();
}

let needVoice = room.dataset.voice === '0';

function showIntro() {
  $('label').textContent = 'Voice check';
  $('question').textContent = 'Say: “Hi, my name is ___, and I’m ready to start my interview.”';
  $('note').textContent = 'This lets us ignore other voices. The clip is saved with your interview.';
  $('timerRow').hidden = true;
  $('skip').hidden = false;
}

// records up to 9 seconds; the matching service needs between 2 and 10
function recordIntro() {
  chunks = [];
  recorder = new MediaRecorder(stream, { audioBitsPerSecond: 32000 });
  recorder.ondataavailable = e => e.data.size && chunks.push(e.data);
  recorder.start();
  startedAt = performance.now();
  setState('intro', 'Recording your intro…', 'Done');
  clock = setTimeout(saveIntro, 9000);
}

async function saveIntro() {
  if (state !== 'intro') return;
  if (performance.now() - startedAt < 3000) { $('err').textContent = 'Keep going for a few seconds.'; return; }
  $('err').textContent = '';
  setState('thinking', 'Saving your intro…', 'Please wait…');
  clearTimeout(clock);
  const clip = await stopRecording();
  const form = new FormData();
  form.append('audio', clip.blob, 'intro');
  try {
    await api(`/api/interviews/${room.dataset.interview}/voice`, { body: form });
    startInterview();
  } catch (e) {
    $('err').textContent = e.message;
    setState('retry-intro', 'Let’s try that again.', 'Record intro');
  }
}

function startInterview() {
  needVoice = false;
  $('skip').hidden = true;
  $('timerRow').hidden = false;
  $('note').textContent = '';
  ask();
}

function show() {
  $('label').textContent = turn.label;
  $('question').textContent = turn.text;
  $('timer').textContent = '0:00';
  $('timer').classList.remove('warn');
}

function setState(s, who, button) {
  state = s;
  $('who').textContent = who;
  $('main').textContent = button;
  $('main').disabled = s === 'speaking' || s === 'thinking';
  $('replay').hidden = s !== 'answering';
}

// The browser's own voice: free and instant. Resolves even if speech never fires.
function speak(text) {
  return new Promise(resolve => {
    if (!window.speechSynthesis) return resolve();
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = 'en-US';
    const giveUp = setTimeout(resolve, 3000 + text.length * 100);
    u.onend = u.onerror = () => { clearTimeout(giveUp); resolve(); };
    speechSynthesis.speak(u);
  });
}

async function ask() {
  show();
  setState('speaking', 'Interviewer is speaking…', 'Listen…');
  await speak(turn.text);
  if (state === 'speaking') record();
}

function record() {
  chunks = [];
  recorder = new MediaRecorder(stream, { audioBitsPerSecond: 32000 });
  recorder.ondataavailable = e => e.data.size && chunks.push(e.data);
  recorder.start(1000);
  startedAt = performance.now();
  setState('answering', 'Your turn. Take your time.', 'Done answering');
  startCaptions();
  clock = setInterval(() => {
    const s = Math.floor((performance.now() - startedAt) / 1000);
    $('timer').textContent = Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
    if (s >= WARN) { $('timer').classList.add('warn'); $('who').textContent = '30 seconds left.'; }
    if (s >= LIMIT) done();
  }, 250);
}

function stopRecording() {
  return new Promise(resolve => {
    clearInterval(clock);
    stopCaptions();
    if (!recorder || recorder.state === 'inactive') return resolve(null);
    recorder.onstop = () => resolve({
      blob: new Blob(chunks, { type: recorder.mimeType }),
      seconds: Math.min(LIMIT, (performance.now() - startedAt) / 1000) });
    recorder.stop();
  });
}

async function done() {
  if (state !== 'answering') return;
  setState('thinking', 'Interviewer is thinking…', 'Please wait…');
  pending = await stopRecording();
  send();
}

async function send() {
  setState('thinking', 'Interviewer is thinking…', 'Please wait…');
  $('err').textContent = '';
  const form = new FormData();
  form.append('audio', pending.blob, 'answer');
  form.append('recorded', pending.seconds);
  try {
    const data = await api(`/api/turns/${turn.id}/answer`, { body: form });
    const p = document.createElement('p');
    p.textContent = `${turn.text} — ${data.transcript}`;
    $('transcript').prepend(p);
    $('note').textContent = data.ignored ? 'We heard another voice and left it out of your answer.' : '';
    if (data.report) return leave(data.report);
    turn = data.turn;
    ask();
  } catch (e) {
    $('err').textContent = e.message;
    if (e.report) { setState('over', 'Interview stopped.', 'See what was saved'); pending = e.report; }
    else if (e.repeat) setState('repeat', 'Let’s try that again.', 'Answer again');
    else setState('resend', 'Your answer is still here.', 'Send again');
  }
}

function leave(url) { state = 'over'; location.href = url; }

$('main').onclick = async () => {
  $('err').textContent = '';
  if (state === 'ready') {
    if (!canRecord()) { $('err').textContent = "This browser can't record audio."; return; }
    // iPhones only allow speech that begins inside a tap
    window.speechSynthesis?.speak(new SpeechSynthesisUtterance(' '));
    try { stream = await openMic(); } catch (e) { $('err').textContent = e.message; return; }
    watchLevel(stream);
    if (needVoice) recordIntro(); else startInterview();
  } else if (state === 'intro') saveIntro();
  else if (state === 'retry-intro') recordIntro();
  else if (state === 'answering') done();
  else if (state === 'repeat') record();
  else if (state === 'resend') send();
  else if (state === 'over') leave(pending);
};

$('skip').onclick = async () => {
  state = 'thinking';
  clearTimeout(clock);
  await stopRecording();
  try { stream = stream || await openMic(); } catch (e) { state = 'ready'; $('err').textContent = e.message; return; }
  window.speechSynthesis?.speak(new SpeechSynthesisUtterance(' '));
  startInterview();
};

$('replay').onclick = async () => {   // restart the answer so the voice isn't recorded
  await stopRecording();
  ask();
};

$('end').onclick = async () => {
  if (!confirm('End the interview now? An answer you are still recording will not be included.')) return;
  state = 'over';
  speechSynthesis?.cancel();
  await stopRecording();
  try { leave((await api(`/api/interviews/${room.dataset.interview}/end`)).report); }
  catch (e) { $('err').textContent = e.message; }
};

$('showT').onchange = e => { $('captions').hidden = !e.target.checked; };
window.addEventListener('beforeunload', e => { if (state !== 'over' && state !== 'ready') e.preventDefault(); });
if (needVoice) showIntro(); else show();

// shared helpers
const csrf = document.querySelector('meta[name=csrf]').content;

async function api(path, options = {}) {
  const headers = { 'X-CSRF': csrf };
  if (options.json) { headers['Content-Type'] = 'application/json'; options.body = JSON.stringify(options.json); }
  let res, data;
  try {
    res = await fetch(path, { method: 'POST', headers, body: options.body, signal: AbortSignal.timeout(110000) });
    data = await res.json();
  } catch {
    throw new Error("Couldn't reach the server. Check your connection and try again.");
  }
  if (!res.ok) throw Object.assign(new Error(data.error || 'Something went wrong.'), data);
  return data;
}

const canRecord = () => !!(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);

async function openMic() {
  try {
    return await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    throw new Error(e.name === 'NotFoundError'
      ? 'No microphone found. Plug one in, then try again.'
      : 'Microphone blocked. Click the lock icon beside the address bar, set Microphone to Allow, then reload.');
  }
}

// draws the input level into #level; calls onSound once something is heard
function watchLevel(stream, onSound) {
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  const analyser = ctx.createAnalyser();
  ctx.createMediaStreamSource(stream).connect(analyser);
  ctx.resume();
  const buf = new Uint8Array(analyser.fftSize);
  const bar = document.getElementById('level');
  (function tick() {
    analyser.getByteTimeDomainData(buf);
    const peak = Math.max(...buf.map(v => Math.abs(v - 128)));
    bar.style.width = Math.min(100, peak * 2) + '%';
    if (peak > 12 && onSound) { onSound(); onSound = null; }
    requestAnimationFrame(tick);
  })();
}

document.querySelectorAll('form.del').forEach(f => f.addEventListener('submit', e => {
  if (!confirm('Delete this interview from your History? The team keeps its copy.')) e.preventDefault();
}));

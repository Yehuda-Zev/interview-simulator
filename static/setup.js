const $ = id => document.getElementById(id);
let micOk = false;

if (!canRecord()) {
  $('unsupported').hidden = false;
  $('mic').disabled = true;
}

$('mic').onclick = async () => {
  $('err').textContent = '';
  $('mic').disabled = true;
  $('micStatus').textContent = 'Listening… say something.';
  try {
    watchLevel(await openMic(), () => {
      micOk = true;
      $('micStatus').textContent = '✓ We can hear you.';
      $('start').disabled = !window.QUOTA_OK;
    });
  } catch (e) {
    $('err').textContent = e.message;
    $('micStatus').textContent = '';
    $('mic').disabled = false;
  }
};

$('start').onclick = async () => {
  if (!micOk) return;
  $('start').disabled = true;
  $('start').textContent = 'Preparing your questions…';
  $('err').textContent = '';
  try {
    const { url } = await api('/api/interviews', { json: {
      role: $('role').value,
      length: Number(document.querySelector('[name=length]:checked').value) } });
    location.href = url;
  } catch (e) {
    $('err').textContent = e.message;
    $('start').textContent = 'Start interview';
    $('start').disabled = false;
  }
};

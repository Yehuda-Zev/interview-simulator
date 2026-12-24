const $ = id => document.getElementById(id);

const making = $('making');
async function build() {
  $('retry').hidden = true;
  $('err').textContent = '';
  $('makingText').textContent = 'Writing your report…';
  try {
    await api(`/api/interviews/${making.dataset.interview}/report`);
    location.reload();
  } catch (e) {
    $('makingText').textContent = 'No report yet';
    $('err').textContent = e.message;
    $('retry').hidden = false;
  }
}
if (making) { $('retry').onclick = build; build(); }

const stars = document.querySelector('.stars');
if (stars) {
  let score = Number(stars.querySelector('.picked')?.dataset.score) || 0;
  stars.onclick = e => {
    const b = e.target.closest('button');
    if (!b) return;
    score = Number(b.dataset.score);
    stars.querySelectorAll('button').forEach(x => x.classList.toggle('picked', x === b));
  };
  $('saveRating').onclick = async () => {
    try {
      await api(`/api/interviews/${stars.dataset.interview}/rating`, { json: { score, comment: $('comment').value } });
      $('rateStatus').textContent = '✓ Saved. Thank you.';
    } catch (e) { $('rateStatus').textContent = e.message; }
  };
  $('print').onclick = () => window.print();
}

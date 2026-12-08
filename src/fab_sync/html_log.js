(() => {
  const checkpoints = Array.from(document.querySelectorAll('[data-checkpoint="true"]'));
  const toolbar = document.querySelector('.toolbar');
  const readingTop = () => toolbar.offsetHeight + 18;
  const updateOffset = () => document.documentElement.style.setProperty('--scroll-offset', readingTop() + 'px');
  updateOffset();
  window.addEventListener('resize', updateOffset);
  function focusLine(id) {
    const line = document.getElementById(id);
    if (!line) return false;
    document.querySelectorAll('.selected').forEach(x => x.classList.remove('selected'));
    line.classList.add('selected');
    window.scrollTo({top:window.scrollY + line.getBoundingClientRect().top - readingTop(), behavior:'instant'});
    history.replaceState(null, '', '#' + id);
    return true;
  }
  document.getElementById('next').addEventListener('click', () => {
    const next = checkpoints.find(x => x.querySelector('.line').getBoundingClientRect().top > readingTop() + 2);
    if (next) focusLine(next.querySelector('.line').id);
    document.getElementById('navigation-status').textContent = next ? '' : 'End of checkpoints';
  });
  document.getElementById('previous').addEventListener('click', () => {
    const prior = checkpoints.filter(x => x.querySelector('.line').getBoundingClientRect().top < readingTop() - 2).pop();
    if (prior) focusLine(prior.querySelector('.line').id);
    document.getElementById('navigation-status').textContent = prior ? '' : 'Start of checkpoints';
  });
  document.getElementById('latest').addEventListener('click', () => {
    const blocks = document.querySelectorAll('.block');
    const latest = blocks[blocks.length - 1];
    if (latest) focusLine(latest.querySelector('.line').id);
  });
  document.getElementById('line-form').addEventListener('submit', event => {
    event.preventDefault();
    const input = document.getElementById('line-number');
    if (input.checkValidity()) focusLine('L' + Number(input.value));
  });
})();

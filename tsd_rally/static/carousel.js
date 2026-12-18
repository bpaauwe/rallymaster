// Featured routes carousel (library.html): the back and forward buttons scroll the track by what is in
// view, and turn off at either end. The track also scrolls by swipe, trackpad and keyboard.
(function () {
  document.querySelectorAll('.carousel').forEach(function (box) {
    var track = box.querySelector('.car-track');
    var prev = box.querySelector('.car-btn.prev'), next = box.querySelector('.car-btn.next');
    if (!track || !prev || !next) return;
    function step() {
      var card = track.querySelector('li');
      var gap = parseFloat(getComputedStyle(track).columnGap) || 0;
      var w = card ? card.getBoundingClientRect().width + gap : track.clientWidth;
      return Math.max(w, Math.floor((track.clientWidth + gap) / w) * w);
    }
    function update() {
      var max = track.scrollWidth - track.clientWidth - 2;
      prev.disabled = track.scrollLeft <= 2;
      next.disabled = track.scrollLeft >= max;
      box.classList.toggle('car-fits', max <= 0);
    }
    [prev, next].forEach(function (b) {
      b.addEventListener('click', function () {
        track.scrollBy({ left: step() * Number(b.dataset.car), behavior: 'smooth' });
      });
    });
    track.addEventListener('scroll', function () { window.requestAnimationFrame(update); }, { passive: true });
    window.addEventListener('resize', update);
    update();
  });
})();

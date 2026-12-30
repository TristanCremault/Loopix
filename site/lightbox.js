// Agrandit les captures d'écran au clic (ou à Entrée au clavier).
(function () {
  const box = document.getElementById('lightbox');
  if (!box || typeof box.showModal !== 'function') return;
  const big = box.querySelector('img');

  function open(img) {
    big.src = img.currentSrc || img.src;
    big.alt = img.alt;
    box.showModal();
  }

  document.querySelectorAll('img.zoomable').forEach((img) => {
    img.tabIndex = 0;
    img.setAttribute('role', 'button');
    img.setAttribute('aria-label', `Agrandir : ${img.alt}`);
    img.addEventListener('click', () => open(img));
    img.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(img); } });
  });

  box.addEventListener('click', () => box.close()); // un clic n'importe où ferme
})();

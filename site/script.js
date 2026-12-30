// Affiche la version, la taille et la date de la dernière version publiée sur GitHub.
// Sans cette étape (hors ligne, limite de l'API...), le bouton garde son lien « dernière version » qui marche tout seul.
(function () {
  const REPO = '__REPO__';
  if (REPO.startsWith('__')) return; // ouvert en local : le dépôt n'est pas encore renseigné

  const btn = document.getElementById('dl-btn');
  const meta = document.getElementById('dl-meta');
  const sha = document.getElementById('sha-link');
  const foot = document.getElementById('foot-version');

  fetch(`https://api.github.com/repos/${REPO}/releases/latest`, { headers: { Accept: 'application/vnd.github+json' } })
    .then((res) => {
      if (res.status === 404) throw new Error('none');
      if (!res.ok) throw new Error('api');
      return res.json();
    })
    .then((rel) => {
      const exe = rel.assets.find((a) => /\.exe$/i.test(a.name));
      if (!exe) throw new Error('none');
      const version = String(rel.tag_name || '').replace(/^v/i, '');
      const mo = (exe.size / (1024 * 1024)).toFixed(0);
      const date = new Date(rel.published_at).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
      btn.href = exe.browser_download_url;
      meta.textContent = `Version ${version} · ${mo} Mo · publiée le ${date} · Windows 10 et 11, 64 bits`;
      const hash = rel.assets.find((a) => a.name === 'SHA256.txt');
      if (hash) sha.href = hash.browser_download_url;
      if (foot) foot.textContent = `v${version}`;
    })
    .catch((err) => {
      if (err.message === 'none') {
        meta.textContent = 'Aucune version publiée pour l\'instant. Reviens bientôt !';
        btn.href = `https://github.com/${REPO}/releases`;
      }
    });
})();

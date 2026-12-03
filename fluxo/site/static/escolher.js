/* Página «Escolher» do email das manchetes: /escolher/?d=AAAA-MM-DD&n=K&t=CÓDIGO (desenho de 30/11, revisto a 03/12).
 * Lê as manchetes do dia na API pública do GitHub (data/sugestoes/AAAA-MM-DD.json), confirma o código (o ficheiro
 * guarda só o SHA-256) e mostra a manchete. Só o clique em «Confirmar e redigir» envia a escolha ao Google Apps
 * Script (sem cookies), que lança o workflow «Redigir escolhida»; a página acompanha até ao fim.
 * Abrir a página não altera nada: os antivírus do email abrem as ligações sozinhos. */
(function () {
  'use strict';
  var box = document.getElementById('escolha');
  if (!box) return;
  var API = box.dataset.api, REPO = box.dataset.repo, ATE = box.dataset.ate || '';
  var q = new URLSearchParams(location.search);
  var d = q.get('d') || '', n = q.get('n') || '', t = q.get('t') || '';
  var $ = function (id) { return document.getElementById(id); };
  var estado = $('es-estado'), bloco = $('es-manchete'), msg = $('es-msg'), bC = $('es-confirmar');

  function dizer(texto, erro) { msg.textContent = texto; msg.className = 'ap-msg' + (erro ? ' ap-erro' : ''); }
  function sha256hex(s) {
    return crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)).then(function (b) {
      return Array.prototype.map.call(new Uint8Array(b), function (x) { return ('0' + x.toString(16)).slice(-2); }).join('');
    });
  }
  function lerFicheiro() {
    return fetch('https://api.github.com/repos/' + REPO + '/contents/data/sugestoes/' + d + '.json?ref=main',
                 { headers: { Accept: 'application/vnd.github.raw+json' } })
      .then(function (r) { if (!r.ok) throw new Error('GitHub ' + r.status); return r.json(); });
  }
  function dataPt(iso) { var m = /^(\d{4})-(\d\d)-(\d\d)/.exec(iso || ''); return m ? m[3] + '/' + m[2] + '/' + m[1] : ''; }

  if (!/^\d{4}-\d\d-\d\d$/.test(d) || !/^[1-6]$/.test(n) || !/^[A-Za-z0-9_-]{20,64}$/.test(t)) {
    estado.textContent = 'Ligação inválida ou incompleta. Abre a ligação a partir do email.';
    return;
  }
  if (!API) { estado.textContent = 'A escolha pelo email ainda não está ativa.'; return; }

  lerFicheiro().then(function (sug) {
    var s = (sug.slots || [])[Number(n) - 1], feito = (sug.chosen || {})[n];
    if (!s || s.empty) { estado.textContent = 'Esta manchete não existe.'; return; }
    return sha256hex(t).then(function (h) {
      if (((sug.hashes || {})[n] || []).indexOf(h) < 0) {
        estado.textContent = 'Esta ligação não corresponde a esta manchete. Usa a ligação do email.';
        return;
      }
      estado.textContent = 'Manchetes de ' + dataPt(sug.date);
      $('es-tema').textContent = s.label + (s.layer === 'A' ? ' · economia geral' : '');
      $('es-titulo').textContent = s.title_pt || s.title;
      $('es-original').textContent = (s.title_pt && s.title_pt !== s.title) ? 'Original: ' + s.title : '';
      $('es-resumo').textContent = s.summary_pt || '';
      var f = $('es-fonte');
      f.textContent = (s.source_name || 'Fonte') + (s.published ? ' · ' + dataPt(s.published) : '') + ' · ';
      var a = document.createElement('a'); a.href = s.url; a.rel = 'noopener'; a.textContent = 'abrir a fonte';
      f.appendChild(a);
      var hoje = new Date().toISOString().slice(0, 10), validar = ATE && hoje <= ATE;
      $('es-nota').textContent = 'A IA redige a notícia só com o que está na fonte (2 a 5 minutos). ' + (validar
        ? 'Recebes logo o email para a validar: nada é publicado sem a tua aprovação.'
        : 'Se passar a verificação automática, é publicada no site e no Instagram e recebes um email com a ligação.');
      bloco.hidden = false;
      if (feito) { bC.disabled = true; dizer('Já escolhida.'); }
    });
  }).catch(function () {
    estado.textContent = 'Não consegui ler as manchetes deste dia. Tenta outra vez daqui a um minuto.';
  });

  function acompanhar(desde, i) {
    fetch(API + '?op=estado-escolha&d=' + d + '&n=' + n + '&desde=' + encodeURIComponent(desde), { credentials: 'omit' })
      .then(function (r) { return r.json(); })
      .then(function (r) {
        if (r.fim) { dizer(r.msg, !r.ok); if (!r.ok) bC.disabled = false; }
        else if (i < 60) setTimeout(function () { acompanhar(desde, i + 1); }, 10000);
        else dizer('Ainda a redigir. O email chega quando estiver pronto.');
      })
      .catch(function () { if (i < 60) setTimeout(function () { acompanhar(desde, i + 1); }, 10000); });
  }

  bC.addEventListener('click', function () {
    bC.disabled = true;
    dizer('A enviar a escolha…');
    fetch(API, { method: 'POST', credentials: 'omit', headers: { 'Content-Type': 'text/plain;charset=utf-8' },
                 body: JSON.stringify({ op: 'escolher', d: d, n: n, t: t }) })
      .then(function (r) { return r.json(); })
      .then(function (r) { dizer(r.msg, !r.ok); if (r.ok) acompanhar(r.desde, 0); else bC.disabled = false; })
      .catch(function (e) { dizer('Erro de ligação: ' + e.message + '. Tenta outra vez.', true); bC.disabled = false; });
  });
})();

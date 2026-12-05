(function () {
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  var phrases = [
    'Parece que alguém tropeçou nos dados. Os magos já estão consertando.',
    'O mestre derrubou a pilha de fichas. Estamos reorganizando a mesa.',
    'Um mímico se disfarçou de servidor. Já chamamos reforços.',
    'O dragão dormiu em cima dos servidores. Tentando acordá-lo com educação.',
    'Um feitiço saiu pela culatra. Os magos estão limpando a fumaça.',
    'O bardo desafinou e o servidor travou. Já pedimos outra música.',
    'Falha crítica no backend. Os clérigos estão curando o que dá.',
    'O ladino roubou uma linha de código. Estamos atrás dele.',
    'Os goblins roeram um cabo. Mandamos o anão engenheiro.',
    'A taverna pegou fogo (de leve). Os magos-bombeiros já chegaram.',
    'O mago errou o encantamento e transformou o servidor em sapo. Revertendo...',
    'Rolamos iniciativa e o servidor tirou 1. Tente de novo em instantes.',
    'Uma poção de cura caiu no teclado. Secando os pergaminhos.',
    'O druida resolveu regar o servidor. Não era assim que funcionava.',
    'O necromante tentou ressuscitar um processo morto. Deu ruim.',
    'A mesa balançou e os dados rolaram. Procurando o d20 embaixo do sofá.',
    'O bardo cantou uma nota proibida. O servidor nunca mais foi o mesmo.',
    'Um kobold apertou o botão vermelho. Ninguém sabia que existia.'
  ];

  var subtitleEl = document.getElementById('subtitle');
  var perceptionEl = document.getElementById('perception');
  var incidentEl = document.getElementById('incident');
  var lastPhrase = -1;

  function nextPhrase() {
    var i;
    do { i = Math.floor(Math.random() * phrases.length); } while (i === lastPhrase && phrases.length > 1);
    lastPhrase = i;
    return phrases[i];
  }

  function setPhrase(first) {
    if (!subtitleEl) return;
    if (first || reduceMotion) {
      subtitleEl.textContent = nextPhrase();
      return;
    }
    subtitleEl.classList.add('is-fading');
    window.setTimeout(function () {
      subtitleEl.textContent = nextPhrase();
      subtitleEl.classList.remove('is-fading');
    }, 450);
  }

  setPhrase(true);
  window.setInterval(function () { setPhrase(false); }, 9000);

  if (incidentEl) {
    incidentEl.textContent = '#' + Math.floor(Math.random() * 0xFFFFFF).toString(16).toUpperCase().padStart(6, '0');
  }

  var reload = document.getElementById('retry');
  if (reload) reload.addEventListener('click', function () { window.location.reload(); });

  function createEmbers() {
    var box = document.getElementById('embers');
    if (!box || reduceMotion) return;
    for (var i = 0; i < 60; i++) {
      var e = document.createElement('span');
      e.className = 'ember';
      e.style.left = Math.random() * 100 + '%';
      e.style.setProperty('--s', (2 + Math.random() * 3).toFixed(1) + 'px');
      e.style.setProperty('--d', (6 + Math.random() * 7).toFixed(1) + 's');
      e.style.setProperty('--w', (Math.random() * 10).toFixed(1) + 's');
      e.style.setProperty('--x', Math.round(-50 + Math.random() * 100) + 'px');
      box.appendChild(e);
    }
  }

  function vNorm(v) { var l = Math.hypot(v[0], v[1], v[2]); return [v[0] / l, v[1] / l, v[2] / l]; }
  function vDot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function vCross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }

  function qAxis(ax, ang) { var s = Math.sin(ang / 2); return [ax[0] * s, ax[1] * s, ax[2] * s, Math.cos(ang / 2)]; }
  function qMul(a, b) {
    return [
      a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1],
      a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
      a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3],
      a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]
    ];
  }
  function qNorm(q) { var l = Math.hypot(q[0], q[1], q[2], q[3]); return [q[0] / l, q[1] / l, q[2] / l, q[3] / l]; }
  function qSlerp(a, b, t) {
    var d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
    if (d < 0) { b = [-b[0], -b[1], -b[2], -b[3]]; d = -d; }
    if (d > 0.9995) {
      return qNorm([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t, a[3] + (b[3] - a[3]) * t]);
    }
    var th = Math.acos(d), s = Math.sin(th);
    var wa = Math.sin((1 - t) * th) / s, wb = Math.sin(t * th) / s;
    return [a[0] * wa + b[0] * wb, a[1] * wa + b[1] * wb, a[2] * wa + b[2] * wb, a[3] * wa + b[3] * wb];
  }
  function qFromVectors(a, b) {
    var d = vDot(a, b);
    if (d < -0.999999) return [0, 1, 0, 0];
    var c = vCross(a, b);
    return qNorm([c[0], c[1], c[2], 1 + d]);
  }
  function qMat(q) {
    var x = q[0], y = q[1], z = q[2], w = q[3];
    return [
      1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
      2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
      2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)
    ];
  }
  function mApply(m, v) {
    return [
      m[0] * v[0] + m[1] * v[1] + m[2] * v[2],
      m[3] * v[0] + m[4] * v[1] + m[5] * v[2],
      m[6] * v[0] + m[7] * v[1] + m[8] * v[2]
    ];
  }

  function createDie(canvas, base, onRoll, startY) {
    if (!canvas) return null;
    var ctx = canvas.getContext('2d');
    if (!ctx) {
      canvas.hidden = true;
      var fallback = canvas.parentNode.querySelector('.die-fallback');
      if (fallback) fallback.hidden = false;
      return null;
    }

    var phi = (1 + Math.sqrt(5)) / 2;
    var verts = [
      [-1, phi, 0], [1, phi, 0], [-1, -phi, 0], [1, -phi, 0],
      [0, -1, phi], [0, 1, phi], [0, -1, -phi], [0, 1, -phi],
      [phi, 0, -1], [phi, 0, 1], [-phi, 0, -1], [-phi, 0, 1]
    ].map(vNorm);

    var idx = [
      [0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11],
      [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
      [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9],
      [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]
    ];

    var faces = idx.map(function (f) {
      var a = verts[f[0]], b = verts[f[1]], c = verts[f[2]];
      var ctr = [(a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3, (a[2] + b[2] + c[2]) / 3];
      return {
        v: f, c: ctr, n: vNorm(ctr),
        up: vNorm([a[0] - ctr[0], a[1] - ctr[1], a[2] - ctr[2]]),
        num: 0, cracks: null
      };
    });

    var pairs = [[20, 1], [8, 13], [14, 7], [2, 19], [18, 3], [6, 15], [12, 9], [4, 17], [16, 5], [10, 11]];
    var p = 0;
    for (var i = 0; i < 20; i++) {
      if (faces[i].num) continue;
      for (var j = i + 1; j < 20; j++) {
        if (vDot(faces[i].n, faces[j].n) < -0.99) {
          faces[i].num = pairs[p][0];
          faces[j].num = pairs[p][1];
          p++;
          break;
        }
      }
    }
    var faceOf = {};
    faces.forEach(function (f) { faceOf[f.num] = f; });

    /* rachaduras bem visíveis */
    function makeCracks(seed) {
      var cracks = [];
      var n = 5 + (seed % 3); /* 5–7 trincas por face */
      for (var k = 0; k < n; k++) {
        var s = (seed * 17 + k * 31) % 100 / 100;
        var ang = s * Math.PI * 2;
        var len = 0.42 + ((seed * 13 + k * 7) % 50) / 100 * 0.45;
        var ox = Math.sin(s * 9.1) * 0.18;
        var oy = Math.cos(s * 7.3) * 0.16;
        var segs = [];
        var steps = 5 + (seed + k) % 4;
        for (var t = 0; t <= steps; t++) {
          var frac = t / steps;
          var wob = Math.sin(frac * 6.5 + seed + k) * 0.08;
          segs.push([
            ox + Math.cos(ang) * len * frac + Math.cos(ang + 1.57) * wob,
            oy + Math.sin(ang) * len * frac + Math.sin(ang + 1.57) * wob
          ]);
        }
        var mid = segs[Math.floor(steps / 2)];
        var branchAng = ang + ((seed + k) % 2 ? 1.2 : -1.2);
        var bl = len * 0.6;
        segs.push(null);
        segs.push(mid);
        segs.push([mid[0] + Math.cos(branchAng) * bl, mid[1] + Math.sin(branchAng) * bl]);
        var mid2 = segs[Math.max(1, Math.floor(steps * 0.72))];
        segs.push(null);
        segs.push(mid2);
        segs.push([mid2[0] + Math.cos(branchAng + 0.95) * bl * 0.75, mid2[1] + Math.sin(branchAng + 0.95) * bl * 0.75]);
        var mid3 = segs[Math.max(1, Math.floor(steps * 0.3))];
        segs.push(null);
        segs.push(mid3);
        segs.push([mid3[0] + Math.cos(-branchAng) * bl * 0.55, mid3[1] + Math.sin(-branchAng) * bl * 0.55]);
        cracks.push(segs);
      }
      return cracks;
    }
    faces.forEach(function (f, i) { f.cracks = makeCracks(f.num * 13 + i * 7); });

    var D = 5.5;
    var size = 120, dpr = 1, S = 43;
    var L = vNorm([0.45, 0.65, 0.75]);
    var Z = [0, 0, 1];
    var TEXT_PX = 44;
    var PX_UNIT = 0.3 / TEXT_PX;

    function proj(pt) {
      var f = D / (D - pt[2]);
      return [size / 2 + pt[0] * f * S, size / 2 - pt[1] * f * S];
    }

    function render(q) {
      var m = qMat(q);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, size, size);

      var rv = verts.map(function (v) { return mApply(m, v); });
      var pv = rv.map(proj);
      var list = [];

      faces.forEach(function (f) {
        var cR = mApply(m, f.c);
        var nR = mApply(m, f.n);
        var facing = vDot(nR, [-cR[0], -cR[1], D - cR[2]]);
        if (facing <= 0) return;
        list.push({ f: f, cR: cR, nR: nR, z: cR[2], facing: facing });
      });
      list.sort(function (a, b) { return a.z - b.z; });

      ctx.lineJoin = 'round';
      ctx.lineWidth = Math.max(1, size / 100);

      list.forEach(function (it) {
        var f = it.f;
        var diff = Math.max(0, vDot(it.nR, L));
        var k = 0.32 + 0.95 * diff;
        var r = Math.min(255, Math.round(base[0] * k + 20 * diff));
        var g = Math.min(255, Math.round(base[1] * k + 8 * diff));
        var b = Math.min(255, Math.round(base[2] * k + 14 * diff));
        var a = pv[f.v[0]], bb = pv[f.v[1]], c = pv[f.v[2]];

        ctx.beginPath();
        ctx.moveTo(a[0], a[1]);
        ctx.lineTo(bb[0], bb[1]);
        ctx.lineTo(c[0], c[1]);
        ctx.closePath();
        ctx.fillStyle = 'rgb(' + r + ',' + g + ',' + b + ')';
        ctx.fill();
        ctx.strokeStyle = '#D4AF37';
        ctx.stroke();

        var alpha = Math.min(1, it.facing * 0.9);
        if (alpha >= 0.08 && f.cracks) {
          var uR0 = mApply(m, f.up);
          var rR0 = vCross(uR0, it.nR);
          var scale = 0.78;
          ctx.save();
          ctx.beginPath();
          ctx.moveTo(a[0], a[1]);
          ctx.lineTo(bb[0], bb[1]);
          ctx.lineTo(c[0], c[1]);
          ctx.closePath();
          ctx.clip();
          ctx.lineCap = 'round';
          ctx.lineJoin = 'round';

          function strokeCracks(lineW, color, aMul) {
            ctx.globalAlpha = Math.min(1, alpha * aMul);
            ctx.strokeStyle = color;
            ctx.lineWidth = lineW;
            f.cracks.forEach(function (segs) {
              ctx.beginPath();
              var started = false;
              for (var si = 0; si < segs.length; si++) {
                var pt = segs[si];
                if (!pt) { started = false; continue; }
                var wx = it.cR[0] + rR0[0] * pt[0] * scale + uR0[0] * pt[1] * scale;
                var wy = it.cR[1] + rR0[1] * pt[0] * scale + uR0[1] * pt[1] * scale;
                var wz = it.cR[2] + rR0[2] * pt[0] * scale + uR0[2] * pt[1] * scale;
                var pp = proj([wx, wy, wz]);
                if (!started) { ctx.moveTo(pp[0], pp[1]); started = true; }
                else ctx.lineTo(pp[0], pp[1]);
              }
              ctx.stroke();
            });
          }
          /* sombra suave */
          strokeCracks(Math.max(1.8, size / 55), 'rgba(40, 20, 5, 0.45)', 0.55);
          /* trinca dourada principal */
          strokeCracks(Math.max(1.2, size / 75), 'rgba(201, 162, 75, 0.95)', 0.95);
          /* núcleo ouro claro */
          strokeCracks(Math.max(0.7, size / 110), 'rgba(251, 234, 176, 0.9)', 0.85);
          /* brilho ouro fino */
          strokeCracks(Math.max(0.4, size / 160), 'rgba(255, 245, 210, 0.7)', 0.55);
          ctx.restore();
        }

        if (alpha < 0.12) return;
        var uR = mApply(m, f.up);
        var rR = vCross(uR, it.nR);
        var kk = 0.1;
        var P0 = proj(it.cR);
        var Pr = proj([it.cR[0] + rR[0] * kk, it.cR[1] + rR[1] * kk, it.cR[2] + rR[2] * kk]);
        var Pd = proj([it.cR[0] - uR[0] * kk, it.cR[1] - uR[1] * kk, it.cR[2] - uR[2] * kk]);
        var s = PX_UNIT / kk;
        ctx.setTransform(
          dpr * (Pr[0] - P0[0]) * s, dpr * (Pr[1] - P0[1]) * s,
          dpr * (Pd[0] - P0[0]) * s, dpr * (Pd[1] - P0[1]) * s,
          dpr * P0[0], dpr * P0[1]
        );
        ctx.globalAlpha = alpha;
        ctx.font = 'bold ' + TEXT_PX + 'px "Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillStyle = '#F4D879';
        var label = String(f.num);
        ctx.fillText(label, 0, 2);
        if (f.num === 6 || f.num === 9) {
          var w = ctx.measureText(label).width;
          ctx.fillRect(-w / 2, 22, w, 3);
        }
        ctx.globalAlpha = 1;
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      });
    }

    function resize() {
      size = canvas.clientWidth || 120;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      S = size * 0.36;
      canvas.width = Math.round(size * dpr);
      canvas.height = Math.round(size * dpr);
      render(q);
    }

    function qIdle(rx, ry) { return qMul(qAxis([1, 0, 0], rx), qAxis([0, 1, 0], ry)); }

    var t = 0;
    var rx = 0.4, ry = startY;
    var q = qIdle(rx, ry);
    var phase = 'idle';
    var phaseStart = 0;
    var qFrom = q, qTarget = q;
    var result = 1;
    var last = 0;
    var trembleAmp = 0.022 + Math.random() * 0.012;
    var trembleSpeed = 5.0 + Math.random() * 2.5;
    var tremblePhase = Math.random() * Math.PI * 2;

    function targetFor(n) {
      var f = faceOf[n];
      var q1 = qFromVectors(f.n, Z);
      var u = mApply(qMat(q1), f.up);
      var fix = Math.PI / 2 - Math.atan2(u[1], u[0]);
      return qMul(qAxis(Z, fix), q1);
    }

    function roll() {
      if (phase !== 'idle' && phase !== 'hold') return false;
      result = 1 + Math.floor(Math.random() * 20);
      qTarget = targetFor(result);
      if (reduceMotion) {
        q = qTarget;
        render(q);
        onRoll(result);
        return true;
      }
      phase = 'spin';
      phaseStart = performance.now();
      return true;
    }
    window.addEventListener('resize', resize);

    function frame(now) {
      var dt = last ? Math.min(now - last, 50) / 16.667 : 1;
      last = now;
      t += 0.016 * dt;
      var elapsed = now - phaseStart;

      if (phase === 'idle') {
        var jitterX = Math.sin(t * trembleSpeed + tremblePhase) * trembleAmp
                    + Math.sin(t * trembleSpeed * 2.4 + 1.1) * trembleAmp * 0.45
                    + Math.sin(t * 11 + tremblePhase * 2) * trembleAmp * 0.2;
        var jitterY = Math.cos(t * trembleSpeed * 0.9 + tremblePhase * 1.2) * trembleAmp * 0.9
                    + Math.sin(t * 9.5 + 0.4) * trembleAmp * 0.22;
        var jitterZ = Math.sin(t * trembleSpeed * 1.4 + 0.6) * trembleAmp * 0.35;
        q = qMul(qAxis([0, 0, 1], jitterZ), qIdle(rx + jitterX, ry + jitterY));
        render(q);
      } else if (phase === 'spin') {
        q = qNorm(qMul(qAxis([0, 1, 0], 0.38 * dt), qMul(qAxis([1, 0, 0], 0.22 * dt), q)));
        if (elapsed > 1500) {
          qFrom = q;
          phase = 'settle';
          phaseStart = now;
        }
        render(q);
      } else if (phase === 'settle') {
        var k = Math.min(elapsed / 700, 1);
        q = qSlerp(qFrom, qTarget, 1 - Math.pow(1 - k, 3));
        if (k >= 1) {
          onRoll(result);
          phase = 'hold';
          phaseStart = now;
        }
        render(q);
      } else if (phase === 'hold') {
        var hx = Math.sin(t * 7.5 + tremblePhase) * trembleAmp * 0.55
               + Math.sin(t * 13 + 0.7) * trembleAmp * 0.2;
        var hy = Math.cos(t * 6.2 + tremblePhase * 1.1) * trembleAmp * 0.5;
        q = qMul(qAxis([1, 0, 0], hx), qMul(qTarget, qAxis([0, 1, 0], hy)));
        render(q);
      }

      requestAnimationFrame(frame);
    }

    resize();
    if (!reduceMotion) requestAnimationFrame(frame);
    else render(q);

    return { roll: roll, busy: function () { return phase !== 'idle' && phase !== 'hold'; } };
  }

  function setupDice() {
    var base = [126, 35, 53];
    var results = [];
    var pending = 0;

    function done(n) {
      results.push(n);
      if (results.length < pending) return;
      var a = results[0], b = results[1], text;
      if (a === 1 && b === 1) text = 'Olhos de cobra! O servidor chorou em silêncio.';
      else if (a === 20 && b === 20) text = 'Dois 20! Muita sorte, mas os magos ainda precisam de tempo.';
      else if (a === 1 || b === 1) text = 'Você rolou ' + a + ' e ' + b + '. Um 1 por aí explica muita coisa.';
      else if (a + b >= 30) text = 'Você rolou ' + a + ' e ' + b + '. Os magos se sentiram motivados.';
      else text = 'Você rolou ' + a + ' e ' + b + '. Ajudou... um pouquinho.';
      if (perceptionEl) perceptionEl.textContent = text;
    }

    var d1 = createDie(document.getElementById('d20a'), base, done, 0.5);
    var d2 = createDie(document.getElementById('d20b'), base, done, 2.3);
    if (!d1 || !d2) return;

    function rollBoth() {
      if (d1.busy() || d2.busy()) return;
      results = [];
      pending = 2;
      if (perceptionEl && !reduceMotion) perceptionEl.textContent = 'Rolando...';
      d1.roll();
      if (reduceMotion) d2.roll();
      else window.setTimeout(function () { d2.roll(); }, 140);
    }

    [document.getElementById('d20a'), document.getElementById('d20b')].forEach(function (c) {
      c.addEventListener('click', rollBoth);
      c.addEventListener('keydown', function (ev) {
        if (ev.key === 'Enter' || ev.key === ' ') {
          ev.preventDefault();
          rollBoth();
        }
      });
    });
  }

  /* fumaça canvas — densa, como se o dado estivesse rachando */
  function createSmokeCanvas(host) {
    if (!host || reduceMotion) return;
    host.innerHTML = '';
    var c = document.createElement('canvas');
    c.className = 'smoke-canvas';
    c.setAttribute('aria-hidden', 'true');
    host.appendChild(c);
    var ctx = c.getContext('2d');
    if (!ctx) return;

    var dpr = 1, W = 0, H = 0;
    var particles = [];
    var MAX = 56;
    var lastSmoke = 0;
    var acc = 0;

    function resize() {
      var wrap = host.parentElement;
      var side = (wrap && wrap.clientWidth) || 120;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      W = Math.round(side * 2.0);
      H = Math.round(side * 2.6);
      c.width = Math.round(W * dpr);
      c.height = Math.round(H * dpr);
      c.style.width = W + 'px';
      c.style.height = H + 'px';
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function spawn(burst) {
      var n = burst ? 3 : 1;
      for (var k = 0; k < n; k++) {
        var heavy = Math.random() < 0.35;
        particles.push({
          x: W * 0.5 + (Math.random() - 0.5) * W * 0.38,
          y: H * 0.52 + Math.random() * H * 0.08,
          vx: (Math.random() - 0.5) * (heavy ? 0.55 : 0.85),
          vy: -(0.55 + Math.random() * 0.7),
          r: heavy ? (14 + Math.random() * 18) : (8 + Math.random() * 14),
          life: 0,
          max: heavy ? (2.6 + Math.random() * 2.2) : (1.6 + Math.random() * 2.0),
          hue: heavy ? (32 + Math.random() * 18) : (42 + Math.random() * 22),
          heavy: heavy
        });
      }
    }

    function tick(now) {
      if (!lastSmoke) lastSmoke = now;
      var dt = Math.min((now - lastSmoke) / 1000, 0.05);
      lastSmoke = now;
      acc += dt;
      while (acc > 0.04) {
        acc -= 0.04;
        if (particles.length < MAX) spawn(Math.random() < 0.25);
      }
      ctx.clearRect(0, 0, W, H);
      for (var i = particles.length - 1; i >= 0; i--) {
        var p = particles[i];
        p.life += dt;
        if (p.life >= p.max) { particles.splice(i, 1); continue; }
        var t = p.life / p.max;
        p.vx += Math.sin(p.life * 3.2 + p.hue) * 0.022;
        p.vy -= 0.006;
        p.x += p.vx;
        p.y += p.vy;
        p.r += p.heavy ? 0.18 : 0.14;

        var peak = p.heavy ? 0.95 : 0.82;
        var alpha = t < 0.1 ? (t / 0.1) * peak : (1 - Math.pow(t, 1.15)) * peak;

        var g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r);
        if (p.heavy) {
          g.addColorStop(0, 'hsla(' + p.hue + ',70%,72%,' + (alpha * 0.88) + ')');
          g.addColorStop(0.35, 'hsla(' + (p.hue - 6) + ',65%,52%,' + (alpha * 0.5) + ')');
          g.addColorStop(0.7, 'hsla(' + (p.hue - 12) + ',50%,32%,' + (alpha * 0.2) + ')');
          g.addColorStop(1, 'hsla(' + p.hue + ',40%,22%,0)');
        } else {
          g.addColorStop(0, 'hsla(' + p.hue + ',75%,80%,' + (alpha * 0.78) + ')');
          g.addColorStop(0.45, 'hsla(' + (p.hue - 8) + ',60%,58%,' + (alpha * 0.38) + ')');
          g.addColorStop(1, 'hsla(' + p.hue + ',45%,40%,0)');
        }
        ctx.beginPath();
        ctx.fillStyle = g;
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fill();
      }
      requestAnimationFrame(tick);
    }

    resize();
    /* estouro inicial — como se acabasse de rachar */
    for (var i = 0; i < 18; i++) spawn(true);
    window.addEventListener('resize', resize);
    requestAnimationFrame(tick);
  }

  function createSmoke() {
    if (reduceMotion) return;
    var boxes = document.querySelectorAll('.smoke');
    for (var b = 0; b < boxes.length; b++) createSmokeCanvas(boxes[b]);
  }

  createEmbers();
  createSmoke();
  setupDice();
})();

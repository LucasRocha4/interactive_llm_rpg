(function () {
  var reduceMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  var perceptions = [
    'Teste de percepção: falhou. Essa rota não existe.',
    'Você se perdeu entre Auria e Vesper. Volte para a taverna.',
    'Um 1 natural. A página fugiu.',
    'Este mapa nunca chegou à Fenda do Meio.',
    'Aqui só tem estrada vazia... e nenhuma página.',
    'Você rolou furtividade e o link sumiu.'
  ];

  var perceptionEl = document.getElementById('perception');
  if (perceptionEl) {
    perceptionEl.textContent = perceptions[Math.floor(Math.random() * perceptions.length)];
  }

  var routeEl = document.getElementById('route-path');
  if (routeEl && routeEl.textContent.indexOf('{{') !== -1) {
    routeEl.textContent = location.pathname;
  }

  function createEmbers() {
    var box = document.getElementById('embers');
    if (!box || reduceMotion) return;
    var total = 60;
    for (var i = 0; i < total; i++) {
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

  /* ---------- dado 3D (canvas 2D, sem dependências) ---------- */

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

  function createDie() {
    var canvas = document.getElementById('d20');
    if (!canvas) return;
    var ctx = canvas.getContext('2d');
    if (!ctx) return;

    function showRoll(n) {
      if (!perceptionEl) return;
      if (n === 20) {
        perceptionEl.textContent = 'Você rolou 20. Acerto crítico, mas a página continua não existindo.';
      } else if (n === 1) {
        perceptionEl.textContent = 'Você rolou 1. Falha crítica. Até o dado desistiu de procurar.';
      } else {
        perceptionEl.textContent = 'Você rolou ' + n + '. A página continua perdida.';
      }
    }

    /* geometria: icosaedro */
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
        v: f,
        c: ctr,
        n: vNorm(ctr),
        up: vNorm([a[0] - ctr[0], a[1] - ctr[1], a[2] - ctr[2]]),
        num: 0
      };
    });

    /* numeração de d20 de verdade: faces opostas somam 21 */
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

    /* câmera / render */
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
        var r = Math.min(255, Math.round(122 * k + 20 * diff));
        var g = Math.min(255, Math.round(22 * k + 8 * diff));
        var b = Math.min(255, Math.round(52 * k + 14 * diff));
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

        /* número na face, acompanhando a perspectiva */
        var alpha = Math.min(1, it.facing * 0.9);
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

    /* animação */
    function qIdle(rx, ry) { return qMul(qAxis([1, 0, 0], rx), qAxis([0, 1, 0], ry)); }

    var t = 0;
    var rx = 0.4, ry = 0.5;
    var q = qIdle(rx, ry);
    var phase = 'idle';
    var phaseStart = 0;
    var qFrom = q, qTarget = q;
    var result = 1;
    var last = 0;

    function targetFor(n) {
      var f = faceOf[n];
      var q1 = qFromVectors(f.n, Z);
      var u = mApply(qMat(q1), f.up);
      var fix = Math.PI / 2 - Math.atan2(u[1], u[0]);
      return qMul(qAxis(Z, fix), q1);
    }

    function roll() {
      if (phase !== 'idle' && phase !== 'hold') return;
      result = 1 + Math.floor(Math.random() * 20);
      qTarget = targetFor(result);

      if (reduceMotion) {
        q = qTarget;
        render(q);
        showRoll(result);
        return;
      }

      phase = 'spin';
      phaseStart = performance.now();
      if (perceptionEl) perceptionEl.textContent = 'Rolando...';
    }

    canvas.addEventListener('click', roll);
    canvas.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter' || ev.key === ' ') {
        ev.preventDefault();
        roll();
      }
    });
    window.addEventListener('resize', resize);

    function frame(now) {
      var dt = last ? Math.min(now - last, 50) / 16.667 : 1;
      last = now;
      t += 0.016 * dt;
      var elapsed = now - phaseStart;

      if (phase === 'idle') {
        ry += 0.014 * dt;
        rx = 0.4 + Math.sin(t * 0.9) * 0.18;
        q = qIdle(rx, ry);
      } else if (phase === 'spin') {
        ry += 0.38 * dt;
        rx += 0.22 * dt;
        q = qIdle(rx, ry);
        if (elapsed > 1500) {
          qFrom = q;
          phase = 'settle';
          phaseStart = now;
        }
      } else if (phase === 'settle') {
        var k = Math.min(elapsed / 700, 1);
        q = qSlerp(qFrom, qTarget, 1 - Math.pow(1 - k, 3));
        if (k >= 1) {
          showRoll(result);
          phase = 'hold';
          phaseStart = now;
        }
      } else if (phase === 'hold') {
        q = qTarget;
        if (elapsed > 2600) {
          qFrom = q;
          phase = 'back';
          phaseStart = now;
        }
      } else if (phase === 'back') {
        var k2 = Math.min(elapsed / 700, 1);
        ry += 0.014 * dt;
        rx = 0.4 + Math.sin(t * 0.9) * 0.18;
        q = qSlerp(qFrom, qIdle(rx, ry), k2 * k2 * (3 - 2 * k2));
        if (k2 >= 1) phase = 'idle';
      }

      render(q);
      requestAnimationFrame(frame);
    }

    resize();
    if (!reduceMotion) requestAnimationFrame(frame);
  }

  createEmbers();
  createDie();
})();

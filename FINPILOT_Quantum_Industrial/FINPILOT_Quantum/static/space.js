// Shared deep-space, cosmic dust, twinkling stars, and orbiting planets renderer.
window.initSpaceCanvas = function initSpaceCanvas(canvasSelector = '#universe', initialMotion = true) {
  const canvas = document.querySelector(canvasSelector);
  if (!canvas) return { setMotion() {}, isMotion: () => false };
  const ctx = canvas.getContext('2d');

  let motion = initialMotion && !matchMedia('(prefers-reduced-motion: reduce)').matches;
  let stars = [];
  let meteors = [];
  let spacePhase = 0;

  function drawNebula(x, y, radius, innerColor, midColor) {
    const g = ctx.createRadialGradient(x, y, radius * 0.05, x, y, radius);
    g.addColorStop(0, innerColor);
    g.addColorStop(0.5, midColor);
    g.addColorStop(1, 'rgba(3, 6, 18, 0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(x, y, radius, 0, Math.PI * 2);
    ctx.fill();
  }

  function drawPlanetSphere(x, y, r, palette, tilt = -0.25, bands = true) {
    const halo = ctx.createRadialGradient(x, y, r * 0.85, x, y, r * 1.55);
    halo.addColorStop(0, palette.halo);
    halo.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(x, y, r * 1.55, 0, Math.PI * 2);
    ctx.fill();

    ctx.save();
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.clip();

    const sphere = ctx.createRadialGradient(x - r * 0.38, y - r * 0.38, r * 0.1, x + r * 0.15, y + r * 0.2, r * 1.25);
    sphere.addColorStop(0, palette.light);
    sphere.addColorStop(0.45, palette.mid);
    sphere.addColorStop(0.85, palette.dark);
    sphere.addColorStop(1, '#040614');
    ctx.fillStyle = sphere;
    ctx.fillRect(x - r, y - r, r * 2, r * 2);

    if (bands) {
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(tilt);
      for (let i = -3; i <= 3; i++) {
        ctx.fillStyle = i % 2 === 0 ? palette.bandA : palette.bandB;
        ctx.fillRect(-r * 1.2, i * (r * 0.22), r * 2.4, r * 0.11);
      }
      ctx.restore();
    }

    const shadow = ctx.createRadialGradient(x - r * 0.45, y - r * 0.4, r * 0.2, x, y, r * 1.05);
    shadow.addColorStop(0, 'rgba(255,255,255,0.08)');
    shadow.addColorStop(0.65, 'rgba(4,7,20,0.08)');
    shadow.addColorStop(1, 'rgba(3,5,16,0.78)');
    ctx.fillStyle = shadow;
    ctx.fillRect(x - r, y - r, r * 2, r * 2);
    ctx.restore();

    ctx.save();
    ctx.strokeStyle = palette.rim;
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.arc(x, y, r - 0.5, Math.PI * 0.95, Math.PI * 1.68);
    ctx.stroke();
    ctx.restore();
  }

  function drawRingedPlanet(x, y, r, tilt) {
    const rx = r * 2.25;
    const ry = r * 0.56;

    const drawRingHalf = (startAngle, endAngle) => {
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(tilt);
      ctx.beginPath();
      ctx.ellipse(0, 0, rx, ry, 0, startAngle, endAngle);
      ctx.strokeStyle = 'rgba(205, 220, 240, 0.20)';
      ctx.lineWidth = Math.max(3, r * 0.18);
      ctx.stroke();

      ctx.beginPath();
      ctx.ellipse(0, 0, rx * 0.84, ry * 0.84, 0, startAngle, endAngle);
      ctx.strokeStyle = 'rgba(155, 175, 205, 0.25)';
      ctx.lineWidth = Math.max(2, r * 0.11);
      ctx.stroke();

      ctx.beginPath();
      ctx.ellipse(0, 0, rx * 1.09, ry * 1.09, 0, startAngle, endAngle);
      ctx.strokeStyle = 'rgba(220, 232, 248, 0.11)';
      ctx.lineWidth = 1.2;
      ctx.stroke();
      ctx.restore();
    };

    drawRingHalf(Math.PI, Math.PI * 2);
    drawPlanetSphere(
      x,
      y,
      r,
      {
        halo: 'rgba(130, 165, 220, 0.16)',
        light: '#cbd8ea',
        mid: '#4a648c',
        dark: '#192238',
        bandA: 'rgba(203, 216, 234, 0.10)',
        bandB: 'rgba(110, 138, 180, 0.09)',
        rim: 'rgba(218, 230, 248, 0.42)',
      },
      tilt
    );
    drawRingHalf(0, Math.PI);
  }

  function drawSpace(now) {
    const w = innerWidth;
    const h = innerHeight;
    ctx.clearRect(0, 0, w, h);

    ctx.save();
    ctx.translate(w * 0.5, h * 0.5);
    ctx.rotate(-0.42);
    const mw = ctx.createLinearGradient(0, -h * 0.35, 0, h * 0.35);
    mw.addColorStop(0, 'rgba(15, 25, 58, 0)');
    mw.addColorStop(0.5, 'rgba(38, 62, 118, 0.10)');
    mw.addColorStop(1, 'rgba(15, 25, 58, 0)');
    ctx.fillStyle = mw;
    ctx.fillRect(-w, -h * 0.35, w * 2, h * 0.7);
    ctx.restore();

    drawNebula(w * 0.78, h * 0.22, Math.max(w, h) * 0.34, 'rgba(42, 92, 175, 0.16)', 'rgba(88, 52, 168, 0.06)');
    drawNebula(w * 0.22, h * 0.74, Math.max(w, h) * 0.3, 'rgba(24, 145, 185, 0.12)', 'rgba(30, 48, 120, 0.05)');
    drawNebula(w * 0.5, h * 0.45, Math.max(w, h) * 0.28, 'rgba(120, 75, 210, 0.06)', 'rgba(10, 20, 52, 0.02)');

    stars.forEach((s) => {
      if (motion) {
        s.y -= s.s;
        if (s.y < -4) {
          s.y = h + 4;
          s.x = Math.random() * w;
        }
      }
      const a = 0.28 + Math.sin(now * 0.0014 + s.p) * 0.28 + 0.2;
      ctx.fillStyle = `rgba(${s.tint},${Math.max(0.1, Math.min(0.95, a))})`;
      ctx.beginPath();
      ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
      ctx.fill();

      if (s.flare) {
        ctx.strokeStyle = `rgba(${s.tint},${Math.max(0.1, a * 0.55)})`;
        ctx.lineWidth = 0.7;
        ctx.beginPath();
        ctx.moveTo(s.x - s.r * 3.2, s.y);
        ctx.lineTo(s.x + s.r * 3.2, s.y);
        ctx.moveTo(s.x, s.y - s.r * 3.2);
        ctx.lineTo(s.x, s.y + s.r * 3.2);
        ctx.stroke();
      }
    });

    if (motion && Math.random() < 0.008 && meteors.length < 2) {
      meteors.push({
        x: Math.random() * w * 0.7 + w * 0.15,
        y: Math.random() * h * 0.35,
        vx: -6.5 - Math.random() * 3,
        vy: 2.8 + Math.random() * 1.8,
        life: 1,
      });
    }
    meteors = meteors.filter((m) => {
      m.x += m.vx;
      m.y += m.vy;
      m.life -= 0.025;
      if (m.life <= 0) return false;
      const grad = ctx.createLinearGradient(m.x, m.y, m.x - m.vx * 8, m.y - m.vy * 8);
      grad.addColorStop(0, `rgba(195, 248, 255, ${m.life * 0.85})`);
      grad.addColorStop(1, 'rgba(85, 232, 255, 0)');
      ctx.strokeStyle = grad;
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(m.x, m.y);
      ctx.lineTo(m.x - m.vx * 8, m.y - m.vy * 8);
      ctx.stroke();
      return true;
    });

    const t = motion ? spacePhase : 0.6;
    const minDim = Math.min(w, h);

    const saturnR = Math.max(38, Math.min(72, minDim * 0.082));
    drawRingedPlanet(w * 0.86 + Math.sin(t * 0.3) * 6, h * 0.2 + Math.cos(t * 0.25) * 5, saturnR, -0.34);

    const iceR = Math.max(24, Math.min(46, minDim * 0.05));
    const iceX = (w > 900 ? 290 : w * 0.2) + Math.cos(t * 0.22) * 5;
    const iceY = h * 0.76 + Math.sin(t * 0.28) * 5;

    ctx.save();
    ctx.translate(iceX, iceY);
    ctx.rotate(0.28);
    ctx.strokeStyle = 'rgba(110, 220, 255, 0.16)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.ellipse(0, 0, iceR * 1.9, iceR * 0.62, 0, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();

    const moonAngle = t * 0.7;
    const mx = iceX + Math.cos(moonAngle) * iceR * 1.9 * Math.cos(0.28) - Math.sin(moonAngle) * iceR * 0.62 * Math.sin(0.28);
    const my = iceY + Math.cos(moonAngle) * iceR * 1.9 * Math.sin(0.28) + Math.sin(moonAngle) * iceR * 0.62 * Math.cos(0.28);
    const moonInFront = Math.sin(moonAngle) >= 0;
    const drawMoon = () => {
      drawPlanetSphere(
        mx,
        my,
        Math.max(5, iceR * 0.22),
        {
          halo: 'rgba(180, 230, 255, 0.25)',
          light: '#eef8ff',
          mid: '#7ca7d9',
          dark: '#1e2c54',
          bandA: 'transparent',
          bandB: 'transparent',
          rim: 'rgba(220, 248, 255, 0.6)',
        },
        0,
        false
      );
    };

    if (!moonInFront) drawMoon();
    drawPlanetSphere(
      iceX,
      iceY,
      iceR,
      {
        halo: 'rgba(115, 175, 215, 0.15)',
        light: '#c7dfee',
        mid: '#396482',
        dark: '#112236',
        bandA: 'rgba(199, 223, 238, 0.09)',
        bandB: 'rgba(95, 145, 175, 0.08)',
        rim: 'rgba(205, 232, 248, 0.45)',
      },
      0.2
    );
    if (moonInFront) drawMoon();

    const dwarfR = Math.max(18, Math.min(34, minDim * 0.036));
    drawPlanetSphere(
      w * 0.9,
      h * 0.84,
      dwarfR,
      {
        halo: 'rgba(195, 155, 120, 0.13)',
        light: '#e2c1a0',
        mid: '#7a594c',
        dark: '#231b26',
        bandA: 'rgba(226, 193, 160, 0.10)',
        bandB: 'rgba(140, 108, 110, 0.08)',
        rim: 'rgba(236, 205, 175, 0.4)',
      },
      -0.18
    );
  }

  function resize() {
    canvas.width = innerWidth * devicePixelRatio;
    canvas.height = innerHeight * devicePixelRatio;
    ctx.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);
    const count = Math.min(180, Math.max(85, Math.floor((innerWidth * innerHeight) / 9500)));
    const tints = ['165,225,255', '225,238,255', '186,162,255', '110,238,255'];
    stars = Array.from({ length: count }, () => ({
      x: Math.random() * innerWidth,
      y: Math.random() * innerHeight,
      r: Math.random() * 1.6 + 0.3,
      s: Math.random() * 0.22 + 0.04,
      p: Math.random() * Math.PI * 2,
      tint: tints[Math.floor(Math.random() * tints.length)],
      flare: Math.random() > 0.93,
    }));
    drawSpace(performance.now());
  }

  function animate(now = performance.now()) {
    spacePhase += 0.012;
    drawSpace(now);
    if (motion) requestAnimationFrame(animate);
  }

  addEventListener('resize', resize);
  resize();
  if (motion) animate();

  return {
    isMotion: () => motion,
    setMotion(next) {
      motion = Boolean(next);
      if (motion) animate();
      else drawSpace(performance.now());
    },
  };
};

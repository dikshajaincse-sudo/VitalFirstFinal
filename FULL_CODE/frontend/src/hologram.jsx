import { useEffect, useRef } from "react";
import "./hologram.css";

// Anatomical cross sections in model space: height, lateral offset,
// forward offset, half-width and depth. Mirror paired limbs about the spine.
const trunk = [
  [17, 0, -2, 4, 4],
  [23, 0, -1, 4.6, 5],
  [26, 0, -1, 6, 6],
  [29, 0, -1, 13, 8],
  [32, 0, 0, 18, 9],
  [37, 0, 0, 17, 10.5],
  [42, 0, 0.4, 16, 11],
  [48, 0, 0, 15, 10],
  [55, 0, -0.4, 12.8, 8.7],
  [61, 0, 0, 12, 8],
  [66, 0, 0.3, 13.2, 9],
  [72, 0, -0.4, 15, 10],
  [78, 0, -1, 15, 10.5],
  [82, 0, -1, 12, 9],
  [86, 0, 0, 4, 5],
];
const head = [
  [1, 0, -1, 0.6, 1],
  [2, 0, -1, 4.2, 5],
  [4, 0, -1, 6.2, 7.2],
  [7, 0, -1, 7.3, 9],
  [10, 0, -0.6, 7.5, 9.3],
  [12, 0, -0.6, 7, 8.8],
  [14, 0, 0.2, 6.9, 8.1],
  [16, 0, 1, 6.2, 7.2],
  [18, 0, 2.6, 5.4, 5.4],
  [20, 0, 4, 3.8, 4],
  [21, 0, 5, 2, 2.6],
];
const arm = [
  [29, 15, 0, 1, 2],
  [31, 17, 0, 4, 5],
  [35, 18, 0, 5.1, 6],
  [40, 19, 0, 4.8, 5.3],
  [46, 20, 0, 4.2, 5],
  [53, 22, -1, 3.4, 4],
  [58, 23, -1, 3, 3.5],
  [62, 24, 0, 3.6, 4],
  [67, 25, 1, 3.2, 3.6],
  [74, 27, 2, 2, 2.4],
  [78, 27.6, 3, 1.8, 2.5],
  [82, 28, 3, 2, 3.6],
  [85, 28, 3, 1.6, 3.3],
  [90, 27.4, 3.5, 1, 2.6],
  [92, 27, 4, 0.5, 1],
];
const leg = [
  [70, 8, -1, 5, 7],
  [76, 8, -1, 7.5, 10],
  [84, 8.5, 0, 7.6, 9.5],
  [91, 9, 0.3, 7, 8.8],
  [100, 9, 1, 5.6, 7],
  [108, 9, 1.5, 4.5, 5.3],
  [113, 9, 1.5, 4.3, 5.2],
  [118, 9, 0, 4.5, 5.5],
  [126, 9, -1, 5.1, 6.5],
  [132, 9, -2, 4.7, 5.7],
  [141, 9, -2, 3.4, 4],
  [150, 9, -2, 2.5, 3],
  [154, 9, -2, 2.8, 3.4],
  [157, 9, 0, 3, 5],
  [160, 9.5, 4, 3.7, 9],
  [162, 10, 4, 3.8, 9.5],
  [163, 10, 4, 3, 8],
];
const nose = [
  [10, 0, 8, 0.3, 0.4],
  [14, 0, 9, 1.2, 1.8],
  [15, 0, 8, 1.5, 1],
];
const parts = [
  [trunk, 1],
  [head, 1],
  [nose, 1],
  ...[-1, 1].flatMap((side) => [
    [arm, side],
    [leg, side],
    [
      [
        [11, 7, 0, 0.6, 1],
        [13, 7, 0, 1, 1.5],
        [16, 7, 0, 0.5, 0.8],
      ],
      side,
    ],
  ]),
];
const tau = Math.PI * 2;

function draw(ctx, angle, dark) {
  const c = Math.cos(angle),
    s = Math.sin(angle);
  const ink = dark ? "144,251,255" : "0,105,102";
  const color = (a) => "rgba(" + ink + "," + a + ")";
  const line = (points, opacity, width = 0.32) => {
    ctx.beginPath();
    for (const [x, y] of points) ctx.lineTo(x, y);
    ctx.strokeStyle = color(opacity);
    ctx.lineWidth = width;
    ctx.stroke();
  };
  ctx.clearRect(-70, -4, 140, 175);
  const aura = ctx.createRadialGradient(0, 67, 2, 0, 67, 67);
  aura.addColorStop(0, dark ? "#2be6fa2b" : "#14baad21");
  aura.addColorStop(1, "transparent");
  ctx.fillStyle = aura;
  ctx.fillRect(-68, 0, 136, 136);
  for (const [y, r, tilt] of [
    [163, 32, 0],
    [74, 51, -0.22],
    [79, 46, 0.23],
  ]) {
    ctx.beginPath();
    ctx.ellipse(0, y, r, r * 0.17, tilt, 0, tau);
    ctx.lineWidth = 0.45;
    ctx.strokeStyle = color(0.4);
    ctx.stroke();
  }

  // Orthographic projection of rotated elliptical sections. The silhouette
  // follows the tangent of each ellipse, while meridians rotate with the body.
  for (const [sections, side] of parts) {
    const rows = sections.map(([y, x, z, w, d]) => [
      x * side * c + z * s,
      y,
      Math.hypot(w * c, d * s),
      w * c,
      d * s,
    ]);
    const edge = (sign) => rows.map(([x, y, r]) => [x + sign * r, y]);
    const contour = [...edge(-1), ...edge(1).reverse()];
    const lo = Math.min(...contour.map((p) => p[0]));
    const hi = Math.max(...contour.map((p) => p[0]));
    const glass = ctx.createLinearGradient(lo, 0, hi, 0);
    for (const [at, a] of [
      [0, 0.68],
      [0.18, 0.32],
      [0.5, 0.09],
      [0.8, 0.2],
      [1, 0.56],
    ])
      glass.addColorStop(at, color(a));
    line([...contour, contour[0]], 0.84, 0.52);
    ctx.fillStyle = glass;
    ctx.fill();
    for (let i = 0; i < 14; i++) {
      const t = (tau * i) / 14;
      line(
        rows.map(([x, y, , w, d]) => [
          x + w * Math.cos(t) + d * Math.sin(t),
          y,
        ]),
        0.13 + 0.18 * Math.max(0, Math.sin(t - angle)),
      );
    }
    for (const [x, y, r] of rows) {
      ctx.beginPath();
      ctx.ellipse(x, y, r, r * 0.13, 0, 0, tau);
      ctx.strokeStyle = color(0.22);
      ctx.lineWidth = 0.28;
      ctx.stroke();
    }
  }
  // Internal thoracic arcs, clavicles and spine.
  for (const side of [-1, 1]) {
    for (let i = 0; i < 9; i++) {
      const r = 13 - Math.abs(i - 4) * 0.85;
      line(
        Array.from({ length: 19 }, (_, j) => {
          const t = (Math.PI * j) / 18;
          return [
            side * r * Math.sin(t) * c - 7 * Math.cos(t) * s,
            31 + i * 2.65 + 3 * Math.sin(t) + j * 0.17,
          ];
        }),
        0.55,
        0.52,
      );
    }
    line(
      [
        [0, 31],
        [side * 8 * c + 5 * s, 29],
        [side * 17 * c, 31],
      ],
      0.66,
      0.75,
    );
  }
  line(
    [
      [0, 16],
      [-5 * s, 31],
      [-7 * s, 45],
      [-4 * s, 62],
      [-7 * s, 77],
    ],
    0.58,
    1,
  );
}

export default function Hologram({ variant }) {
  const ref = useRef(null);
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    let frame,
      visible = false,
      angle = 0.38,
      last = 0;
    const paint = () => draw(ctx, angle, variant === "login");
    const tick = (time) => {
      if (time - last >= 30) {
        angle += (Math.min(time - last, 60) * tau) / 34000;
        last = time;
        paint();
      }
      frame = requestAnimationFrame(tick);
    };
    const sync = () => {
      cancelAnimationFrame(frame);
      if (!visible || document.hidden) return;
      paint();
      if (!motion.matches) frame = requestAnimationFrame(tick);
    };
    const resize = new ResizeObserver(() => {
      const scale = Math.min(3, window.devicePixelRatio || 1.5);
      canvas.width = Math.round(canvas.clientWidth * scale);
      canvas.height = Math.round(canvas.clientHeight * scale);
      ctx.setTransform(
        canvas.width / 140,
        0,
        0,
        canvas.height / 175,
        canvas.width / 2,
        (canvas.height * 4) / 175,
      );
      paint();
    });
    const view = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    });
    resize.observe(canvas);
    view.observe(canvas);
    motion.addEventListener("change", sync);
    document.addEventListener("visibilitychange", sync);
    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect();
      view.disconnect();
      motion.removeEventListener("change", sync);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [variant]);
  return (
    <canvas
      ref={ref}
      aria-hidden="true"
      className={"vf-holo vf-holo-" + variant}
    />
  );
}

/* mesc_circle (Pyro Studio): red hand-drawn ring around (x, y) with radius r, drawn on. */
SKINS.mesc_circle = (P, K, tl) => {
  const c = P.content, r = c.r || 140, size = r * 2 + 80;
  const g = K.div({ left: (c.x - size / 2) + "px", top: (c.y - size / 2) + "px", width: size + "px", height: size + "px" });
  const sv = K.svg("svg", { width: size, height: size, viewBox: "0 0 " + size + " " + size }, g);
  const cx = size / 2, rnd = K.rng(P.seed);
  let d = "";
  for (let i = 0; i <= 40; i++) {
    const a = -1.2 + (i / 40) * (Math.PI * 2 + 0.5), rr = r * (1 + (rnd() - 0.5) * 0.06 + (i / 40) * 0.05);
    d += (i ? "L" : "M") + (cx + Math.cos(a) * rr * 1.08).toFixed(1) + " " + (cx + Math.sin(a) * rr).toFixed(1);
  }
  const path = K.svg("path", { d, fill: "none", stroke: c.color || P.colors.red, "stroke-width": 16, "stroke-linecap": "round", "stroke-linejoin": "round" }, sv);
  path.style.filter = "drop-shadow(0 4px 0 rgba(0,0,0,.5))";
  const L = 2 * Math.PI * r * 1.3 + 100;
  path.setAttribute("stroke-dasharray", L); path.setAttribute("stroke-dashoffset", L);
  tl.to(path, { attr: { "stroke-dashoffset": 0 }, duration: 0.4, ease: "power2.out" }, 0.03);
  tl.to(g, { opacity: 0, duration: 0.15 }, P.duration - 0.15);
};

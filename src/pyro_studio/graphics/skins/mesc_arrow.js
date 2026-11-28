/* mesc_arrow (Pyro Studio): thick white arrow with black outline pointing at (x, y).
   content: x, y = tip, angle = degrees the arrow points (0 = right, 90 = down), len, color. */
SKINS.mesc_arrow = (P, K, tl) => {
  const c = P.content, len = c.len || 380, ang = c.angle == null ? 135 : c.angle, color = c.color || "#fff";
  const g = K.div({ left: (c.x - len) + "px", top: (c.y - 90) + "px", width: len + "px", height: "180px", opacity: 0,
    transformOrigin: len + "px 90px", transform: "rotate(" + ang + "deg)" });
  const sv = K.svg("svg", { width: len, height: 180, viewBox: "0 0 " + len + " 180" }, g);
  const hw = 150, sh = 52;
  K.svg("path", { d: "M0 " + (90 - sh / 2) + " L" + (len - hw) + " " + (90 - sh / 2) + " L" + (len - hw) + " 6 L" + len + " 90 L" + (len - hw) + " 174 L" + (len - hw) + " " + (90 + sh / 2) + " L0 " + (90 + sh / 2) + " Z",
    fill: color, stroke: "#000", "stroke-width": 12, "stroke-linejoin": "round", "paint-order": "stroke" }, sv);
  g.style.filter = "drop-shadow(0 10px 0 rgba(0,0,0,.45)) drop-shadow(0 0 18px rgba(255,255,255,.35))";
  const rad = ang * Math.PI / 180, dx = -Math.cos(rad) * 140, dy = -Math.sin(rad) * 140, d = P.duration;
  tl.fromTo(g, { opacity: 0, x: dx, y: dy, scale: 0.7 }, { opacity: 1, x: 0, y: 0, scale: 1, duration: 0.3, ease: "back.out(1.8)", immediateRender: false }, 0.02);
  tl.to(g, { x: -Math.cos(rad) * 26, y: -Math.sin(rad) * 26, duration: 0.28, ease: "sine.inOut", yoyo: true, repeat: Math.max(1, Math.floor((d - 0.5) / 0.28)) }, 0.35);
  tl.to(g, { opacity: 0, duration: 0.15 }, d - 0.15);
};

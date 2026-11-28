/* mesc_headline (Pyro Studio, MESC look): bold italic condensed white headline with glow, words
   snap in from below with overshoot. content.headline (newline = new line), content.highlight =
   words in yellow, content.y = top in px (default 260), content.size = max font size. */
SKINS.mesc_headline = (P, K, tl) => {
  const c = P.content, C = P.colors, W = P.w;
  const lines = String(c.headline || "").toUpperCase().split("\n");
  const longest = Math.max(...lines.map((l) => l.length), 1);
  const size = Math.min(c.size || 170, Math.floor((W - 90) / (longest * 0.47)));
  const hl = new Set((c.highlight || []).map((w) => String(w).toUpperCase()));
  const top = c.y == null ? 260 : c.y;
  const box = K.div({ left: "0px", top: top + "px", width: W + "px", textAlign: "center" });
  const words = [];
  lines.forEach((line) => {
    const row = document.createElement("div");
    Object.assign(row.style, { lineHeight: size * 0.98 + "px", whiteSpace: "nowrap" });
    line.split(" ").forEach((w) => {
      const s = document.createElement("span");
      s.textContent = w;
      Object.assign(s.style, {
        display: "inline-block", fontFamily: K.font("heavy"), fontSize: size + "px", fontStyle: "italic",
        margin: "0 " + Math.round(size * 0.1) + "px", color: hl.has(w) ? C.yellow : "#fff", transform: "skewX(-8deg)", opacity: 0,
        webkitTextStroke: Math.round(size / 16) + "px #000", paintOrder: "stroke fill",
        textShadow: hl.has(w) ? "0 0 36px rgba(255,213,0,.75)" : "0 0 34px rgba(110,170,255,.85), 0 6px 0 rgba(0,0,0,.6)",
      });
      row.appendChild(s); words.push(s);
    });
    box.appendChild(row);
  });
  const d = P.duration, out = Math.min(0.2, d * 0.2);
  words.forEach((s, i) => {
    tl.fromTo(s, { y: 90, scale: 0.6, opacity: 0 }, { y: 0, scale: 1, opacity: 1, duration: 0.32, ease: "back.out(2.2)", immediateRender: false }, 0.04 + i * 0.07);
  });
  tl.fromTo(box, { scale: 1 }, { scale: 1.05, duration: d, ease: "none", immediateRender: false }, 0);
  tl.to(box, { opacity: 0, y: -30, duration: out, ease: "power2.in" }, d - out);
};

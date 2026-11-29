/* mesc_caption (Pyro Studio): spoken-word captions, 1 to 3 words at a time in the lower third,
   Anton caps, white with black outline, emphasised word in yellow, each group pops in.
   content.words = [[text, start_s, end_s, emphasis 0|1]] relative to the cue; content.y. */
SKINS.mesc_caption = (P, K, tl) => {
  const c = P.content, C = P.colors, W = P.w;
  const words = (c.words || []).map((w) => ({ t: c.uppercase === false ? String(w[0]) : String(w[0]).toUpperCase(), s: w[1], e: w[2], em: !!w[3] }));
  const maxWords = c.max_words || 3, fixed = c.size || 0, emColor = c.color || C.yellow;
  const groups = [];
  let cur = [];
  words.forEach((w) => {
    const prev = cur[cur.length - 1];
    const len = cur.reduce((a, x) => a + x.t.length + 1, 0) + w.t.length;
    if (cur.length && (cur.length >= maxWords || len > 17 || w.s - prev.e > 0.45 || /[.!?]$/.test(prev.t))) { groups.push(cur); cur = []; }
    cur.push(w);
  });
  if (cur.length) groups.push(cur);
  const top = c.y == null ? 1330 : c.y;
  groups.forEach((g, gi) => {
    const start = g[0].s, next = groups[gi + 1];
    const end = Math.min(next ? next[0].s : g[g.length - 1].e + 0.25, g[g.length - 1].e + 0.45);
    const size = fixed ? (g.reduce((a, x) => a + x.t.length + 1, 0) > 13 ? Math.round(fixed * 0.82) : fixed) : (g.reduce((a, x) => a + x.t.length + 1, 0) > 13 ? 92 : 112);
    const el = K.div({ left: "0px", top: top + "px", width: W + "px", textAlign: "center", opacity: 0 });
    g.forEach((w) => {
      const s = document.createElement("span");
      s.textContent = w.t + " ";
      Object.assign(s.style, {
        display: "inline-block", fontFamily: K.font("heavy"), fontSize: size + "px", lineHeight: size * 1.05 + "px",
        color: w.em ? emColor : "#fff", webkitTextStroke: Math.round(size / 11) + "px #000", paintOrder: "stroke fill",
        textShadow: "0 8px 0 rgba(0,0,0,.55), 0 0 26px rgba(0,0,0,.6)", margin: "0 8px",
      });
      el.appendChild(s);
    });
    tl.set(el, { opacity: 1, scale: 0.86 }, start);
    tl.to(el, { scale: 1, duration: 0.14, ease: "back.out(2.6)" }, start);
    tl.set(el, { opacity: 0 }, end);
  });
};

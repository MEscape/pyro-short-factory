/* mesc_number (Pyro Studio): big number that counts up with glow and a label.
   content: value (number), unit (for example a euro sign or SCHUSS), label, decimals, y. */
SKINS.mesc_number = (P, K, tl) => {
  const c = P.content, C = P.colors, W = P.w, dec = c.decimals || 0, top = c.y == null ? 520 : c.y;
  const box = K.div({ left: "0px", top: top + "px", width: W + "px", textAlign: "center", opacity: 0 });
  const num = document.createElement("div");
  Object.assign(num.style, { fontFamily: K.font("heavy"), fontStyle: "italic", fontSize: "300px", lineHeight: "300px", color: c.color || "#fff",
    webkitTextStroke: "14px #000", paintOrder: "stroke fill", textShadow: "0 0 50px rgba(110,170,255,.9), 0 14px 0 rgba(0,0,0,.55)", transform: "skewX(-8deg)" });
  box.appendChild(num);
  if (c.label) {
    const l = document.createElement("div");
    l.textContent = String(c.label).toUpperCase();
    Object.assign(l.style, { fontFamily: K.font("heavy"), fontSize: "92px", color: C.yellow, webkitTextStroke: "8px #000", paintOrder: "stroke fill", fontStyle: "italic", transform: "skewX(-8deg)" });
    box.appendChild(l);
  }
  const state = { v: 0 }, unit = c.unit ? " " + c.unit : "", target = Number(c.value) || 0;
  const draw = () => { num.textContent = state.v.toFixed(dec).replace(".", ",") + unit; };
  draw();
  tl.fromTo(box, { opacity: 0, scale: 0.5 }, { opacity: 1, scale: 1, duration: 0.3, ease: "back.out(2)", immediateRender: false }, 0.02);
  tl.fromTo(state, { v: 0 }, { v: target, duration: Math.min(0.9, P.duration * 0.5), ease: "power3.out", onUpdate: draw, immediateRender: false }, 0.1);
  tl.to(box, { opacity: 0, scale: 1.1, duration: 0.16 }, P.duration - 0.16);
};

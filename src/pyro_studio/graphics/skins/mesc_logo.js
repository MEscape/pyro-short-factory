/* mesc_logo (Pyro Studio): retailer logo on a rounded card with glow, pops in.
   images[0] = logo, content: x, y = centre, size = card width, bg = card colour. */
SKINS.mesc_logo = (P, K, tl) => {
  const c = P.content, s = c.size || 330, x = c.x == null ? 540 : c.x, y = c.y == null ? 420 : c.y;
  const card = K.div({ left: (x - s / 2) + "px", top: (y - s / 2) + "px", width: s + "px", height: s + "px", borderRadius: s * 0.14 + "px",
    background: c.bg || "#fff", boxShadow: "0 0 60px rgba(120,170,255,.55), 0 14px 0 rgba(0,0,0,.4)", border: "8px solid #fff", opacity: 0 });
  const img = document.createElement("img");
  img.src = P.images[0];
  Object.assign(img.style, { position: "absolute", left: "7%", top: "7%", width: "86%", height: "86%", objectFit: "contain" });
  card.appendChild(img);
  const rot = (K.rng(P.seed)() - 0.5) * 10;
  tl.fromTo(card, { opacity: 0, scale: 0.3, rotation: rot - 14 }, { opacity: 1, scale: 1, rotation: rot, duration: 0.38, ease: "back.out(2.4)", immediateRender: false }, 0.02);
  tl.to(card, { y: -14, duration: 0.8, ease: "sine.inOut", yoyo: true, repeat: 3 }, 0.45);
  tl.to(card, { opacity: 0, scale: 0.8, duration: 0.16 }, P.duration - 0.16);
};

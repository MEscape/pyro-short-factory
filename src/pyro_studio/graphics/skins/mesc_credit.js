/* mesc_credit (Pyro Studio): small credit pill for third-party material (TD-12: source and creator
   stay visible while the material is on screen). content.text, content.y. */
SKINS.mesc_credit = (P, K, tl) => {
  const c = P.content;
  const el = K.div({ left: "44px", top: (c.y == null ? 120 : c.y) + "px", padding: "10px 24px", borderRadius: "999px",
    background: "rgba(0,0,0,.62)", color: "#fff", fontFamily: K.font("text"), fontSize: "30px", whiteSpace: "nowrap", opacity: 0 });
  el.textContent = c.text || "";
  tl.to(el, { opacity: 1, duration: 0.15 }, 0.05);
  tl.to(el, { opacity: 0, duration: 0.12 }, Math.max(0.2, P.duration - 0.12));
};

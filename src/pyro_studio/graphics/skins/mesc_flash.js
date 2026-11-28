/* mesc_flash (Pyro Studio): a full-frame flash for hits and cuts. */
SKINS.mesc_flash = (P, K, tl) => {
  const f = K.div({ left: "0px", top: "0px", width: P.w + "px", height: P.h + "px", background: P.content.color || "#fff", opacity: 0 });
  tl.fromTo(f, { opacity: 0 }, { opacity: 0.75, duration: 0.04, immediateRender: false }, 0);
  tl.to(f, { opacity: 0, duration: Math.max(0.12, P.duration - 0.04), ease: "power2.out" }, 0.04);
};

// The same small effect as the buttons in the app (web/src/ui/DecodeButton.tsx): on hover, letters mix and settle again.
addEventListener("DOMContentLoaded", () => {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  for (const button of document.querySelectorAll("#kc-login, #kc-form-buttons input, form input[type=submit]")) {
    const part = button.tagName === "INPUT" ? "value" : "textContent", words = button[part].trim();
    let timer = 0;
    button.addEventListener("pointerenter", () => {
      const began = performance.now();
      clearInterval(timer);
      timer = setInterval(() => {
        const settled = Math.floor((performance.now() - began) / 35);
        button[part] = [...words].map((c, i) => (c === " " || i < settled ? c : "abcdefghijkmnopqrstuvwxyz"[Math.floor(Math.random() * 25)])).join("");
        if (settled >= words.length) clearInterval(timer);
      }, 40);
    });
  }
});

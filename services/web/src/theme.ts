import colors from "./theme-colors.json";

export type Theme = "auto" | "light" | "dark";

const dark = () => window.matchMedia("(prefers-color-scheme: dark)");
const resolve = (t: Theme): "light" | "dark" => (t === "auto" ? (dark().matches ? "dark" : "light") : t);

// Couleur de la barre système (PWA installée) : src/theme-colors.json (source unique, aussi lue par vite.config.ts)
function paint(t: Theme) {
  const r = resolve(t);
  document.documentElement.dataset.theme = r;
  const metas = document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]');
  // balises recréées : iOS ignore souvent une simple modification de la couleur
  metas.forEach((old, i) => {
    const scheme = i === 0 ? "light" : "dark";   // ordre de index.html : clair puis sombre
    const m = old.cloneNode() as HTMLMetaElement;
    if (t === "auto") { m.media = `(prefers-color-scheme: ${scheme})`; m.content = colors[scheme]; }
    else { m.removeAttribute("media"); m.content = colors[r]; }
    old.replaceWith(m);
  });
  const bar = document.querySelector<HTMLMetaElement>('meta[name="apple-mobile-web-app-status-bar-style"]');
  if (bar) bar.content = r === "dark" ? "black-translucent" : "default";
}

let listener: (() => void) | null = null;
const valid = (v: string | null | undefined): v is Theme => v === "auto" || v === "light" || v === "dark";

// Double mémorisation : localStorage + cookie (repli si le stockage de la PWA est vidé). Choix par défaut : Perle (clair).
function store(t: Theme) {
  try { localStorage.setItem("theme", t); } catch { /* stockage indisponible */ }
  try { document.cookie = `theme=${t}; path=/; max-age=31536000; SameSite=Lax${location.protocol === "https:" ? "; Secure" : ""}`; } catch { /* cookies bloqués */ }
}

// Passage jour/nuit choisi à la main : le nouveau thème balaie l'écran en diagonale, d'un coin à l'autre
// (transition de vue, voir styles.css). Sans l'API, avec moins d'animations ou sans changement visible : immédiat.
function paintAnimated(t: Theme) {
  const doc = document as Document & { startViewTransition?: (cb: () => void) => unknown };
  const same = document.documentElement.dataset.theme === resolve(t);
  if (same || !doc.startViewTransition || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return paint(t);
  doc.startViewTransition(() => paint(t));
}

export function applyTheme(t: Theme, animate = false) {
  if (animate) paintAnimated(t); else paint(t);
  // mode auto : suit le réglage du système en direct
  if (listener) dark().removeEventListener("change", listener);
  listener = t === "auto" ? () => paint("auto") : null;
  if (listener) dark().addEventListener("change", listener);
  store(t);
}

export function savedTheme(): Theme {
  let v: string | null = null;
  try { v = localStorage.getItem("theme"); } catch { /* stockage indisponible */ }
  if (!valid(v)) v = document.cookie.match(/(?:^|; )theme=(light|dark|auto)/)?.[1] ?? null;
  return valid(v) ? v : "light";
}

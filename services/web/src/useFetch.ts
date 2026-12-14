import { useLayoutEffect, useState } from "react";
import { generation, trace } from "./api";

// Données déjà affichées, gardées en mémoire seulement (rien sur disque) : en revenant sur une page, elle s'affiche
// aussitôt avec ce qu'on avait, puis se met à jour en arrière-plan. Toute écriture (POST/PUT/DELETE) vide ce cache.
const cache = new Map<string, { gen: number; data: unknown }>();
const MAX = 150;

export function useFetch<T>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  // avant l'affichage : la page en cache apparaît sans passer par l'état « chargement »
  useLayoutEffect(() => {
    let alive = true;
    setError(null);
    const [p, paths] = trace(fn);
    const key = paths.length ? fn.toString() + "\n" + paths.join("\n") : null;
    const hit = key ? cache.get(key) : undefined;
    if (hit && hit.gen === generation) setData(hit.data as T);
    const gen = generation;
    p.then((d) => {
      if (key && gen === generation) {
        cache.delete(key);
        cache.set(key, { gen, data: d });
        if (cache.size > MAX) cache.delete(cache.keys().next().value as string);
      }
      if (alive) setData(d);
    }).catch((e) => alive && setError(String(e)));
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return { data, error, loading: data === null && error === null };
}

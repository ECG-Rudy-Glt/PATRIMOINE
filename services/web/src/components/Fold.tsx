// Carte repliable : ouverte sur grand écran, repliée sur téléphone (le titre garde le chiffre clé).
import { ReactNode } from "react";
import { useNarrow } from "../useNarrow";

export default function Fold({ title, children }: { title: ReactNode; children: ReactNode }) {
  const narrow = useNarrow();
  return (
    <details className="card fold" open={!narrow} key={String(narrow)}>
      <summary><h2>{title}</h2></summary>
      {children}
    </details>
  );
}

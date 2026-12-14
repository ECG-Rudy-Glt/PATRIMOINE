// Sélecteur unique (périmètre, vues, thème, période) : GlassTabs de Liquid Glass UI, la sélection voyage
// comme une lentille de verre. Les valeurs de l'app (nombre, null, texte) passent en texte pour le kit.
import { useEffect, useRef, type ReactNode } from "react";
import { GlassTabs } from "@/components/liquid-glass/glass-tabs";

export function Segmented<T extends string | number | null>({ value, onChange, options, label, fill, className = "" }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode; title?: string }[]; label: string;
  fill?: boolean; className?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const byKey = new Map(options.map((o) => [String(o.value), o.value]));
  // trop d'options pour l'écran : l'option choisie reste visible
  useEffect(() => {
    box.current?.querySelector<HTMLElement>('[aria-checked="true"], [data-selected]')?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [value]);
  return (
    <div ref={box} className={`lg-seg max-w-full overflow-x-auto [scrollbar-width:none] ${fill ? "w-full" : ""} ${className}`}>
      <GlassTabs<string>
        aria-label={label}
        size="md"
        value={String(value)}
        onValueChange={(k) => { if (byKey.has(k)) onChange(byKey.get(k) as T); }}
        className={fill ? "flex w-full [&>[role=radio]]:flex-1 [&>[role=radio]]:px-2" : ""}
        options={options.map((o) => ({ value: String(o.value), label: o.title ? <span title={o.title}>{o.label}</span> : o.label }))}
      />
    </div>
  );
}

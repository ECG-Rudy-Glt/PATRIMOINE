// Action délibérée (coût, suppression) : glisser le pouce de verre jusqu'au bout. GlassSlideToConfirm de Liquid Glass UI.
// onConfirm rend la promesse du vrai travail : un échec ramène le pouce et affiche errorLabel.
import { GlassSlideToConfirm } from "@/components/liquid-glass/glass-slide-to-confirm";

export function ConfirmSlide({ children, onConfirm, pendingLabel, successLabel, errorLabel, danger, disabled, resetAfter = 2400 }: {
  children: string; onConfirm: () => Promise<unknown>; pendingLabel: string; successLabel: string; errorLabel?: string;
  danger?: boolean; disabled?: boolean; resetAfter?: number;
}) {
  return (
    <GlassSlideToConfirm className="lgk mx-auto w-full max-w-80" size="md" hint={false} disabled={disabled} resetAfter={resetAfter}
      pendingLabel={pendingLabel} successLabel={successLabel} errorLabel={errorLabel ?? "Échec, réessayer"}
      fillClassName={danger ? "bg-red-600 text-white" : "bg-neutral-900 text-white dark:bg-white dark:text-neutral-900"}
      onConfirm={onConfirm}>
      {children}
    </GlassSlideToConfirm>
  );
}

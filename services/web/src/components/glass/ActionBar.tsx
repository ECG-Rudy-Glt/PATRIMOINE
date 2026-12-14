// Actions de l'accueil : deux boutons de verre (GlassButton) et le « + » dont le menu sort en s'étirant
// sur un col qui s'amincit puis se rompt (GlassDropdownMenu de Liquid Glass UI).
import { Link, useNavigate } from "react-router-dom";
import { GlassButton } from "@/components/liquid-glass/glass-button";
import { GlassDropdownMenu, GlassDropdownMenuContent, GlassDropdownMenuItem, GlassDropdownMenuTrigger } from "@/components/liquid-glass/glass-dropdown-menu";
import Icon from "../Icon";

type Act = { to: string; label: string; icon: string };

export function ActionBar({ left, right, menu }: { left: Act; right: Act; menu: Act[] }) {
  const go = useNavigate();
  return (
    <div className="lg-actions flex items-center justify-center gap-2.5">
      <GlassButton asChild size="lg" icon={<Icon name={left.icon} size={17} />} iconPosition="start" className="flex-1 max-w-48">
        <Link to={left.to}>{left.label}</Link>
      </GlassButton>
      <GlassDropdownMenu>
        <GlassDropdownMenuTrigger aria-label="Plus d'actions" className="size-12 !px-0 [&_svg]:!size-[22px]">
          <Icon name="plus" size={22} />
        </GlassDropdownMenuTrigger>
        <GlassDropdownMenuContent side="bottom" className="min-w-56 !rounded-[16px]">
          {menu.map((m) => (
            <GlassDropdownMenuItem key={m.to + m.label} onSelect={() => go(m.to)} className="h-11">
              <Icon name={m.icon} size={18} />{m.label}
            </GlassDropdownMenuItem>
          ))}
        </GlassDropdownMenuContent>
      </GlassDropdownMenu>
      <GlassButton asChild size="lg" icon={<Icon name={right.icon} size={16} />} className="flex-1 max-w-48">
        <Link to={right.to}>{right.label}</Link>
      </GlassButton>
    </div>
  );
}

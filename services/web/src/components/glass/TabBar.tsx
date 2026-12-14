// Barre du bas (mobile/tablette) : la page en cours est une pastille que GlassLens (Liquid Glass UI) fait voyager
// d'un onglet à l'autre comme une lentille ; on peut aussi la faire glisser du doigt.
import { NavLink, useLocation } from "react-router-dom";
import { GlassLens } from "@/components/liquid-glass/glass-lens";
import Icon from "../Icon";

export type Tab = { to: string; label: string; icon: string };

const HL = "absolute inset-x-0.5 inset-y-1 rounded-full bg-white shadow-[0_1px_3px_rgba(14,17,24,.12)] dark:bg-neutral-700 [[data-glass-moving]_&]:opacity-0";
const ITEM = "tab relative z-0 flex flex-1 flex-col items-center justify-center gap-0.5 rounded-full outline-none focus-visible:ring-2 focus-visible:ring-[#3291FF]";
const TXT = "relative z-20 flex flex-col items-center gap-0.5 [[data-glass-traveling]_&]:text-neutral-500";

export function TabBar({ tabs, moreOpen, onMore, unread }: { tabs: Tab[]; moreOpen: boolean; onMore: () => void; unread?: number }) {
  const { pathname } = useLocation();
  const current = moreOpen ? "plus" : tabs.find((t) => (t.to === "/" ? pathname === "/" : pathname.startsWith(t.to)))?.to ?? null;
  return (
    <nav className="tabbar" aria-label="Navigation principale">
      <div role="tablist" aria-label="Pages principales" data-glass-host="" className="relative isolate flex h-full w-full items-stretch px-1">
        <GlassLens value={current} orientation="horizontal" />
        {tabs.map((t) => {
          const on = current === t.to;
          return (
            <NavLink key={t.to} to={t.to} end={t.to === "/"} role="tab" aria-selected={on} aria-current={on ? "page" : undefined} className={ITEM + (on ? " on" : "")}>
              {on && <span aria-hidden data-glass-highlight="" className={HL} />}
              <span className={TXT}><Icon name={t.icon} size={20} /><span>{t.label}</span></span>
            </NavLink>
          );
        })}
        <button type="button" role="tab" aria-selected={moreOpen} aria-haspopup="dialog" aria-expanded={moreOpen} onClick={onMore} className={ITEM + (moreOpen ? " on" : "")}>
          {moreOpen && <span aria-hidden data-glass-highlight="" className={HL} />}
          <span className={TXT}><Icon name="more" size={20} /><span>Plus</span></span>
          {!!unread && <span className="count z-30" aria-label={`${unread} alerte(s) non lue(s)`}>{unread}</span>}
        </button>
      </div>
    </nav>
  );
}

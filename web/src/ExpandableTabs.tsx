import React, { useRef, useState } from "react";
import {
  AnimatePresence,
  LazyMotion,
  domAnimation,
  m,
  useReducedMotion,
} from "framer-motion";
import { useOnClickOutside } from "usehooks-ts";
import type { LucideIcon } from "lucide-react";
import "./tabs.css";

type TabItem =
  | { title: string; icon: LucideIcon; type?: never; action: () => void }
  | { type: "separator" };

interface ExpandableTabsProps {
  tabs: TabItem[];
  current: string;
}

// Keep the route and the label being previewed independent. Collapsing the
// preview must never navigate or dismiss a dialog.
export function ExpandableTabs({ tabs, current }: ExpandableTabsProps) {
  const [preview, setPreview] = useState<string | null>(null);
  const nav = useRef<HTMLElement>(null);
  const reduce = useReducedMotion();
  const collapse = () => setPreview(null);
  useOnClickOutside(nav, collapse);
  const transition = reduce
    ? { duration: 0 }
    : { type: "spring" as const, bounce: 0, duration: 0.32 };

  return (
    <LazyMotion features={domAnimation}>
      <nav
        className="expand-tabs"
        aria-label="Main navigation"
        ref={nav}
        onPointerLeave={collapse}
        onBlur={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) collapse();
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") collapse();
        }}
      >
        {tabs.map((tab, index) => {
          if (tab.type === "separator")
            return (
              <span key={index} className="tab-divider" aria-hidden="true" />
            );
          const Icon = tab.icon;
          const expanded = (preview ?? current) === tab.title;
          return (
            <button
              key={tab.title}
              type="button"
              aria-label={tab.title}
              aria-current={current === tab.title ? "page" : undefined}
              data-expanded={expanded}
              onPointerEnter={(e) => {
                if (e.pointerType === "mouse") setPreview(tab.title);
              }}
              onFocus={(e) => {
                if (e.target.matches(":focus-visible")) setPreview(tab.title);
              }}
              onClick={() => {
                collapse();
                tab.action();
              }}
            >
              <Icon size={20} aria-hidden="true" />
              <AnimatePresence initial={false}>
                {expanded && (
                  <m.span
                    aria-hidden="true"
                    initial={{ width: 0, opacity: 0 }}
                    animate={{ width: "auto", opacity: 1 }}
                    exit={{ width: 0, opacity: 0 }}
                    transition={transition}
                  >
                    <span>{tab.title}</span>
                  </m.span>
                )}
              </AnimatePresence>
            </button>
          );
        })}
      </nav>
    </LazyMotion>
  );
}

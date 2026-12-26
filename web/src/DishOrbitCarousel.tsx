import React from "react";
import {
  ShoppingBag,
  Utensils,
  Volume2,
  SlidersHorizontal,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import "./orbit.css";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { gsap } from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";

gsap.registerPlugin(ScrollTrigger);

/*
 * Dish Orbit Carousel: a smart-kitchen-display menu. The plated dish sits on
 * the left; changing dish swings it out over the top on a wide orbit while the
 * next plate swings in from the other side. The two-weight title wipes out and
 * back in (thin line from the right, heavy line from the left), the restaurant card
 * and its coloured rating badge cross-fade, and a pastel arc behind the scene
 * turns and takes the dish's colour. The desktop scroll advances the plates through a bounded sticky section.
 * Arrows, thumbnails, the side pager, arrow keys and swipes jump too.
 */

export type Dish = {
  /** The thin first title line, e.g. "Char grill". */
  title: string;
  /** The heavy second title line, e.g. "Ribeye". */
  subtitle: string;
  /** Plate photo, ideally a top-down cut-out (transparent PNG/WebP), square. */
  image: string;
  alt?: string;
  /** Small line above the title. Defaults to "#n Most loved dish". */
  eyebrow?: string;
  /** Two-line label under the thumbnail. Defaults to title + subtitle. */
  label?: string;
  rating: number;
  restaurant: string;
  /** Kitchen or restaurant, under the chef's name. */
  kitchen?: string;
  description: string;
  id: string;
  price: number;
  position: string;
  details?: string[];
  /** Badge and band colour: hex or rgb(), so the band can morph between dishes. */
  accent: string;
};

export type DishOrbitCarouselProps = {
  dishes: Dish[];
  /** Root height. A definite length: percentages collapse on a host page. */
  height?: string;
  /** Optional photo behind the display, e.g. a kitchen wall. Washed by the theme background. */
  backdrop?: string;
  /** Scroll on forever: past the last dish comes the first again, and up from the first, the last. */
  loop?: boolean;
  /** Embedded display face (Outfit, OFL). Pass null to use the host's font. */
  fontSrc?: string | null;
  onMenu?: (dish: Dish, index: number) => void;
  onOrder?: (dish: Dish, index: number) => void;
  read: (message: string) => void;
  preferences: () => void;
  feedback: Record<string, number>;
  reactTo: (id: string, value: number) => void;
  onChange?: (index: number) => void;
  className?: string;
};

// #region carousel
export function wrapIndex(i: number, n: number): number {
  if (n <= 0) return 0;
  return ((Math.round(i) % n) + n) % n;
}

/** Which way to swing when jumping from one dish to another: the shorter way round. */
export function stepDirection(from: number, to: number, n: number): 1 | -1 {
  if (n <= 0) return 1;
  const fwd = (((to - from) % n) + n) % n;
  return fwd <= n - fwd ? 1 : -1;
}

/** Scroll stretches in the section: one per dish change, plus one back round to the first when looping. */
export function scrollSteps(n: number, loop: boolean): number {
  return Math.max(0, loop ? n : n - 1);
}

/** The scroll stretch for dish `i` nearest the current one (when looping, dish 0 is also the last stretch). */
export function segmentFor(
  i: number,
  current: number,
  n: number,
  loop: boolean,
): number {
  return loop && i === 0 && current > n / 2 ? n : i;
}

/** First thumbnail shown in the strip window, keeping the current one in view. */
export function stripStart(index: number, n: number, visible: number): number {
  if (n <= visible) return 0;
  return Math.max(0, Math.min(index - 1, n - visible));
}

/** Title font size so a line of `chars` characters fits `width` px at `em` average glyph width. */
export function fitSize(
  chars: number,
  max: number,
  width: number,
  em: number,
): number {
  return Math.min(max, width / (Math.max(1, chars) * em));
}
/**
 * The pastel band: a thick stroke along the plates' orbit circle, tapering at
 * both ends. Angles in degrees, screen space (0 = right, 90 = straight down).
 */
export function arcPath(
  a0: number,
  a1: number,
  cx: number,
  cy: number,
  r: number,
  w: number,
  steps = 48,
): string {
  const outer: string[] = [];
  const inner: string[] = [];
  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const a = ((a0 + (a1 - a0) * t) * Math.PI) / 180;
    const h = (w / 2) * Math.pow(Math.sin(Math.PI * t), 0.45);
    const c = Math.cos(a);
    const s = Math.sin(a);
    outer.push(
      (cx + c * (r + h)).toFixed(1) + " " + (cy + s * (r + h)).toFixed(1),
    );
    inner.push(
      (cx + c * (r - h)).toFixed(1) + " " + (cy + s * (r - h)).toFixed(1),
    );
  }
  return "M" + outer.join("L") + "L" + inner.reverse().join("L") + "Z";
}

/** Where the band rests for each dish, as [start, end] angles along the orbit. Measured off the reference. */
export const ARC_REST = [
  [50, 98],
  [46, 124],
  [60, 126],
  [40, 100],
];
export function arcRest(index: number): number[] {
  return ARC_REST[
    ((index % ARC_REST.length) + ARC_REST.length) % ARC_REST.length
  ];
}

/** The band mid-swap: it stretches to trail between the outgoing and incoming plate. */
export const ARC_SWEEP = [38, 146];
// #endregion

// The plates' orbit: its pivot sits above the canvas (the .dsh-orbit transform-origin).
const ORBIT_X = 299;
const ORBIT_Y = -450;
const ORBIT_R = 650;
const SCROLL_PER_DISH = 0.28; // stage heights of scroll per dish
const SWING = 50; // degrees the plate travels round the orbit's pivot
const ITEM = 118; // thumbnail pitch in canvas px
const VISIBLE = 4;

const FONT = "dsh-face";

const CSS =
  ".dsh-trk{position:relative;width:100%}" +
  ".dsh-root{position:sticky;top:0;overflow:hidden;width:100%;background:var(--color-background);color:var(--color-foreground);" +
  "font-family:" +
  FONT +
  ",ui-sans-serif,system-ui,sans-serif;container-type:inline-size;-webkit-tap-highlight-color:transparent}" +
  ".dsh-root *{box-sizing:border-box}" +
  ".dsh-bd{position:absolute;inset:0;width:100%;height:100%;max-width:none;object-fit:cover;pointer-events:none}" +
  ".dsh-wash{position:absolute;inset:0;background:color-mix(in oklab,var(--color-background) 38%,transparent);pointer-events:none}" +
  // multiply by the background: a no-op on a light theme, lights-off on a dark one
  ".dsh-dim{position:absolute;inset:0;background:var(--color-background);mix-blend-mode:multiply;opacity:.72;pointer-events:none}" +
  ".dsh-root:focus-visible{outline:2px solid var(--color-primary);outline-offset:-4px}" +
  ".dsh-canvas{position:absolute;left:50%;top:50%;width:960px;height:520px;transform:translate(-50%,-50%) scale(var(--dsh-s,1));transform-origin:50% 50%}" +
  ".dsh-arc{position:absolute;left:0;top:0;width:960px;height:520px;overflow:visible;pointer-events:none}" +
  ".dsh-btn{appearance:none;border:0;background:none;color:inherit;font:inherit;padding:0;margin:0;cursor:pointer}" +
  ".dsh-btn:focus-visible{outline:2px solid var(--color-primary);outline-offset:3px;border-radius:10px}" +
  ".dsh-ico{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}" +
  ".dsh-top{position:absolute;left:800px;top:52px;display:flex;gap:14px}" +
  ".dsh-top .dsh-btn{width:36px;height:36px;display:grid;place-items:center;border-radius:10px}" +
  ".dsh-pager{position:absolute;left:76px;top:172px;display:flex;flex-direction:column;align-items:center;gap:7px}" +
  ".dsh-dot{width:14px;height:10px;display:grid;place-items:center}" +
  ".dsh-dot i{display:block;width:3px;height:3px;border-radius:3px;background:var(--color-foreground);opacity:.45;transition:height .45s cubic-bezier(.3,.7,.2,1),opacity .3s}" +
  ".dsh-dot[aria-current] i{height:22px;opacity:.9}" +
  ".dsh-dot[aria-current]{height:26px}" +
  ".dsh-dot{transition:height .45s cubic-bezier(.3,.7,.2,1)}" +
  ".dsh-plates{position:absolute;left:130px;top:82px;width:245px;height:245px;touch-action:pan-y}" +
  ".dsh-orbit{position:absolute;inset:0;transform-origin:69% -217%;visibility:hidden;will-change:transform}" +
  ".dsh-orbit>img{display:block;width:245px;height:245px;max-width:none;object-fit:contain;user-select:none;-webkit-user-drag:none;" +
  "filter:drop-shadow(0 16px 22px rgba(0,0,0,.2)) drop-shadow(0 3px 5px rgba(0,0,0,.12))}" +
  ".dsh-head{position:absolute;left:388px;top:96px;width:330px;height:150px}" +
  ".dsh-hd{position:absolute;inset:0;visibility:hidden}" +
  ".dsh-eye{font-size:12.5px;font-weight:600;letter-spacing:.01em;margin:0 0 4px 2px}" +
  ".dsh-t1,.dsh-t2{display:block;white-space:nowrap;line-height:1;text-transform:uppercase;margin:0}" +
  ".dsh-t1{font-weight:200;letter-spacing:-.015em;margin-top:6px}" +
  ".dsh-t2{font-weight:800;letter-spacing:-.025em;margin-top:6px;color:color-mix(in oklab,var(--color-foreground) 86%,transparent)}" +
  ".dsh-acts{position:absolute;left:396px;top:280px;display:flex;gap:44px;font-size:12.5px;font-weight:500}" +
  ".dsh-acts .dsh-btn{display:flex;align-items:center;gap:9px;padding:4px 0}" +
  ".dsh-acts .dsh-ico{width:13px;height:13px}" +
  ".dsh-acts .dsh-fill{fill:currentColor;stroke:none}" +
  ".dsh-card{position:absolute;left:722px;top:137px;width:223px;padding:18px 20px 20px;border-radius:20px;" +
  "background:color-mix(in oklab,var(--color-background) 72%,transparent);-webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px);" +
  "box-shadow:0 1px 0 color-mix(in oklab,var(--color-foreground) 6%,transparent) inset,0 18px 40px -24px rgba(0,0,0,.25)}" +
  ".dsh-tabs{display:flex;justify-content:space-between;padding:0 6px 0 20px;font-size:12px;margin-bottom:20px}" +
  ".dsh-tab{color:var(--color-muted-foreground);font-weight:500;padding:3px 0}" +
  ".dsh-tab[aria-selected=true]{color:var(--color-foreground);font-weight:600}" +
  ".dsh-bodies{display:grid}" +
  ".dsh-body{grid-area:1/1;visibility:hidden}" +
  ".dsh-rate{position:relative;height:62px;margin:0 0 14px 6px}" +
  ".dsh-badge{position:absolute;left:0;top:0;width:46px;height:62px;border-radius:10px}" +
  ".dsh-badge svg{position:absolute;left:17px;bottom:9px;width:12px;height:12px;fill:var(--color-foreground);opacity:.8}" +
  ".dsh-num{position:absolute;left:10px;top:4px;font-size:36px;font-weight:700;letter-spacing:-.04em;line-height:1}" +
  ".dsh-restaurant{font-size:19px;font-weight:600;letter-spacing:-.01em;margin:0}" +
  ".dsh-kit{font-size:10.5px;color:var(--color-muted-foreground);margin:3px 0 12px}" +
  ".dsh-desc{font-size:12.5px;line-height:1.38;margin:0;min-height:52px}" +
  ".dsh-ing{display:flex;flex-wrap:wrap;gap:5px;margin:0;padding:0;list-style:none;min-height:52px}" +
  ".dsh-ing li{font-size:11px;padding:4px 9px;border-radius:99px;background:color-mix(in oklab,var(--color-foreground) 7%,transparent)}" +
  ".dsh-react{display:flex;gap:12px;margin-top:20px}" +
  ".dsh-like{display:flex;align-items:center;gap:8px;height:34px;padding:0 14px 0 10px;border-radius:99px;font-size:10.5px;" +
  "background:color-mix(in oklab,var(--color-foreground) 6%,transparent);transition:background .25s}" +
  ".dsh-meh{width:34px;height:34px;display:grid;place-items:center;border-radius:99px;background:color-mix(in oklab,var(--color-foreground) 6%,transparent)}" +
  ".dsh-react .dsh-ico{width:16px;height:16px}" +
  ".dsh-react [aria-pressed=true] .dsh-ico{fill:currentColor}" +
  ".dsh-strip{position:absolute;left:130px;top:362px;width:550px;height:122px;display:flex;align-items:center}" +
  ".dsh-arrow{width:36px;height:36px;display:grid;place-items:center;flex:none}" +
  ".dsh-arrow svg{width:12px;height:16px;fill:currentColor}" +
  ".dsh-win{position:relative;width:" +
  ITEM * VISIBLE +
  "px;height:122px;overflow:hidden;flex:none;margin:0 2px;" +
  "-webkit-mask-image:linear-gradient(90deg,#000 88%,transparent);mask-image:linear-gradient(90deg,#000 88%,transparent)}" +
  ".dsh-track{position:absolute;left:0;top:0;display:flex;transition:transform .6s cubic-bezier(.65,0,.35,1)}" +
  ".dsh-th{width:" +
  ITEM +
  "px;height:122px;display:flex;justify-content:center;padding-top:3px}" +
  ".dsh-th .dsh-btn{width:80px;height:116px;border-radius:14px;display:flex;flex-direction:column;align-items:center;gap:7px;padding-top:9px;transition:background .45s}" +
  ".dsh-th .dsh-btn[aria-current]{background:color-mix(in oklab,var(--color-background) 62%,transparent);box-shadow:0 10px 24px -16px rgba(0,0,0,.3)}" +
  ".dsh-th img{width:56px;height:56px;max-width:none;object-fit:contain;filter:drop-shadow(0 4px 6px rgba(0,0,0,.18));transition:transform .45s}" +
  ".dsh-th .dsh-btn[aria-current] img{transform:scale(1.06)}" +
  ".dsh-th span{font-size:10px;line-height:1.25;text-align:center;font-weight:500;color:color-mix(in oklab,var(--color-foreground) 78%,transparent);max-width:78px}" +
  ".dsh-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}" +
  "@container (max-width:639px){" +
  ".dsh-canvas{position:relative;left:auto;top:auto;width:100%;height:auto;transform:none;display:flex;flex-direction:column;align-items:center;padding:14px 16px 18px}" +
  ".dsh-arc{width:200%;height:auto;left:-60%;top:-30px}" +
  ".dsh-top{position:relative;left:auto;top:auto;align-self:flex-end}" +
  ".dsh-pager{left:14px;top:150px}" +
  ".dsh-plates{position:relative;left:auto;top:auto;width:min(52vw,32svh);height:min(52vw,32svh);margin-top:0}" +
  ".dsh-orbit>img{width:100%;height:100%}" +
  ".dsh-head{position:relative;left:auto;top:auto;width:100%;height:132px;margin-top:10px}" +
  ".dsh-hd{text-align:center;transform:scale(.78);transform-origin:50% 0}" +
  ".dsh-acts{position:relative;left:auto;top:auto;margin-top:4px}" +
  ".dsh-card{position:relative;left:auto;top:auto;width:100%;max-width:420px;margin-top:12px}" +
  // phone: the pinned stage has to fit one screen; the pager, swipes and scroll cover the strip
  ".dsh-strip{display:none}" +
  "}" +
  "@media (prefers-reduced-motion:reduce){.dsh-track,.dsh-dot,.dsh-dot i,.dsh-th .dsh-btn,.dsh-th img,.dsh-like{transition:none}}";

const HIDE_1 = "inset(0% 0% 0% 100%)"; // thin line: wipes in from the right
const HIDE_2 = "inset(0% 100% 0% 0%)"; // heavy line: wipes in from the left
const SHOW = "inset(0% 0% 0% 0%)";

const Icon = {
  up: (
    <svg className="dsh-ico" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M7 10v10H3.5V10zM7 10l4-7c1.6 0 2.6 1.2 2.2 2.8L12.6 9H19a2 2 0 0 1 2 2.3l-1.3 7A2 2 0 0 1 17.7 20H7" />
    </svg>
  ),
  down: (
    <svg className="dsh-ico" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M17 14V4h3.5v10zM17 14l-4 7c-1.6 0-2.6-1.2-2.2-2.8l.6-3.2H5a2 2 0 0 1-2-2.3l1.3-7A2 2 0 0 1 6.3 4H17" />
    </svg>
  ),
};

function Plate({ dish }: { dish: Dish }) {
  return (
    <div
      className="orbit-photo"
      aria-hidden="true"
      style={{
        backgroundImage: "url(" + dish.image + ")",
        backgroundPosition: dish.position,
      }}
    />
  );
}

export function DishOrbitCarousel({
  dishes,
  height = "100svh",
  backdrop,
  loop = false,
  fontSrc = "/orbit-outfit.woff2",
  onMenu,
  onOrder,
  read,
  preferences,
  feedback,
  reactTo,
  onChange,
  className,
}: DishOrbitCarouselProps) {
  const n = dishes.length;
  const [moving, setMoving] = useState(false);
  const [index, setIndex] = useState(0);
  const [tab, setTab] = useState("overview");

  const trackRef = useRef(null as HTMLDivElement | null);
  const rootRef = useRef(null as HTMLDivElement | null);
  const stRef = useRef(null as ScrollTrigger | null);
  const segRef = useRef(0);
  const indexRef = useRef(0);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;
  const orbits = useRef([] as (HTMLDivElement | null)[]);
  const heads = useRef([] as (HTMLDivElement | null)[]);
  const bodies = useRef([] as (HTMLDivElement | null)[]);
  const arcRef = useRef(null as SVGPathElement | null);
  const arc = useRef({ a0: 0, a1: 0 });
  const shown = useRef(-1);
  const dirRef = useRef(1 as 1 | -1);
  const tlRef = useRef(null as gsap.core.Timeline | null);
  const reducedRef = useRef(false);
  const swipe = useRef(null as { x: number; y: number } | null);

  // Fit the 960 x 520 design canvas to the root. Measured on resize only.
  useLayoutEffect(() => {
    const el = rootRef.current;
    if (!el) return;
    const fit = () => {
      const w = el.clientWidth;
      const h = el.clientHeight;
      el.style.setProperty("--dsh-s", String(Math.min(w / 960, h / 520, 1.6)));
    };
    fit();
    const ro = new ResizeObserver(fit);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const on = () => (reducedRef.current = mq.matches);
    on();
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);

  // The swap. Every dish is in the DOM; GSAP only moves the outgoing and incoming ones.
  useLayoutEffect(() => {
    const from = shown.current;
    const to = index;
    const parts = (i: number) => {
      const head = heads.current[i];
      return {
        orbit: orbits.current[i],
        head,
        eye: head && head.querySelector(".dsh-eye"),
        t1: head && head.querySelector(".dsh-t1"),
        t2: head && head.querySelector(".dsh-t2"),
        body: bodies.current[i],
      };
    };
    // Writes the band's path only; no layout is read.
    const drawArc = () =>
      arcRef.current?.setAttribute(
        "d",
        arcPath(arc.current.a0, arc.current.a1, ORBIT_X, ORBIT_Y, ORBIT_R, 118),
      );
    const rest = arcRest(to);
    const tint = dishes[to] ? dishes[to].accent : "transparent";
    if (tlRef.current) tlRef.current.progress(1).kill();
    const b = parts(to);
    if (from === -1 || from === to || reducedRef.current) {
      for (let i = 0; i < n; i++)
        if (i !== to) {
          const p = parts(i);
          gsap.set([p.orbit, p.head, p.body], { autoAlpha: 0 });
        }
      gsap.set([b.orbit, b.head, b.body, b.eye], {
        autoAlpha: 1,
        rotation: 0,
        y: 0,
      });
      gsap.set(b.t1, { clipPath: SHOW });
      gsap.set(b.t2, { clipPath: SHOW });
      arc.current.a0 = rest[0];
      arc.current.a1 = rest[1];
      drawArc();
      if (arcRef.current) gsap.set(arcRef.current, { fill: tint });
      shown.current = to;
      return;
    }
    const a = parts(from);
    const d = dirRef.current;
    setMoving(true);
    const tl = gsap.timeline({
      onComplete: () => {
        tlRef.current = null;
        setMoving(false);
      },
    });
    tlRef.current = tl;
    // plate: out over the top on the orbit, the next one swings in from the far side
    tl.to(
      a.orbit,
      { rotation: SWING * d, duration: 0.62, ease: "power2.in" },
      0,
    )
      .set(a.orbit, { autoAlpha: 0, rotation: 0 }, 0.62)
      .fromTo(
        b.orbit,
        { autoAlpha: 1, rotation: -SWING * d },
        { rotation: 0, duration: 0.95, ease: "power3.out" },
        0.3,
      );
    // title: thin line clips away to the right, heavy line to the left, then the next wipes in
    tl.to(a.t1, { clipPath: HIDE_1, duration: 0.42, ease: "power2.in" }, 0)
      .to(a.t2, { clipPath: HIDE_2, duration: 0.42, ease: "power2.in" }, 0.06)
      .to(a.eye, { autoAlpha: 0, duration: 0.25 }, 0)
      .set(a.head, { autoAlpha: 0 }, 0.5)
      .set(b.head, { autoAlpha: 1 }, 0.5)
      .fromTo(
        b.eye,
        { autoAlpha: 0, y: 6 },
        { autoAlpha: 1, y: 0, duration: 0.4, ease: "power2.out" },
        0.55,
      )
      .fromTo(
        b.t1,
        { clipPath: HIDE_1 },
        { clipPath: SHOW, duration: 0.7, ease: "power3.out" },
        0.55,
      )
      .fromTo(
        b.t2,
        { clipPath: HIDE_2 },
        { clipPath: SHOW, duration: 0.7, ease: "power3.out" },
        0.62,
      );
    // card: cross-fade, the incoming rows rise in turn
    tl.to(
      a.body,
      { autoAlpha: 0, y: -6, duration: 0.3, ease: "power1.in" },
      0.05,
    ).set(b.body, { autoAlpha: 1, y: 0 }, 0.4);
    if (b.body)
      tl.fromTo(
        b.body.children,
        { autoAlpha: 0, y: 10 },
        {
          autoAlpha: 1,
          y: 0,
          duration: 0.5,
          stagger: 0.06,
          ease: "power2.out",
        },
        0.4,
      );
    // the band stretches along the orbit with the plates, then settles into the next dish's span, morphing colour
    tl.to(
      arc.current,
      {
        a0: ARC_SWEEP[0],
        a1: ARC_SWEEP[1],
        duration: 0.6,
        ease: "power2.inOut",
        onUpdate: drawArc,
      },
      0,
    ).to(
      arc.current,
      {
        a0: rest[0],
        a1: rest[1],
        duration: 0.85,
        ease: "power3.out",
        onUpdate: drawArc,
      },
      0.6,
    );
    if (arcRef.current)
      tl.to(
        arcRef.current,
        { fill: tint, duration: 1.1, ease: "power1.inOut" },
        0.1,
      );
    shown.current = to;
  }, [index, n]);

  useEffect(
    () => () => {
      tlRef.current?.kill();
    },
    [],
  );

  const select = (next: number, dir: 1 | -1) => {
    if (next === indexRef.current) return;
    dirRef.current = dir;
    indexRef.current = next;
    setIndex(next);
    onChangeRef.current?.(next);
  };

  // The page scroll drives the dish: the stage pins, one stretch of scroll per dish, snapping between them.
  const [pinned, pin] = useState(false);
  useLayoutEffect(() => {
    const mq = matchMedia(
      "(min-width: 980px) and (min-height: 720px) and (prefers-reduced-motion: no-preference)",
    );
    const update = () => pin(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);
  const steps = pinned ? scrollSteps(n, loop) : 0;
  useEffect(() => {
    const track = trackRef.current;
    if (!track || steps < 1) return;
    const trigger = ScrollTrigger.create({
      trigger: track,
      start: "top top",
      end: () => "+=" + (track.offsetHeight - rootRef.current!.offsetHeight),

      onUpdate: (self) => {
        // Looping: the last stretch shows the first dish, so jump back to the top unseen.
        if (loop && self.progress >= 1 && self.direction > 0) {
          segRef.current = 0;
          self.scroll(self.start + 1);
          select(0, 1);
          return;
        }
        const seg = Math.round(self.progress * steps);
        if (seg === segRef.current) return;
        const dir = seg > segRef.current ? 1 : -1;
        segRef.current = seg;
        select(wrapIndex(seg, n), dir);
      },
    });
    // At the very top no scroll is left to fire onUpdate, so scrolling up there wraps round to the last dish.
    // Deferred a frame so the browser's own wheel scroll has landed first.
    let raf = 0;
    const onWheel = (e: WheelEvent) => {
      const y = trigger.scroll();
      if (
        !loop ||
        e.deltaY >= 0 ||
        y < trigger.start - 1 ||
        y > trigger.start + 1
      )
        return;
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        segRef.current = n - 1;
        trigger.scroll(
          trigger.start + ((trigger.end - trigger.start) * (n - 1)) / steps,
        );
        select(n - 1, -1);
      });
    };
    window.addEventListener("wheel", onWheel, { passive: true });
    stRef.current = trigger;
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("wheel", onWheel);
      trigger.kill();
      stRef.current = null;
    };
  }, [steps, loop, n]);

  // Buttons, keys and swipes jump to a dish and move the scroll to its stretch, so the two stay in step.
  const go = (to: number, dir?: 1 | -1) => {
    if (n < 2) return;
    const next = wrapIndex(to, n);
    if (next === index) return;
    const st = stRef.current;
    const y = st ? st.scroll() : 0;
    if (st && y >= st.start - 1 && y <= st.end + 1) {
      const seg = segmentFor(next, segRef.current, n, loop);
      segRef.current = seg;
      st.scroll(st.start + ((st.end - st.start) * seg) / steps);
    }
    select(next, dir ?? stepDirection(index, next, n));
  };
  const step = (d: 1 | -1) => go(index + d, d);

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      step(1);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      step(-1);
    }
  };
  const onPointerDown = (e: React.PointerEvent) => {
    e.currentTarget.setPointerCapture(e.pointerId);
    swipe.current = { x: e.clientX, y: e.clientY };
  };
  const onPointerUp = (e: React.PointerEvent) => {
    const s = swipe.current;
    swipe.current = null;
    if (!s) return;
    const dx = e.clientX - s.x;
    if (Math.abs(dx) > 40 && Math.abs(dx) > Math.abs(e.clientY - s.y) * 1.4)
      step(dx < 0 ? 1 : -1);
  };

  const start = stripStart(index, n, VISIBLE);
  const dish = dishes[index];
  const [adding, setAdding] = useState(false);
  async function add() {
    if (adding || moving) return;
    setAdding(true);
    try {
      await onOrder?.(dish, index);
    } finally {
      setAdding(false);
    }
  }

  return (
    <div
      ref={trackRef}
      className={"dsh-trk" + (className ? " " + className : "")}
      style={{
        height: "calc(" + height + " * " + (1 + steps * SCROLL_PER_DISH) + ")",
      }}
    >
      <div
        ref={rootRef}
        className="dsh-root"
        style={{ height }}
        role="region"
        aria-roledescription="carousel"
        aria-label="Dishes"
        tabIndex={0}
        onKeyDown={onKeyDown}
      >
        <style>
          {(fontSrc
            ? "@font-face{font-family:" +
              FONT +
              ";src:url(" +
              fontSrc +
              ") format('woff2');font-weight:100 900;font-display:swap}"
            : "") + CSS}
        </style>
        {backdrop ? (
          <img
            className="dsh-bd"
            src={backdrop}
            alt=""
            width={1200}
            height={900}
          />
        ) : null}
        {backdrop ? <div className="dsh-dim" /> : null}
        {backdrop ? <div className="dsh-wash" /> : null}

        <div className="dsh-canvas">
          <svg className="dsh-arc" viewBox="0 0 960 520" aria-hidden="true">
            <path ref={arcRef} style={{ opacity: 0.34 }} />
          </svg>

          <div className="dsh-top">
            <button
              type="button"
              className="dsh-btn"
              aria-label="Read dish aloud"
              onClick={() =>
                read(
                  dish.label +
                    ", " +
                    dish.price +
                    " rupees, from " +
                    dish.restaurant +
                    ". " +
                    dish.description,
                )
              }
            >
              <Volume2 size={19} />
            </button>
            <button
              type="button"
              className="dsh-btn"
              aria-label="Food preferences"
              onClick={preferences}
            >
              <SlidersHorizontal size={19} />
            </button>
          </div>
          {n > 1 && (
            <div className="phone-step">
              <button
                className="dsh-btn"
                aria-label="Previous dish"
                onClick={() => step(-1)}
              >
                <ChevronLeft />
              </button>
              <button
                className="dsh-btn"
                aria-label="Next dish"
                onClick={() => step(1)}
              >
                <ChevronRight />
              </button>
            </div>
          )}

          <div className="dsh-pager" role="tablist" aria-label="Choose a dish">
            {dishes.map((d, i) => (
              <button
                key={i}
                type="button"
                role="tab"
                className="dsh-btn dsh-dot"
                aria-selected={i === index}
                aria-current={i === index ? "true" : undefined}
                aria-label={d.title + " " + d.subtitle}
                onClick={() => go(i)}
              >
                <i />
              </button>
            ))}
          </div>

          <div
            className="dsh-plates"
            onPointerDown={onPointerDown}
            onPointerUp={onPointerUp}
            onPointerCancel={() => (swipe.current = null)}
          >
            {dishes.map((d, i) => (
              <div
                key={i}
                ref={(el) => {
                  orbits.current[i] = el;
                }}
                className="dsh-orbit"
                aria-hidden={i !== index}
              >
                <Plate dish={d} />
              </div>
            ))}
          </div>

          <div className="dsh-head" aria-live="polite">
            {dishes.map((d, i) => (
              <div
                key={i}
                ref={(el) => {
                  heads.current[i] = el;
                }}
                className="dsh-hd"
                aria-hidden={i !== index}
              >
                <p className="dsh-eye">
                  {d.eyebrow ?? "#" + (i + 1) + " Most loved dish"}
                </p>
                <h2 style={{ margin: 0, font: "inherit" }}>
                  <span
                    className="dsh-t1"
                    style={{
                      fontSize: fitSize(d.title.length, 56, 330, 0.56) + "px",
                    }}
                  >
                    {d.title}
                  </span>
                  <span
                    className="dsh-t2"
                    style={{
                      fontSize:
                        fitSize(d.subtitle.length, 62, 320, 0.64) + "px",
                    }}
                  >
                    {d.subtitle}
                  </span>
                </h2>
              </div>
            ))}
          </div>

          <div className="dsh-acts">
            <button
              type="button"
              className="dsh-btn add-orbit"
              disabled={adding || moving}
              onClick={add}
            >
              <ShoppingBag size={16} />{" "}
              {adding ? "Adding…" : "Add · ₹" + dish.price}
            </button>
            <button
              type="button"
              className="dsh-btn"
              disabled={moving}
              onClick={() => onMenu?.(dish, index)}
            >
              <Utensils size={15} /> View menu
            </button>
          </div>

          <div className="dsh-card">
            <div className="dsh-tabs" role="tablist" aria-label="Dish details">
              {["overview", "details"].map((t) => (
                <button
                  key={t}
                  type="button"
                  role="tab"
                  className="dsh-btn dsh-tab"
                  aria-selected={tab === t}
                  onClick={() => setTab(t)}
                >
                  {t === "overview" ? "Overview" : "Diet & allergens"}
                </button>
              ))}
            </div>
            <div className="dsh-bodies">
              {dishes.map((d, i) => (
                <div
                  key={i}
                  ref={(el) => {
                    bodies.current[i] = el;
                  }}
                  className="dsh-body"
                  aria-hidden={i !== index}
                >
                  <div className="dsh-rate">
                    <div className="dsh-badge" style={{ background: d.accent }}>
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path d="m12 2.5 2.9 6 6.6.8-4.9 4.6 1.3 6.6L12 17.2l-5.9 3.3 1.3-6.6-4.9-4.6 6.6-.8z" />
                      </svg>
                    </div>
                    <span
                      className="dsh-num"
                      aria-label={"Rated " + d.rating.toFixed(1) + " out of 5"}
                    >
                      {d.rating.toFixed(1)}
                    </span>
                  </div>
                  <p className="dsh-restaurant">{d.restaurant}</p>
                  <p className="dsh-kit">{d.kitchen ?? " "}</p>
                  {tab === "overview" || !d.details?.length ? (
                    <p className="dsh-desc">{d.description}</p>
                  ) : (
                    <ul className="dsh-ing">
                      {d.details.map((x) => (
                        <li key={x}>{x}</li>
                      ))}
                    </ul>
                  )}
                  <div className="dsh-react">
                    <button
                      type="button"
                      className="dsh-btn dsh-like"
                      aria-pressed={feedback[d.id] === 1}
                      tabIndex={i === index ? 0 : -1}
                      onClick={() => {
                        reactTo(d.id, 1);
                      }}
                    >
                      {Icon.up}
                      {feedback[d.id] === 1 ? "Liked" : "Like"}
                    </button>
                    <button
                      type="button"
                      className="dsh-btn dsh-meh"
                      aria-pressed={feedback[d.id] === -1}
                      aria-label="Not for me"
                      tabIndex={i === index ? 0 : -1}
                      onClick={() => {
                        reactTo(d.id, -1);
                        if (feedback[d.id] !== -1) step(1);
                      }}
                    >
                      {Icon.down} {feedback[d.id] === -1 ? "Skipped" : "Skip"}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="dsh-strip" hidden={n < 2}>
            <button
              type="button"
              className="dsh-btn dsh-arrow"
              aria-label="Previous dish"
              onClick={() => step(-1)}
            >
              <svg viewBox="0 0 12 16" aria-hidden="true">
                <path d="M11 0v16L0 8z" />
              </svg>
            </button>
            <div className="dsh-win">
              <div
                className="dsh-track"
                style={{ transform: "translateX(" + -start * ITEM + "px)" }}
              >
                {dishes.map((d, i) => (
                  <div key={i} className="dsh-th">
                    <button
                      type="button"
                      className="dsh-btn"
                      tabIndex={i >= start && i < start + VISIBLE ? 0 : -1}
                      aria-current={i === index ? "true" : undefined}
                      onClick={() => go(i)}
                    >
                      <Plate dish={d} />
                      <span>{d.label ?? d.title + " " + d.subtitle}</span>
                    </button>
                  </div>
                ))}
              </div>
            </div>
            <button
              type="button"
              className="dsh-btn dsh-arrow"
              aria-label="Next dish"
              onClick={() => step(1)}
            >
              <svg viewBox="0 0 12 16" aria-hidden="true">
                <path d="M1 0v16l11-8z" />
              </svg>
            </button>
          </div>
        </div>
        <p className="dsh-sr" aria-live="polite">
          {dish
            ? "Dish " +
              (index + 1) +
              " of " +
              n +
              ": " +
              dish.title +
              " " +
              dish.subtitle
            : ""}
        </p>
      </div>
    </div>
  );
}

export default DishOrbitCarousel;

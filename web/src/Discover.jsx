import DishOrbitCarousel from "./DishOrbitCarousel";
import React, { useState, useEffect, useRef } from "react";
import {
  ArrowUpRight,
  Compass,
  Flame,
  Dessert,
  Store,
  LoaderCircle,
  RotateCcw,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Mic,
  Square,
  Sparkles,
  MapPin,
  ChevronDown,
  ShoppingBag,
  Plus,
  Star,
  Clock3,
  ReceiptText,
  ShieldCheck,
  MessagesSquare,
  Utensils,
  Settings2,
  Users,
} from "lucide-react";
import names from "./dishes.json";
import { api } from "./api";
import "@fontsource-variable/fraunces";
import "@fontsource-variable/fraunces/wght-italic.css";
import "./discover.css";
import { distanceLabel } from "./Account";
import { ExpandableTabs } from "./ExpandableTabs";

const base = (name) => name.split(" (")[0];
function featured(d, i) {
  const name = base(d.name),
    tile = names.indexOf(name);
  const parts = name.split(" "),
    subtitle = parts.pop();
  const portion = d.name.match(/\((.*?)\)/)?.[1] || "Regular";
  const allergens =
    d.allergens.map((a) => a.replaceAll("_", " ")).join(", ") || "None listed";
  return {
    ...d,
    title: parts.join(" ") || portion,
    subtitle,
    label: d.name,
    image: "/food/" + Math.floor(tile / 16) + ".webp",
    position:
      ((tile % 4) * 100) / 3 +
      "% " +
      ((Math.floor(tile / 4) % 4) * 100) / 3 +
      "%",
    accent: ["#ffad65", "#b9d69b", "#f6b7ad", "#e4c0ee", "#f9d271", "#83cec3"][
      i % 6
    ],
    portion,
    dietLabel:
      { veg: "Vegetarian", egg: "Contains egg", nonveg: "Non-veg" }[
        d.veg_type
      ] ?? d.veg_type,
    allergenLabel: allergens,

    description:
      "Spice " +
      d.spice_level +
      "/5 · " +
      d.veg_type +
      " · " +
      d.eta +
      " min delivery. Allergens — " +
      allergens +
      ".",
  };
}
export function Photo({ name }) {
  const n = names.indexOf(base(name));
  if (n < 0)
    return (
      <span className="foodphoto">
        <Utensils />
      </span>
    );
  return (
    <span aria-hidden="true" className="foodphoto">
      <span
        style={{
          backgroundImage: "url(/food/" + Math.floor(n / 16) + ".webp)",
          backgroundPosition:
            ((n % 4) * 100) / 3 +
            "% " +
            ((Math.floor(n / 4) % 4) * 100) / 3 +
            "%",
        }}
      />
    </span>
  );
}
export function covers(venues) {
  const used = new Set();
  return venues.map((v, index) => {
    const d =
      v.dishes.find((d) => !used.has(base(d.name))) ||
      v.dishes[index % v.dishes.length];
    used.add(base(d.name));
    return d;
  });
}
export function SpeechHint({ sound }) {
  if (!sound.problem && !sound.listening) return null;
  return (
    <div role="status" className="speechHint">
      {sound.listening
        ? "Listening… Tap stop, then review and send."
        : sound.problem}
      <button onClick={sound.listening ? sound.microphone : sound.dismiss}>
        {sound.listening ? "Stop" : "Dismiss"}
      </button>
    </div>
  );
}
export function Discover({
  me,
  open,
  brand,
  start,
  send,
  edit,
  text,
  type,
  sound,
  count,
  modal,
}) {
  const p = me.profile;
  const [venues, setVenues] = useState(null),
    [failed, fail] = useState(false),
    [retry, reload] = useState(0);
  const rail = useRef();
  const [feedback, setFeedback] = useState({});
  function reactTo(id, score) {
    setFeedback((old) => ({ ...old, [id]: old[id] === score ? 0 : score }));
    rail.current?.scrollTo({ left: 0 });
  }
  useEffect(() => {
    let alive = true;
    fail(false);
    setFeedback({});
    setVenues(null);
    api("search_restaurants", {})
      .then((r) => {
        if (alive) setVenues(r.restaurants);
      })
      .catch(() => {
        if (alive) fail(true);
      });
    return () => {
      alive = false;
    };
  }, [JSON.stringify(p), retry]);
  const restaurants = venues || [];
  const images = covers(restaurants);
  const seen = new Set();
  const picks = [...images, ...restaurants.flatMap((v) => v.dishes)].filter(
    (d) => {
      if (!d || d.price > p.budget || seen.has(base(d.name))) return false;
      seen.add(base(d.name));
      return true;
    },
  );
  const highlights = picks.slice(0, 6).map(featured);
  const ranked = [...picks].sort(
    (a, b) => (feedback[b.id] || 0) - (feedback[a.id] || 0),
  );
  const prompts = [
    [Flame, "Spicy under ₹300", "Find something spicy under ₹300"],
    [Clock3, "In 30 min", "Find food in 30 minutes"],
    [Dessert, "Desserts", "Find a dessert"],
  ];
  const top = () =>
    window.scrollTo({
      top: 0,
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "instant"
        : "smooth",
    });
  const tabs = [
    { title: "Discover", icon: Compass, action: top },
    { title: "Restaurants", icon: Store, action: () => open("Restaurants") },
    { title: "Ask Genie", icon: Sparkles, action: start },
    { type: "separator" },
    { title: "My orders", icon: ReceiptText, action: () => open("My orders") },
    { title: "Group order", icon: Users, action: () => open("Group order") },
  ];
  return (
    <div className="discover">
      <div className="mast">
        <div className="wrap">
          <button className="brand-home" aria-label="Back to top" onClick={top}>
            {brand}
          </button>
          <ExpandableTabs
            tabs={tabs}
            current={tabs.find((t) => t.title === modal)?.title ?? "Discover"}
          />
          <div className="usernav">
            <button
              className="city"
              aria-label={"Delivery preferences, " + p.city}
              onClick={() => open("Preferences")}
            >
              <MapPin size={17} />
              {p.city}
              <ChevronDown size={14} />
            </button>
            <button
              className="basket"
              aria-label={
                "Your cart, " + count + (count === 1 ? " item" : " items")
              }
              onClick={() => open("Your cart")}
            >
              <ShoppingBag size={17} />
              Cart <b aria-live="polite">{count}</b>
            </button>
            <button
              className={me.email ? "face" : "login-home"}
              aria-label={me.email ? "Account" : "Log in"}
              onClick={() => open(me.email ? "Account" : "Log in")}
            >
              {me.email ? p.name.trim()[0]?.toUpperCase() || "G" : "Log in"}
            </button>
          </div>
        </div>
      </div>
      <main className="wrap">
        <section className="genie-query">
          <div className="lead">
            <h1>
              What are you <i>craving?</i>
            </h1>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                text.trim() ? send(text) : start();
              }}
            >
              <Sparkles size={19} className="ask-icon" aria-hidden="true" />
              <input
                aria-label="Ask Genie"
                value={text}
                maxLength={600}
                onChange={(e) => type(e.target.value)}
                placeholder={
                  sound.listening ? "Listening…" : "Ask Genie for a meal…"
                }
              />
              <button
                type="button"
                className="talk"
                aria-pressed={sound.listening}
                aria-label={sound.listening ? "Stop listening" : "Voice input"}
                onClick={sound.microphone}
              >
                {sound.listening ? (
                  <Square size={18} fill="currentColor" />
                ) : (
                  <Mic size={21} />
                )}
              </button>
              <button className="go" aria-label="Send to Genie">
                <ArrowUp size={23} />
              </button>
            </form>
            <SpeechHint sound={sound} />
            <div className="suggest">
              {prompts.map(([Icon, label, query]) => (
                <button key={label} onClick={() => send(query)}>
                  <Icon size={16} />
                  {label}
                </button>
              ))}
            </div>
          </div>
        </section>
        {highlights.length > 0 && (
          <DishOrbitCarousel
            key={highlights.map((d) => d.id).join("-")}
            dishes={highlights}
            height="min(49vw, 720px, 85svh)"
            feedback={feedback}
            reactTo={reactTo}
            read={sound.read}
            preferences={() => open("Preferences")}
            onMenu={(d) =>
              open(
                "Restaurants",
                restaurants.find((r) => r.id === d.restaurant_id),
              )
            }
            onOrder={(d) => edit(d.id)}
          />
        )}
        {!highlights.length && (
          <div
            className={"menu-state" + (!venues && !failed ? " is-loading" : "")}
            role="status"
          >
            {failed ? (
              <>
                <Store />
                <h2>Menus couldn’t load</h2>
                <button onClick={() => reload((n) => n + 1)}>
                  <RotateCcw size={16} />
                  Try again
                </button>
              </>
            ) : !venues ? (
              <>
                <span className="spin">
                  <LoaderCircle />
                </span>
                Finding meals in {p.city}…
              </>
            ) : (
              <>
                <Utensils />
                <h2>No featured meals under ₹{p.budget}</h2>
                <button onClick={() => open("Preferences")}>
                  <Settings2 size={17} />
                  Review preferences
                </button>
              </>
            )}
          </div>
        )}
        {picks.length > 0 && (
          <>
            <div className="sectiontitle">
              <div>
                <h2>Top picks for you</h2>
                <button
                  className="dietline"
                  onClick={() => open("Preferences")}
                >
                  <Settings2 size={15} />
                  {
                    {
                      veg: "Vegetarian",
                      jain: "Jain",
                      nonveg: "Non-vegetarian",
                      eggetarian: "Eggetarian",
                    }[p.diet]
                  }{" "}
                  · Up to ₹{p.budget}
                  {p.allergens.length
                    ? " · Excludes " + p.allergens.join(", ")
                    : ""}
                </button>
              </div>
              {ranked.length > 1 && (
                <div className="sliderbuttons">
                  {[-1, 1].map((dir) => (
                    <button
                      key={dir}
                      aria-label={dir < 0 ? "Previous dishes" : "More dishes"}
                      onClick={() =>
                        rail.current?.scrollBy({
                          left:
                            dir *
                            (rail.current.firstElementChild.offsetWidth +
                              parseFloat(
                                getComputedStyle(rail.current).columnGap,
                              )),
                          behavior: window.matchMedia(
                            "(prefers-reduced-motion: reduce)",
                          ).matches
                            ? "instant"
                            : "smooth",
                        })
                      }
                    >
                      {dir < 0 ? (
                        <ArrowLeft size={19} />
                      ) : (
                        <ArrowRight size={19} />
                      )}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <div className="rail" ref={rail}>
              {ranked.map((d) => {
                const qty =
                  me.cart.items.find((i) => i.id === d.id)?.quantity || 0;
                return (
                  <div className="pick" key={d.id}>
                    <div className="shot">
                      <Photo name={d.name} />
                      <span className="eta">
                        <Clock3 size={13} />
                        {d.eta} min · {distanceLabel(d)}
                      </span>
                      <button
                        className="plus"
                        aria-label={"Add " + d.name}
                        onClick={() => edit(d.id)}
                      >
                        {qty > 0 && qty}
                        <Plus size={20} />
                      </button>
                    </div>
                    <div className="price">
                      <strong>{d.name}</strong>
                      <b>₹{d.price}</b>
                    </div>
                    <div className="where">
                      {d.restaurant}
                      <span>
                        <Star size={13} fill="currentColor" /> {d.rating}
                      </span>
                    </div>
                    <small>
                      {d.veg_type} · Spice {d.spice_level}/5 ·{" "}
                      {d.allergens.join(", ") || "No listed allergens"}
                    </small>
                  </div>
                );
              })}
            </div>
          </>
        )}
        {venues && (
          <>
            <div className="sectiontitle" id="nearby">
              <h2>Restaurants in {p.city}</h2>
              <button className="all" onClick={() => open("Restaurants")}>
                View all <ArrowUpRight size={16} />
              </button>
            </div>
            <div className="localgrid">
              {restaurants.slice(0, 6).map((v, i) => (
                <button key={v.id} onClick={() => open("Restaurants", v)}>
                  <Photo name={images[i].name} />
                  <div>
                    <strong>{v.name}</strong>
                    <small>
                      {v.cuisine} · ★ {v.rating} · {distanceLabel(images[i])}
                    </small>
                  </div>
                  <ArrowUpRight size={18} />
                </button>
              ))}
            </div>
            {!restaurants.length && (
              <p>No open restaurants match your preferences in this city.</p>
            )}
          </>
        )}
        <div className="explain">
          {[
            [
              MessagesSquare,
              "Ask in your own words",
              "Try “make it two” or swap a dish in chat.",
              start,
            ],
            [
              ShieldCheck,
              "Set your preferences",
              "Filter by diet and listed allergens.",
              () => open("Preferences"),
            ],
            [
              Users,
              "Order with friends",
              "Invite others to add to your cart.",
              () => open("Group order"),
            ],
          ].map(([Icon, title, copy, fn]) => (
            <button key={title} onClick={fn}>
              <Icon size={23} />
              <strong>{title}</strong>
              <span>{copy}</span>
            </button>
          ))}
        </div>
        <div className="foot">
          {brand}
          <small>
            Simulated orders · Illustrative food images · {me.agent} assistant
          </small>
          <button onClick={() => open("Preferences")}>Preferences</button>
        </div>
      </main>
    </div>
  );
}

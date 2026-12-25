import React, { useState, useEffect, useRef } from "react";
import {
  ArrowUpRight,
  ArrowRight,
  ArrowLeft,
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
  Check,
  Users,
} from "lucide-react";
import names from "./dishes.json";
import { api } from "./api";
import "@fontsource-variable/fraunces";
import "@fontsource-variable/fraunces/wght-italic.css";
import "./discover.css";

const base = (name) => name.split(" (")[0];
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
}) {
  const p = me.profile;
  const [venues, setVenues] = useState(null),
    [failed, fail] = useState(false),
    [retry, reload] = useState(0);
  const rail = useRef();
  useEffect(() => {
    let alive = true;
    fail(false);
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
  const picks = images.filter(
    (d, i) =>
      d.price <= p.budget &&
      images.findIndex((x) => base(x.name) === base(d.name)) === i,
  );
  const prompts = [
    "Spicy under ₹300",
    "Ready in 30 minutes",
    "Something sweet",
  ];
  const jump = () =>
    document.querySelector("#nearby")?.scrollIntoView({ behavior: "smooth" });
  return (
    <div className="discover">
      <div className="mast">
        <div className="wrap">
          {brand}
          <div className="links">
            <button onClick={jump}>Restaurants</button>
            <button onClick={start}>
              <Sparkles size={16} />
              Ask Genie
            </button>
            <button onClick={() => open("My orders")}>My orders</button>
          </div>
          <div className="usernav">
            <button className="city" onClick={() => open("Preferences")}>
              <MapPin size={17} />
              {p.city}
              <ChevronDown size={14} />
            </button>
            <button className="basket" onClick={() => open("Your cart")}>
              <ShoppingBag size={17} />
              Cart <b>{count}</b>
            </button>
            <button
              className="face"
              aria-label="Account"
              onClick={() => open(me.email ? "Account" : "Log in")}
            >
              {p.name[0].toUpperCase()}
            </button>
          </div>
        </div>
      </div>
      <div className="wrap">
        <section className="cover">
          <div className="coverArt" />
          <div className="lead">
            <div className="kicker">
              <Sparkles size={16} fill="currentColor" /> AI FOOD ASSISTANT
            </div>
            <h1>
              What are you
              <br />
              craving <i>today?</i>
            </h1>
            <p>
              Tell Genie what you like, your budget and how soon
              <br className="wide" /> you want it. Get picks that fit your diet.
            </p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                text.trim() ? send(text) : start();
              }}
            >
              <input
                aria-label="Ask Genie"
                value={text}
                maxLength={600}
                onChange={(e) => type(e.target.value)}
                placeholder="Try “Spicy veg food under ₹300”"
              />
              <button
                type="button"
                className="talk"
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
              {prompts.map((q, i) => (
                <button
                  key={q}
                  onClick={() =>
                    send(
                      [
                        "Find something spicy under ₹300",
                        "Find food in 30 minutes",
                        "Find a dessert",
                      ][i],
                    )
                  }
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        </section>
        <div className="mobileLinks">
          <button onClick={start}>
            <Sparkles size={16} />
            Genie
          </button>
          <button onClick={jump}>
            <Utensils size={16} />
            Nearby
          </button>
          <button onClick={() => open("My orders")}>
            <ReceiptText size={16} />
            Orders
          </button>
        </div>
        <div className="sectiontitle">
          <div>
            <h2>Top picks for you</h2>
            <button className="dietline" onClick={() => open("Preferences")}>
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
          <div className="sliderbuttons">
            {[-1, 1].map((dir) => (
              <button
                key={dir}
                aria-label={dir < 0 ? "Previous dishes" : "More dishes"}
                onClick={() =>
                  rail.current?.scrollBy({
                    left:
                      dir * (rail.current.firstElementChild.offsetWidth + 20),
                    behavior: "smooth",
                  })
                }
              >
                {dir < 0 ? <ArrowLeft size={19} /> : <ArrowRight size={19} />}
              </button>
            ))}
          </div>
        </div>
        {failed ? (
          <button onClick={() => reload(retry + 1)}>
            Can’t load menus. Retry
          </button>
        ) : !venues ? (
          <p>Checking nearby menus…</p>
        ) : !picks.length ? (
          <button onClick={() => open("Preferences")}>
            No picks in budget. Edit preferences
          </button>
        ) : (
          <div className="rail" ref={rail}>
            {picks.map((d) => {
              const qty =
                me.cart.items.find((i) => i.id === d.id)?.quantity || 0;
              return (
                <div className="pick" key={d.id}>
                  <div className="shot">
                    <Photo name={d.name} />
                    <span className="eta">
                      <Clock3 size={13} />
                      {d.eta} min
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
        )}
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
                  {v.cuisine} · ★ {v.rating}
                </small>
              </div>
              <ArrowUpRight size={18} />
            </button>
          ))}
        </div>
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
      </div>
    </div>
  );
}

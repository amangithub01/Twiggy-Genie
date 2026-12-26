import { storage } from "./storage";
import React, { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  CreditCard,
  Square,
  House,
  CookingPot,
  MapPin,
  ChevronDown,
  Plus,
  Minus,
  ArrowUp,
  ArrowUpRight,
  Check,
  Utensils,
  Settings2,
  MessageCircle,
  ShoppingBag,
  Mic,
  Volume2,
  VolumeX,
  Users,
  ShieldCheck,
  X,
  Menu,
  Sun,
  CloudSun,
  Clock3,
  Search,
  SquarePen,
  Leaf,
  Flame,
  ChevronRight,
  LoaderCircle,
  PackageCheck,
  ReceiptText,
  Heart,
} from "lucide-react";
import "@fontsource-variable/dm-sans";
import "@fontsource-variable/bricolage-grotesque";
import { api, events } from "./api";
import { Bowl, Bag } from "./Art";
import "./style.css";
import { useVoice } from "./Voice";
import { Discover, Photo, covers, SpeechHint } from "./Discover";

const cities = ["Bengaluru", "Mumbai", "Delhi", "Chennai", "Hyderabad", "Pune"];
const diets = {
  veg: "Vegetarian",
  nonveg: "Non-vegetarian",
  jain: "Jain",
  eggetarian: "Eggetarian",
};
const allergens = [
  "peanut",
  "dairy",
  "soy",
  "gluten",
  "egg",
  "tree_nut",
  "shellfish",
];
const suggestions = [
  ["dosa", "South Indian", "Find a masala dosa"],
  ["biryani", "Biryani", "Find biryani"],
  ["salad", "Healthy bowls", "Find a fresh salad"],
];
const shortcuts = [
  [Flame, "Spicy under ₹300", "Find something spicy under ₹300"],
  [Clock3, "In 30 min", "Find food in 30 minutes"],
  [Leaf, "Light & healthy", "Find healthy food"],
  [Heart, "My usual", "My usual"],
];
const initial = {
  name: "Guest",
  city: "Bengaluru",
  address: "City centre",
  budget: 500,
  diet: "veg",
  allergens: [],
};
const tidy = (s) => s.toLowerCase().replaceAll("_", " ");
function Brand() {
  return (
    <div className="brand">
      <span>
        <CookingPot size={25} />
      </span>
      Twiggy <em>Genie</em>
    </div>
  );
}
function Settings({ profile, onSave }) {
  const [p, set] = useState(profile);
  function field(name) {
    return {
      value: p[name] ?? "",
      onChange: (e) =>
        set({
          ...p,
          [name]: e.target.value,
          ...(name === "city"
            ? { lat: null, lng: null, address: "City centre" }
            : {}),
        }),
    };
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onSave({ ...p, lat: p.lat || null, lng: p.lng || null });
      }}
    >
      <label>
        Name
        <input {...field("name")} required maxLength={60} />
      </label>
      <div className="two">
        <label>
          City
          <select {...field("city")}>
            {cities.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Budget (₹)
          <input
            type="number"
            min={1}
            max={1000000}
            required
            {...field("budget")}
          />
        </label>
      </div>
      <label>
        Delivery address
        <input required {...field("address")} />
      </label>
      <details>
        <summary>Delivery coordinates · optional</summary>
        <div className="two">
          <label>
            Latitude
            <input type="number" step="any" {...field("lat")} />
          </label>
          <label>
            Longitude
            <input type="number" step="any" {...field("lng")} />
          </label>
        </div>
      </details>
      <small>ETA uses your city centre unless coordinates are provided.</small>
      <label>
        Diet
        <select {...field("diet")}>
          {Object.entries(diets).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </label>
      <label>Allergies</label>
      <div className="chips">
        {allergens.map((a) => (
          <button
            type="button"
            key={a}
            className={p.allergens.includes(a) ? "selected" : ""}
            onClick={() =>
              set({
                ...p,
                allergens: p.allergens.includes(a)
                  ? p.allergens.filter((x) => x !== a)
                  : [...p.allergens, a],
              })
            }
          >
            {tidy(a)}
          </button>
        ))}
      </div>
      <button className="primary full">Save preferences</button>
    </form>
  );
}
function Dish({ item: initialDish, add, group, portions }) {
  const [chosen, choose] = useState(initialDish.id);
  const item = portions?.find((i) => i.id === chosen) || initialDish;

  return (
    <div className="dish">
      <Photo name={item.name} />
      <div>
        <strong>
          {portions?.length > 1 ? item.name.split(" (")[0] : item.name}
        </strong>
        {portions?.length > 1 && (
          <select
            className="portions"
            aria-label={"Choose portion for " + initialDish.name.split(" (")[0]}
            value={item.id}
            onChange={(e) => choose(e.target.value)}
          >
            {portions.map((i, k) => (
              <option key={i.id} value={i.id}>
                {i.name.match(/\((.*)\)/)?.[1] || "Standard"} · ₹{i.price} ·{" "}
                {i.eta} min · ★ {i.rating}
              </option>
            ))}
          </select>
        )}
        <small>
          {item.restaurant} · {item.eta} min
        </small>
        <small>
          {item.veg_type} · Spice {item.spice_level}/5 ·{" "}
          {item.allergens.join(", ") || "No listed allergens"}
        </small>
        <b>₹{item.price}</b> <small>★ {item.rating}</small>
      </div>
      <button
        className="circle add"
        aria-label={"Add " + item.name}
        onClick={() => add(item.id)}
      >
        <Plus size={18} />
        {group ? "Group" : ""}
      </button>
    </div>
  );
}
function Explore({ add, group, run, selected }) {
  const [list, set] = useState([]),
    [q, type] = useState(""),
    [venue, pick] = useState(null),
    [busy, loading] = useState(false);
  const search = (preselect = null) =>
    run(async () => {
      loading(true);
      try {
        set((await api("search_restaurants", { query: q })).restaurants);
        pick(preselect);
      } finally {
        loading(false);
      }
    });
  useEffect(() => {
    search(selected);
  }, []);
  return (
    <>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          search();
        }}
      >
        <input
          value={q}
          onChange={(e) => type(e.target.value)}
          placeholder="Search by dish, cuisine or restaurant"
        />
        <button className="circle">
          <Search size={18} />
        </button>
      </form>
      <p>Open nearby · filtered by your diet and allergies</p>
      {busy ? (
        "Searching…"
      ) : venue ? (
        <>
          <button onClick={() => pick(null)}>← All restaurants</button>
          <h3>{venue.name}</h3>
          {Array.from(
            venue.dishes
              .reduce((groups, d) => {
                const name = d.name.split(" (")[0];
                if (!groups.has(name)) groups.set(name, []);
                groups.get(name).push(d);
                return groups;
              }, new Map())
              .values(),
          ).map((variants) => (
            <Dish
              key={variants[0].id}
              item={variants[0]}
              add={add}
              group={group}
              portions={variants}
            />
          ))}
        </>
      ) : list.length ? (
        list.map((r, i) => (
          <button className="venue" key={r.id} onClick={() => pick(r)}>
            <Photo name={covers(list)[i].name} />
            <div>
              <strong>{r.name}</strong>
              <small>
                {r.cuisine} · ★ {r.rating} · {r.dishes.length} matches
              </small>
            </div>
            <ChevronRight size={18} />
          </button>
        ))
      ) : (
        "No matches. Try a different dish."
      )}
    </>
  );
}
// Supabase confirmation links may return tokens in the URL fragment.
// Remove them immediately. Only a server-verified login starts a Twiggy session.
function readAuthNotice() {
  const fragment = new URLSearchParams(location.hash.slice(1));
  if (!fragment.has("access_token") && !fragment.has("error_code")) return "";
  history.replaceState(null, "", location.pathname + location.search);
  return fragment.has("error_code")
    ? "This confirmation link could not be used. Check your latest email."
    : "Please log in with your confirmed email.";
}
const authNotice = readAuthNotice();

function App({ resetSession, notice }) {
  const [me, setMe] = useState(null),
    [modal, open] = useState(notice ? "Log in" : ""),
    [signingIn, setSigningIn] = useState(false),
    [text, type] = useState(""),
    [messages, chat] = useState([]),
    [busy, loading] = useState(false),
    [error, notify] = useState(""),
    [home, setHome] = useState(!location.hash || location.hash === "#home"),
    [selected, select] = useState(null),
    [paying, setPaying] = useState(false),
    [link, share] = useState(""),
    [offline, retry] = useState(false);
  const [group, join] = useState(
    location.hash.startsWith("#group=") ? location.hash.slice(7) : "",
  );
  const end = useRef(),
    input = useRef(),
    timer = useRef(),
    boot = useRef(false);
  const toast = (s) => {
    notify(s);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => notify(""), 4500);
  };
  const sound = useVoice(text, type, toast);
  const { voice, listening, microphone } = sound;
  const showChat = () => {
    sound.stop();
    setHome(false);
    if (!location.hash.startsWith("#group=")) location.hash = "chat";
    open("");
  };
  const showHome = () => {
    sound.stop();
    open("");
    setHome(true);
    location.hash = "home";
  };
  useEffect(() => {
    const change = () => {
      setHome(!location.hash || location.hash === "#home");
      open("");
    };
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  const returned = useRef(false);
  useEffect(() => {
    if (!me || returned.current) return;
    const checkout = new URLSearchParams(location.search).get("checkout");
    if (!checkout) return;
    returned.current = true;
    history.replaceState(null, "", location.pathname + location.hash);
    open("My orders");
    if (checkout === "cancel") {
      toast("Payment cancelled. Your simulated order is unchanged.");
      return;
    }
    run(async () => {
      const result = await api("stripe/verify", { session_id: checkout });
      await refresh();
      toast(
        result.paid
          ? "Stripe test payment verified."
          : "Payment is still pending.",
      );
    });
  }, [!!me]);
  async function run(fn) {
    try {
      return await fn();
    } catch (e) {
      toast(e.message);
    }
  }
  async function refresh() {
    setMe(await api("me"));
  }
  async function start() {
    try {
      retry(false);
      if (!storage.getItem("twiggy"))
        storage.setItem("twiggy", (await api("eval/token", initial)).token);
      await refresh();
    } catch (e) {
      if (!storage.getItem("twiggy") && !boot.current) {
        boot.current = true;
        return start();
      }
      retry(true);
    }
  }
  useEffect(() => {
    start();
  }, []);
  useEffect(() => {
    if (!me) return;
    let ctrl = new AbortController();
    async function loop() {
      while (!ctrl.signal.aborted) {
        try {
          await events("events", null, setMe, ctrl.signal);
        } catch {
          if (ctrl.signal.aborted) return;
        }
        await new Promise((r) => setTimeout(r, 2000));
      }
    }
    loop();
    return () => ctrl.abort();
  }, [!!me]);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, busy, me?.orders[0]?.status]);
  useEffect(() => {
    const key = (e) => {
      if (e.key === "Escape") open("");
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);
  if (!me)
    return (
      <main className="splash">
        <Brand />
        {offline ? (
          <button onClick={start}>Reconnect</button>
        ) : (
          <LoaderCircle className="spin" />
        )}
      </main>
    );
  const { profile: p, cart: c, orders } = me;
  const count = c.items.reduce((n, i) => n + i.quantity, 0);
  const append = (m) => chat((ms) => [...ms, m]);
  const patch = (changes) =>
    chat((ms) =>
      ms.map((m, index) =>
        index === ms.length - 1 ? { ...m, ...changes } : m,
      ),
    );
  async function send(msg) {
    if (!msg.trim() || busy) return;
    sound.stop();
    sound.dismiss();
    showChat();
    type("");
    loading(true);
    append({ user: msg });
    append({ text: "", trace: [] });
    let reply = "",
      trace = [];
    try {
      await events("chat", { text: msg }, (e) => {
        if (e.tool) {
          trace = [...trace, e];
          patch({ trace });
        }
        if (e.delta) {
          reply += e.delta;
          patch({ text: reply });
        }
        if (e.result) {
          patch(e.result);
          if (voice) sound.read(e.result.text);
        }
      });
      await refresh();
    } catch (e) {
      patch({ text: e.message });
    } finally {
      loading(false);
      input.current?.focus();
    }
  }
  function edit(id, quantity = 1, mode = "add") {
    return run(async () => {
      if (group && mode === "add") {
        await api("contribute", { link: group, dish_id: id });
        toast("Added to the group cart");
        return;
      }
      await api("add_to_cart", { dish_id: id, quantity, mode });
      await refresh();
      if (mode === "add") toast("Added to your cart");
      chat((ms) =>
        ms.map((m) =>
          m.kind === "preview" || m.kind === "extra"
            ? {
                ...m,
                kind: "outdated",
                text: "Cart updated. Review again to confirm.",
              }
            : m,
        ),
      );
    });
  }
  async function auth(e) {
    e.preventDefault();
    if (signingIn) return;
    const data = Object.fromEntries(new FormData(e.target));
    setSigningIn(true);
    try {
      const result = await api(modal === "Log in" ? "login" : "signup", {
        ...data,
        profile: p,
      });
      if (result.confirmation_required) {
        open("Check your email");
        return;
      }
      if (!result.token) throw Error("Could not sign in. Please try again.");
      storage.setItem("twiggy", result.token);
      resetSession();
    } catch (err) {
      toast(err.message);
    } finally {
      setSigningIn(false);
    }
  }
  const picks = (weather) =>
    run(async () => {
      open("");
      const v = await api("picks" + (weather ? "?weather=true" : ""));
      append({ text: v.label, items: v.items });
    });
  const reset = () =>
    run(async () => {
      await api("reset", {});
      chat([]);
      type("");
      open("");
      input.current?.focus();
    });
  const nav = (
    <>
      <button onClick={showHome} aria-label="Discover">
        <Brand />
      </button>
      <button className="new" onClick={reset} disabled={busy}>
        <SquarePen size={17} />
        New chat
      </button>
      <nav>
        {[
          [House, "Discover"],
          [MessageCircle, "Genie chat"],
          [Utensils, "Restaurants"],
          [ReceiptText, "My orders"],
          [Users, "Group order"],
          [Settings2, "Preferences"],
        ].map(([Icon, title]) => (
          <button
            key={title}
            className={title === "Genie chat" ? "current" : ""}
            onClick={() =>
              title === "Discover"
                ? showHome()
                : open(title === "Genie chat" ? "" : title)
            }
          >
            <Icon size={19} />
            {title}
          </button>
        ))}
      </nav>
      <div className="sidebottom">
        <div className="mode">
          <i />
          {me.agent === "Local" ? "Local assistant" : "Gemini assistant"}
        </div>
        <button
          className="person"
          onClick={() => open(me.email ? "Account" : "Log in")}
        >
          <span className="avatar">{p.name[0]?.toUpperCase()}</span>
          <div>
            <strong>{p.name}</strong>
            <small>{me.email || "Sign in or register"}</small>
          </div>
          <ChevronRight size={16} />
        </button>
      </div>
    </>
  );
  const cart = (
    <>
      <div className="carttitle">
        <ShoppingBag size={21} />
        Your cart <span>{count}</span>
        <button
          className="icon"
          onClick={() => open("Group order")}
          aria-label="Invite friends"
        >
          <Users size={18} />
        </button>
      </div>
      {!count ? (
        <div className="empty">
          <Bag />
          <h3>Your cart is empty</h3>
          <p>
            Ask Genie for a recommendation
            <br />
            or explore nearby restaurants.
          </p>
          <button
            className="browse"
            onClick={() => {
              select(null);
              open("Restaurants");
            }}
          >
            Browse restaurants <ArrowUpRight size={16} />
          </button>
        </div>
      ) : (
        <div className="filled">
          {c.items.map((i) => (
            <div className="line" key={i.id}>
              <strong>{i.name}</strong>
              <small>{i.restaurant}</small>
              <div className="row">
                <div className="stepper">
                  <button
                    aria-label="Decrease"
                    onClick={() =>
                      edit(
                        i.id,
                        i.quantity - 1,
                        i.quantity === 1 ? "remove" : "set",
                      )
                    }
                  >
                    <Minus size={14} />
                  </button>
                  {i.quantity}
                  <button
                    aria-label="Increase"
                    onClick={() => edit(i.id, i.quantity + 1, "set")}
                  >
                    <Plus size={14} />
                  </button>
                </div>
                <b>₹{i.price * i.quantity}</b>
              </div>
            </div>
          ))}
          <div className="total">
            Total <strong>₹{c.total}</strong>
          </div>
          <p>Estimated delivery · {c.eta} min</p>
          <div className="safe">
            <ShieldCheck size={17} /> Diet and listed allergens checked
          </div>
          {!c.over_budget && (
            <div className="safe">
              <Check size={17} /> Within your ₹{p.budget} budget
            </div>
          )}
          {(c.over_budget || c.high_value) && (
            <p className="warn">
              Extra approval required ·{" "}
              {c.over_budget ? "over budget" : "above ₹2,000"}
            </p>
          )}
          <button
            className="primary full"
            disabled={busy}
            onClick={() => send("Review order")}
          >
            Review order <ArrowUpRight size={17} />
          </button>
        </div>
      )}
      <div className="prefs">
        <div className="row">
          <strong>Your preferences</strong>
          <button
            className="icon"
            aria-label="Edit preferences"
            onClick={() => open("Preferences")}
          >
            <Settings2 size={17} />
          </button>
        </div>
        <div className="chips">
          <span>
            <Leaf size={14} />
            {diets[p.diet]}
          </span>
          <span>₹{p.budget} budget</span>
          {p.allergens.map((a) => (
            <span key={a}>No {tidy(a)}</span>
          ))}
        </div>
      </div>
    </>
  );
  function pay(id) {
    if (!me.stripe.enabled) {
      open("Stripe test checkout");
      return;
    }
    run(async () => {
      setPaying(true);
      try {
        const result = await api("stripe/checkout", { order_id: id });
        if (result.paid) {
          await refresh();
          return;
        }
        location.assign(result.url);
      } finally {
        setPaying(false);
      }
    });
  }
  function receipt(order) {
    const o = orders.find((v) => v.order_id === order.order_id) || order;
    return (
      <div className="receipt" key={o.order_id}>
        <strong>
          <PackageCheck size={18} /> {tidy(o.status)}
        </strong>
        <small>
          #{o.order_id.slice(0, 8)} ·{" "}
          {new Date(o.created * 1000).toLocaleTimeString()}
        </small>
        {o.items.map((i) => (
          <div key={i.id}>
            {i.quantity} × {i.name}
          </div>
        ))}
        <b>₹{o.total}</b>
        <small>{o.address}</small>
        {me.stripe.paid.includes(o.order_id) ? (
          <div className="safe">
            <Check size={16} /> Stripe test payment verified
          </div>
        ) : (
          o.status !== "CANCELLED" && (
            <>
              <button
                className="stripe"
                disabled={paying}
                onClick={() => pay(o.order_id)}
              >
                <CreditCard size={17} />{" "}
                {me.stripe.enabled
                  ? "Pay ₹" + o.total + " with Stripe"
                  : "Stripe test checkout"}
              </button>
              <small>
                {me.stripe.enabled
                  ? "Optional test payment · No real charge"
                  : "Sandbox setup required · No real charge"}
              </small>
            </>
          )
        )}
        {["PLACED", "ACCEPTED", "PREPARING"].includes(o.status) && (
          <button
            className="browse"
            onClick={() =>
              run(async () => {
                await api("cancel_order", { order_id: o.order_id });
                await refresh();
              })
            }
          >
            Cancel order
          </button>
        )}
      </div>
    );
  }
  return (
    <>
      {home ? (
        <Discover
          {...{ me, send, edit, text, type, sound, count }}
          brand={<Brand />}
          start={showChat}
          open={(name, v) => {
            select(v);
            open(name);
          }}
        />
      ) : (
        <div className="app">
          <aside>{nav}</aside>
          <main className="center">
            <header>
              <button
                className="icon mobile"
                aria-label="Menu"
                onClick={() => open("Menu")}
              >
                <Menu />
              </button>
              <button className="location" onClick={() => open("Preferences")}>
                <MapPin size={18} />
                {p.city}
                <ChevronDown size={15} />
              </button>
              <div className="headtools">
                <button
                  className="icon"
                  title="Meal picks for now"
                  aria-label="Meal picks for now"
                  onClick={() => picks(false)}
                >
                  <Sun size={19} />
                </button>
                <button
                  className="icon"
                  title="Weather picks"
                  aria-label="Weather picks"
                  onClick={() => picks(true)}
                >
                  <CloudSun size={20} />
                </button>
                <button
                  className="icon"
                  aria-label="Read replies aloud"
                  title="Read replies aloud"
                  onClick={sound.toggle}
                  aria-pressed={voice}
                >
                  {voice ? <Volume2 size={20} /> : <VolumeX size={20} />}
                </button>
                <button
                  className="icon smallcart"
                  onClick={() => open("Your cart")}
                >
                  <ShoppingBag size={19} />
                  {count}
                </button>
              </div>
            </header>
            {group && (
              <div className="group">
                Adding dishes to a friend’s cart{" "}
                <button
                  onClick={() => {
                    join("");
                    location.hash = "";
                  }}
                >
                  Leave
                </button>
              </div>
            )}
            <section className="conversation">
              {!messages.length ? (
                <div className="welcome">
                  <Bowl />
                  <h1>
                    What are you <em>craving?</em>
                  </h1>
                  <p>
                    Tell me your mood, budget or cravings. I’ll find your next
                    meal.
                  </p>
                  <div className="quick">
                    {shortcuts.map(([Icon, label, prompt]) => (
                      <button key={label} onClick={() => send(prompt)}>
                        <Icon size={16} />
                        {label}
                      </button>
                    ))}
                  </div>
                  <div className="eyebrow">Explore by craving</div>
                  <div className="cards">
                    {suggestions.map(([img, label, prompt]) => (
                      <button key={img} onClick={() => send(prompt)}>
                        <img src={"/food/" + img + ".jpg"} alt="" />
                        <span>
                          {label}
                          <ArrowUpRight size={16} />
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="thread">
                  {messages.map((m, k) =>
                    m.user ? (
                      <div key={k} className="user">
                        {m.user}
                      </div>
                    ) : (
                      <article key={k}>
                        <div className="agentname">
                          <CookingPot size={20} /> Genie{" "}
                          {m.metrics && <small>· {m.metrics.mode}</small>}
                        </div>
                        {!!m.trace?.length && (
                          <details>
                            <summary>{m.trace.length} tool calls</summary>
                            {m.trace.map((x, j) => (
                              <code key={j}>
                                {x.ok ? "✓" : "×"} {x.tool} · {x.ms} ms
                              </code>
                            ))}
                          </details>
                        )}
                        <div>
                          {m.text || "Checking your options…"}{" "}
                          {m.text && (
                            <button
                              aria-label="Play reply"
                              className="play"
                              onClick={() => sound.read(m.text)}
                            >
                              <Volume2 size={16} />
                            </button>
                          )}
                        </div>
                        {m.text?.includes("°C") && (
                          <small>
                            Weather by{" "}
                            <a
                              href="https://open-meteo.com/"
                              target="_blank"
                              rel="noreferrer"
                            >
                              Open-Meteo
                            </a>
                          </small>
                        )}
                        {m.items?.map((i) => (
                          <Dish key={i.id} item={i} add={edit} group={group} />
                        ))}
                        {m.order && receipt(m.order)}
                        {m.cart &&
                          ["preview", "extra"].includes(m.kind) &&
                          k === messages.length - 1 && (
                            <div className="actions">
                              <button
                                className="primary"
                                onClick={() => send("Yes")}
                                disabled={busy}
                              >
                                {m.kind === "extra"
                                  ? "Approve total"
                                  : "Yes, confirm"}
                              </button>
                              <button
                                onClick={() => send("No")}
                                disabled={busy}
                              >
                                No thanks
                              </button>
                            </div>
                          )}
                      </article>
                    ),
                  )}
                  <div ref={end} />
                </div>
              )}
            </section>
            <footer>
              <SpeechHint sound={sound} />
              <form
                className="composer"
                onSubmit={(e) => {
                  e.preventDefault();
                  send(text);
                }}
              >
                <input
                  ref={input}
                  value={text}
                  maxLength={600}
                  onChange={(e) => type(e.target.value)}
                  aria-label="Message Genie"
                  placeholder={
                    listening
                      ? "Listening…"
                      : "Ask Genie to find or order food…"
                  }
                />
                <button
                  type="button"
                  className={"icon " + (listening ? "active" : "")}
                  aria-label={listening ? "Stop listening" : "Voice input"}
                  onClick={microphone}
                >
                  {listening ? (
                    <Square size={18} fill="currentColor" />
                  ) : (
                    <Mic size={21} />
                  )}
                </button>
                <button
                  className="send"
                  aria-label="Send message"
                  disabled={busy}
                >
                  {busy ? (
                    <LoaderCircle className="spin" />
                  ) : (
                    <ArrowUp size={22} />
                  )}
                </button>
              </form>
              <small>
                <ShieldCheck size={14} /> Genie always asks before placing an
                order.
              </small>
            </footer>
          </main>
          <section className="cart">{cart}</section>
        </div>
      )}
      {modal && (
        <div
          className="overlay"
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) open("");
          }}
        >
          <div
            className={
              "dialog" + (modal === "Restaurants" ? " catalogModal" : "")
            }
            role="dialog"
            aria-label={modal}
          >
            <div className="row title">
              {!["Menu", "Your cart"].includes(modal) && <h2>{modal}</h2>}
              <button
                className="icon close"
                aria-label="Close"
                onClick={() => open("")}
              >
                <X size={19} />
              </button>
            </div>
            {modal === "Stripe test checkout" && (
              <>
                <p>
                  This demo accepts Stripe test cards only. Checkout is
                  unavailable until the host adds the test secret and return URL
                  to the server.
                </p>
                <button className="primary" onClick={() => open("My orders")}>
                  Back to orders
                </button>
              </>
            )}
            {modal === "Menu" && nav}
            {modal === "Your cart" && cart}
            {modal === "Preferences" && (
              <Settings
                profile={p}
                onSave={(v) =>
                  run(async () => {
                    setMe(await api("profile", v, "PUT"));
                    open("");
                    chat([]);
                    toast("Preferences saved");
                  })
                }
              />
            )}
            {modal === "Restaurants" && (
              <Explore
                add={edit}
                group={group}
                run={run}
                selected={home ? selected : null}
              />
            )}
            {modal === "My orders" &&
              (orders.length ? (
                orders.map(receipt)
              ) : (
                <>
                  <p>Confirmed orders will appear here.</p>
                  <button className="primary" onClick={() => picks(false)}>
                    Find a meal for now
                  </button>
                </>
              ))}
            {modal === "Group order" && (
              <>
                <p>
                  Invite friends to add dishes to your cart for one hour. Choose
                  the same city. Only you can confirm checkout.
                </p>
                {link ? (
                  <>
                    <input
                      readOnly
                      value={link}
                      onFocus={(e) => e.target.select()}
                    />
                    <button
                      className="primary full"
                      onClick={() =>
                        run(async () => {
                          await navigator.clipboard.writeText(link);
                          toast("Link copied");
                        })
                      }
                    >
                      Copy invitation
                    </button>
                  </>
                ) : (
                  <button
                    className="primary full"
                    onClick={() =>
                      run(async () =>
                        share(
                          location.origin +
                            "/#group=" +
                            (await api("group", {})).link,
                        ),
                      )
                    }
                  >
                    Create private link
                  </button>
                )}
                <button
                  className="browse"
                  onClick={() =>
                    run(async () => {
                      await api("group", null, "DELETE");
                      share("");
                      toast("Sharing disabled");
                    })
                  }
                >
                  Stop sharing
                </button>
              </>
            )}
            {modal === "Check your email" && (
              <>
                <p>
                  If you’re new, follow the confirmation link in your inbox
                  before logging in. Already registered? Log in with your
                  existing password.
                </p>
                <button className="primary full" onClick={() => open("Log in")}>
                  Go to login
                </button>
              </>
            )}
            {["Log in", "Sign up"].includes(modal) && (
              <form key={modal} onSubmit={auth}>
                {notice && modal === "Log in" && <p role="status">{notice}</p>}
                {me.auth_provider === "supabase" && (
                  <small>Sign-in by Supabase Auth</small>
                )}
                <p>
                  Save your preferences and future orders. Your guest cart stays
                  in the guest session.
                </p>
                <label>
                  Email
                  <input
                    name="email"
                    type="email"
                    autoComplete="email"
                    required
                  />
                </label>
                <label>
                  Password
                  <input
                    name="password"
                    autoComplete={
                      modal === "Log in" ? "current-password" : "new-password"
                    }
                    minLength="8"
                    type="password"
                    placeholder="At least 8 characters"
                    required
                  />
                </label>
                <button disabled={signingIn} className="primary full">
                  {signingIn ? "Please wait…" : modal}
                </button>
                <button
                  type="button"
                  className="browse"
                  onClick={() =>
                    open(modal === "Log in" ? "Sign up" : "Log in")
                  }
                >
                  {modal === "Log in" ? "Create account" : "Back to login"}
                </button>
              </form>
            )}
            {modal === "Account" && (
              <>
                <p>{me.email}</p>
                <button
                  className="primary"
                  onClick={() =>
                    run(async () => {
                      await api("logout", {});
                      storage.removeItem("twiggy");
                      resetSession();
                    })
                  }
                >
                  Log out
                </button>
              </>
            )}
          </div>
        </div>
      )}
      {error && (
        <div className="toast" role="status">
          {error}
        </div>
      )}
    </>
  );
}
// Reset private UI and stream state even if storage is limited to this tab.
function SessionRoot() {
  const [generation, change] = useState(0);
  return (
    <App
      key={generation}
      notice={generation ? "" : authNotice}
      resetSession={() => change((n) => n + 1)}
    />
  );
}
createRoot(document.querySelector("#root")).render(<SessionRoot />);

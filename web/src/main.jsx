import { storage } from "./storage";
import React, { useState, useRef, useEffect, useLayoutEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  CreditCard,
  QrCode,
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
  ChevronLeft,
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
import {
  AccountForm,
  GuestActions,
  DeliveryFields,
  distanceLabel,
} from "./Account";
import { QrPayment } from "./QrPayment";
import { useVoice } from "./Voice";
import { Discover, Photo, covers, SpeechHint } from "./Discover";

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
function Settings({ profile, onSave, centres, sound }) {
  const [p, set] = useState(profile);
  const [locating, setLocating] = useState(false);
  function field(name) {
    return {
      value: p[name] ?? "",
      onChange: (e) =>
        set({
          ...p,
          [name]: e.target.value,
        }),
    };
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (!locating) onSave(p);
      }}
    >
      <label>
        Name
        <input {...field("name")} required maxLength={60} />
      </label>
      <DeliveryFields
        profile={p}
        setProfile={set}
        centres={centres}
        locating={locating}
        setLocating={setLocating}
      />
      <div className="two">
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
      </div>
      <label>Allergies</label>
      <div className="chips">
        {allergens.map((a) => (
          <button
            type="button"
            key={a}
            aria-pressed={p.allergens.includes(a)}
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
      <button
        className="voice-pref"
        type="button"
        role="switch"
        aria-checked={sound.voice}
        onClick={sound.toggle}
      >
        <Volume2 size={18} />
        Read replies aloud<span>{sound.voice ? "On" : "Off"}</span>
      </button>
      <button className="primary full" disabled={locating}>
        Save preferences
      </button>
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
          {item.distance_km != null && " · " + distanceLabel(item)}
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
  const search = (preselect = null, query = q) =>
    run(async () => {
      loading(true);
      try {
        set((await api("search_restaurants", { query })).restaurants);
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
          type="search"
          aria-label="Search the menu"
          value={q}
          onChange={(e) => type(e.target.value)}
          placeholder="Search by dish, cuisine or restaurant"
        />
        <button
          className="circle"
          aria-label="Search restaurants"
          disabled={busy}
        >
          <Search size={18} />
        </button>
      </form>
      <p className="filter-hint">
        <ShieldCheck size={16} />
        Filtered by your diet and listed allergies
      </p>
      {busy ? (
        <p role="status">Searching…</p>
      ) : venue ? (
        <>
          <button className="menu-back" onClick={() => pick(null)}>
            <ChevronLeft size={17} />
            Back to results
          </button>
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
                {r.cuisine} · ★ {r.rating} · {distanceLabel(r.dishes[0])} ·{" "}
                {r.dishes.length} matches
              </small>
            </div>
            <ChevronRight size={18} />
          </button>
        ))
      ) : (
        <div role="status" className="empty-results">
          <Search />
          <h3>No matching dishes</h3>
          <p>Try another dish, cuisine or restaurant.</p>
          {q && (
            <button
              className="browse"
              onClick={() => {
                type("");
                search(null, "");
              }}
            >
              Clear search
            </button>
          )}
        </div>
      )}
    </>
  );
}
// The card represents the preview that Genie actually returned. Never silently
// substitute the contents of a later cart into a confirmation.
function OrderReview({ preview, cart, extra, busy, send }) {
  const [expired, setExpired] = useState(
    () => Date.now() >= preview.expires_at * 1000,
  );
  useEffect(() => {
    const remaining = preview.expires_at * 1000 - Date.now();
    const timeout = setTimeout(() => setExpired(true), Math.max(0, remaining));
    return () => clearTimeout(timeout);
  }, [preview.expires_at]);
  const changed =
    preview.total !== cart.total ||
    preview.items.length !== cart.items.length ||
    preview.items.some(
      (item) =>
        !cart.items.some(
          (line) => line.id === item.id && line.quantity === item.quantity,
        ),
    );
  if (changed || expired)
    return (
      <div className="review" role="status">
        <strong>
          {changed ? "Your cart changed." : "This order preview expired."}
        </strong>
        {cart.items.length > 0 && (
          <button
            className="primary full"
            disabled={busy}
            onClick={() => send("Review order")}
          >
            Review cart again
          </button>
        )}
      </div>
    );
  return (
    <div className="review" aria-label="Order summary" role="group">
      <div className="row">
        <strong>{extra ? "Final approval" : "Order summary"}</strong>
        <span>
          <Clock3 size={15} /> {preview.eta} min
        </span>
      </div>
      {preview.items.map((i) => (
        <div className="cart-item" key={i.id}>
          <Photo name={i.name} />
          <div>
            <strong>
              {i.quantity} × {i.name}
            </strong>
            <small>
              {i.restaurant}
              {i.distance_km != null && " · " + distanceLabel(i)}
            </small>
          </div>
          <b>₹{i.price * i.quantity}</b>
        </div>
      ))}
      <div className="row">
        <strong>Total</strong>
        <strong>₹{preview.total}</strong>
      </div>
      <div className="actions">
        <button className="primary" onClick={() => send("Yes")} disabled={busy}>
          {extra ? "Approve total" : "Yes, confirm"}
        </button>
        <button onClick={() => send("No")} disabled={busy}>
          No thanks
        </button>
      </div>
    </div>
  );
}

function App({ resetSession }) {
  const [me, setMe] = useState(null),
    [modal, open] = useState(""),
    [text, type] = useState(""),
    [messages, chat] = useState([]),
    [busy, loading] = useState(false),
    [error, notify] = useState(""),
    [home, setHome] = useState(!location.hash || location.hash === "#home"),
    [selected, select] = useState(null),
    [paying, setPaying] = useState(false),
    [qrOrder, setQrOrder] = useState(null),
    [paymentError, setPaymentError] = useState(null),
    [link, share] = useState(""),
    [offline, retry] = useState(false);
  const [group, join] = useState(
    location.hash.startsWith("#group=") ? location.hash.slice(7) : "",
  );
  const dialog = useRef(null);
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
  // Keep the page and keyboard focus behind a dialog isolated until it closes.
  const isOpen = Boolean(modal && me);
  useLayoutEffect(() => {
    if (!isOpen) return;
    const previous = document.activeElement;
    const background = document.querySelector(
      "#root > .discover, #root > .app",
    );
    if (background) background.inert = true;
    return () => {
      if (background) background.inert = false;
      if (previous?.isConnected) previous.focus({ preventScroll: true });
    };
  }, [isOpen]);
  useLayoutEffect(() => {
    if (!isOpen) return;
    dialog.current.scrollTop = 0;
    dialog.current.focus({ preventScroll: true });
  }, [modal, isOpen]);
  function handleDialogKey(event) {
    if (event.key === "Escape") {
      open("");
      return;
    }
    if (event.key !== "Tab") return;
    const items = [
      ...dialog.current.querySelectorAll(
        "button:enabled,input:enabled,select:enabled,summary,a[href]",
      ),
    ].filter((el) => el.getClientRects().length && el.tabIndex >= 0);
    const first = items[0],
      last = items.at(-1);
    if (
      event.target === dialog.current ||
      event.target === (event.shiftKey ? first : last)
    ) {
      event.preventDefault();
      (event.shiftKey ? last : first)?.focus();
    }
  }
  if (!me)
    return (
      <main className="splash">
        <Brand />
        {offline ? (
          <>
            <p role="alert">Couldn’t reach Twiggy. Check your connection.</p>
            <button className="primary" onClick={start}>
              Try again
            </button>
          </>
        ) : (
          <div role="status" className="connecting">
            <LoaderCircle size={18} className="spin" />
            Connecting to Twiggy…
          </div>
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
      if (!dialog.current) input.current?.focus({ preventScroll: true });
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
  const picks = (weather) =>
    run(async () => {
      showChat();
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
      <button onClick={showHome} aria-label="Twiggy Genie home">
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
      <details className="meal-tools">
        <summary>Meal suggestions</summary>
        <button disabled={busy} onClick={() => picks(false)}>
          <Sun size={17} />
          For this time of day
        </button>
        <button disabled={busy} onClick={() => picks(true)}>
          <CloudSun size={17} />
          For today's weather
        </button>
      </details>
      <div className="sidebottom">
        <div className="mode">
          <i />
          {me.agent === "Local" ? "Local assistant" : "Gemini assistant"}
        </div>
        {me.email ? (
          <button className="person" onClick={() => open("Account")}>
            <span className="avatar">{p.name[0]?.toUpperCase()}</span>
            <div>
              <strong>{p.name}</strong>
              <small>{me.email}</small>
            </div>
            <ChevronRight size={16} />
          </button>
        ) : (
          <GuestActions open={open} />
        )}
      </div>
    </>
  );
  const cart = (
    <>
      {modal !== "Your cart" && (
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
      )}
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
              <div className="cart-item">
                <Photo name={i.name} />
                <div>
                  <strong>{i.name}</strong>
                  <small>
                    {i.restaurant}
                    {i.distance_km != null && " · " + distanceLabel(i)}
                  </small>
                </div>
              </div>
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
          <button className="delivery-link" onClick={() => open("Preferences")}>
            <MapPin size={16} />
            <span>
              {p.lat == null
                ? "Distance from city centre"
                : "Distance from delivery pin"}
              <small>
                {p.address}, {p.city}
              </small>
            </span>
            <ChevronRight size={15} />
          </button>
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
  const qrTarget =
    qrOrder && (orders.find((v) => v.order_id === qrOrder.order_id) || qrOrder);
  async function pay(id, qr = false) {
    if (paying) return;
    setPaying(true);
    setPaymentError(null);
    try {
      const result = await api(qr ? "payments/qr/confirm" : "stripe/checkout", {
        order_id: id,
      });
      if (!qr && !result.paid) {
        location.assign(result.url);
        return;
      }
      await refresh();
      if (qr) open("My orders");
      toast(
        result.method === "qr_demo"
          ? "QR test payment confirmed."
          : "Stripe test payment verified.",
      );
    } catch (err) {
      setPaymentError({ id, message: err.message });
    } finally {
      setPaying(false);
    }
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
        {o.status !== "CANCELLED" && (
          <div className="order-steps" aria-label="Simulated order progress">
            {[
              "PLACED",
              "ACCEPTED",
              "PREPARING",
              "OUT_FOR_DELIVERY",
              "DELIVERED",
            ].map((stage, index, steps) => (
              <span key={stage} data-done={index <= steps.indexOf(o.status)} />
            ))}
          </div>
        )}
        <small>Simulated delivery · Original estimate {o.eta} min</small>
        {o.items.map((i) => (
          <div key={i.id}>
            {i.quantity} × {i.name}
            {i.distance_km != null && (
              <small>
                {i.restaurant} · {distanceLabel(i)} to destination
              </small>
            )}
          </div>
        ))}
        <b>₹{o.total}</b>
        <small>{o.address}</small>
        {me.stripe.paid.includes(o.order_id) || o.qr_demo_paid ? (
          <div className="safe">
            <Check size={16} />{" "}
            {o.qr_demo_paid
              ? "QR / UPI test payment confirmed"
              : "Stripe test payment verified"}
          </div>
        ) : (
          o.status !== "CANCELLED" && (
            <>
              <div className="payment-options">
                <button
                  className="stripe"
                  disabled={paying}
                  onClick={() => pay(o.order_id)}
                >
                  <CreditCard size={17} /> Pay ₹{o.total} with Stripe
                </button>
                <button
                  className="upi"
                  disabled={paying}
                  onClick={() => {
                    setPaymentError(null);
                    setQrOrder(o);
                    open("Pay with QR / UPI");
                  }}
                >
                  <QrCode size={18} /> Pay with QR / UPI
                </button>
              </div>
              <small>Test payments only · No real charge</small>
              {paymentError?.id === o.order_id &&
                modal !== "Pay with QR / UPI" && (
                  <p role="alert" className="payment-error">
                    {paymentError.message}
                  </p>
                )}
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
          {...{ me, send, edit, text, type, sound, count, modal, group }}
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
              <button
                className="icon back-to-discover"
                onClick={showHome}
                aria-label="Back to Discover"
              >
                <House size={20} />
              </button>
              <button className="location" onClick={() => open("Preferences")}>
                <MapPin size={18} />
                <span>
                  {p.city}
                  <small>
                    {p.lat != null
                      ? "Delivery pin saved"
                      : "Set delivery location"}
                  </small>
                </span>
                <ChevronDown size={15} />
              </button>
              <div className="headtools">
                <button
                  className="icon smallcart"
                  aria-label={
                    "Your cart, " + count + (count === 1 ? " item" : " items")
                  }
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
                            <summary>
                              {m.trace.length}{" "}
                              {m.trace.length === 1
                                ? "tool call"
                                : "tool calls"}
                            </summary>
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
                            <OrderReview
                              preview={m.cart}
                              cart={c}
                              extra={m.kind === "extra"}
                              busy={busy}
                              send={send}
                            />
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
                    <LoaderCircle
                      size={18}
                      className="spin"
                      aria-label="Waiting for Genie"
                    />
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
            ref={dialog}
            tabIndex={-1}
            aria-modal="true"
            onKeyDown={handleDialogKey}
            role="dialog"
            aria-label={modal}
          >
            <div className="row title">
              {modal === "Your cart" ? (
                <h2>
                  <ShoppingBag size={21} /> Your cart <span>{count}</span>
                </h2>
              ) : (
                <h2>{modal === "Sign up" ? "Create account" : modal}</h2>
              )}
              {modal === "Your cart" && (
                <button
                  className="icon invite"
                  aria-label="Invite friends"
                  onClick={() => open("Group order")}
                >
                  <Users size={18} />
                </button>
              )}
              <button
                className="icon close"
                aria-label="Close"
                onClick={() => open("")}
              >
                <X size={19} />
              </button>
            </div>
            {modal === "Pay with QR / UPI" && qrTarget && (
              <>
                <QrPayment
                  order={qrTarget}
                  stripePaid={me.stripe.paid.includes(qrTarget.order_id)}
                  busy={paying}
                  onConfirm={() => pay(qrTarget.order_id, true)}
                  back={() => open("My orders")}
                />
                {paymentError?.id === qrTarget.order_id && (
                  <p className="payment-error" role="alert">
                    {paymentError.message}
                  </p>
                )}
              </>
            )}
            {modal === "Menu" && nav}
            {modal === "Your cart" && cart}
            {modal === "Preferences" && (
              <Settings
                profile={p}
                centres={me.city_centres}
                sound={sound}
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
                  <div className="empty-results">
                    <ReceiptText size={30} />
                    <h3>No orders yet</h3>
                    <p>Your orders will appear here after you confirm them.</p>
                  </div>
                  <button className="primary full" onClick={() => picks(false)}>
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
                      aria-label="Group invitation link"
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
            {["Log in", "Sign up"].includes(modal) && (
              <AccountForm
                key={modal}
                signup={modal === "Sign up"}
                me={me}
                open={open}
                resetSession={resetSession}
              />
            )}
            {modal === "Account" && (
              <>
                <div className="account-details">
                  <strong>{p.name}</strong>
                  <small>{me.email}</small>
                  <p>
                    <MapPin size={15} /> {p.address}, {p.city}
                  </p>
                  <button
                    className="browse"
                    onClick={() => open("Preferences")}
                  >
                    Edit delivery details <ChevronRight size={15} />
                  </button>
                </div>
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
          {error === "Added to your cart" &&
            modal !== "Your cart" &&
            count > 0 && (
              <button
                onClick={() => {
                  notify("");
                  open("Your cart");
                }}
              >
                View cart · ₹{c.total}
                <ChevronRight size={16} />
              </button>
            )}
        </div>
      )}
    </>
  );
}
// Reset private UI and stream state even if storage is limited to this tab.
function SessionRoot() {
  const [generation, change] = useState(0);
  return <App key={generation} resetSession={() => change((n) => n + 1)} />;
}
createRoot(document.querySelector("#root")).render(<SessionRoot />);

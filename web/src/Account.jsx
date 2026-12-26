import React, { useEffect, useRef, useState } from "react";
import {
  Eye,
  EyeOff,
  LoaderCircle,
  LocateFixed,
  MapPin,
  Check,
  ArrowRight,
  UserRound,
} from "lucide-react";
import { api } from "./api";
import { storage } from "./storage";
import "./account.css";

export function distanceLabel(item) {
  if (item.distance_km == null) return "";
  const km = item.distance_km;
  return (km < 0.1 ? "<0.1" : km.toFixed(1)) + " km";
}

// Only compare against the six public city centres on the device. No external geocoder.
function nearbyCity(centres, lat, lng) {
  const radians = Math.PI / 180;
  return Object.entries(centres)
    .map(([city, [x, y]]) => {
      const km =
        111.2 * Math.hypot(lat - x, (lng - y) * Math.cos(lat * radians));
      return { city, km };
    })
    .sort((a, b) => a.km - b.km)[0];
}

export function DeliveryFields({
  profile: p,
  setProfile: set,
  centres,
  locating,
  setLocating,
}) {
  const [notice, setNotice] = useState("");
  const [accuracy, setAccuracy] = useState(null);
  const request = useRef(0);
  const gpsButton = useRef(null);
  useEffect(
    () => () => {
      request.current++;
    },
    [],
  );
  const pinned = p.lat != null && p.lng != null && p.lat !== "" && p.lng !== "";
  const clear = (changes = {}) => {
    request.current++;
    setLocating(false);
    setNotice("");
    setAccuracy(null);
    set((prev) => ({ ...prev, lat: null, lng: null, ...changes }));
  };
  function locate() {
    if (locating) return;
    if (!window.isSecureContext)
      return setNotice("Location requires HTTPS. Enter your address instead.");
    if (!navigator.geolocation)
      return setNotice("Location is unavailable. Enter your address instead.");
    const id = ++request.current;
    setNotice("");
    setLocating(true);
    const fail = (error) => {
      if (id !== request.current) return;
      setLocating(false);
      setNotice(
        error.code === 1
          ? "Location permission denied. Enter your address or allow location in your browser."
          : "Couldn’t get a location. Try again or enter your address.",
      );
    };
    try {
      navigator.geolocation.getCurrentPosition(
        ({ coords }) => {
          if (id !== request.current) return;
          setLocating(false);
          const lat = Number(coords.latitude.toFixed(5)),
            lng = Number(coords.longitude.toFixed(5));
          const nearby = nearbyCity(centres, lat, lng);
          if (!nearby || nearby.km > 60) {
            setNotice(
              "This location looks far from our six cities. Choose a delivery city and enter an address instead.",
            );
            return;
          }
          setAccuracy(Math.round(coords.accuracy));
          set((prev) => ({
            ...prev,
            lat,
            lng,
            city: nearby.city,
            address:
              prev.city !== nearby.city || prev.address === "City centre"
                ? ""
                : prev.address,
          }));
          if (nearby.city !== p.city)
            setNotice(
              "City updated to " +
                nearby.city +
                ". Check your address before saving.",
            );
        },
        fail,
        { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 },
      );
    } catch {
      fail({});
    }
  }
  return (
    <section className="delivery-fields" aria-label="Delivery location">
      <div className="delivery-heading">
        <MapPin size={17} /> Delivery location
      </div>
      <div className="pin-row">
        <label>
          City
          <select
            autoComplete="address-level2"
            required
            value={p.city}
            onChange={(e) => clear({ city: e.target.value, address: "" })}
          >
            {Object.keys(centres).map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <button
          type="button"
          className={"gps-button" + (pinned ? " pinned" : "")}
          ref={gpsButton}
          onClick={locate}
          aria-disabled={locating}
        >
          {locating ? (
            <LoaderCircle className="spin" size={17} />
          ) : (
            <LocateFixed size={17} />
          )}
          {locating ? "Locating…" : pinned ? "Update GPS" : "Use my location"}
        </button>
      </div>
      <div role="status" className="pin-status">
        {pinned ? (
          <div className="pin-saved">
            <Check size={15} />
            <span>
              Pin selected{accuracy != null ? " · ±" + accuracy + " m" : ""}
            </span>
            <button
              type="button"
              onClick={() => {
                clear();
                gpsButton.current?.focus({ preventScroll: true });
              }}
            >
              Remove pin
            </button>
          </div>
        ) : (
          <small>
            GPS is optional. Without a pin, distances use the city centre.
          </small>
        )}
        {notice && <small className="pin-notice">{notice}</small>}
      </div>
      <label>
        Delivery address
        <input
          required
          maxLength={250}
          pattern=".*\S.*"
          autoComplete="street-address"
          placeholder="Flat, street and locality"
          value={p.address}
          onChange={(e) => set({ ...p, address: e.target.value })}
        />
      </label>
      <details className="coords">
        <summary>
          {pinned ? "Check coordinates" : "Enter coordinates manually"}
        </summary>
        <div className="two">
          {["lat", "lng"].map((key, i) => {
            const bound = i ? 180 : 90;
            return (
              <label key={key}>
                {i ? "Longitude" : "Latitude"}
                <input
                  type="number"
                  step="any"
                  min={-bound}
                  max={bound}
                  required={p[i ? "lat" : "lng"] != null}
                  value={p[key] ?? ""}
                  onChange={(e) => {
                    request.current++;
                    setLocating(false);
                    setAccuracy(null);
                    setNotice("");
                    set({
                      ...p,
                      [key]: e.target.value === "" ? null : e.target.value,
                    });
                  }}
                />
              </label>
            );
          })}
        </div>
      </details>
    </section>
  );
}

export function AccountForm({ me, signup, open, resetSession }) {
  const [p, set] = useState(() => ({
    ...me.profile,
    name: me.profile.name === "Guest" ? "" : me.profile.name,
    address: me.profile.address === "City centre" ? "" : me.profile.address,
  }));
  const [locating, setLocating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [visible, reveal] = useState(false);
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    if (saving || locating) return;
    const data = new FormData(event.currentTarget);
    const credentials = {
      email: data.get("email").trim(),
      password: data.get("password"),
    };
    if (signup)
      credentials.profile = {
        ...p,
        name: p.name.trim(),
        address: p.address.trim(),
      };
    setSaving(true);
    setError("");
    try {
      const result = await api(signup ? "signup" : "login", credentials);
      if (!result.token) throw Error("Could not sign in. Please try again.");
      storage.setItem("twiggy", result.token);
      resetSession();
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }
  return (
    <form className="account-form" onSubmit={submit}>
      <p className="form-note">
        {signup
          ? "Save your delivery details and food preferences."
          : "Welcome back. Sign in to see your saved details and orders."}
      </p>
      {signup && (
        <label>
          Full name
          <input
            value={p.name}
            onChange={(e) => set({ ...p, name: e.target.value })}
            autoComplete="name"
            placeholder="Your full name"
            maxLength={60}
            pattern=".*\S.*"
            required
          />
        </label>
      )}
      <label>
        Email address
        <input
          name="email"
          type="email"
          maxLength={254}
          placeholder="you@example.com"
          autoComplete="email"
          required
        />
      </label>
      <div className="password-field">
        <label htmlFor="account-password">Password</label>
        <input
          id="account-password"
          name="password"
          required
          type={visible ? "text" : "password"}
          autoComplete={signup ? "new-password" : "current-password"}
          minLength={8}
          maxLength={128}
          placeholder={signup ? "At least 8 characters" : "Your password"}
        />
        <button
          type="button"
          aria-label={visible ? "Hide password" : "Show password"}
          onClick={() => reveal(!visible)}
        >
          {visible ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </div>
      {signup && (
        <DeliveryFields
          profile={p}
          setProfile={set}
          centres={me.city_centres}
          locating={locating}
          setLocating={setLocating}
        />
      )}
      {me.cart.items.length > 0 && (
        <small>Your guest cart stays in this guest session.</small>
      )}
      {error && <p role="alert">{error}</p>}
      <button className="primary full" disabled={saving || locating}>
        {saving ? "Please wait…" : signup ? "Create account" : "Log in"}
        <ArrowRight size={17} />
      </button>
      <div className="form-switch">
        {signup ? "Already have an account?" : "New to Twiggy?"}
        <button
          type="button"
          disabled={saving}
          onClick={() => open(signup ? "Log in" : "Sign up")}
        >
          {signup ? "Log in" : "Create account"}
        </button>
      </div>
    </form>
  );
}

export function GuestActions({ open }) {
  return (
    <div className="guest-actions">
      <button className="primary" onClick={() => open("Sign up")}>
        <UserRound size={17} />
        Create account
      </button>
      <button className="login-link" onClick={() => open("Log in")}>
        Log in
      </button>
    </div>
  );
}

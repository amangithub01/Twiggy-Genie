import React from "react";
import { QRCodeSVG } from "qrcode.react";
import { Check, LoaderCircle, ShieldCheck } from "lucide-react";
import "./payments.css";

// The .invalid address intentionally cannot be used as a real UPI destination.
export function QrPayment({ order, stripePaid, busy, onConfirm, back }) {
  const reference = order.order_id.slice(0, 8);
  const unavailable =
    order.status === "CANCELLED" || order.qr_demo_paid || stripePaid;
  const fields = new URLSearchParams({
    pa: "twiggygenie@demo.invalid",
    pn: "TwiggyGenie",
    am: String(order.total),
    cu: "INR",
    tn: "Order-" + reference,
    tr: order.order_id,
  });
  return (
    <section className="qr-payment">
      <span className="demo-label">
        <ShieldCheck size={15} /> Demo only
      </span>
      <h3>₹{order.total}</h3>
      <p>Twiggy Genie · Order #{reference}</p>
      {unavailable ? (
        <p role="status">
          {order.status === "CANCELLED"
            ? "Order cancelled."
            : "This order is already paid."}
        </p>
      ) : (
        <>
          <div className="qr-frame">
            <QRCodeSVG
              value={"upi://pay?" + fields}
              size={204}
              marginSize={4}
              level="M"
              role="img"
              aria-label={
                "Demo UPI QR for order " + reference + ", ₹" + order.total
              }
              fgColor="#182319"
            />
          </div>
          <p className="qr-note">
            Scan to inspect the test details. No money is transferred. Use the
            button below to simulate payment.
          </p>
          <button className="primary full" disabled={busy} onClick={onConfirm}>
            {busy ? (
              <LoaderCircle className="spin" size={18} />
            ) : (
              <Check size={18} />
            )}
            {busy ? "Confirming…" : "Confirm test payment"}
          </button>
        </>
      )}
      <button className="browse" onClick={back} disabled={busy}>
        Back to orders
      </button>
    </section>
  );
}

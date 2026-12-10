import { useState } from "react";
import { confirmAlert, subscribeAlert, unsubscribeAlert } from "./api";

type Status = { kind: "idle" | "busy" | "done" | "error"; message?: string };

export function AlertSignup({ region, regionName }: { region: string; regionName: string }) {
  const [email, setEmail] = useState("");
  const [threshold, setThreshold] = useState(10);
  const [status, setStatus] = useState<Status>({ kind: "idle" });

  return (
    <form
      className="alert-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (!email.includes("@")) {
          setStatus({ kind: "error", message: "Enter your email address." });
          return;
        }
        setStatus({ kind: "busy" });
        subscribeAlert(email.trim(), region, threshold)
          .then((result) => setStatus({ kind: "done", message: result.detail }))
          .catch((error: unknown) =>
            setStatus({ kind: "error", message: error instanceof Error ? error.message : "Something went wrong." }),
          );
      }}
    >
      <p className="alert-lead">
        Get one email a day when Agile prices in {regionName} drop to your price or lower.
      </p>
      <div className="alert-fields">
        <label>
          Email
          <input
            type="email"
            autoComplete="email"
            placeholder="name@example.com"
            value={email}
            onChange={(event) => {
              setEmail(event.target.value);
              if (status.kind === "error") setStatus({ kind: "idle" });
            }}
            required
          />
        </label>
        <label>
          Alert me at or below, p/kWh
          <input
            type="number"
            min={-20}
            max={100}
            step={0.5}
            value={threshold}
            onChange={(event) => setThreshold(Number(event.target.value))}
          />
        </label>
        <button type="submit" className="preset on" disabled={status.kind === "busy"}>
          {status.kind === "busy" ? "Sending…" : "Email me"}
        </button>
      </div>
      {status.message ? (
        <p className={status.kind === "error" ? "alert-msg error" : "alert-msg"} role="status">
          {status.message}
        </p>
      ) : null}
      <p className="note">
        We'll email you once to confirm. We store only your email, region and price, never share them, and delete them
        when you unsubscribe. Unconfirmed sign-ups are deleted after 48 hours.
      </p>
    </form>
  );
}

// Email links land here with ?confirm=... or ?unsubscribe=...&sig=...
// Acting needs a click, so email scanners that pre-open links change nothing.
export function AlertLanding() {
  const params = new URLSearchParams(window.location.search);
  const token = params.get("confirm");
  const unsubscribeId = params.get("unsubscribe");
  const sig = params.get("sig");
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const [open, setOpen] = useState(Boolean(token || (unsubscribeId && sig)));
  if (!open) return null;

  const clearLink = () => window.history.replaceState(null, "", window.location.pathname);
  const run = (action: Promise<{ detail: string }>) => {
    setStatus({ kind: "busy" });
    action
      .then((result) => {
        setStatus({ kind: "done", message: result.detail });
        clearLink();
      })
      .catch((error: unknown) =>
        setStatus({ kind: "error", message: error instanceof Error ? error.message : "Something went wrong." }),
      );
  };

  return (
    <section className="card alert-landing" role="dialog" aria-label="Price alert">
      {status.kind === "done" || status.kind === "error" ? (
        <>
          <p className={status.kind === "error" ? "alert-msg error" : "alert-msg"}>{status.message}</p>
          <button
            type="button"
            className="preset"
            onClick={() => {
              clearLink();
              setOpen(false);
            }}
          >
            Close
          </button>
        </>
      ) : token ? (
        <>
          <p>Confirm that you want price alert emails?</p>
          <button type="button" className="preset on" disabled={status.kind === "busy"} onClick={() => run(confirmAlert(token))}>
            Confirm my alert
          </button>
        </>
      ) : (
        <>
          <p>Stop price alert emails and delete your email address?</p>
          <button
            type="button"
            className="preset on"
            disabled={status.kind === "busy"}
            onClick={() => run(unsubscribeAlert(unsubscribeId ?? "", sig ?? ""))}
          >
            Unsubscribe
          </button>
        </>
      )}
    </section>
  );
}

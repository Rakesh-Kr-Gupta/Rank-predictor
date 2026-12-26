import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/core";

const KEY = "piq.consent.v1";
export type ConsentState = { analytics: boolean; decided: boolean };

export function readConsent(): ConsentState {
  try { const v = localStorage.getItem(KEY); return v ? JSON.parse(v) : { analytics: false, decided: false }; } catch { return { analytics: false, decided: false }; }
}

/** Essential storage only by default; analytics events are sent only after explicit opt-in. */
export function CookieConsent() {
  const [show, setShow] = useState(false);
  useEffect(() => { setShow(!readConsent().decided); }, []);
  if (!show) return null;
  const save = (analytics: boolean) => {
    try { localStorage.setItem(KEY, JSON.stringify({ analytics, decided: true })); } catch { /* ignore */ }
    setShow(false);
  };
  return (
    <div role="dialog" aria-label="Privacy preferences" className="fixed inset-x-3 bottom-3 z-40 mx-auto max-w-2xl rounded-2xl border border-ink-200 bg-white p-4 shadow-lift sm:flex sm:items-center sm:gap-4 print:hidden">
      <p className="text-sm text-ink-700">We use essential storage to keep you signed in. With your permission we also record anonymous usage to improve the product. See our <Link to="/privacy" className="link">Privacy policy</Link>.</p>
      <div className="mt-3 flex shrink-0 gap-2 sm:mt-0">
        <Button size="sm" variant="secondary" onClick={() => save(false)}>Essential only</Button>
        <Button size="sm" onClick={() => save(true)}>Allow analytics</Button>
      </div>
    </div>
  );
}

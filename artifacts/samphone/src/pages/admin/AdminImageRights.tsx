import { useCallback, useEffect, useState } from "react";
import { Link } from "wouter";
import { Button } from "@/components/ui/button";
import AdminShell from "@/components/admin/AdminShell";
import { useAuth } from "@/contexts/AuthContext";
import { adminBearerToken, SAMPHONE_API_BASE } from "@/config/samphone";

function bearerHeaders(token: string, json = false): Record<string, string> {
  const h: Record<string, string> = { Authorization: `Bearer ${token}`, Accept: "application/json" };
  if (json) h["Content-Type"] = "application/json";
  return h;
}

type RightsStatus = {
  sources?: { id: string; label: string; url: string; confirmed?: boolean; last_ack?: Record<string, unknown> }[];
  acks?: Record<string, unknown>[];
};

export default function AdminImageRights() {
  const { user } = useAuth();
  const token = adminBearerToken(user?.token);
  const [status, setStatus] = useState<RightsStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!token) return;
    setErr(null);
    try {
      const res = await fetch(`${SAMPHONE_API_BASE}/admin/image-rights/status`, {
        headers: bearerHeaders(token),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(String((data as { detail?: string }).detail || res.statusText));
      setStatus(data as RightsStatus);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not load rights status.");
    }
  }, [token]);

  useEffect(() => {
    void load();
  }, [load]);

  const ack = async () => {
    if (!token) return;
    setBusy(true);
    setErr(null);
    try {
      const res = await fetch(`${SAMPHONE_API_BASE}/admin/image-rights/acknowledge`, {
        method: "POST",
        headers: bearerHeaders(token, true),
        body: JSON.stringify({
          source: "https://partob.com/",
          confirmed: true,
          note: "Commercial permission to use Partob catalogue images on Samphone.",
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(String((data as { detail?: string }).detail || res.statusText));
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not save acknowledgement.");
    } finally {
      setBusy(false);
    }
  };

  const partob = status?.sources?.find((s) => s.id === "partob");

  return (
    <AdminShell title="Image rights">
      <div className="mx-auto max-w-3xl space-y-6 p-4 md:p-6">
        <div className="rounded-2xl border border-black/[0.06] bg-white p-5 shadow-sm">
          <h2 className="font-display text-xl font-bold text-navy">Image source permission</h2>
          <p className="mt-1 text-sm text-neutral-600">
            Record that Samphone may use images from authorized suppliers before auto-applying them in{" "}
            <Link className="underline" href="/admin/image-finder">
              Image finder
            </Link>
            .
          </p>

          <div className="mt-4 rounded-lg border border-black/[0.06] bg-[#F7F8FC] p-4">
            <p className="font-semibold text-navy">{partob?.label || "Partob.com"}</p>
            <a className="text-sm text-brand underline" href={partob?.url || "https://partob.com/"} target="_blank" rel="noreferrer">
              {partob?.url || "https://partob.com/"}
            </a>
            <p className="mt-2 text-sm">
              Status:{" "}
              <span className={partob?.confirmed ? "font-semibold text-emerald-700" : "font-semibold text-amber-700"}>
                {partob?.confirmed ? "Permission recorded" : "Not recorded yet"}
              </span>
            </p>
            {partob?.last_ack ? (
              <p className="mt-1 text-xs text-neutral-500">Last ack: {String(partob.last_ack.at || "")}</p>
            ) : null}
          </div>

          <Button className="mt-4 bg-brand text-white hover:bg-brand-dark" disabled={busy} onClick={() => void ack()}>
            Confirm Partob commercial permission
          </Button>
          {err ? <p className="mt-3 text-sm text-red-600">{err}</p> : null}
        </div>
      </div>
    </AdminShell>
  );
}

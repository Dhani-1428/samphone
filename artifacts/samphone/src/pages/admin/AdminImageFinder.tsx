import { useCallback, useEffect, useState } from "react";
import { Link } from "wouter";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import AdminShell from "@/components/admin/AdminShell";
import { useAuth } from "@/contexts/AuthContext";
import { adminBearerToken, SAMPHONE_API_BASE } from "@/config/samphone";
import {
  fetchImageFinderMissing,
  fetchImageFinderStatus,
  runImageFinderAutoFind,
} from "@/lib/samphone-cloud";

function bearerHeaders(token: string): Record<string, string> {
  return { Authorization: `Bearer ${token}`, Accept: "application/json" };
}

type MissingRow = {
  id?: string;
  title?: string;
  sku?: string;
  image?: string;
};

type MatchResult = {
  item?: { id?: number; title?: string; sku?: string; product_id?: string; status?: string };
  top?: { title?: string; image_url?: string; score?: number; product_url?: string } | null;
  applied?: { image_url?: string };
  apply_error?: string;
};

export default function AdminImageFinder() {
  const { user } = useAuth();
  const token = adminBearerToken(user?.token);
  const [status, setStatus] = useState<Record<string, unknown> | null>(null);
  const [missing, setMissing] = useState<MissingRow[]>([]);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [permission, setPermission] = useState(false);
  const [results, setResults] = useState<MatchResult[]>([]);
  const [lastJob, setLastJob] = useState<Record<string, unknown> | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    setErr(null);
    try {
      const [st, miss] = await Promise.all([
        fetchImageFinderStatus(token),
        fetchImageFinderMissing({ q, limit: 40, token }),
      ]);
      setStatus(st);
      setMissing((miss.items || []) as MissingRow[]);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not load image finder.");
    }
  }, [token, q]);

  useEffect(() => {
    void load();
  }, [load]);

  const refreshIndex = async () => {
    if (!token) return;
    setBusy(true);
    setErr(null);
    try {
      const res = await fetch(`${SAMPHONE_API_BASE}/admin/image-finder/refresh-index`, {
        method: "POST",
        headers: bearerHeaders(token),
      });
      const data = (await res.json().catch(() => ({}))) as Record<string, unknown>;
      if (!res.ok) throw new Error(String(data.detail || res.statusText));
      setLastJob(data);
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Index refresh failed.");
    } finally {
      setBusy(false);
    }
  };

  const runScan = async (mode: "scan_only" | "auto_apply") => {
    if (!token) return;
    if (mode === "auto_apply" && !permission) {
      setErr("Tick the Partob commercial-permission box before auto-apply.");
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      const data = await runImageFinderAutoFind(
        {
          mode,
          batch_size: 15,
          max_products: 15,
          include_web: true,
          confirm_auto_apply: mode === "auto_apply",
          admin_confirmed_permission: permission,
        },
        token,
      );
      setLastJob(data);
      setResults(((data.results as MatchResult[]) || []).slice(0, 30));
      await load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Auto-find failed.");
    } finally {
      setBusy(false);
    }
  };

  const index = (status?.index as Record<string, unknown> | undefined) || {};

  return (
    <AdminShell title="Image finder">
      <div className="mx-auto max-w-5xl space-y-6 p-4 md:p-6">
        <div className="rounded-2xl border border-black/[0.06] bg-white p-5 shadow-sm">
          <h2 className="font-display text-xl font-bold text-navy">Partob image fill</h2>
          <p className="mt-1 text-sm text-neutral-600">
            Products without photos are matched against{" "}
            <a className="underline" href="https://partob.com/" target="_blank" rel="noreferrer">
              partob.com
            </a>{" "}
            (authorized). Scan first, then auto-apply only with permission confirmed.
          </p>
          <p className="mt-2 text-xs text-neutral-500">
            Also see <Link href="/admin/image-rights">Image rights</Link>.
          </p>

          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <div className="rounded-lg bg-[#F7F8FC] p-3 text-sm">
              <p className="text-xs font-bold uppercase tracking-wide text-brand">Index</p>
              <p className="mt-1 font-semibold text-navy">
                {index.ready ? `${index.product_count ?? "—"} Partob SKUs` : "Not built"}
              </p>
              <p className="text-xs text-neutral-500">{String(index.built_at || "—")}</p>
            </div>
            <div className="rounded-lg bg-[#F7F8FC] p-3 text-sm">
              <p className="text-xs font-bold uppercase tracking-wide text-brand">Missing (sample)</p>
              <p className="mt-1 font-semibold text-navy">{missing.length}</p>
            </div>
            <div className="rounded-lg bg-[#F7F8FC] p-3 text-sm">
              <p className="text-xs font-bold uppercase tracking-wide text-brand">Last job</p>
              <p className="mt-1 font-semibold text-navy">
                {lastJob ? `matched ${String(lastJob.matched ?? "—")} / applied ${String(lastJob.applied ?? "—")}` : "—"}
              </p>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap items-end gap-3">
            <div className="min-w-[12rem] flex-1">
              <Label>Search missing</Label>
              <Input className="mt-1" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Title / SKU…" />
            </div>
            <Button type="button" variant="outline" disabled={busy} onClick={() => void load()}>
              Reload
            </Button>
            <Button type="button" variant="outline" disabled={busy} onClick={() => void refreshIndex()}>
              Refresh Partob index
            </Button>
            <Button type="button" className="bg-brand text-white hover:bg-brand-dark" disabled={busy} onClick={() => void runScan("scan_only")}>
              Scan matches
            </Button>
          </div>

          <label className="mt-4 flex items-start gap-2 text-sm text-neutral-700">
            <input
              type="checkbox"
              className="mt-1"
              checked={permission}
              onChange={(e) => setPermission(e.target.checked)}
            />
            <span>
              I confirm Samphone has commercial permission to use Partob product images for catalogue photos.
            </span>
          </label>

          <div className="mt-3">
            <Button
              type="button"
              className="bg-sam text-white hover:bg-sam-dark"
              disabled={busy || !permission}
              onClick={() => void runScan("auto_apply")}
            >
              Auto-apply top matches (batch)
            </Button>
          </div>

          {err ? <p className="mt-3 text-sm text-red-600">{err}</p> : null}
          {busy ? <p className="mt-3 text-sm text-neutral-500">Working…</p> : null}
        </div>

        {results.length ? (
          <div className="rounded-2xl border border-black/[0.06] bg-white p-5 shadow-sm">
            <h3 className="font-semibold text-navy">Scan results</h3>
            <ul className="mt-3 divide-y divide-black/[0.06]">
              {results.map((r, i) => (
                <li key={i} className="flex flex-wrap items-start gap-3 py-3 text-sm">
                  {r.top?.image_url ? (
                    <img src={r.top.image_url} alt="" className="h-14 w-14 rounded-lg object-cover ring-1 ring-black/[0.06]" />
                  ) : (
                    <div className="flex h-14 w-14 items-center justify-center rounded-lg bg-neutral-100 text-[10px] text-neutral-400">
                      none
                    </div>
                  )}
                  <div className="min-w-0 flex-1">
                    <p className="font-medium text-navy">{r.item?.title || "—"}</p>
                    <p className="text-xs text-neutral-500">
                      {r.top
                        ? `Match: ${r.top.title} · score ${r.top.score ?? "—"} · ${r.item?.status || ""}`
                        : "No confident Partob match"}
                    </p>
                    {r.apply_error ? <p className="text-xs text-red-600">{r.apply_error}</p> : null}
                    {r.applied?.image_url ? (
                      <p className="text-xs text-emerald-700">Applied → {r.applied.image_url}</p>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        <div className="rounded-2xl border border-black/[0.06] bg-white p-5 shadow-sm">
          <h3 className="font-semibold text-navy">Products missing images</h3>
          <ul className="mt-3 divide-y divide-black/[0.06]">
            {missing.map((m) => (
              <li key={String(m.id)} className="py-2 text-sm">
                <p className="font-medium text-navy">{m.title || m.id}</p>
                <p className="text-xs text-neutral-500">{m.sku || "no sku"}</p>
              </li>
            ))}
            {!missing.length ? <li className="py-2 text-sm text-neutral-500">No missing images in this sample (or catalog unavailable).</li> : null}
          </ul>
        </div>
      </div>
    </AdminShell>
  );
}

import { useCallback, useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import AdminShell from "@/components/admin/AdminShell";
import { useAuth } from "@/contexts/AuthContext";
import { adminBearerToken, SAMPHONE_API_BASE } from "@/config/samphone";
import { fetchImageFinderMissing, runImageFinderAutoFind } from "@/lib/samphone-cloud";

function bearerHeaders(token: string): Record<string, string> {
  return { Authorization: `Bearer ${token}`, Accept: "application/json" };
}

type Row = {
  productId: string;
  title: string;
  sku: string;
  partobImage?: string;
  partobTitle?: string;
  partobUrl?: string;
  score?: number;
  appliedUrl?: string;
  error?: string;
};

export default function AdminImageFinder() {
  const { user } = useAuth();
  const token = adminBearerToken(user?.token);
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<Row[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [permission, setPermission] = useState(false);
  const [indexCount, setIndexCount] = useState<number | null>(null);

  const loadMissing = useCallback(async () => {
    if (!token) return;
    setErr(null);
    try {
      const miss = await fetchImageFinderMissing({ q, limit: 60, token });
      setRows(
        (miss.items || []).map((m) => ({
          productId: String(m.id || ""),
          title: String(m.title || m.id || ""),
          sku: String(m.sku || ""),
        })),
      );
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not load products missing images.");
    }
  }, [token, q]);

  useEffect(() => {
    void loadMissing();
  }, [loadMissing]);

  const refreshPartob = async () => {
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
      setIndexCount(typeof data.product_count === "number" ? data.product_count : null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Partob index refresh failed.");
    } finally {
      setBusy(false);
    }
  };

  const findPartob = async (mode: "scan_only" | "auto_apply") => {
    if (!token) return;
    if (mode === "auto_apply" && !permission) {
      setErr("Confirm Partob permission before applying images.");
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      const data = await runImageFinderAutoFind(
        {
          mode,
          batch_size: 40,
          max_products: 40,
          include_web: true,
          confirm_auto_apply: mode === "auto_apply",
          admin_confirmed_permission: permission,
          q: q || undefined,
        },
        token,
      );
      const results = (data.results as Array<Record<string, unknown>>) || [];
      setRows(
        results.map((r) => {
          const item = (r.item as Record<string, unknown>) || {};
          const top = (r.top as Record<string, unknown> | null) || null;
          const applied = (r.applied as Record<string, unknown> | undefined) || undefined;
          return {
            productId: String(item.product_id || item.id || ""),
            title: String(item.title || ""),
            sku: String(item.sku || ""),
            partobImage: top ? String(top.image_url || "") : undefined,
            partobTitle: top ? String(top.title || "") : undefined,
            partobUrl: top ? String(top.product_url || "") : undefined,
            score: top && typeof top.score === "number" ? top.score : undefined,
            appliedUrl: applied ? String(applied.image_url || "") : undefined,
            error: r.apply_error ? String(r.apply_error) : undefined,
          };
        }),
      );
      if (mode === "auto_apply") await loadMissing();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Partob match failed.");
    } finally {
      setBusy(false);
    }
  };

  const withPartob = rows.filter((r) => r.partobImage);
  const withoutPartob = rows.filter((r) => !r.partobImage);

  return (
    <AdminShell title="Image finder">
      <div className="mx-auto max-w-4xl space-y-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="font-display text-2xl font-bold text-navy">Partob images</h1>
            <p className="mt-1 text-sm text-neutral-600">
              Only products on our site that have no photo — matched from{" "}
              <a className="underline" href="https://partob.com/" target="_blank" rel="noreferrer">
                partob.com
              </a>
              .
            </p>
            {indexCount != null ? (
              <p className="mt-1 text-xs text-neutral-500">{indexCount} Partob products indexed</p>
            ) : null}
          </div>
          <div className="flex flex-wrap gap-2">
            <Input
              className="h-9 w-48"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search title / SKU"
              onKeyDown={(e) => {
                if (e.key === "Enter") void loadMissing();
              }}
            />
            <Button type="button" variant="outline" className="h-9" disabled={busy} onClick={() => void loadMissing()}>
              Reload
            </Button>
            <Button type="button" variant="outline" className="h-9" disabled={busy} onClick={() => void refreshPartob()}>
              Refresh Partob
            </Button>
            <Button
              type="button"
              className="h-9 bg-brand text-white hover:bg-brand-dark"
              disabled={busy}
              onClick={() => void findPartob("scan_only")}
            >
              Find Partob matches
            </Button>
          </div>
        </div>

        <label className="flex items-start gap-2 text-sm text-neutral-700">
          <input
            type="checkbox"
            className="mt-1"
            checked={permission}
            onChange={(e) => setPermission(e.target.checked)}
          />
          <span>I confirm commercial permission to use Partob images on Samphone.</span>
        </label>

        <Button
          type="button"
          className="bg-sam text-white hover:bg-sam-dark"
          disabled={busy || !permission || withPartob.length === 0}
          onClick={() => void findPartob("auto_apply")}
        >
          Apply Partob images ({withPartob.length})
        </Button>

        {err ? <p className="text-sm text-red-600">{err}</p> : null}
        {busy ? <p className="text-sm text-neutral-500">Working…</p> : null}

        <div className="overflow-hidden rounded-2xl border border-black/[0.06] bg-white shadow-sm">
          <div className="border-b border-black/[0.06] px-4 py-3">
            <p className="text-sm font-semibold text-navy">
              Missing on our site
              {withPartob.length ? ` · ${withPartob.length} with Partob match` : ""}
            </p>
          </div>
          <ul className="divide-y divide-black/[0.06]">
            {rows.map((r) => (
              <li key={r.productId || r.title} className="flex flex-wrap items-center gap-4 px-4 py-3">
                <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-lg bg-neutral-100 text-[10px] text-neutral-400 ring-1 ring-black/[0.06]">
                  No image
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-navy">{r.title}</p>
                  <p className="text-xs text-neutral-500">{r.sku || "no SKU"}</p>
                  {r.appliedUrl ? <p className="text-xs text-emerald-700">Applied</p> : null}
                  {r.error ? <p className="text-xs text-red-600">{r.error}</p> : null}
                </div>
                {r.partobImage ? (
                  <a
                    href={r.partobUrl || r.partobImage}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-3 rounded-xl bg-[#F7F8FC] px-3 py-2 hover:bg-[#EEF1F8]"
                  >
                    <img
                      src={r.partobImage}
                      alt=""
                      className="h-16 w-16 rounded-lg object-cover ring-1 ring-black/[0.06]"
                    />
                    <div className="max-w-[12rem]">
                      <p className="text-xs font-semibold text-navy">partob.com</p>
                      <p className="truncate text-[11px] text-neutral-500">{r.partobTitle || "match"}</p>
                      {r.score != null ? (
                        <p className="text-[11px] text-neutral-400">{Math.round(r.score * 100)}%</p>
                      ) : null}
                    </div>
                  </a>
                ) : (
                  <p className="text-xs text-neutral-400">No Partob match yet — run Find Partob matches</p>
                )}
              </li>
            ))}
            {!rows.length ? (
              <li className="px-4 py-8 text-center text-sm text-neutral-500">
                No products missing images in this sample.
              </li>
            ) : null}
          </ul>
        </div>

        {withoutPartob.length > 0 && withPartob.length > 0 ? (
          <p className="text-xs text-neutral-500">
            {withoutPartob.length} still have no Partob match after the last scan.
          </p>
        ) : null}
      </div>
    </AdminShell>
  );
}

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
  status?: string;
  error?: string;
  skipReason?: string;
};

export default function AdminImageFinder() {
  const { user } = useAuth();
  const token = adminBearerToken(user?.token);
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<Row[]>([]);
  const [missingTotal, setMissingTotal] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadingList, setLoadingList] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [permission, setPermission] = useState(false);
  const [summary, setSummary] = useState<string | null>(null);
  const [indexCount, setIndexCount] = useState<number | null>(null);

  const loadMissing = useCallback(async () => {
    if (!token) return;
    setErr(null);
    setLoadingList(true);
    try {
      const pageSize = 200;
      const all: Row[] = [];
      let offset = 0;
      let reportedTotal: number | null = null;
      for (let page = 0; page < 500; page += 1) {
        const miss = await fetchImageFinderMissing({ q, limit: pageSize, offset, token });
        const batch = miss.items || [];
        for (const m of batch) {
          all.push({
            productId: String(m.id || ""),
            title: String(m.title || m.id || ""),
            sku: String(m.sku || ""),
          });
        }
        if (typeof miss.total === "number") reportedTotal = miss.total;
        setRows([...all]);
        setMissingTotal(reportedTotal ?? all.length);
        const more = Boolean(miss.has_more) || (reportedTotal != null && all.length < reportedTotal);
        if (!batch.length || !more) break;
        offset += batch.length;
      }
      setMissingTotal(reportedTotal ?? all.length);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not load products missing images.");
    } finally {
      setLoadingList(false);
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
      setSummary(`Partob index ready · ${data.product_count ?? "—"} products`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Partob index refresh failed.");
    } finally {
      setBusy(false);
    }
  };

  const mapResults = (results: Array<Record<string, unknown>>): Row[] =>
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
        status: String(item.status || ""),
        error: r.apply_error ? String(r.apply_error) : undefined,
        skipReason: r.skip_reason ? String(r.skip_reason) : undefined,
      };
    });

  /** Match by title/description and immediately publish Partob images onto missing products. */
  const autoFillFromPartob = async () => {
    if (!token) return;
    if (!permission) {
      setErr("Confirm Partob commercial permission before auto-fill.");
      return;
    }
    setBusy(true);
    setErr(null);
    setSummary(null);
    try {
      const data = await runImageFinderAutoFind(
        {
          mode: "auto_apply",
          batch_size: 50,
          max_products: 50,
          include_web: true,
          confirm_auto_apply: true,
          admin_confirmed_permission: true,
          refresh_index: true,
          q: q || undefined,
          min_auto_score: 0.5,
        },
        token,
      );
      const results = (data.results as Array<Record<string, unknown>>) || [];
      setRows(mapResults(results));
      setSummary(
        `Scanned ${data.scanned ?? results.length} · matched ${data.matched ?? 0} · applied ${data.applied ?? 0} from partob.com`,
      );
      await loadMissing();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Auto-fill failed.");
    } finally {
      setBusy(false);
    }
  };

  const previewMatches = async () => {
    if (!token) return;
    setBusy(true);
    setErr(null);
    try {
      const data = await runImageFinderAutoFind(
        {
          mode: "scan_only",
          batch_size: 50,
          max_products: 50,
          include_web: true,
          q: q || undefined,
        },
        token,
      );
      const results = (data.results as Array<Record<string, unknown>>) || [];
      setRows(mapResults(results));
      setSummary(`Preview · scanned ${data.scanned ?? results.length} · matched ${data.matched ?? 0}`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Preview failed.");
    } finally {
      setBusy(false);
    }
  };

  const applied = rows.filter((r) => r.appliedUrl).length;
  const matched = rows.filter((r) => r.partobImage).length;

  return (
    <AdminShell title="Image finder">
      <div className="mx-auto max-w-4xl space-y-5">
        <div>
          <h1 className="font-display text-2xl font-bold text-navy">Partob auto images</h1>
          <p className="mt-1 text-sm text-neutral-600">
            Products on our site with no photo are matched to{" "}
            <a className="underline" href="https://partob.com/" target="_blank" rel="noreferrer">
              partob.com
            </a>{" "}
            by <strong>title</strong> and <strong>description</strong>. When a confident match exists, the
            Partob image is downloaded and set on the product automatically.
          </p>
          {indexCount != null ? (
            <p className="mt-1 text-xs text-neutral-500">{indexCount} Partob products indexed</p>
          ) : null}
        </div>

        <div className="flex flex-wrap items-end gap-2">
          <Input
            className="h-10 w-56"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Filter title / SKU"
            onKeyDown={(e) => {
              if (e.key === "Enter") void loadMissing();
            }}
          />
          <Button type="button" variant="outline" className="h-10" disabled={busy || loadingList} onClick={() => void loadMissing()}>
            Reload missing
          </Button>
          <Button type="button" variant="outline" className="h-10" disabled={busy} onClick={() => void previewMatches()}>
            Preview matches
          </Button>
          <Button type="button" variant="outline" className="h-10" disabled={busy} onClick={() => void refreshPartob()}>
            Refresh Partob index
          </Button>
        </div>

        <label className="flex items-start gap-2 rounded-xl bg-[#F7F8FC] px-4 py-3 text-sm text-neutral-800">
          <input
            type="checkbox"
            className="mt-1"
            checked={permission}
            onChange={(e) => setPermission(e.target.checked)}
          />
          <span>
            I confirm Samphone has commercial permission to use Partob images. Auto-fill will set matching
            images on our catalogue products.
          </span>
        </label>

        <Button
          type="button"
          className="h-11 bg-sam px-6 text-white hover:bg-sam-dark"
          disabled={busy || !permission}
          onClick={() => void autoFillFromPartob()}
        >
          Automatically fill missing images from Partob
        </Button>

        {summary ? <p className="text-sm font-medium text-navy">{summary}</p> : null}
        {err ? <p className="text-sm text-red-600">{err}</p> : null}
        {busy || loadingList ? (
          <p className="text-sm text-neutral-500">
            {busy ? "Working — downloading and attaching Partob images…" : "Loading products missing images…"}
          </p>
        ) : null}

        <div className="overflow-hidden rounded-2xl border border-black/[0.06] bg-white shadow-sm">
          <div className="border-b border-black/[0.06] px-4 py-3">
            <p className="text-sm font-semibold text-navy">
              Missing on our site
              {missingTotal != null ? ` · ${missingTotal} without image` : ""}
              {matched ? ` · ${matched} Partob matches` : ""}
              {applied ? ` · ${applied} applied` : ""}
            </p>
          </div>
          <ul className="divide-y divide-black/[0.06]">
            {rows.map((r) => (
              <li key={r.productId || r.title} className="flex flex-wrap items-center gap-4 px-4 py-3">
                <div className="flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-neutral-100 text-[10px] text-neutral-400 ring-1 ring-black/[0.06]">
                  {r.appliedUrl ? (
                    <img src={r.appliedUrl} alt="" className="h-full w-full object-cover" />
                  ) : (
                    "No image"
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-navy">{r.title}</p>
                  <p className="text-xs text-neutral-500">{r.sku || "no SKU"}</p>
                  {r.appliedUrl ? <p className="text-xs font-semibold text-emerald-700">Applied from Partob</p> : null}
                  {r.skipReason ? <p className="text-xs text-amber-700">{r.skipReason}</p> : null}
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
                        <p className="text-[11px] text-neutral-400">{Math.round(r.score * 100)}% match</p>
                      ) : null}
                    </div>
                  </a>
                ) : (
                  <p className="text-xs text-neutral-400">No Partob match for this title/description</p>
                )}
              </li>
            ))}
            {!rows.length && !loadingList ? (
              <li className="px-4 py-8 text-center text-sm text-neutral-500">
                No products missing images.
              </li>
            ) : null}
          </ul>
        </div>
      </div>
    </AdminShell>
  );
}

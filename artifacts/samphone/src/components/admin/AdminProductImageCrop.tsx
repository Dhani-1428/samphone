import { useEffect, useRef, useState } from "react";
import { Crop } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type Props = {
  source: string;
  busy?: boolean;
  onCancel: () => void;
  onApply: (file: File) => void | Promise<void>;
};

const VIEW = 320;
const OUT = 900;

/**
 * Square crop for admin product images (no extra deps).
 * Drag to pan, slider to zoom, Apply exports a JPEG File.
 */
export default function AdminProductImageCrop({ source, busy = false, onCancel, onApply }: Props) {
  const imgRef = useRef<HTMLImageElement | null>(null);
  const [ready, setReady] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragStart = useRef<{ x: number; y: number; ox: number; oy: number } | null>(null);
  const [applying, setApplying] = useState(false);

  useEffect(() => {
    setReady(false);
    setZoom(1);
    setOffset({ x: 0, y: 0 });
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      imgRef.current = img;
      setReady(true);
    };
    img.onerror = () => {
      imgRef.current = null;
      setReady(false);
    };
    img.src = source;
  }, [source]);

  const coverScale = (() => {
    const img = imgRef.current;
    if (!img || !img.naturalWidth || !img.naturalHeight) return 1;
    return Math.max(VIEW / img.naturalWidth, VIEW / img.naturalHeight);
  })();

  const drawScale = coverScale * zoom;

  const clampOffset = (x: number, y: number, z = zoom) => {
    const img = imgRef.current;
    if (!img) return { x: 0, y: 0 };
    const scale = coverScale * z;
    const w = img.naturalWidth * scale;
    const h = img.naturalHeight * scale;
    const minX = Math.min(0, VIEW - w);
    const minY = Math.min(0, VIEW - h);
    return {
      x: Math.max(minX, Math.min(0, x)),
      y: Math.max(minY, Math.min(0, y)),
    };
  };

  const onPointerDown = (e: React.PointerEvent) => {
    if (!ready || busy || applying) return;
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    setDragging(true);
    dragStart.current = { x: e.clientX, y: e.clientY, ox: offset.x, oy: offset.y };
  };

  const onPointerMove = (e: React.PointerEvent) => {
    if (!dragging || !dragStart.current) return;
    const dx = e.clientX - dragStart.current.x;
    const dy = e.clientY - dragStart.current.y;
    setOffset(clampOffset(dragStart.current.ox + dx, dragStart.current.oy + dy));
  };

  const onPointerUp = () => {
    setDragging(false);
    dragStart.current = null;
  };

  const onZoomChange = (next: number) => {
    const z = Math.max(1, Math.min(4, next));
    setZoom(z);
    setOffset((prev) => clampOffset(prev.x, prev.y, z));
  };

  const applyCrop = async () => {
    const img = imgRef.current;
    if (!img || !ready || busy || applying) return;
    setApplying(true);
    try {
      const canvas = document.createElement("canvas");
      canvas.width = OUT;
      canvas.height = OUT;
      const ctx = canvas.getContext("2d");
      if (!ctx) throw new Error("Canvas unavailable");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, OUT, OUT);

      const scale = drawScale;
      const srcX = -offset.x / scale;
      const srcY = -offset.y / scale;
      const srcSize = VIEW / scale;

      ctx.drawImage(img, srcX, srcY, srcSize, srcSize, 0, 0, OUT, OUT);

      const blob = await new Promise<Blob | null>((resolve) =>
        canvas.toBlob((b) => resolve(b), "image/jpeg", 0.92),
      );
      if (!blob) throw new Error("Could not encode image");
      const file = new File([blob], "product-image.jpg", {
        type: "image/jpeg",
        lastModified: Date.now(),
      });
      await onApply(file);
    } finally {
      setApplying(false);
    }
  };

  return (
    <div className="space-y-3 rounded-xl border border-black/[0.1] bg-[#F7F8FC] p-3">
      <div className="flex items-center gap-2 text-sm font-semibold text-navy">
        <Crop className="h-4 w-4 text-sam" strokeWidth={2.2} />
        Crop image (square)
      </div>

      <div
        className={cn(
          "relative mx-auto overflow-hidden rounded-xl bg-neutral-200 ring-1 ring-black/[0.08]",
          dragging ? "cursor-grabbing" : "cursor-grab",
        )}
        style={{ width: VIEW, height: VIEW, touchAction: "none" }}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
      >
        {ready && imgRef.current ? (
          <img
            src={source}
            alt=""
            draggable={false}
            className="pointer-events-none absolute max-w-none select-none"
            style={{
              width: imgRef.current.naturalWidth * drawScale,
              height: imgRef.current.naturalHeight * drawScale,
              transform: `translate(${offset.x}px, ${offset.y}px)`,
            }}
          />
        ) : (
          <div className="flex h-full items-center justify-center text-xs font-semibold text-neutral-500">
            Loading…
          </div>
        )}
        <div className="pointer-events-none absolute inset-0 rounded-xl ring-2 ring-sam/70 ring-inset" />
      </div>

      <label className="flex items-center gap-3 text-xs font-semibold text-neutral-600">
        <span className="w-10 shrink-0">Zoom</span>
        <input
          type="range"
          min={1}
          max={4}
          step={0.01}
          value={zoom}
          disabled={!ready || busy || applying}
          onChange={(e) => onZoomChange(Number(e.target.value))}
          className="w-full accent-[#F2AA3E]"
        />
      </label>

      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          className="bg-brand text-white hover:bg-brand-dark"
          disabled={!ready || busy || applying}
          onClick={() => void applyCrop()}
        >
          {busy || applying ? "Saving…" : "Apply crop"}
        </Button>
        <Button type="button" variant="ghost" disabled={busy || applying} onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

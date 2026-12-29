import { useCallback, useEffect, useRef, useState } from "react";
import { SAMPHONE_API_BASE } from "@/config/samphone";

type VoiceSearchResponse = {
  transcript?: string;
  displayQuery?: string;
  productParams?: { q?: string };
  empty?: boolean;
  detail?: string;
};

function pickMimeType(): string {
  if (typeof MediaRecorder === "undefined") return "";
  const types = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"];
  return types.find((type) => MediaRecorder.isTypeSupported(type)) || "";
}

function extensionFor(mime: string): string {
  if (mime.includes("mp4")) return "m4a";
  if (mime.includes("ogg")) return "ogg";
  return "webm";
}

export function useSiteVoiceSearch(onQuery: (query: string) => void) {
  const [listening, setListening] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const silenceTimerRef = useRef<number | null>(null);
  const maxTimerRef = useRef<number | null>(null);
  const speechHeardRef = useRef(false);
  const stoppingRef = useRef(false);
  const onQueryRef = useRef(onQuery);
  onQueryRef.current = onQuery;

  const clearTimers = () => {
    if (silenceTimerRef.current != null) window.clearTimeout(silenceTimerRef.current);
    if (maxTimerRef.current != null) window.clearTimeout(maxTimerRef.current);
    silenceTimerRef.current = null;
    maxTimerRef.current = null;
  };

  const releaseMic = () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    void audioCtxRef.current?.close().catch(() => undefined);
    audioCtxRef.current = null;
    recorderRef.current = null;
  };

  const submitAudio = useCallback(async (blob: Blob, mime: string) => {
    setBusy(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", blob, `voice.${extensionFor(mime)}`);
      const res = await fetch(`${SAMPHONE_API_BASE}/voice/search`, { method: "POST", body: form });
      const data = (await res.json().catch(() => ({}))) as VoiceSearchResponse;
      const query = String(data.displayQuery || data.productParams?.q || data.transcript || "").trim();
      if (!res.ok || data.empty || !query) {
        setError("empty");
        return;
      }
      onQueryRef.current(query);
    } catch {
      setError("failed");
    } finally {
      setBusy(false);
    }
  }, []);

  const stop = useCallback(
    async (commit: boolean) => {
      if (stoppingRef.current) return;
      stoppingRef.current = true;
      clearTimers();
      const recorder = recorderRef.current;
      const mime = recorder?.mimeType || "audio/webm";
      const blob = await new Promise<Blob>((resolve) => {
        if (!recorder || recorder.state === "inactive") {
          resolve(new Blob(chunksRef.current, { type: mime }));
          return;
        }
        recorder.onstop = () => resolve(new Blob(chunksRef.current, { type: mime }));
        try {
          recorder.stop();
        } catch {
          resolve(new Blob(chunksRef.current, { type: mime }));
        }
      });
      releaseMic();
      setListening(false);
      stoppingRef.current = false;
      if (!commit || !speechHeardRef.current || blob.size < 800) {
        if (commit) setError("empty");
        return;
      }
      await submitAudio(blob, mime);
    },
    [submitAudio],
  );

  const start = useCallback(async () => {
    if (listening || busy) return;
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("failed");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const mime = pickMimeType();
      const recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
      recorderRef.current = recorder;
      chunksRef.current = [];
      speechHeardRef.current = false;
      stoppingRef.current = false;
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.start(200);
      setListening(true);

      const ctx = new AudioContext();
      audioCtxRef.current = ctx;
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      source.connect(analyser);
      const samples = new Uint8Array(analyser.fftSize);
      const startedAt = Date.now();

      const armSilence = () => {
        if (!speechHeardRef.current) return;
        if (silenceTimerRef.current != null) window.clearTimeout(silenceTimerRef.current);
        silenceTimerRef.current = window.setTimeout(() => {
          void stop(true);
        }, 1600);
      };

      const tick = () => {
        if (!recorderRef.current || stoppingRef.current) return;
        analyser.getByteTimeDomainData(samples);
        let sum = 0;
        for (let i = 0; i < samples.length; i += 1) {
          const v = (samples[i] - 128) / 128;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / samples.length);
        if (rms > 0.045) {
          speechHeardRef.current = true;
          armSilence();
        }
        if (Date.now() - startedAt < 15000) window.setTimeout(tick, 120);
      };
      tick();

      maxTimerRef.current = window.setTimeout(() => {
        void stop(true);
      }, 15000);
      window.setTimeout(() => {
        if (!speechHeardRef.current && recorderRef.current) void stop(true);
      }, 10000);
    } catch {
      releaseMic();
      setListening(false);
      setError("denied");
    }
  }, [busy, listening, stop]);

  const toggle = useCallback(() => {
    if (listening) void stop(true);
    else void start();
  }, [listening, start, stop]);

  useEffect(
    () => () => {
      clearTimers();
      try {
        recorderRef.current?.stop();
      } catch {
        /* ignore */
      }
      releaseMic();
    },
    [],
  );

  return { listening, busy, error, toggle };
}

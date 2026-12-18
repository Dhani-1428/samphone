import type { ReactNode } from "react";

export type BoyMood = "idle" | "happy" | "think" | "wave" | "error";

type Look = { x?: number; y?: number };

type Props = {
  mood?: BoyMood;
  look?: Look;
  line?: string;
};

/** Lightweight stand-in for the illustrated register companion. */
export function boyReaction(_root: HTMLElement | null): BoyMood {
  return "idle";
}

export default function RegisterBoy({ mood = "idle", line }: Props): ReactNode {
  return (
    <div className="flex h-full w-full flex-col items-center justify-center gap-3 bg-gradient-to-b from-[#EEF2FF] to-[#F7F8FA] p-6 text-center">
      <div className="flex h-28 w-28 items-center justify-center rounded-full bg-white text-4xl shadow-sm">
        {mood === "happy" ? "🙂" : mood === "error" ? "😕" : "👋"}
      </div>
      {line ? <p className="max-w-xs text-sm text-[#3D4A63]">{line}</p> : null}
    </div>
  );
}

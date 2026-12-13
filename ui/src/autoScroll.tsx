import { type RefObject, useCallback, useLayoutEffect, useRef, useState } from "react";

/** Odległość od dołu (px), w której uznajemy, że użytkownik „jest na końcu” i śledzi rozmowę. */
const BOTTOM_TOLERANCE_PX = 24;

function prefersReducedMotion(): boolean {
  return typeof window.matchMedia === "function"
    ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
    : false;
}

function jumpToBottom(el: HTMLElement, smooth: boolean): void {
  const top = el.scrollHeight;
  if (smooth && !prefersReducedMotion() && typeof el.scrollTo === "function") {
    el.scrollTo({ top, behavior: "smooth" });
  } else {
    el.scrollTop = top;
  }
}

/**
 * Autoprzewijanie logu do najnowszej wiadomości (także przy strumieniowaniu — `trigger` zmienia
 * się z każdą aktualizacją). Gdy użytkownik sam przewinął w górę, nie wyrywamy go: pokazujemy
 * `unseen`, a `jumpToLatest` wraca na dół (smooth tylko bez prefers-reduced-motion).
 * `enabled=false` (ukryty ekran) wstrzymuje; po powrocie zawsze skacze na dół.
 */
export function useAutoScroll(
  ref: RefObject<HTMLElement | null>,
  trigger: unknown,
  enabled = true,
) {
  const following = useRef(true);
  const wasEnabled = useRef(enabled);
  const [unseen, setUnseen] = useState(false);

  const onScroll = useCallback(() => {
    const el = ref.current;
    if (!el || !enabled) return;
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight <= BOTTOM_TOLERANCE_PX;
    following.current = atBottom;
    if (atBottom) setUnseen(false);
  }, [ref, enabled]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: trigger to sygnał „nowa treść”.
  useLayoutEffect(() => {
    const el = ref.current;
    const reactivated = enabled && !wasEnabled.current;
    wasEnabled.current = enabled;
    if (!el || !enabled) return;
    if (reactivated) following.current = true; // ukryty log traci pozycję przewinięcia
    if (following.current) {
      jumpToBottom(el, false);
      setUnseen(false);
    } else {
      setUnseen(true);
    }
  }, [ref, trigger, enabled]);

  const jumpToLatest = useCallback(() => {
    const el = ref.current;
    if (!el) return;
    following.current = true;
    jumpToBottom(el, true);
    setUnseen(false);
  }, [ref]);

  return { onScroll, unseen, jumpToLatest };
}

export function NewMessagesButton({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" className="secondary new-messages" onClick={onClick}>
      Nowe wiadomości ↓
    </button>
  );
}

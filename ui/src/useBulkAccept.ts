import { useEffect, useRef, useState } from "react";
import { FLAG_LABELS } from "./AnalyzeReviewItem";
import type { ReviewItem } from "./analyzeApi";
import { ApiError } from "./api";
import { analyzeErrorText, type useAnalyzeSession } from "./useAnalyzeSession";

/** Błędy dotyczące jednej pozycji: reszta serii idzie dalej. */
const ITEM_ERRORS = new Set(["revision_conflict", "item_regenerating", "item_not_found"]);

/** Tylko nierozstrzygnięte; decyzji i ręcznych poprawek człowieka zbiorcza akceptacja nie rusza. */
export const bulkTargets = (items: ReviewItem[]) =>
  items.filter((i) => i.status === "pending" && !i.edited);

/** „2× liczba, której nie ma w źródle; 1× …” dla oflagowanych pozycji. */
export function flagSummary(items: ReviewItem[]): string {
  const counts = new Map<string, number>();
  for (const item of items) {
    for (const { flag } of item.verification.checks) {
      if (flag) counts.set(flag, (counts.get(flag) ?? 0) + 1);
    }
  }
  return [...counts].map(([flag, n]) => `${n}× ${FLAG_LABELS[flag] ?? flag}`).join("; ");
}

export interface BulkProgress {
  total: number;
  accepted: number;
  done: boolean;
  error?: string;
}

/** Seria PATCH po jednej pozycji, z `base_revision`: zmienionej w międzyczasie nie akceptuje. */
export function useBulkAccept(
  state: ReturnType<typeof useAnalyzeSession>,
  onSessionExpired: () => void,
) {
  const [progress, setProgress] = useState<BulkProgress | null>(null);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false; // zamknięty widok nie wysyła dalszych decyzji
    };
  }, []);

  function accept(targets: ReviewItem[]) {
    const id = state.session?.session_id;
    if (!id) return;
    void state.run(async () => {
      let accepted = 0;
      let error: string | undefined;
      const total = targets.length;
      setProgress({ total, accepted, done: false });
      for (const item of targets) {
        if (!alive.current) return;
        try {
          state.putItem(
            await state.api.patch(id, item.item_id, {
              status: "accepted",
              base_revision: item.revision,
            }),
          );
          accepted += 1;
          setProgress({ total, accepted, done: false });
        } catch (failure) {
          if (failure instanceof ApiError && failure.status === 401) return onSessionExpired();
          error = analyzeErrorText(failure);
          if (!(failure instanceof ApiError && ITEM_ERRORS.has(failure.message))) break;
        }
      }
      if (error) {
        // Aktualna treść pozycji, których nie udało się zaakceptować.
        const snapshot = await state.api.items(id).catch(() => null);
        for (const item of snapshot?.items ?? []) state.putItem(item);
      }
      setProgress({ total, accepted, done: true, error });
    });
  }

  return { progress, accept, clear: () => setProgress(null) };
}

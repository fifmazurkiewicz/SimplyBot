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

/** Pozycje, których zbiorcza akceptacja nie objęła; `retryable` = warto spróbować ponownie. */
export interface BulkFailure {
  item: ReviewItem;
  retryable: boolean;
}

export interface BulkProgress {
  total: number;
  accepted: number;
  done: boolean;
  failed: BulkFailure[];
  error?: string;
}

/** Ragger ma limit żądań na minutę: seria PATCH idzie po dwa naraz i czeka na `Retry-After`. */
const CONCURRENCY = 2;
const MAX_ATTEMPTS = 5;
const DEFAULT_WAIT_S = 2;
const MAX_WAIT_S = 30;

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));
const isRateLimited = (failure: unknown) => failure instanceof ApiError && failure.status === 429;

/**
 * Zbiorcza akceptacja: jedno żądanie `items/bulk`, a gdy serwer go nie zna (404/405) —
 * seria PATCH z `base_revision` (zmienionej w międzyczasie pozycji nie akceptuje).
 */
export function useBulkAccept(
  state: ReturnType<typeof useAnalyzeSession>,
  onSessionExpired: () => void,
) {
  const [progress, setProgress] = useState<BulkProgress | null>(null);
  const alive = useRef(true);
  const bulkSupported = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false; // zamknięty widok nie wysyła dalszych decyzji
    };
  }, []);

  /** Ponawia po 429 zgodnie z `Retry-After`; inne błędy i wyczerpanie prób idą dalej. */
  async function withRetry<T>(call: () => Promise<T>, pause: { until: number }): Promise<T> {
    for (let attempt = 1; ; attempt += 1) {
      const wait = pause.until - Date.now();
      if (wait > 0) await sleep(wait);
      if (!alive.current) throw new Error("closed");
      try {
        return await call();
      } catch (failure) {
        if (!isRateLimited(failure) || attempt >= MAX_ATTEMPTS) throw failure;
        const seconds = (failure as ApiError).retryAfterSec ?? DEFAULT_WAIT_S;
        pause.until = Math.max(pause.until, Date.now() + Math.min(seconds, MAX_WAIT_S) * 1000);
      }
    }
  }

  function accept(targets: ReviewItem[]) {
    const id = state.session?.session_id;
    if (!id) return;
    void state.run(async () => {
      const total = targets.length;
      const byId = new Map(targets.map((item) => [item.item_id, item]));
      const failed: BulkFailure[] = [];
      const pause = { until: 0 };
      let accepted = 0;
      let error: string | undefined;
      const update = () => setProgress({ total, accepted, done: false, failed: [...failed] });
      update();

      const expired = (failure: unknown) =>
        failure instanceof ApiError && failure.status === 401 && (onSessionExpired(), true);

      let pending = targets;
      let usedBulk = false;
      if (bulkSupported.current) {
        try {
          const includeFlagged = targets.some((i) => i.verification.status === "flagged");
          const result = await withRetry(
            () =>
              state.api.bulk(
                id,
                targets.map((i) => i.item_id),
                includeFlagged,
              ),
            pause,
          );
          accepted = result.updated.length;
          const handled = new Set(result.updated);
          for (const { item_id } of result.skipped) {
            handled.add(item_id);
            const item = byId.get(item_id);
            if (item) failed.push({ item, retryable: false });
          }
          for (const item of targets) {
            if (!handled.has(item.item_id)) failed.push({ item, retryable: true });
          }
          if (result.skipped.length) error = "Serwer pominął część pozycji.";
          pending = [];
          usedBulk = true;
        } catch (failure) {
          if (expired(failure)) return;
          if (!alive.current) return;
          const missing = failure instanceof ApiError && [404, 405].includes(failure.status);
          if (missing) {
            bulkSupported.current = false; // starszy Ragger: dalej seria PATCH
          } else {
            error = analyzeErrorText(failure);
            failed.push(...targets.map((item) => ({ item, retryable: true })));
            pending = [];
          }
        }
      }

      let next = 0;
      let stopped = false;
      async function worker() {
        while (!stopped && next < pending.length) {
          const item = pending[next++];
          try {
            const saved = await withRetry(
              () =>
                state.api.patch(id as string, item.item_id, {
                  status: "accepted",
                  base_revision: item.revision,
                }),
              pause,
            );
            state.putItem(saved);
            accepted += 1;
          } catch (failure) {
            if (!alive.current) return;
            if (expired(failure)) {
              stopped = true;
              return;
            }
            error = analyzeErrorText(failure);
            const own = failure instanceof ApiError && ITEM_ERRORS.has(failure.message);
            failed.push({ item, retryable: !own });
            if (!own) {
              stopped = true; // serwer niedostępny albo limit: nie męczymy go resztą serii
              failed.push(...pending.slice(next).map((rest) => ({ item: rest, retryable: true })));
              next = pending.length;
            }
          }
          update();
        }
      }
      await Promise.all(Array.from({ length: Math.min(CONCURRENCY, pending.length) }, worker));
      if (!alive.current) return;

      if (failed.length || usedBulk) {
        // Bulk zwraca same identyfikatory; przy błędach potrzebna też aktualna treść pozycji.
        const snapshot = await state.api.items(id).catch(() => null);
        for (const item of snapshot?.items ?? []) state.putItem(item);
      }
      setProgress({ total, accepted, done: true, failed, error });
    });
  }

  /** Ponawia tylko to, co warto: z bieżącą rewizją i tylko wciąż nierozstrzygnięte. */
  function retry() {
    const ids = new Set(progress?.failed.filter((f) => f.retryable).map((f) => f.item.item_id));
    accept(bulkTargets(state.items).filter((item) => ids.has(item.item_id)));
  }

  return { progress, accept, retry, clear: () => setProgress(null) };
}

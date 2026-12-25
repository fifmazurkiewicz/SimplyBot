import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  analyzeApi,
  type Change,
  type Message,
  type ReviewItem,
  type Scope,
  type Session,
} from "./analyzeApi";
import { ApiError } from "./api";
import { readSse } from "./sse";

const RETRY_MS = 2000;
const MAX_RETRY_MS = 30_000;
const TERMINAL = new Set(["published", "rolled_back", "failed", "cancelled"]);

const ERRORS: Record<string, string> = {
  feature_disabled: "Ten tryb jest wyłączony na serwerze dokumentów.",
  forbidden: "Brak uprawnień. Tryb jest dla właściciela grupy i administratora.",
  group_not_found: "Grupa nie istnieje albo serwer dokumentów jej nie udostępnia.",
  group_empty: "W grupie nie ma dokumentów do analizy.",
  session_active: "W tej grupie trwa już inna analiza. Zakończ ją albo przerwij.",
  cost_limit_reached: "Wyczerpany limit kosztu tej analizy.",
  cost_not_confirmed: "Koszt nie został potwierdzony.",
  estimate_exceeds_limit: "Szacunek przekracza limit. Rozpocznij analizę z wyższym limitem.",
  max_cost_above_server_limit: "Limit jest wyższy, niż pozwala serwer.",
  plan_superseded: "Plan się zmienił. Sprawdź nową wersję.",
  invalid_state: "W tym momencie nie można tego zrobić. Odświeżyłem stan.",
  revision_conflict: "Asystent zmienił tę pozycję. Sprawdź aktualną treść i zdecyduj ponownie.",
  item_regenerating: "Asystent właśnie poprawia tę pozycję.",
  nothing_to_undo: "Nie ma czego cofnąć.",
  flagged_items_unresolved: "Najpierw zdecyduj o wszystkich oflagowanych pozycjach.",
  items_regenerating: "Poczekaj, aż asystent skończy poprawki.",
  group_session_published: "Ten dokument obejmuje opublikowana analiza grupy. Najpierw ją wycofaj.",
  ragger_unavailable: "Serwis dokumentów jest niedostępny. Spróbuj ponownie później.",
  rate_limited: "Serwer dokumentów przyjmuje teraz zbyt wiele żądań. Spróbuj za chwilę.",
};

export function analyzeErrorText(failure: unknown): string {
  if (failure instanceof ApiError && ERRORS[failure.message]) return ERRORS[failure.message];
  return "Operacja nie powiodła się.";
}

/** Nowsza rewizja wygrywa: spóźnione zdarzenie nie cofa tego, co człowiek właśnie zapisał. */
function upsert(items: ReviewItem[], next: ReviewItem): ReviewItem[] {
  const index = items.findIndex((i) => i.item_id === next.item_id);
  if (index === -1) return [...items, next];
  if (items[index].revision > next.revision) return items;
  return items.map((item, i) => (i === index ? next : item));
}

function addMessage(messages: Message[], next: Message): Message[] {
  return messages.some((m) => m.message_id === next.message_id) ? messages : [...messages, next];
}

/** Sesja analizy: odczyt, strumień zmian na żywo ze wznawianiem i akcje użytkownika. */
export function useAnalyzeSession(scope: Scope, onSessionExpired: () => void) {
  const api = useMemo(
    () => analyzeApi({ groupId: scope.groupId, docId: scope.docId }),
    [scope.groupId, scope.docId],
  );
  const [session, setSession] = useState<Session | null | undefined>(undefined);
  const [messages, setMessages] = useState<Message[]>([]);
  const [items, setItems] = useState<ReviewItem[]>([]);
  const [dropped, setDropped] = useState<{ seq: number; reason: string }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [offline, setOffline] = useState(false);
  const [loaded, setLoaded] = useState(false); // pozycje odczytane: dopiero wtedy wolno publikować
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const running = useRef(false);
  const sessionId = session?.session_id;

  const guard = useCallback(
    (failure: unknown) => {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setError(analyzeErrorText(failure));
    },
    [onSessionExpired],
  );

  // biome-ignore lint/correctness/useExhaustiveDependencies: attempt ponawia odczyt
  useEffect(() => {
    let cancelled = false;
    setError(null);
    api
      .list()
      .then((sessions) => {
        if (cancelled) return;
        const latest = sessions[0];
        // Usunięta (`cancelled`) nie wraca; `failed` i `rolled_back` pokazują, co się stało.
        setSession(latest && latest.state !== "cancelled" ? latest : null);
      })
      .catch((failure) => {
        if (!cancelled) guard(failure);
      });
    return () => {
      cancelled = true;
    };
  }, [api, guard, attempt]);

  useEffect(() => {
    if (!sessionId) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer: number | undefined;
    let failures = 0; // kolejne nieudane połączenia: odstęp rośnie, żeby nie dobijać Raggera

    const apply = (change: Change) => {
      if (change.type === "source_dropped") {
        const reason = change.reason ?? "Fragment źródłowy pominięty";
        setDropped((all) =>
          all.some((d) => d.seq === change.seq) ? all : [...all, { seq: change.seq, reason }],
        );
      } else if (change.type === "item_removed") {
        setItems((all) => all.filter((i) => i.item_id !== change.item_id));
      } else if (change.item) {
        const item = change.item;
        setItems((all) => upsert(all, item));
      }
    };

    // Każde (ponowne) połączenie: pełny odczyt, potem strumień od ostatniej znanej zmiany.
    async function connect(id: string) {
      let retryAfterMs = 0;
      try {
        // Najpierw stan: wiadomości czytane po nim są co najmniej tak świeże jak on.
        const current = await api.get(id);
        const [history, snapshot] = await Promise.all([api.messages(id), api.items(id)]);
        if (signal.aborted) return;
        setSession(current);
        setMessages(history);
        setItems(snapshot.items);
        setLoaded(true);
        setOffline(false);
        failures = 0;
        let state = current.state;
        if (TERMINAL.has(state)) return;
        for await (const { event, data } of readSse(
          await api.events(id, snapshot.lastSeq, signal),
        )) {
          if (signal.aborted) return;
          if (event === "state") {
            const next = JSON.parse(data) as Session;
            // Strumień po wznowieniu może nie powtórzyć wiadomości: doczytaj przy zmianie stanu.
            if (next.state !== state) {
              const latest = await api.messages(id);
              if (signal.aborted) return;
              setMessages(latest);
            }
            state = next.state;
            setSession(next);
          } else if (event === "message") {
            const message = JSON.parse(data) as Message;
            setMessages((all) => addMessage(all, message));
          } else if (event === "change") apply(JSON.parse(data) as Change);
        }
        if (TERMINAL.has(state)) return;
      } catch (failure) {
        if (signal.aborted) return;
        const limited = failure instanceof ApiError && failure.status === 429;
        if (failure instanceof ApiError && failure.status < 500 && !limited) return guard(failure);
        setOffline(true);
        retryAfterMs = limited ? ((failure as ApiError).retryAfterSec ?? 0) * 1000 : 0;
      }
      failures += 1;
      const delay = Math.min(
        Math.max(retryAfterMs, RETRY_MS * 2 ** Math.min(failures - 1, 4)),
        MAX_RETRY_MS,
      );
      if (!signal.aborted) timer = window.setTimeout(() => void connect(id), delay);
    }

    void connect(sessionId);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [api, sessionId, guard]);

  /** Jedna akcja naraz; po błędzie odświeżamy stan z serwera. */
  async function run(action: () => Promise<void>): Promise<boolean> {
    if (running.current) return false;
    running.current = true;
    setBusy(true);
    setError(null);
    try {
      await action();
      return true;
    } catch (failure) {
      guard(failure);
      if (sessionId) {
        try {
          const [current, snapshot] = await Promise.all([api.get(sessionId), api.items(sessionId)]);
          setSession(current);
          setItems(snapshot.items);
        } catch {
          // Pierwotny błąd jest już pokazany.
        }
      }
      return false;
    } finally {
      running.current = false;
      setBusy(false);
    }
  }

  return {
    api,
    session,
    setSession,
    messages,
    addMessage: (message: Message) => setMessages((all) => addMessage(all, message)),
    items,
    putItem: (item: ReviewItem) => setItems((all) => upsert(all, item)),
    dropped,
    error,
    offline,
    loaded,
    busy,
    run,
    retry: () => setAttempt((n) => n + 1),
    reset: () => {
      setSession(null);
      setLoaded(false);
      setMessages([]);
      setItems([]);
      setDropped([]);
      setError(null);
    },
  };
}

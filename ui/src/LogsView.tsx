import { Fragment, type KeyboardEvent, useEffect, useRef, useState } from "react";
import {
  ApiError,
  fetchMe,
  LOG_SERVICES,
  type LogEntry,
  type LogFilters,
  type LogService,
  streamLogs,
} from "./api";
import { NewMessagesButton, useAutoScroll } from "./autoScroll";

const MAX_ROWS = 1000;
const RETRY_MS = 3000;
const NO_FILTERS: LogFilters = { level: "", q: "", conversation_id: "", request_id: "" };

type OpenDebugTurn = (conversationId: string, turnIndex: number) => void;

/** Konsola logów (tylko admin): cztery źródła, wspólne filtry, podgląd na żywo. */
export function LogsView({
  onSessionExpired,
  onOpenDebugTurn,
}: {
  onSessionExpired: () => void;
  onOpenDebugTurn: OpenDebugTurn;
}) {
  const [service, setService] = useState<LogService>("bot-core");
  const [filters, setFilters] = useState<LogFilters>(NO_FILTERS);
  const [applied, setApplied] = useState<LogFilters>(NO_FILTERS);
  const tabs = useRef<HTMLDivElement>(null);

  // Pisanie w polu nie zrywa strumienia po każdym znaku.
  useEffect(() => {
    const timer = window.setTimeout(() => setApplied(filters), 300);
    return () => window.clearTimeout(timer);
  }, [filters]);

  // Strumień nie przedłuża sesji (sam się wznawia); robi to dopiero działanie admina.
  // biome-ignore lint/correctness/useExhaustiveDependencies: zmiana zakładki/filtrów = aktywność.
  useEffect(() => {
    fetchMe().catch(() => undefined);
  }, [service, applied]);

  /** Kliknięcie identyfikatora filtruje od razu; filtr obowiązuje na wszystkich zakładkach. */
  function pin(patch: Partial<LogFilters>) {
    const next = { ...filters, ...patch };
    setFilters(next);
    setApplied(next);
  }

  function onTabKey(event: KeyboardEvent) {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const index = LOG_SERVICES.findIndex((item) => item.id === service);
    const next = LOG_SERVICES[(index + step + LOG_SERVICES.length) % LOG_SERVICES.length];
    setService(next.id);
    tabs.current?.querySelector<HTMLElement>(`#logs-tab-${next.id}`)?.focus();
  }

  const field = (name: keyof LogFilters, label: string) => (
    <label>
      {label}
      <input
        type="search"
        value={filters[name]}
        maxLength={name === "q" ? 200 : 64}
        onChange={(event) => setFilters({ ...filters, [name]: event.target.value })}
      />
    </label>
  );

  return (
    <main className="logs">
      <h2 className="visually-hidden">Logi</h2>
      <div
        ref={tabs}
        className="logs-tabs"
        role="tablist"
        aria-label="Źródło logów"
        onKeyDown={onTabKey}
      >
        {LOG_SERVICES.map((item) => (
          <button
            key={item.id}
            id={`logs-tab-${item.id}`}
            type="button"
            role="tab"
            className="secondary"
            aria-selected={service === item.id}
            aria-controls="logs-panel"
            tabIndex={service === item.id ? 0 : -1}
            onClick={() => setService(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <form className="logs-filters" onSubmit={(event) => event.preventDefault()}>
        <label>
          Poziom od
          <select value={filters.level} onChange={(event) => pin({ level: event.target.value })}>
            <option value="">wszystkie</option>
            <option value="INFO">INFO</option>
            <option value="WARNING">WARNING</option>
            <option value="ERROR">ERROR</option>
          </select>
        </label>
        {field("q", "Tekst")}
        {field("conversation_id", "Rozmowa")}
        {field("request_id", "Żądanie")}
        <button type="button" className="secondary" onClick={() => pin(NO_FILTERS)}>
          Wyczyść filtry
        </button>
      </form>
      <div id="logs-panel" role="tabpanel" aria-labelledby={`logs-tab-${service}`}>
        <LogStream
          key={JSON.stringify([service, applied])}
          service={service}
          filters={applied}
          onPin={pin}
          onSessionExpired={onSessionExpired}
          onOpenDebugTurn={onOpenDebugTurn}
        />
      </div>
    </main>
  );
}

function LogStream({
  service,
  filters,
  onPin,
  onSessionExpired,
  onOpenDebugTurn,
}: {
  service: LogService;
  filters: LogFilters;
  onPin: (patch: Partial<LogFilters>) => void;
  onSessionExpired: () => void;
  onOpenDebugTurn: OpenDebugTurn;
}) {
  const [rows, setRows] = useState<LogEntry[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [connected, setConnected] = useState(false);
  const [paused, setPaused] = useState(false);
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const scroller = useRef<HTMLElement>(null);
  const { onScroll, unseen, jumpToLatest } = useAutoScroll(scroller, rows);

  useEffect(() => {
    if (paused) return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer = 0;
    async function connect() {
      let delay = 0;
      try {
        for await (const event of streamLogs(service, filters, signal)) {
          if (signal.aborted) return;
          setConnected(true);
          if (event.type === "status") {
            setProblem(event.status === "ok" ? null : (event.detail ?? event.status));
          } else {
            setRows((current) => {
              const known = new Set(current.map((row) => row.key));
              const fresh = event.items.filter((row) => !known.has(row.key));
              return fresh.length ? [...current, ...fresh].slice(-MAX_ROWS) : current;
            });
          }
        }
      } catch (failure) {
        if (signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) return onSessionExpired();
        if (failure instanceof ApiError && failure.status === 403) {
          setProblem("Brak uprawnień do logów.");
          return;
        }
        setProblem("Utracono połączenie ze strumieniem. Łączę ponownie…");
        delay = RETRY_MS;
      }
      // Serwer kończy długie strumienie; łączymy się ponownie (duplikaty odsiewa `key`).
      if (!signal.aborted) timer = window.setTimeout(connect, delay || 200);
    }
    void connect();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [service, filters, paused, onSessionExpired]);

  function toggle(key: string) {
    setOpen((current) => {
      const next = new Set(current);
      if (!next.delete(key)) next.add(key);
      return next;
    });
  }

  return (
    <div className="logs-stream">
      <div className="logs-toolbar">
        <button
          type="button"
          className="secondary"
          aria-pressed={paused}
          onClick={() => setPaused((value) => !value)}
        >
          {paused ? "Wznów na żywo" : "Wstrzymaj"}
        </button>
        <p className="status" role="status">
          {paused ? "Wstrzymane." : connected ? `Na żywo · ${rows.length} wpisów` : "Łączę…"}
        </p>
        {unseen && <NewMessagesButton onClick={jumpToLatest} />}
      </div>
      {problem && (
        <p className="error" role="alert">
          {problem}
        </p>
      )}
      {connected && !problem && rows.length === 0 && <p className="hint">Brak wpisów.</p>}
      <section
        ref={scroller}
        className="logs-scroll"
        aria-label="Wpisy logów"
        // biome-ignore lint/a11y/noNoninteractiveTabindex: przewijany obszar musi być dostępny z klawiatury
        tabIndex={0}
        onScroll={onScroll}
      >
        <table className="logs-table">
          <thead>
            <tr>
              <th scope="col">Czas</th>
              <th scope="col">Poziom</th>
              <th scope="col">Źródło</th>
              <th scope="col">Komunikat</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <Fragment key={row.key}>
                <tr className={`log-${row.level.toLowerCase()}`}>
                  <td className="log-time">{formatTime(row.ts)}</td>
                  <td className="log-level">{row.level}</td>
                  <td>{row.logger}</td>
                  <td className="log-cell">
                    <button
                      type="button"
                      className="log-message"
                      aria-expanded={open.has(row.key)}
                      onClick={() => toggle(row.key)}
                    >
                      {row.msg}
                      {row.status != null && ` · ${row.status}`}
                      {row.duration_ms != null && ` · ${row.duration_ms} ms`}
                    </button>
                    <span className="log-ids">
                      {row.conversation_id && (
                        <button
                          type="button"
                          className="secondary"
                          title={row.conversation_id}
                          onClick={() => onPin({ conversation_id: row.conversation_id ?? "" })}
                        >
                          rozmowa {row.conversation_id.slice(0, 8)}
                        </button>
                      )}
                      {row.request_id && (
                        <button
                          type="button"
                          className="secondary"
                          title={row.request_id}
                          onClick={() => onPin({ request_id: row.request_id ?? "" })}
                        >
                          żądanie {row.request_id.slice(0, 8)}
                        </button>
                      )}
                      {row.conversation_id && row.turn_id != null && (
                        <button
                          type="button"
                          className="secondary"
                          onClick={() =>
                            onOpenDebugTurn(row.conversation_id ?? "", Number(row.turn_id))
                          }
                        >
                          Tura {Number(row.turn_id) + 1} w Debug
                        </button>
                      )}
                    </span>
                  </td>
                </tr>
                {open.has(row.key) && (
                  <tr>
                    <td colSpan={4}>
                      <pre className="debug-json">{JSON.stringify(row, null, 2)}</pre>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}

function formatTime(ts: string | null): string {
  const date = new Date(ts ?? "");
  if (Number.isNaN(date.getTime())) return ts ?? "—";
  return date.toLocaleTimeString("pl-PL", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    fractionalSecondDigits: 3,
  });
}

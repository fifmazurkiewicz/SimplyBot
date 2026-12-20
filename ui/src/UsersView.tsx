import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { type AccountSummary, ApiError, createAccount, fetchAccounts } from "./api";

const MESSAGES = {
  loading: "Ładuję użytkowników…",
  empty: "Brak kont.",
  error: "Nie udało się pobrać użytkowników.",
  created: "Konto utworzone.",
  createError: "Nie udało się utworzyć konta.",
  taken: "Login jest już zajęty.",
  weak: "Hasło nie spełnia wymagań.",
};

function createErrorMessage(failure: unknown): string {
  if (failure instanceof ApiError) {
    if (failure.message === "login_taken") return MESSAGES.taken;
    if (failure.message === "weak_password") return MESSAGES.weak;
  }
  return MESSAGES.createError;
}

/** Zarządzanie kontami: lista + tworzenie z rolą admin|user (CORE-14). */
export function UsersView({ onSessionExpired }: { onSessionExpired: () => void }) {
  const [items, setItems] = useState<AccountSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loginName, setLoginName] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [role, setRole] = useState<"user" | "admin">("user");
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const loginRef = useRef<HTMLInputElement>(null);

  const reload = useCallback(
    (signal?: AbortSignal) => {
      setError(null);
      return fetchAccounts(signal)
        .then(setItems)
        .catch((failure) => {
          if (signal?.aborted) return;
          if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
          else setError(failure instanceof Error ? failure.message : MESSAGES.error);
        });
    },
    [onSessionExpired],
  );

  useEffect(() => {
    const controller = new AbortController();
    setItems(null);
    void reload(controller.signal);
    return () => controller.abort();
  }, [reload]);

  // Fokus na Login po sukcesie/błędzie, gdy pola znów są odblokowane (disabled podczas busy).
  useEffect(() => {
    if (busy) return;
    if (formError || status === MESSAGES.created) loginRef.current?.focus();
  }, [formError, status, busy]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    setStatus(null);
    setBusy(true);
    try {
      await createAccount({ login: loginName, password, role });
      setLoginName("");
      setPassword("");
      setShowPassword(false);
      setRole("user");
      setStatus(MESSAGES.created);
      await reload();
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setFormError(createErrorMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  const passwordDescribedBy = [formError ? "new-account-error" : null, "password-policy-hint"]
    .filter(Boolean)
    .join(" ");

  return (
    <main className="users">
      <h2 className="visually-hidden">Użytkownicy</h2>
      <p className="hint">Twórz konta z rolą użytkownika lub administratora.</p>

      {items === null && !error ? (
        <p className="status" role="status">
          {MESSAGES.loading}
        </p>
      ) : null}
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      {items && items.length === 0 ? (
        <p className="status" role="status">
          {MESSAGES.empty}
        </p>
      ) : null}
      {items && items.length > 0 ? (
        <ul className="user-list" aria-label="Lista kont">
          {items.map((account) => (
            <li key={account.id} className="user-item">
              <span className="user-login">{account.login}</span>
              <span className="badge">{account.role === "admin" ? "admin" : "użytkownik"}</span>
              {account.must_change_password ? (
                <span className="badge badge-must-change">zmiana hasła</span>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}

      <form className="users-form" onSubmit={(event) => void submit(event)}>
        <h3>Nowe konto</h3>
        <label htmlFor="new-account-login">Login</label>
        <input
          ref={loginRef}
          id="new-account-login"
          name="login"
          autoComplete="off"
          value={loginName}
          disabled={busy}
          aria-invalid={formError ? true : undefined}
          aria-describedby={formError ? "new-account-error" : undefined}
          onChange={(event) => {
            setLoginName(event.target.value);
            if (formError) setFormError(null);
            if (status) setStatus(null);
          }}
          required
          maxLength={64}
        />
        <label htmlFor="new-account-password">Hasło tymczasowe</label>
        <div className="password-row">
          <input
            id="new-account-password"
            name="password"
            type={showPassword ? "text" : "password"}
            autoComplete="new-password"
            value={password}
            disabled={busy}
            aria-invalid={formError ? true : undefined}
            aria-describedby={passwordDescribedBy}
            onChange={(event) => {
              setPassword(event.target.value);
              if (formError) setFormError(null);
              if (status) setStatus(null);
            }}
            required
            minLength={12}
          />
          <button
            type="button"
            className="secondary"
            aria-pressed={showPassword}
            aria-controls="new-account-password"
            disabled={busy}
            onClick={() => setShowPassword((value) => !value)}
          >
            {showPassword ? "Ukryj" : "Pokaż"}
          </button>
        </div>
        <p id="password-policy-hint" className="hint">
          Minimum 12 znaków.
        </p>
        <fieldset className="role-filter" disabled={busy}>
          <legend>Rola</legend>
          <div role="radiogroup" aria-label="Rola konta">
            <label>
              <input
                type="radio"
                name="role"
                value="user"
                checked={role === "user"}
                onChange={() => setRole("user")}
              />{" "}
              użytkownik
            </label>
            <label>
              <input
                type="radio"
                name="role"
                value="admin"
                checked={role === "admin"}
                onChange={() => setRole("admin")}
              />{" "}
              admin
            </label>
          </div>
        </fieldset>
        <button
          type="submit"
          disabled={busy || !loginName.trim() || password.length < 12}
          aria-busy={busy || undefined}
        >
          {busy ? "Tworzenie…" : "Utwórz konto"}
        </button>
        {formError ? (
          <p id="new-account-error" className="error" role="alert">
            {formError}
          </p>
        ) : null}
        {status ? (
          <p className="status" role="status">
            {status}
          </p>
        ) : null}
      </form>
    </main>
  );
}

import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { AnalyzeReindexView } from "./AnalyzeReindexView";
import {
  ApiError,
  addGroupMember,
  createDocGroup,
  type DocGroup,
  type DocGroupMember,
  deleteDocGroup,
  fetchAdminGroups,
  fetchGroupMembers,
  fetchMyGroups,
  removeGroupMember,
  setDefaultDocGroup,
} from "./api";

const ROLE_LABELS: Record<DocGroup["access"], string> = {
  admin: "Administrator",
  owner: "Właściciel",
  member: "Członek",
  default: "Tylko odczyt",
};

const ERRORS: Record<string, string> = {
  group_exists: "Grupa o takiej nazwie już istnieje.",
  group_limit_exceeded: "Osiągnięto limit 10 własnych grup.",
  invalid_name: "Nazwa musi zawierać co najmniej jedną literę łacińską lub cyfrę.",
  account_not_found: "Nie ma konta o takim loginie.",
  owner_not_removable: "Właściciela nie można usunąć z grupy.",
  ragger_unavailable: "Serwis dokumentów jest niedostępny. Spróbuj ponownie później.",
  forbidden: "Brak uprawnień do tej operacji.",
  group_not_found: "Grupa nie istnieje lub nie masz do niej dostępu.",
};

function errorText(failure: unknown): string {
  if (failure instanceof ApiError) return ERRORS[failure.message] ?? "Operacja nie powiodła się.";
  return "Operacja nie powiodła się.";
}

function GroupMembers({
  group,
  onSessionExpired,
  onMembers,
}: {
  group: DocGroup;
  onSessionExpired: () => void;
  onMembers: (members: DocGroupMember[]) => void;
}) {
  const [members, setMembers] = useState<DocGroupMember[] | null>(group.members ?? null);
  const [login, setLogin] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const errorId = `member-error-${group.group_id}`;

  const guard = useCallback(
    (failure: unknown) => {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setError(errorText(failure));
    },
    [onSessionExpired],
  );

  const load = useCallback(() => {
    setError(null);
    fetchGroupMembers(group.group_id).then(setMembers).catch(guard);
  }, [group.group_id, guard]);

  // Raz po otwarciu panelu; admin dostaje członków razem z listą grup.
  // biome-ignore lint/correctness/useExhaustiveDependencies: bez ponawiania po błędzie
  useEffect(() => {
    if (!group.members) load();
  }, [load]);

  function update(next: DocGroupMember[], message: string) {
    setMembers(next);
    onMembers(next);
    setStatus(message);
  }

  async function add(event: FormEvent) {
    event.preventDefault();
    const name = login.trim();
    if (!name || busy) return;
    setBusy(true);
    setError(null);
    setStatus(null);
    try {
      update(await addGroupMember(group.group_id, name), `Dodano ${name} do grupy.`);
      setLogin("");
    } catch (failure) {
      guard(failure);
    } finally {
      setBusy(false);
    }
  }

  async function remove(member: DocGroupMember) {
    if (busy) return; // równoległe operacje nadpisałyby listę nieaktualnym stanem
    setBusy(true);
    setError(null);
    setStatus(null);
    try {
      await removeGroupMember(group.group_id, member.account_id);
      update(
        (members ?? []).filter((m) => m.account_id !== member.account_id),
        `Usunięto ${member.login} z grupy.`,
      );
      inputRef.current?.focus();
    } catch (failure) {
      guard(failure);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="group-members">
      {members === null && !error ? (
        <p className="status" role="status">
          Ładuję członków…
        </p>
      ) : null}
      {members === null && error ? (
        <button type="button" className="secondary" onClick={load}>
          Spróbuj ponownie
        </button>
      ) : null}
      <ul aria-label={`Członkowie grupy ${group.name}`} className="member-list">
        {(members ?? []).map((member) => (
          <li key={member.account_id}>
            <span>
              {member.login} ({member.role === "owner" ? "właściciel" : "członek"})
            </span>
            {member.role === "member" ? (
              <button
                type="button"
                className="secondary"
                aria-disabled={busy || undefined}
                onClick={() => void remove(member)}
                aria-label={`Usuń ${member.login} z grupy ${group.name}`}
              >
                Usuń
              </button>
            ) : null}
          </li>
        ))}
      </ul>
      <form onSubmit={(event) => void add(event)} className="group-form">
        <label>
          Login konta
          <input
            ref={inputRef}
            value={login}
            maxLength={64}
            aria-invalid={error && members !== null ? true : undefined}
            aria-describedby={error ? errorId : undefined}
            onChange={(event) => {
              setLogin(event.target.value);
              if (members !== null) setError(null);
            }}
            autoComplete="off"
          />
        </label>
        <button type="submit" disabled={busy || !login.trim()}>
          Dodaj członka
        </button>
      </form>
      {error ? (
        <p id={errorId} className="error" role="alert">
          {error}
        </p>
      ) : null}
      {status ? (
        <p className="status" role="status">
          {status}
        </p>
      ) : null}
    </div>
  );
}

function ConfirmDelete({
  group,
  busy,
  onConfirm,
  onCancel,
}: {
  group: DocGroup;
  busy: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const cancelRef = useRef<HTMLButtonElement>(null);
  const textId = `delete-text-${group.group_id}`;
  useEffect(() => cancelRef.current?.focus(), []);
  return (
    <div
      className="group-confirm"
      role="alertdialog"
      aria-label="Potwierdzenie usunięcia"
      aria-describedby={textId}
      onKeyDown={(event) => {
        if (event.key === "Escape" && !busy) onCancel();
      }}
    >
      <p id={textId}>
        Usunięcie grupy „{group.name}” trwale skasuje wszystkie jej dokumenty. Tej operacji nie
        można cofnąć.
      </p>
      <div className="group-actions">
        <button type="button" className="danger-solid" disabled={busy} onClick={onConfirm}>
          {busy ? "Usuwanie…" : "Potwierdź usunięcie"}
        </button>
        <button
          ref={cancelRef}
          type="button"
          className="secondary"
          disabled={busy}
          onClick={onCancel}
        >
          Anuluj
        </button>
      </div>
    </div>
  );
}

/** D-125: „Moje grupy” — lista wg roli, tworzenie, członkowie, domyślna; admin widzi wszystkie. */
export function MyGroupsView({
  isAdmin,
  onSessionExpired,
  onChanged,
}: {
  isAdmin: boolean;
  onSessionExpired: () => void;
  onChanged?: () => void;
}) {
  const [groups, setGroups] = useState<DocGroup[] | null>(null);
  const [defaultGroup, setDefaultGroup] = useState("simplybot");
  const [name, setName] = useState("");
  const [loadError, setLoadError] = useState<string | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [openMembers, setOpenMembers] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  const [analyzing, setAnalyzing] = useState<DocGroup | null>(null);
  const analyzedRef = useRef<string | null>(null);

  // Po zamknięciu asystenta fokus wraca na przycisk, który go otworzył.
  useEffect(() => {
    if (analyzing || !analyzedRef.current) return;
    document.getElementById(`analyze-${analyzedRef.current}`)?.focus();
    analyzedRef.current = null;
  }, [analyzing]);

  const guard = useCallback(
    (failure: unknown, show: (message: string) => void) => {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else show(errorText(failure));
    },
    [onSessionExpired],
  );

  const reload = useCallback(async () => {
    setLoadError(null);
    try {
      const mine = await fetchMyGroups();
      setDefaultGroup(mine.default_group);
      setGroups(isAdmin ? await fetchAdminGroups() : mine.groups);
    } catch (failure) {
      guard(failure, setLoadError);
    }
  }, [guard, isAdmin]);

  useEffect(() => {
    void reload();
  }, [reload]);

  async function create(event: FormEvent) {
    event.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    setStatus(null);
    setError(null);
    setCreateError(null);
    try {
      const group = await createDocGroup(name.trim());
      setName("");
      setStatus(`Utworzono grupę ${group.name}.`);
      await reload();
      onChanged?.();
    } catch (failure) {
      guard(failure, setCreateError);
    } finally {
      setBusy(false);
    }
  }

  async function makeDefault(group: DocGroup) {
    setStatus(null);
    setError(null);
    try {
      await setDefaultDocGroup(group.group_id);
      setDefaultGroup(group.group_id);
      setStatus(`Grupa ${group.name} jest teraz domyślna.`);
      document.getElementById(`group-${group.group_id}`)?.focus(); // przycisk znika
      onChanged?.();
    } catch (failure) {
      guard(failure, setError);
    }
  }

  async function remove(group: DocGroup) {
    setDeleting(true);
    setStatus(null);
    setError(null);
    try {
      await deleteDocGroup(group.group_id);
      setConfirmDelete(null);
      setStatus(`Usunięto grupę ${group.name} wraz z dokumentami.`);
      headingRef.current?.focus();
      await reload();
      onChanged?.();
    } catch (failure) {
      guard(failure, setError);
    } finally {
      setDeleting(false);
    }
  }

  function cancelDelete(groupId: string) {
    setConfirmDelete(null);
    document.getElementById(`delete-${groupId}`)?.focus();
  }

  function card(group: DocGroup) {
    const canManage = group.access === "admin" || group.access === "owner";
    const owner = group.members?.find((m) => m.role === "owner");
    const membersId = `members-${group.group_id}`;
    return (
      <li key={group.group_id} className="group-card">
        <div className="group-title">
          <h4 id={`group-${group.group_id}`} tabIndex={-1}>
            {group.name}
          </h4>
          <span className="badge">{ROLE_LABELS[group.access]}</span>
          {group.group_id === defaultGroup ? (
            <span className="badge badge-product">Domyślna</span>
          ) : null}
        </div>
        <p className="hint">
          Identyfikator: {group.group_id}
          {!group.is_default && group.members
            ? ` · Właściciel: ${owner?.login ?? "brak"} · Osoby z dostępem: ${group.members.length}`
            : ""}
        </p>
        <div className="group-actions">
          {group.group_id === defaultGroup ? null : (
            <button
              type="button"
              className="secondary"
              onClick={() => void makeDefault(group)}
              aria-label={`Ustaw grupę ${group.name} jako domyślną`}
            >
              Ustaw jako domyślną
            </button>
          )}
          {canManage ? (
            <button
              id={`analyze-${group.group_id}`}
              type="button"
              className="secondary"
              onClick={() => {
                analyzedRef.current = group.group_id;
                setAnalyzing(group);
              }}
              aria-label={`Analizuj i reindeksuj grupę ${group.name}`}
            >
              Analizuj i reindeksuj
            </button>
          ) : null}
          {canManage && !group.is_default ? (
            <button
              type="button"
              className="secondary"
              aria-expanded={openMembers === group.group_id}
              aria-controls={openMembers === group.group_id ? membersId : undefined}
              onClick={() => setOpenMembers(openMembers === group.group_id ? null : group.group_id)}
              aria-label={`Członkowie grupy ${group.name}`}
            >
              Członkowie
            </button>
          ) : null}
          {isAdmin && !group.is_default ? (
            <button
              id={`delete-${group.group_id}`}
              type="button"
              className="danger group-delete"
              onClick={() => setConfirmDelete(group.group_id)}
              aria-label={`Usuń grupę ${group.name}`}
            >
              Usuń grupę
            </button>
          ) : null}
        </div>
        {openMembers === group.group_id ? (
          <div id={membersId}>
            <GroupMembers
              group={group}
              onSessionExpired={onSessionExpired}
              onMembers={(members) => {
                if (!group.members) return;
                setGroups((all) =>
                  (all ?? []).map((g) => (g.group_id === group.group_id ? { ...g, members } : g)),
                );
              }}
            />
          </div>
        ) : null}
        {confirmDelete === group.group_id ? (
          <ConfirmDelete
            group={group}
            busy={deleting}
            onConfirm={() => void remove(group)}
            onCancel={() => cancelDelete(group.group_id)}
          />
        ) : null}
      </li>
    );
  }

  const all = groups ?? [];
  const base = all.filter((g) => g.is_default);
  const rest = all.filter((g) => !g.is_default);
  const sections = isAdmin
    ? [{ title: "Grupy użytkowników", items: rest, empty: "Nikt nie utworzył jeszcze grupy." }]
    : [
        {
          title: "Twoje grupy",
          items: rest.filter((g) => g.access === "owner"),
          empty: "Nie masz jeszcze własnej grupy. Utwórz ją powyżej, a potem wgraj dokumenty.",
        },
        {
          title: "Udostępnione Tobie",
          items: rest.filter((g) => g.access !== "owner"),
          empty: null,
        },
      ];
  sections.push({ title: "Grupa bazowa", items: base, empty: null });

  if (analyzing) {
    return (
      <AnalyzeReindexView
        groupId={analyzing.group_id}
        groupName={analyzing.name}
        onClose={() => setAnalyzing(null)}
        onSessionExpired={onSessionExpired}
      />
    );
  }

  return (
    <main className="my-groups">
      <div className="page-header">
        <h2 ref={headingRef} tabIndex={-1}>
          Moje grupy
        </h2>
      </div>
      <p className="hint">
        Grupa to zestaw dokumentów, z którego bot korzysta w rozmowie. Grupę wybierzesz w czacie i w
        rozmowie głosowej.{isAdmin ? " Jako administrator widzisz wszystkie grupy." : ""}
      </p>

      <form className="group-create group-form" onSubmit={(event) => void create(event)}>
        <label>
          Nazwa nowej grupy
          <input
            value={name}
            maxLength={80}
            aria-invalid={createError ? true : undefined}
            aria-describedby={createError ? "group-create-error" : undefined}
            onChange={(event) => {
              setName(event.target.value);
              setCreateError(null);
            }}
            autoComplete="off"
          />
        </label>
        <button type="submit" disabled={busy || !name.trim()}>
          Utwórz grupę
        </button>
        {createError ? (
          <p id="group-create-error" className="error" role="alert">
            {createError}
          </p>
        ) : null}
      </form>

      {loadError ? (
        <div className="error" role="alert">
          <p>{loadError}</p>
          <button type="button" className="secondary" onClick={() => void reload()}>
            Spróbuj ponownie
          </button>
        </div>
      ) : null}
      {error ? (
        <p className="error" role="alert">
          {error}
        </p>
      ) : null}
      {status ? (
        <p className="status" role="status">
          {status}
        </p>
      ) : null}
      {groups === null && !loadError ? (
        <p className="status" role="status">
          Ładuję grupy…
        </p>
      ) : null}

      {groups === null
        ? null
        : sections.map((section) =>
            section.items.length === 0 && !section.empty ? null : (
              <section key={section.title} className="group-section">
                <h3>{section.title}</h3>
                {section.items.length === 0 ? (
                  <p className="hint">{section.empty}</p>
                ) : (
                  <ul className="group-list" aria-label={section.title}>
                    {section.items.map(card)}
                  </ul>
                )}
              </section>
            ),
          )}
    </main>
  );
}

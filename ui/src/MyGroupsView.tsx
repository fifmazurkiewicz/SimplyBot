import { type FormEvent, useCallback, useEffect, useState } from "react";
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

const ACCESS_LABELS: Record<DocGroup["access"], string> = {
  admin: "administrator",
  owner: "właściciel",
  member: "członek",
  default: "grupa bazowa",
};

const ERRORS: Record<string, string> = {
  group_exists: "Grupa o takiej nazwie już istnieje.",
  group_limit_exceeded: "Osiągnięto limit grup do utworzenia.",
  invalid_name: "Nazwa grupy jest nieprawidłowa.",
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
  onError,
}: {
  group: DocGroup;
  onSessionExpired: () => void;
  onError: (message: string) => void;
}) {
  const [members, setMembers] = useState<DocGroupMember[] | null>(group.members ?? null);
  const [login, setLogin] = useState("");

  const guard = useCallback(
    (failure: unknown) => {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else onError(errorText(failure));
    },
    [onError, onSessionExpired],
  );

  useEffect(() => {
    if (members !== null) return;
    fetchGroupMembers(group.group_id).then(setMembers).catch(guard);
  }, [group.group_id, guard, members]);

  async function add(event: FormEvent) {
    event.preventDefault();
    if (!login.trim()) return;
    try {
      setMembers(await addGroupMember(group.group_id, login.trim()));
      setLogin("");
    } catch (failure) {
      guard(failure);
    }
  }

  async function remove(accountId: string) {
    try {
      await removeGroupMember(group.group_id, accountId);
      setMembers((all) => (all ?? []).filter((m) => m.account_id !== accountId));
    } catch (failure) {
      guard(failure);
    }
  }

  return (
    <div className="group-members">
      <ul aria-label={`Członkowie grupy ${group.name}`}>
        {(members ?? []).map((member) => (
          <li key={member.account_id}>
            <span>
              {member.login} ({member.role === "owner" ? "właściciel" : "członek"})
            </span>
            {member.role === "member" ? (
              <button
                type="button"
                className="secondary"
                onClick={() => void remove(member.account_id)}
                aria-label={`Usuń ${member.login} z grupy ${group.name}`}
              >
                Usuń
              </button>
            ) : null}
          </li>
        ))}
      </ul>
      {group.is_default ? null : (
        <form onSubmit={(event) => void add(event)} className="group-member-form">
          <label>
            Login konta
            <input
              value={login}
              maxLength={64}
              onChange={(event) => setLogin(event.target.value)}
              autoComplete="off"
            />
          </label>
          <button type="submit" disabled={!login.trim()}>
            Dodaj członka
          </button>
        </form>
      )}
    </div>
  );
}

/** D-125: „Moje grupy” — lista, tworzenie, członkowie, domyślna; admin widzi wszystkie i usuwa. */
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
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [openMembers, setOpenMembers] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null);

  const guard = useCallback(
    (failure: unknown) => {
      if (failure instanceof ApiError && failure.status === 401) onSessionExpired();
      else setError(errorText(failure));
    },
    [onSessionExpired],
  );

  const reload = useCallback(async () => {
    try {
      const mine = await fetchMyGroups();
      setDefaultGroup(mine.default_group);
      setGroups(isAdmin ? await fetchAdminGroups() : mine.groups);
      setError(null);
    } catch (failure) {
      guard(failure);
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
    try {
      const group = await createDocGroup(name.trim());
      setName("");
      setStatus(`Utworzono grupę ${group.name}.`);
      await reload();
      onChanged?.();
    } catch (failure) {
      guard(failure);
    } finally {
      setBusy(false);
    }
  }

  async function makeDefault(groupId: string) {
    try {
      await setDefaultDocGroup(groupId);
      setDefaultGroup(groupId);
      setStatus("Zapisano grupę domyślną.");
      onChanged?.();
    } catch (failure) {
      guard(failure);
    }
  }

  async function remove(group: DocGroup) {
    setBusy(true);
    try {
      await deleteDocGroup(group.group_id);
      setConfirmDelete(null);
      setStatus(`Usunięto grupę ${group.name} wraz z dokumentami.`);
      await reload();
      onChanged?.();
    } catch (failure) {
      guard(failure);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="my-groups">
      <div className="page-header">
        <h2>Moje grupy</h2>
      </div>
      <p className="hint">
        Grupa to zestaw dokumentów, z którego bot korzysta w rozmowie. Grupę wybierzesz w czacie i w
        rozmowie głosowej.
      </p>

      <form className="group-create" onSubmit={(event) => void create(event)}>
        <label>
          Nazwa nowej grupy
          <input
            value={name}
            maxLength={80}
            onChange={(event) => setName(event.target.value)}
            autoComplete="off"
          />
        </label>
        <button type="submit" disabled={busy || !name.trim()}>
          Utwórz grupę
        </button>
      </form>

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
      {groups === null && !error ? (
        <p className="status" role="status">
          Ładuję grupy…
        </p>
      ) : null}

      <ul className="group-list" aria-label="Lista grup">
        {(groups ?? []).map((group) => {
          const canManage = group.access === "admin" || group.access === "owner";
          return (
            <li key={group.group_id} className="group-item">
              <h3>{group.name}</h3>
              <p className="hint">
                {group.group_id} · {ACCESS_LABELS[group.access]}
                {group.group_id === defaultGroup ? " · domyślna" : ""}
              </p>
              <div className="group-actions">
                {group.group_id === defaultGroup ? null : (
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => void makeDefault(group.group_id)}
                    aria-label={`Ustaw grupę ${group.name} jako domyślną`}
                  >
                    Ustaw jako domyślną
                  </button>
                )}
                {canManage && !group.is_default ? (
                  <button
                    type="button"
                    className="secondary"
                    aria-expanded={openMembers === group.group_id}
                    onClick={() =>
                      setOpenMembers(openMembers === group.group_id ? null : group.group_id)
                    }
                    aria-label={`Członkowie grupy ${group.name}`}
                  >
                    Członkowie
                  </button>
                ) : null}
                {isAdmin && !group.is_default ? (
                  <button
                    type="button"
                    className="danger"
                    onClick={() => setConfirmDelete(group.group_id)}
                    aria-label={`Usuń grupę ${group.name}`}
                  >
                    Usuń grupę
                  </button>
                ) : null}
              </div>
              {openMembers === group.group_id ? (
                <GroupMembers
                  group={group}
                  onSessionExpired={onSessionExpired}
                  onError={setError}
                />
              ) : null}
              {confirmDelete === group.group_id ? (
                <div
                  className="group-confirm"
                  role="alertdialog"
                  aria-label="Potwierdzenie usunięcia"
                >
                  <p>
                    Usunięcie grupy „{group.name}” trwale skasuje wszystkie jej dokumenty w
                    Raggerze. Tej operacji nie można cofnąć.
                  </p>
                  <button
                    type="button"
                    className="danger"
                    disabled={busy}
                    onClick={() => void remove(group)}
                  >
                    Potwierdź usunięcie
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    onClick={() => setConfirmDelete(null)}
                  >
                    Anuluj
                  </button>
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
    </main>
  );
}

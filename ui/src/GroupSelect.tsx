import { useEffect, useId, useState } from "react";
import { ApiError, type DocGroup, fetchMyGroups } from "./api";

/** Grupy dostępne dla konta (admin: wszystkie) + domyślna z Ustawień; `null` = ładowanie. */
export function useMyGroups(onSessionExpired?: () => void, reloadKey = 0) {
  const [groups, setGroups] = useState<DocGroup[] | null>(null);
  const [defaultGroup, setDefaultGroup] = useState("simplybot");
  const [failed, setFailed] = useState(false);

  // biome-ignore lint/correctness/useExhaustiveDependencies: reloadKey odświeża listę po zmianie
  useEffect(() => {
    const controller = new AbortController();
    fetchMyGroups()
      .then((result) => {
        if (controller.signal.aborted) return;
        setGroups(result.groups);
        setDefaultGroup(result.default_group);
        setFailed(false);
      })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) onSessionExpired?.();
        else setFailed(true);
      });
    return () => controller.abort();
  }, [onSessionExpired, reloadKey]);

  return { groups, defaultGroup, failed };
}

export function groupLabel(group: DocGroup): string {
  return group.name === group.group_id ? group.name : `${group.name} (${group.group_id})`;
}

/** Wybór grupy dokumentów dla rozmowy lub widoku dokumentów. */
export function GroupSelect({
  groups,
  value,
  onChange,
  disabled,
  label = "Grupa dokumentów",
  className = "group-select",
}: {
  className?: string;
  groups: DocGroup[];
  value: string;
  onChange: (groupId: string) => void;
  disabled?: boolean;
  label?: string;
}) {
  const id = useId();
  return (
    <div className={className}>
      <label htmlFor={id}>{label}</label>
      <select
        id={id}
        value={value}
        disabled={disabled || groups.length === 0}
        onChange={(event) => onChange(event.target.value)}
      >
        {groups.map((group) => (
          <option key={group.group_id} value={group.group_id}>
            {groupLabel(group)}
          </option>
        ))}
      </select>
    </div>
  );
}

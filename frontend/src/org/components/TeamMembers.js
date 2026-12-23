import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/org/context/AuthContext";
import { useLang } from "@/org/context/LangContext";
import api from "@/org/lib/api";

// Contact IDs stay untouched. A separate form value requires a deliberate account choice.
export const accountValue = id => "team:" + id;
export const accountId = value => value?.startsWith("team:") ? value.slice(5) : "";
export const assignment = value => accountId(value)
  ? { assigned_user_id: accountId(value) }
  : { responsible_id: value || null };

export function useTeamMembers() {
  const { user } = useAuth();
  const fr = useLang().lang === "fr";
  const enabled = user.role === "direction";
  const query = useQuery({
    queryKey: ["task-assignees", user.id],
    queryFn: async ({ signal }) => (await api.get("/task-assignees", { signal })).data,
    enabled, gcTime: 0, retry: false,
  });
  const labels = fr ? { collaborator: "Collaborateur", viewer: "Lecture seule" }
    : { collaborator: "Collaborator", viewer: "Read only" };
  const options = enabled && !query.isError ? (query.data || []).map(person => ({
    value: person.id, label: [fr ? "Compte" : "Account", person.name, labels[person.role]].join(" · "),
  })) : [];
  return { enabled, options, failed: query.isError, loading: enabled && query.isPending };
}

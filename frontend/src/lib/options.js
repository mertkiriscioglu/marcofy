import { useApi, useLoad, useWorkspace } from "./workspace";

export function useStaff() {
  const api = useApi();
  const { can } = useWorkspace();
  const { data } = useLoad(async () => (can("member:read") ? (await api.get("/members", { params: { side: "agency" } })).data : []), []);
  return (data || []).filter((m) => m.status === "active" && m.user_id);
}

export function useClients() {
  const api = useApi();
  const { can } = useWorkspace();
  const { data } = useLoad(async () => (can("client:read") ? (await api.get("/clients")).data : []), []);
  return data || [];
}

export function useProjects(clientId) {
  const api = useApi();
  const { can } = useWorkspace();
  const { data } = useLoad(async () => (can("project:read") ? (await api.get("/projects", { params: clientId ? { client_id: clientId } : {} })).data : []), [clientId]);
  return data || [];
}

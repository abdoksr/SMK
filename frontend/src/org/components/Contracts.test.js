import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { toast } from "sonner";
import api from "@/org/lib/api";
import Contracts from "./Contracts";

jest.mock("@/org/lib/api", () => ({
  __esModule: true, default: { get: jest.fn(), post: jest.fn() }, apiError: x => x,
}));
jest.mock("@/org/context/LangContext", () => ({ useLang: () => ({ lang: "fr" }) }));
jest.mock("./DocumentDialog", () => ({ DocumentDialog: () => null }));
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn() } }));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const find = key => document.querySelector('[data-testid="' + key + '"]');
const click = key => act(async () => { find(key).click(); });
const settle = () => act(async () => { await new Promise(resolve => setTimeout(resolve, 25)); });
let host, root, client;
beforeEach(() => {
  jest.resetAllMocks();
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  client = new QueryClient({defaultOptions:{ queries:{ retry:false } }});
  URL.createObjectURL = jest.fn(()=>"blob:test");
  URL.revokeObjectURL = jest.fn();
});
afterEach(async () => {
  await act(async () => root.unmount());
  client.clear();
  host.remove();
});

test.each([
  ["même reçu", "mine", true],
  ["autre aperçu", "other", false],
  ["version sans reçu", undefined, false],
  ["aucune version", null, false],
  ["coupure prolongée puis reconnexion", "mine", true, "offline"],
  ["conflit explicite", "mine", false, "conflict"],
])("réponse perdue après confirmation, %s", async (_, receipt, recovered, scenario = "") => {
  const base = { template: true, fields: ["projet"], versions: [] };
  const doc = { version: 1, created: "2027-01-02", receipt, events: [] };
  api.get.mockResolvedValueOnce({data: base}).mockResolvedValue({
    data:{...base, versions: receipt===null?[]:[doc]},
  });
  if (scenario === "offline") api.get.mockRejectedValueOnce(new Error("network"));
  const failure = scenario === "conflict"
    ? { response: { status: 409, data: { detail: "Nouvel aperçu requis" } } }
    : new Error("network");
  api.post.mockResolvedValueOnce({data:{
    ready:true, used:["projet"], unused:[], values:{projet:"Essai"}, receipt:"mine",
    version:1, ticket:"fake", docx:"YQ==", pdf:"Yg==", expires:Date.now()/1000+900,
  }}).mockRejectedValueOnce(failure);
  await act(async()=>root.render(<QueryClientProvider client={client}>
    <Contracts id="p" project={{name:"Essai"}} />
  </QueryClientProvider>));
  await settle();
  await click("generate-contract");
  expect(find("confirm-contract").disabled).toBe(true);
  await click("accept-contract");
  await click("confirm-contract");
  await settle();
  if (scenario === "offline") {
    expect(find("generate-contract").disabled).toBe(true);
    expect(toast.success).not.toHaveBeenCalled();
    await click("verify-contract");
    await settle();
  }
  expect(api.post.mock.calls.map(([path])=>path)).toEqual([
    "/projects/p/contracts/preview","/projects/p/contracts/confirm",
  ]);
  expect(api.get).toHaveBeenCalledTimes(scenario === "offline" ? 3 : scenario === "conflict" ? 1 : 2);
  if(recovered) {
    expect(toast.success).toHaveBeenCalledWith(expect.stringContaining("V1"));
    expect(find("contract-version-1")).not.toBeNull();
    expect(find("contract-review")).toBeNull();
    expect(host.querySelector('[role="alert"]')).toBeNull();
  } else {
    expect(toast.success).not.toHaveBeenCalled();
    expect(host.querySelector('[role="alert"]')).not.toBeNull();
  }
});

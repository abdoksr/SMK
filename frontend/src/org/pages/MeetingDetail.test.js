import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import { MeetingDetail } from "@/org/pages/Meetings";

jest.mock("@/org/lib/api", () => ({
  __esModule: true,
  default: { get: jest.fn(), put: jest.fn(), post: jest.fn() },
  apiError: (d) => d || "Erreur",
}));
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn() } }));

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

// Fictitious server with optional rejected or lost responses.
let server;
let putPlan;
const deferred = () => { let resolve, reject; const promise = new Promise((a, b) => { resolve = a; reject = b; }); return { promise, resolve, reject }; };

beforeEach(() => {
  server = { id: "m-fictif", title: "Réunion fictive", type: "reunion_client", agenda: "", notes: "", decisions_text: "", actions: [], document_ids: [] };
  putPlan = [];
  api.get.mockImplementation(async (url) => ({ data: url === "/documents" ? [] : { ...server } }));
  api.put.mockImplementation((url, body) => {
    const step = putPlan.shift() || "ok";
    const apply = () => { Object.assign(server, body); return { data: { ...server } }; };
    if (step === "fail") return Promise.reject(new Error("Network Error"));
    if (step === "response-lost") {
      apply();
      return Promise.reject(new Error("Network Error"));
    }
    if (step.promise) return step.promise.then(apply);
    return Promise.resolve(apply());
  });
});

async function settle(rounds = 6) {
  for (let i = 0; i < rounds; i++) await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
}

async function mount(qc, onClose) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = createRoot(host);
  await act(async () => {
    root.render(
      <QueryClientProvider client={qc}><LangProvider>
        <MeetingDetail id="m-fictif" projectName={() => null} onClose={onClose} onChanged={() => {}} />
      </LangProvider></QueryClientProvider>
    );
  });
  await settle();
  return { host, unmount: () => act(async () => root.unmount()) };
}

const $ = (host, id) => host.querySelector(`[data-testid="${id}"]`);
const backdrop = (host) => $(host, "meeting-detail").firstChild;

async function type(el, value) {
  await act(async () => {
    const prototype = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(prototype, "value").set.call(el, value);
    el.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

async function click(el) {
  await act(async () => { el.dispatchEvent(new MouseEvent("click", { bubbles: true })); });
  await settle();
}

test("échec de sauvegarde : aucune fermeture ne perd le brouillon, Réessayer enregistre puis ferme", async () => {
  const onClose = jest.fn();
  const { host, unmount } = await mount(new QueryClient(), onClose);
  putPlan = ["fail", "fail", "fail"];
  await type($(host, "meeting-notes"), "Brouillon fictif important");

  for (const control of [$(host, "close-meeting-detail"), $(host, "modal-close"), backdrop(host)]) {
    await click(control);
    expect(onClose).not.toHaveBeenCalled();
    expect($(host, "meeting-notes").value).toBe("Brouillon fictif important");
    expect($(host, "meeting-notes-status").dataset.status).toBe("error");
    expect($(host, "meeting-notes-retry")).not.toBeNull();
  }
  expect(server.notes).toBe("");

  await type($(host, "meeting-notes"), "Brouillon fictif important, complété");
  await click($(host, "meeting-notes-retry"));
  expect($(host, "meeting-notes-status").dataset.status).toBe("saved");
  expect(server.notes).toBe("Brouillon fictif important, complété");

  await click($(host, "close-meeting-detail"));
  expect(onClose).toHaveBeenCalledTimes(1);
  await unmount();
});

test("frappe pendant une requête lente : la fermeture attend la dernière saisie", async () => {
  const onClose = jest.fn();
  const { host, unmount } = await mount(new QueryClient(), onClose);
  const slow = deferred();
  putPlan = [slow];
  await type($(host, "meeting-notes"), "Premier");
  await click($(host, "close-meeting-detail"));
  expect($(host, "close-meeting-detail").textContent).toBe("Enregistrement…");
  await type($(host, "meeting-notes"), "Premier puis second");
  await click($(host, "modal-close"));
  expect(onClose).not.toHaveBeenCalled();

  await act(async () => slow.resolve());
  await settle();
  expect(api.put.mock.calls.map(([, body]) => body.notes)).toEqual(["Premier", "Premier puis second"]);
  expect(server.notes).toBe("Premier puis second");
  expect(onClose).toHaveBeenCalledTimes(1);
  await unmount();
});

test("réouverture : le texte enregistré est affiché et reste modifiable", async () => {
  const qc = new QueryClient();
  const first = await mount(qc, jest.fn());
  await type($(first.host, "meeting-agenda"), "Ordre du jour fictif");
  await click($(first.host, "close-meeting-detail"));
  await first.unmount();

  const second = await mount(qc, jest.fn());
  const agenda = $(second.host, "meeting-agenda");
  expect(agenda.value).toBe("Ordre du jour fictif");
  await type(agenda, "Ordre du jour fictif modifié");
  await click($(second.host, "close-meeting-detail"));
  expect(server.agenda).toBe("Ordre du jour fictif modifié");
  await second.unmount();
});

test("réponse perdue : réessayer rétablit aussi le texte avant modification", async () => {
  const close = jest.fn();
  const { host, unmount } = await mount(new QueryClient(), close);
  putPlan = ["response-lost"];
  const notes = $(host, "meeting-notes");
  await type(notes, "Texte appliqué sans réponse");
  await click($(host, "close-meeting-detail"));
  expect(server.notes).toBe("Texte appliqué sans réponse");
  expect(close).not.toHaveBeenCalled();

  await type(notes, "");
  await click($(host, "meeting-notes-retry"));
  expect(server.notes).toBe("");
  expect($(host, "meeting-notes-status").dataset.status).toBe("saved");
  await click($(host, "close-meeting-detail"));
  expect(close).toHaveBeenCalledTimes(1);
  await unmount();
});

test("saisie IME : la fermeture attend la validation du texte", async () => {
  const close = jest.fn();
  const { host, unmount } = await mount(new QueryClient(), close);
  const notes = $(host, "meeting-notes");
  const calls = api.put.mock.calls.length;
  await act(async () => notes.dispatchEvent(new CompositionEvent("compositionstart", { bubbles: true })));
  await type(notes, "編");
  await click($(host, "close-meeting-detail"));
  expect(api.put.mock.calls).toHaveLength(calls);
  expect(close).not.toHaveBeenCalled();

  await type(notes, "編集");
  await act(async () => notes.dispatchEvent(new CompositionEvent("compositionend", { bubbles: true, data: "編集" })));
  await click($(host, "close-meeting-detail"));
  expect(server.notes).toBe("編集");
  expect(close).toHaveBeenCalledTimes(1);
  await unmount();
});

test("ajout d’action : Entrée IME ignorée et action suivante conservée", async () => {
  const { host, unmount } = await mount(new QueryClient(), jest.fn());
  const action = $(host, "meeting-new-action");
  const saved = deferred();
  const calls = api.post.mock.calls.length;
  api.post.mockReturnValueOnce(saved.promise);
  await type(action, "Première action");
  await act(async () => action.dispatchEvent(new KeyboardEvent("keydown", {
    key: "Enter", bubbles: true, isComposing: true,
  })));
  expect(api.post.mock.calls).toHaveLength(calls);

  await click($(host, "add-action-btn"));
  expect(api.post).toHaveBeenLastCalledWith("/meetings/m-fictif/actions", { text: "Première action" });
  await type(action, "Action suivante");
  await act(async () => saved.resolve({ data: {} }));
  await settle();
  expect(action.value).toBe("Action suivante");
  await unmount();
});

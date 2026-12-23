import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import api from "@/org/lib/api";
import { LangProvider } from "@/org/context/LangContext";
import SiteVisit from "./SiteVisit";
import { SAVE_DELAY } from "./SiteDraft";
import SiteReserves from "./SiteReserves";
import { DocumentDialog } from "./DocumentDialog";
import { validPrivateLink } from "./DocumentFile";

jest.mock("@/org/lib/api", () => ({
  __esModule: true, default: { get: jest.fn(), put: jest.fn(), post: jest.fn() }, apiError: d => d,
}));
jest.mock("sonner", () => ({ toast: { success: jest.fn(), error: jest.fn() } }));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let host, root, cache, report, close, changed;
const find = id => host.querySelector('[data-testid="' + id + '"]');
const click = async id => act(async () => { find(id).click(); });
const type = async (id, text) => act(async () => {
  const field = find(id);
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(field), "value").set.call(field, text);
  field.dispatchEvent(new Event("input", { bubbles: true }));
});
const advance = async (delay = SAVE_DELAY) => act(async () => { jest.advanceTimersByTime(delay); });
const reply = body => ({ data: { ...report, ...body, final: body.finalize, revision: body.revision + 1 } });
const fixture = () => <SiteVisit id="visit" close={close} changed={changed} />;
async function mount(children = fixture()) {
  await act(async () => root.render(<QueryClientProvider client={cache}><LangProvider>{children}</LangProvider></QueryClientProvider>));
  await advance(5);
}

beforeEach(() => {
  jest.clearAllMocks();
  jest.useFakeTimers();
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  close = jest.fn();
  changed = jest.fn();
  cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  report = { revision: 0, final: false, phase: "Mur", summary: "", participants: "Direction",
    next_date: "", header: { title: "Contrôle fictif", actions: [] }, photos: [], prior: {}, follow: {},
    points: [["before", "a", "Contrôle", "Check"]], checks: { a: { result: "ok", note: "" } }, specialties: [] };
  api.get.mockImplementation(async path => ({ data: path === "/site-templates" ? { items: [] } :
    path === "/projects" ? [] : report }));
  api.put.mockImplementation(async (_url, body) => reply(body));
});
afterEach(async () => {
  await act(async () => root.unmount());
  cache.clear();
  host.remove();
  jest.restoreAllMocks();
  jest.useRealTimers();
});

test("saisie regroupée et sans écrasement pendant la réponse lente du serveur", async () => {
  let release;
  api.put.mockImplementationOnce((_url, body) => new Promise(resolve => { release = () => resolve(reply(body)); }));
  await mount();
  await type("site-phase", "Pein");
  await advance(SAVE_DELAY - 1);
  await type("site-phase", "Peinture");
  expect(api.put).not.toHaveBeenCalled();
  await advance();
  expect(api.put).toHaveBeenCalledTimes(1);
  expect(api.put.mock.calls[0][1]).toMatchObject({ revision: 0, phase: "Peinture", finalize: false });
  expect(find("site-phase").closest("fieldset").disabled).toBe(false);
  await type("site-phase", "Peinture du mur ");
  await advance();
  expect(api.put).toHaveBeenCalledTimes(1);
  await act(async () => release());
  expect(find("site-phase").value).toBe("Peinture du mur ");
  expect(find("site-final").disabled).toBe(true);
  await advance();
  expect(api.put.mock.calls[1][1]).toMatchObject({ revision: 1, phase: "Peinture du mur ", finalize: false });
  expect(find("site-draft-state").textContent).toContain("enregistré");
  expect(find("site-final").disabled).toBe(false);
});

test("fermeture attend les saisies accumulées pendant une sauvegarde", async () => {
  let release;
  api.put.mockImplementationOnce((_url, body) => new Promise(resolve => { release = () => resolve(reply(body)); }));
  await mount();
  await type("site-phase", "Mur A");
  await advance();
  await type("site-summary", "À reprendre");
  await click("modal-close");
  expect(close).not.toHaveBeenCalled();
  await act(async () => release());
  expect(api.put.mock.calls[1][1]).toMatchObject({ revision: 1, summary: "À reprendre", finalize: false });
  expect(close).toHaveBeenCalledTimes(1);
});

test("panne à la fermeture, brouillon conservé, nouvelle tentative explicite", async () => {
  api.put.mockRejectedValueOnce(new Error("offline"));
  await mount();
  await type("site-summary", "À contrôler");
  await click("modal-close");
  expect(close).not.toHaveBeenCalled();
  expect(find("site-summary").value).toBe("À contrôler");
  await advance(5000);
  expect(api.put).toHaveBeenCalledTimes(1);
  await click("site-retry");
  expect(api.put.mock.calls[1][1]).toMatchObject({ summary: "À contrôler", revision: 0 });
  expect(find("site-retry")).toBeNull();
  await click("modal-close");
  expect(close).toHaveBeenCalledTimes(1);
});

test("réponse perdue après écriture reconnue sans doubler la révision", async () => {
  const original = Object.getOwnPropertyDescriptor(window, "crypto");
  Object.defineProperty(window, "crypto", { value: { getRandomValues: bytes => bytes.fill(20) }, configurable: true });
  try {
    api.put.mockImplementationOnce(async (_url, body) => {
      report = reply(body).data;
      throw Error("connection lost after write");
    });
    await mount();
    await type("site-summary", "Contrôle B");
    await advance();
    expect(find("site-retry")).not.toBeNull();
    await click("site-retry");
    expect(api.put).toHaveBeenCalledTimes(1);
    expect(find("site-reload")).toBeNull();
    expect(find("site-draft-state").textContent).toContain("enregistré");
    expect(find("site-pdf").disabled).toBe(false);
  } finally {
    if (original) Object.defineProperty(window, "crypto", original);
    else delete window.crypto;
  }
});

test("conflit avec une validation parallèle, aucune réécriture forcée", async () => {
  api.put.mockRejectedValueOnce({ response: { status: 409, data: { detail: "PV validé" } } });
  await mount();
  await type("site-summary", "Notes locales");
  await advance();
  expect(find("site-summary").value).toBe("Notes locales");
  expect(find("site-save")).toBeNull();
  expect(find("site-final")).toBeNull();
  report = { ...report, revision: 1, final: true, summary: "Verrouillé" };
  jest.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  await click("site-reload");
  expect(find("site-summary").value).toBe("Notes locales");
  await click("site-reload");
  await advance(10000);
  expect(find("site-summary").value).toBe("Verrouillé");
  expect(find("download-final-report")).not.toBeNull();
  expect(api.put).toHaveBeenCalledTimes(1);
});

test("une lecture seule ne sauvegarde rien et ne signe aucun PV", async () => {
  await mount(<SiteVisit id="visit" close={close} changed={changed} readOnly />);
  await advance(10000);
  await click("modal-close");
  expect(api.put).not.toHaveBeenCalled();
  expect(find("site-save")).toBeNull();
  expect(find("site-final")).toBeNull();
});

test("les photos connues sont conservées sans renvoyer leurs données binaires", async () => {
  report.photos = [{ image: "AAA", digest: "a".repeat(64), marks: [], caption: "Ma photo", target: "a" }];
  await mount();
  await type("photo-caption", "Rive");
  await advance();
  expect(api.put.mock.calls[0][1].photos[0]).toMatchObject({ image: "", caption: "Rive" });
  expect(host.querySelector("img").src).toBe("data:image/jpeg;base64,AAA");
  jest.spyOn(window, "confirm").mockReturnValue(true);
  await type("note-a", "Légende");
  await click("site-save");
  await click("site-final");
  expect(host.querySelector("img").src).toBe("data:image/jpeg;base64,AAA");
  expect(find("site-save")).toBeNull();
});

test("les réserves clôturées conservent le lien vers le PV de levée", async () => {
  const openVisit = jest.fn();
  api.get.mockResolvedValueOnce({ data: [{ id: "a", closed: true, date: "2026-01-01", label: "Mur", events: [
    { status: "opened", visit_id: "from", note: "Reprise mur" },
    { status: "closed", visit_id: "to", note: "Levée vérifiée", photo_count: 1 },
  ] }] });
  await mount(<SiteReserves projectId="proj" openVisit={openVisit} />);
  expect(find("site-reserves-open").textContent).toContain("0");
  await click("site-reserves-closed");
  expect(host.textContent).toContain("Levée vérifiée");
  expect(host.textContent).toContain("1 photo");
  await click("site-source-to-a");
  expect(openVisit).toHaveBeenCalledWith("to");
});

test("fichier trop lourd conservé hors de SMK via lien privé valide, sans envoi de pièce", async () => {
  api.post.mockResolvedValueOnce({ data: { id: "doc" } });
  await mount(<DocumentDialog initialTitle="Plan" onClose={jest.fn()} onCreated={jest.fn()} />);
  const input = find("document-file");
  expect(input.accept).toContain(".pln");
  await act(async () => {
    Object.defineProperty(input, "files", { value: [{ size: 12000001, name: "Plan.pln" }] });
    input.dispatchEvent(new Event("change", { bubbles: true }));
  });
  expect(find("submit-document").disabled).toBe(true);
  for (const link of ["http://studio.test", "https://user@studio.test", "https://studio.test:98765", "javascript:bad"]) {
    expect(validPrivateLink(link)).toBe(false);
  }
  await type("document-link-input", "https://studio.test/plan");
  await click("submit-document");
  expect(api.post).toHaveBeenCalledWith("/documents", expect.objectContaining({
    external_link: "https://studio.test/plan", awaiting_file: false,
  }));
  expect(api.put).not.toHaveBeenCalled();
});

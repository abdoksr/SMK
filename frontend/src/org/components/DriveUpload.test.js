import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { LangProvider } from "@/org/context/LangContext";
import api from "@/org/lib/api";
import { ProjectFolders } from "./ProjectFolders";

jest.mock("@/org/lib/api", () => ({
  __esModule: true, default: { get: jest.fn(), post: jest.fn(), put: jest.fn() },
}));
jest.mock("react-router-dom", () => ({
  Link: ({ to, ...props }) => <a href={to} {...props} />,
}), { virtual: true });
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const path = "/projects/villa/drive/uploads";
const id = "82df60a2-091c-40d0-a45e-da1d7de12068";
const meta = {
  id, folder: "aps", title: "Étage", category: "dwg", name: "Étage.dwg", size: 9,
  sha256: "93584c75ee588ea57840965c12bb2c2d0c73ba00ce9ebfec62dc84141c578559",
};
const file = (content = "AC10ABCDE") => new File([content], meta.name);
const job = offset => ({ ...meta, offset, complete: offset === 9 });
const find = key => document.querySelector('[data-testid="drive-upload-' + key + '"]');
const tick = async () => act(async () => { await new Promise(resolve => setTimeout(resolve, 10)); });
const click = async key => act(async () => { find(key).click(); });
const network = async name => act(async () => { window.dispatchEvent(new Event(name)); });
const choose = async supplied => act(async () => {
  const picker = find("file");
  Object.defineProperty(picker, "files", { configurable: true, value: [supplied] });
  picker.dispatchEvent(new Event("change", { bubbles: true }));
});
async function until(condition) {
  for (let n = 0; n < 50 && !condition(); n++) await tick();
  expect(Boolean(condition())).toBe(true);
}

const initialCrypto = Object.getOwnPropertyDescriptor(globalThis, "crypto");
let root, qc, host, onSelect, options;
beforeEach(() => {
  jest.resetAllMocks();
  Object.defineProperty(globalThis, "crypto", { configurable: true, value: { randomUUID: () => id } });
  options = { state: "ready", chunk_size: 4, max_size: 12, extensions: ["dwg", "pln"], pending: [] };
  api.get.mockResolvedValue({ data: options });
  api.post.mockResolvedValue({ data: job(0) });
  api.put.mockImplementation(async (_, blob, request) => ({ data: job(request.params.offset + blob.size) }));
  onSelect = jest.fn();
  qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});
afterEach(async () => {
  await act(async () => root.unmount());
  qc.clear();
  host.remove();
  if (initialCrypto) Object.defineProperty(globalThis, "crypto", initialCrypto);
  else delete globalThis.crypto;
  localStorage.clear();
});
async function mount(direction = true) {
  await act(async () => root.render(<QueryClientProvider client={qc}><LangProvider>
    <ProjectFolders projectId="villa" selected="aps" direction={direction} generated={{}}
      onSelect={onSelect} records={[]} />
  </LangProvider></QueryClientProvider>));
  if (direction) {
    await click("open");
    await until(() => find("file") || !!host.querySelector('a[href="?tab=overview"]'));
  }
}

test("l’accès direction est nécessaire avant toute demande Drive", async () => {
  await mount(false);
  expect(find("open")).toBeNull();
  expect(api.get).not.toHaveBeenCalled();
});

test("Drive indisponible, accès à la configuration et alternative privée en anglais", async () => {
  localStorage.setItem("smk_lang", "en");
  options.state = "disabled";
  await mount();
  expect(host.textContent).toContain("private HTTPS link");
  expect(find("file")).toBeNull();
  expect(api.post).not.toHaveBeenCalled();
});

test("préparation, empreinte complète, envoi séquentiel borné et rafraîchissement des documents", async () => {
  qc.setQueryData(["documents", "villa"], []);
  await mount();
  expect(api.get).toHaveBeenCalledWith(path, expect.any(Object));
  expect(find("folder").value).toBe("aps");
  await choose(file("AC10ABCDE1234"));
  expect(find("start").disabled).toBe(true);
  await choose(new File(["AC10"], "fichier.exe"));
  expect(find("start").disabled).toBe(true);
  await choose(file());
  expect(api.post).not.toHaveBeenCalled();
  await click("start");
  await until(() => find("success"));
  expect(api.post).toHaveBeenCalledWith(path, meta, expect.any(Object));
  expect(api.put.mock.calls.map(([url, blob, req]) => [url, blob.size, req.params.offset])).toEqual([
    [path + "/" + id, 4, 0], [path + "/" + id, 4, 4], [path + "/" + id, 1, 8],
  ]);
  expect(api.put.mock.calls[0][2].headers["Content-Type"]).toBe("application/octet-stream");
  expect(onSelect).toHaveBeenCalledWith("aps");
  expect(qc.getQueryState(["documents", "villa"]).isInvalidated).toBe(true);
  expect(Object.keys(localStorage)).toEqual(["smk_lang"]);
  expect(sessionStorage.length).toBe(0);
});

test("la reprise après fermeture vérifie le contenu même à nom et taille identiques", async () => {
  const resume = { ...job(4), id: "8314f0aa-400c-4863-b3b3-a950505d0a7b" };
  options.pending.push(resume);
  api.post.mockResolvedValue({ data: { ...resume, offset: 8 } });
  api.put.mockResolvedValue({ data: { ...resume, offset: 9, complete: true } });
  await mount();
  await click("pending");
  expect(find("progress").value).toBe(4);
  await choose(file("AC10XBCDE"));
  await click("start");
  await until(() => host.querySelector('[role="alert"]'));
  expect(api.post).not.toHaveBeenCalled();
  await choose(file());
  await click("start");
  await until(() => find("success"));
  expect(api.post.mock.calls[0][1].id).toBe(resume.id);
  expect(api.put).toHaveBeenCalledTimes(1);
  expect(api.put.mock.calls[0][2].params.offset).toBe(8);
});

test.each(["pause", "offline"])("%s interrompt le dépôt sans erreur tardive, reprise sur le serveur", async reason => {
  let late;
  api.put.mockImplementationOnce(() => new Promise(resolve => { late = resolve; }));
  await mount();
  await choose(file());
  await click("start");
  await until(() => late);
  const signal = api.put.mock.calls[0][2].signal;
  if (reason === "pause") await click("pause");
  else {
    await network("offline");
    expect(find("start").disabled).toBe(true);
    await network("online");
  }
  expect(signal.aborted).toBe(true);
  await act(async () => late({ data: job(9) }));
  expect(find("success")).toBeNull();
  expect(onSelect).not.toHaveBeenCalled();
  api.post.mockResolvedValue({ data: job(4) });
  await click("start");
  await until(() => find("success"));
  expect(api.put.mock.calls.map(([, , req]) => req.params.offset)).toEqual([0, 4, 8]);
  expect(api.post.mock.calls[0][1]).toEqual(api.post.mock.calls[1][1]);
});

test("un décalage non confirmé ne déclenche ni répétition sans fin ni faux succès", async () => {
  api.put.mockResolvedValue({ data: job(0) });
  await mount();
  await choose(file());
  await click("start");
  await until(() => host.querySelector('[role="alert"]'));
  expect(api.put).toHaveBeenCalledTimes(1);
  expect(onSelect).not.toHaveBeenCalled();
  expect(find("success")).toBeNull();
});

test("une réponse perdue après dépôt est récupérée sans nouvelle copie ni divulgation d’erreur", async () => {
  api.put.mockRejectedValueOnce(new Error("ne pas exposer"));
  await mount();
  await choose(file());
  await click("start");
  await until(() => host.querySelector('[role="alert"]'));
  expect(host.textContent).not.toContain("ne pas exposer");
  api.post.mockResolvedValue({ data: { ...job(9), url: "https://drive.google.com.evil.example/file/abc" } });
  await click("start");
  await until(() => find("success"));
  expect(find("success").querySelector("a")).toBeNull();
  expect(api.put).toHaveBeenCalledTimes(1);
  expect(onSelect).toHaveBeenCalledTimes(1);
});

test("un dépôt identique reprend l’identifiant existant retourné par le serveur", async () => {
  const existing = "d317e819-a3ab-48ef-b7c1-f52141bb9922";
  api.post.mockResolvedValue({ data: { ...job(8), id: existing } });
  api.put.mockResolvedValue({ data: { ...job(9), id: existing } });
  await mount();
  await choose(file());
  await click("start");
  await until(() => find("success"));
  expect(api.put.mock.calls[0][0]).toBe(path + "/" + existing);
  expect(api.put.mock.calls[0][2].params.offset).toBe(8);
});

test.each([{ id: "../invalid" }, { folder: "3d" }, { title: "Autre" }, { category: "photographie" }])(
  "l’incohérence du dépôt est bloquée avant tout envoi de fichier (%p)", async changes => {
    api.post.mockResolvedValue({ data: { ...job(0), ...changes } });
    await mount();
    await choose(file());
    await click("start");
    await until(() => host.querySelector('[role="alert"]'));
    expect(api.put).not.toHaveBeenCalled();
    expect(onSelect).not.toHaveBeenCalled();
  });

test("un dépôt déjà terminé est reconnu dès la reprise sans renvoyer le fichier", async () => {
  const existing = "c80130a0-7496-4845-bdb5-1a01d3235678";
  api.post.mockResolvedValue({ data: { ...job(9), id: existing, url: "https://drive.google.com/file/d/sample/view" } });
  await mount();
  await choose(file());
  await click("start");
  await until(() => find("success"));
  expect(find("success").querySelector("a").getAttribute("href")).toBe("https://drive.google.com/file/d/sample/view");
  expect(api.put).not.toHaveBeenCalled();
  expect(onSelect).toHaveBeenCalledWith("aps");
});

test("un fichier PLN destiné au dossier 3D propose une maquette et conserve la catégorie choisie", async () => {
  await mount();
  await act(async () => {
    find("folder").value = "3d";
    find("folder").dispatchEvent(new Event("change", { bubbles: true }));
  });
  await choose(new File(["ROF FDB xyz"], "villa.pln"));
  expect(find("category").value).toBe("maquette_3d");
  await act(async () => {
    find("category").value = "rendu_3d";
    find("category").dispatchEvent(new Event("change", { bubbles: true }));
  });
  await choose(new File(["ROF FDB abc"], "maison.pln"));
  expect(find("category").value).toBe("rendu_3d");
  expect(find("title").value).toBe("maison");
});

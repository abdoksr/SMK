import { act } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import Comptabilite from "./Comptabilite";
import Fiscalite from "./Fiscalite";

jest.mock("@/finance/lib/api", () => ({ api: {}, formatApiErrorDetail: s => s }));
jest.mock("sonner", () => ({ toast: { success: jest.fn() } }));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

let host, root, client;
beforeEach(() => {
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity, retry: false } } });
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  client.clear();
});

async function show(path, data, page) {
  client.setQueryData([path], data);
  await act(async () => root.render(<QueryClientProvider client={client}>{page}</QueryClientProvider>));
}

test("les dépenses du cabinet et les catégories libres apparaissent dans le détail annuel", async () => {
  await show("/comptabilite", {
    annee: 2026, resultat: {
      chiffre_affaires: 100, charges_externes: 0, charges_personnel: 0, charges_diverses: 0,
      charges_autres: 20.5, depenses_ht: 20.5, dotations_amortissements: 0, resultat_net: 79.5,
      depenses_par_categorie: [{ categorie: "Rokhas", ht: 10 }, { categorie: "Relevés 3D", ht: 10.5 }],
    },
    bilan: { actif: {}, passif: {} }, recettes: [], depenses_journal: [],
  }, <Comptabilite />);
  const detail = host.querySelector('[data-testid="account-expenses"]');
  expect(detail.open).toBe(true);
  for (const value of ["Rokhas", "Relevés 3D", "20,50 DH"]) expect(detail.textContent).toContain(value);
  expect(host.textContent).toContain("79,50 DH");
});

test("la simulation IS reprend le résultat de gestion en précisant sa portée", async () => {
  await show("/fiscalite", {
    annee: 2026, settings: {}, charges_sociales: {}, tva: { rows: [] },
    is: { resultat_net: 79.5, montant: 7.95, taux_effectif: 10 },
  }, <Fiscalite />);
  const tab = host.querySelector('[data-testid="tab-is"]');
  await act(async () => tab.dispatchEvent(new MouseEvent("mousedown", { bubbles: true, button: 0 })));
  expect(host.textContent).toContain("79,50 DH");
  expect(host.textContent).toContain("avant tout retraitement fiscal");
  expect(host.querySelector('[data-testid="is-montant"]').textContent).toBe("7,95 DH");
});

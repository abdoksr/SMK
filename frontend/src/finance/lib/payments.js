// Convert fixed-point decimal amounts separately before adding a previous
// payment back in. This keeps a remaining balance of exactly 0.01 payable.
function cents(value) {
  const parts = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(String(value));
  if (!parts) return null;
  const result = Number(parts[2] + (parts[3] || "").padEnd(2, "0"));
  if (!Number.isSafeInteger(result)) return null;
  return parts[1] ? -result : result;
}

export function availableCents(invoice, editing) {
  if (!invoice) return null;
  const balance = cents(invoice.solde_du);
  const original = editing?.facture_id === invoice.id ? cents(editing.montant) : 0;
  if (balance === null || original === null || !Number.isSafeInteger(balance + original)) return null;
  return balance + original;
}

export function paymentError(invoice, amount, editing) {
  if (!invoice) return "Sélectionnez une facture existante.";
  const requested = cents(amount);
  if (requested === null || requested <= 0) return "Indiquez un montant positif avec au plus deux décimales.";
  const available = availableCents(invoice, editing);
  if (available === null) return "Le solde est indisponible. Rechargez les factures.";
  if (available <= 0) return "Cette facture est déjà réglée.";
  if (requested > available) return "Le montant dépasse le solde de la facture.";
  return "";
}

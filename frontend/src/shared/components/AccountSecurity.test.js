import { act } from "react";
import { createRoot } from "react-dom/client";
import { AuthProvider as FinanceAuth, useAuth as useFinance } from "@/finance/context/AuthContext";
import { AuthProvider as OrgAuth, useAuth as useOrg } from "@/org/context/AuthContext";
import { api as finance } from "@/finance/lib/api";
import org from "@/org/lib/api";
import SignIn from "./SignIn";
import AccountSecurity from "./AccountSecurity";

jest.mock("@/org/lib/api", () => ({
  __esModule: true, default: { get: jest.fn(), post: jest.fn() },
}));
jest.mock("@/finance/lib/api", () => ({
  api: { get: jest.fn(), post: jest.fn() }, formatApiErrorDetail: jest.fn(),
}));
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const find = id => document.querySelector('[data-testid="' + id + '"]');
const click = async id => act(async () => { find(id).click(); });
const fill = async (id, value) => act(async () => {
  const input = find(id);
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
});
const email = "test@example.org";
const password = "test-only-password";
const status = { mfa_enabled: false, mfa_available: true, backup_codes_remaining: 0, recovery_codes_remaining: 0 };
const setupKey = "SAMPLE-TEST-VALUE";
const signIn = jest.fn();
const mount = async ui => act(async () => root.render(ui));
function FinanceLogin() {
  return <SignIn portal="finance" api={finance} login={useFinance().login} onAuthenticated={signIn} />;
}
function OrgLogin() {
  return <SignIn portal="org" api={org} login={useOrg().login} onAuthenticated={signIn} lang="en" />;
}

let root, host;
beforeEach(() => {
  jest.resetAllMocks();
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});
afterEach(async () => {
  await act(async () => root.unmount());
  host.remove();
  sessionStorage.clear();
  localStorage.clear();
  jest.useRealTimers();
});

for (const [portal, api, field] of [["org", org, "token"], ["finance", finance, "access_token"]]) {
  test(portal + " · le défi 2FA ne crée aucune session avant le second facteur", async () => {
    api.post.mockResolvedValueOnce({ data: { mfa_required: true } })
      .mockRejectedValueOnce({ response: { status: 403, data: { detail: "sensitive-trace" } } })
      .mockResolvedValueOnce({ data: { user: { email }, [field]: "test-session" } });
    await mount(portal === "org" ? <OrgAuth><OrgLogin /></OrgAuth> : <FinanceAuth><FinanceLogin /></FinanceAuth>);
    await fill("login-email", email);
    await fill("login-password", password);
    await click("login-submit");
    expect(api.post).toHaveBeenCalledWith("/auth/login", { email, password }, expect.anything());
    expect(find("login-password")).toBeNull();
    expect(sessionStorage.length).toBe(0);
    expect(signIn).not.toHaveBeenCalled();
    await fill("login-otp", "123456");
    await click("login-submit");
    expect(find("login-error").textContent).not.toContain("sensitive-trace");
    expect(find("login-otp").value).toBe("");
    expect(sessionStorage.length).toBe(0);
    await fill("login-otp", "SAMPLE-BACKUP");
    await click("login-submit");
    expect(api.post).toHaveBeenLastCalledWith("/auth/login", { email, password, otp: "SAMPLE-BACKUP" }, expect.anything());
    expect(signIn).toHaveBeenCalledTimes(1);
    expect(sessionStorage.length).toBe(1);
    expect(sessionStorage.getItem("smk_" + portal + "_token")).toBe("test-session");
    expect(localStorage.length).toBe(0);
  });

  test(portal + " · récupération avec code hors ligne, facteur séparé et contrôle en octets", async () => {
    api.post.mockResolvedValue({ data: { ok: true } });
    await mount(<SignIn portal={portal} login={signIn} api={api} />);
    await click("login-forgot");
    await fill("login-email", email);
    await fill("reset-code", "password-recovery");
    await fill("login-otp", "second-factor");
    await fill("security-new", "é".repeat(37));
    await fill("security-repeat", "é".repeat(37));
    await click("reset-submit");
    expect(api.post).not.toHaveBeenCalled();
    await fill("security-new", password);
    await click("reset-submit");
    expect(api.post).not.toHaveBeenCalled();
    await fill("security-repeat", password);
    await click("reset-submit");
    expect(api.post).toHaveBeenCalledWith("/auth/reset-password", {
      email, new_password: password, recovery_code: "password-recovery", otp: "second-factor",
    }, expect.anything());
    expect(signIn).not.toHaveBeenCalled();
    expect(find("login-password").value).toBe("");
    expect(find("reset-code")).toBeNull();
    expect(find("reset-success")).not.toBeNull();
    expect(sessionStorage.length + localStorage.length).toBe(0);
  });

  test(portal + " · activation manuelle, codes éphémères, aucun lien ni stockage", async () => {
    api.get.mockResolvedValue({ data: status });
    api.post.mockResolvedValueOnce({ data: { secret: setupKey, expires_in: 600, uri: "otpauth://never-render" } })
      .mockResolvedValueOnce({ data: { backup_codes: ["sample-backup-A", "sample-backup-B"] } });
    await mount(<AccountSecurity api={api} portal={portal} email={email} />);
    await click("security-setup");
    await fill("security-current", password);
    await click("security-submit");
    expect(api.post).toHaveBeenCalledWith("/auth/security/mfa/setup", { current_password: password }, expect.anything());
    expect(find("security-secret").textContent).toBe(setupKey);
    expect(host.innerHTML).not.toContain("otpauth:");
    expect(host.querySelector("a, img")).toBeNull();
    await fill("security-otp", "012345");
    await click("security-submit");
    expect(api.post).toHaveBeenLastCalledWith("/auth/security/mfa/confirm",
      { current_password: password, otp: "012345" }, expect.anything());
    expect(find("security-secret")).toBeNull();
    expect(find("security-backup-code").textContent).toBe("sample-backup-A");
    await click("security-codes-done");
    expect(host.textContent).not.toContain("sample-backup");
    expect(sessionStorage.length + localStorage.length).toBe(0);
  });
}

test("configuration indisponible et secret expiré, le mot de passe reste modifiable", async () => {
  jest.useFakeTimers();
  org.get.mockResolvedValueOnce({ data: { ...status, mfa_available: false } }).mockResolvedValue({ data: status });
  org.post.mockResolvedValue({ data: { secret: setupKey, expires_in: 600 } });
  await mount(<AccountSecurity api={org} portal="org" lang="en" email={email} />);
  expect(find("security-setup")).toBeNull();
  await click("security-password");
  await click("security-cancel");
  await click("security-setup");
  await fill("security-current", password);
  await click("security-submit");
  expect(find("security-secret")).not.toBeNull();
  await act(async () => jest.advanceTimersByTime(600001));
  expect(find("security-secret")).toBeNull();
  expect(find("security-current").value).toBe("");
  expect(host.textContent).toContain("expired");
});

test.each([
  ["password", "/password"], ["disable", "/mfa/disable"], ["revoke", "/revoke"],
  ["backup", "/mfa/codes"], ["recovery", "/recovery-codes"],
])("action protégée %s, ancien mot de passe et second facteur requis", async (kind, path) => {
  org.get.mockResolvedValue({ data: { ...status, mfa_enabled: true } });
  org.post.mockResolvedValue({ data: { ok: true, backup_codes: ["backup"], recovery_codes: ["recovery"] } });
  await mount(<AccountSecurity api={org} portal="org" email={email} />);
  await click("security-" + kind);
  await fill("security-current", password);
  const body = { current_password: password, otp: "654321" };
  if (kind === "password") {
    body.new_password = "different-test-password";
    await fill("security-new", body.new_password);
    await fill("security-repeat", body.new_password);
  }
  await click("security-submit");
  expect(org.post).not.toHaveBeenCalled();
  await fill("security-otp", body.otp);
  await click("security-submit");
  expect(org.post).toHaveBeenCalledWith("/auth/security" + path, body, expect.anything());
  if (["backup", "recovery"].includes(kind)) expect(find("security-" + kind + "-code").textContent).toBe(kind);
  else expect(find("security-notice")).not.toBeNull();
});

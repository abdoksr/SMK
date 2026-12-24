"""Local-only password, second factor and recovery acceptance for both SMK portals."""
import base64
import hmac
import secrets
import time


def _code(seed):
    """RFC 6238 interoperability check for the ephemeral test enrollment only."""
    key = base64.b32decode(seed)
    digest = hmac.digest(key, (int(time.time()) // 30).to_bytes(8, "big"), "sha1")
    start = digest[-1] & 15
    value = int.from_bytes(digest[start:start + 4], "big") & 0x7fffffff
    return f"{value % 1_000_000:06d}"


def _check_portal(context, web, portal, email, initial):
    target = web + "/" + portal + "/security"
    tabs = [context.new_page(), context.new_page()]
    primary, other = tabs
    step = "sign-in"

    def login(tab, password, backup=None):
        tab.goto(target)
        field = tab.get_by_test_id
        field("login-email").fill(email)
        field("login-password").fill(password)
        field("login-submit").click()
        if backup:
            field("login-otp").fill(backup)
            field("login-submit").click()
        field("security-settings").wait_for()
        assert tab.url == target

    def action(kind, password, backup=None, new=None):
        find("security-" + kind).click()
        find("security-current").fill(password)
        if new:
            find("security-new").fill(new)
            find("security-repeat").fill(new)
        if backup:
            find("security-otp").fill(backup)
        find("security-submit").click()

    def codes(kind, count):
        node = find("security-" + kind + "-code")
        find("security-codes").wait_for()
        results = node.all_text_contents()
        assert len(results) == count == len(set(results))
        find("security-codes-done").click()
        find("security-settings").wait_for()
        assert not node.count()
        return results

    try:
        for tab in tabs:
            tab.set_default_timeout(10000)
            tab.set_viewport_size({"width": 390, "height": 844})
            tab.route("**/*", lambda route: route.continue_() if route.request.url.startswith(
                (web + "/", "http://127.0.0.1:8121/", "data:", "blob:")) else route.abort())
        find = primary.get_by_test_id
        login(primary, initial)
        step = "enable MFA"
        action("setup", initial)
        find("security-otp").fill(_code(find("security-secret").inner_text()))
        find("security-submit").click()
        backup = codes("backup", 8)
        step = "challenge and revoke other session"
        login(other, initial, backup[0])
        action("revoke", initial, backup[1])
        find("security-settings").wait_for()
        other.reload()
        other.get_by_test_id("login-email").wait_for()
        step = "change password and renew backup codes"
        changed = secrets.token_urlsafe(26)
        action("password", initial, backup[2], changed)
        find("security-settings").wait_for()
        action("backup", changed, backup[3])
        backup = codes("backup", 8)
        step = "generate password recovery codes"
        action("recovery", changed, backup[0])
        recovery = codes("recovery", 4)
        step = "forgotten password with separate recovery and MFA codes"
        reset = secrets.token_urlsafe(26)
        field = other.get_by_test_id
        field("login-forgot").click()
        field("login-email").fill(email)
        field("reset-code").fill(recovery[0])
        field("security-new").fill(reset)
        field("security-repeat").fill(reset)
        field("login-otp").fill(backup[1])
        field("reset-submit").click()
        field("reset-success").wait_for()
        primary.reload()
        find("login-email").wait_for()
        step = "verify new password and disable MFA"
        login(primary, reset, backup[2])
        action("disable", reset, backup[3])
        find("security-setup").wait_for()
        assert primary.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        print(f"OK · {portal} mobile MFA, revocation, password change, recovery and sign-in", flush=True)
    except Exception:
        # Do not log a Playwright trace containing form values or a setup key.
        raise AssertionError(f"Security browser check failed in {portal} at {step}") from None
    finally:
        for tab in tabs:
            tab.close()


def exercise_security(page, web, email, org_password, finance_password):
    """Call last, after all other scenarios, on studio_browser's isolated fixture."""
    if web != "http://127.0.0.1:3121" or email != "recette@example.org":
        raise ValueError("Local studio_browser fixtures only")
    for portal, password in (("org", org_password), ("finance", finance_password)):
        with page.context.browser.new_context() as context:
            _check_portal(context, web, portal, email, password)

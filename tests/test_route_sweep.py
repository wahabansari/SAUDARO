"""Route-by-route checks for the "done when" list: every URL is classified, and each class is probed."""

import re
from typing import Any

import pytest

from tests.apihelpers import PASSWORD, Api

UUID = "11111111-1111-1111-1111-111111111111"


@pytest.fixture(autouse=True)
def _roomy_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    """Some probes invite a second person; the starter plan's one seat is tested in test_m5_growth.py."""

    async def no_limit(*_args: Any, **_kwargs: Any) -> None:
        return None

    monkeypatch.setattr("saudaro_api.entitlements.check_seats", no_limit)


PUBLIC = {
    ("POST", "/v1/auth/signup"),
    ("POST", "/v1/auth/password-check"),
    ("POST", "/v1/auth/verify-email"),
    ("POST", "/v1/auth/resend-verification"),
    ("POST", "/v1/auth/login"),
    ("POST", "/v1/auth/refresh"),
    ("POST", "/v1/auth/forgot-password"),
    ("POST", "/v1/auth/reset-password"),
    ("GET", "/v1/fx-rates"),
    ("GET", "/v1/health"),
    ("GET", "/v1/invitations/preview"),
    ("POST", "/v1/invitations/accept"),
    ("POST", "/v1/auth/recovery"),
}
ANY_MEMBER = {  # any signed-in user
    ("POST", "/v1/auth/logout"),
    ("POST", "/v1/auth/change-password"),
    ("GET", "/v1/security/overview"),
    ("POST", "/v1/security/mfa/enroll"),
    ("POST", "/v1/security/mfa/verify-enrollment"),
    ("POST", "/v1/security/mfa/verify"),
    ("POST", "/v1/security/mfa/disable"),
    ("POST", "/v1/security/recovery-codes"),
    ("GET", "/v1/security/events"),
    ("GET", "/v1/security/sessions"),
    ("POST", "/v1/security/sessions/revoke-others"),
    ("GET", "/v1/me"),
    ("PATCH", "/v1/me"),
    ("POST", "/v1/me/avatar"),
    ("GET", "/v1/me/notification-preferences"),
    ("PUT", "/v1/me/notification-preferences"),
    ("GET", "/v1/company"),
    ("GET", "/v1/company/members"),
}
OWNER_OR_ADMIN = {
    ("GET", "/v1/company/security"),
    ("PUT", "/v1/company"),
    ("POST", "/v1/company/reveal-numbers"),
    ("POST", "/v1/company/invitations"),
    ("GET", "/v1/company/invitations"),
    ("DELETE", "/v1/company/invitations/{invitation_id}"),
    ("DELETE", "/v1/company/members/{user_id}"),
}
OWNER_ONLY = {("PATCH", "/v1/company/members/{user_id}"), ("PATCH", "/v1/company/security")}
# Module 2. Readable by a guest or a signed-in user; the answer is shaped by who asks.
BROWSE = {
    ("GET", "/v1/categories"),
    ("GET", "/v1/categories/{slug}"),
    ("GET", "/v1/home"),
    ("GET", "/v1/verification/levels"),
    ("GET", "/v1/products"),
    ("GET", "/v1/products/{store_slug}/{product_slug}"),
    ("POST", "/v1/products/{store_slug}/{product_slug}/view"),
    ("GET", "/v1/stores"),
    ("GET", "/v1/stores/{slug}"),
    ("GET", "/v1/stores/{slug}/passport"),
    ("GET", "/v1/stores/{slug}/products"),
    ("GET", "/v1/stores/{slug}/reviews"),
    # Module 3: the public RFQ board and private links. A guest sees public fields only.
    ("GET", "/v1/board"),
    ("GET", "/v1/board/{number}"),
    ("GET", "/v1/board/{number}/attachments/{attachment_id}/link"),
    ("GET", "/v1/rfqs/link/{token}"),
}
ENGAGE = {  # any signed-in user
    ("GET", "/v1/me/compare"),
    ("PUT", "/v1/me/compare"),
    ("DELETE", "/v1/me/compare"),
    ("GET", "/v1/me/saved/products"),
    ("PUT", "/v1/me/saved/products/{product_id}"),
    ("DELETE", "/v1/me/saved/products/{product_id}"),
    ("GET", "/v1/me/saved/stores"),
    ("PUT", "/v1/me/saved/stores/{slug}"),
    ("DELETE", "/v1/me/saved/stores/{slug}"),
    ("GET", "/v1/products/{store_slug}/{product_slug}/tiers"),
    ("POST", "/v1/products/{store_slug}/{product_slug}/documents/{document_id}/link"),
    ("POST", "/v1/reports"),
}
STORE = {  # members of a company that has a store (importer-only companies get 403)
    ("GET", "/v1/store"),
    ("POST", "/v1/store"),
    ("PATCH", "/v1/store"),
    ("POST", "/v1/store/publish"),
    ("POST", "/v1/store/unpublish"),
    ("POST", "/v1/store/logo"),
    ("POST", "/v1/store/cover"),
    ("GET", "/v1/store/stats"),
    ("GET", "/v1/store/certificates"),
    ("POST", "/v1/store/certificates"),
    ("DELETE", "/v1/store/certificates/{certificate_id}"),
    ("GET", "/v1/store/products"),
    ("POST", "/v1/store/products"),
    ("GET", "/v1/store/products/{product_id}"),
    ("PATCH", "/v1/store/products/{product_id}"),
    ("DELETE", "/v1/store/products/{product_id}"),
    ("POST", "/v1/store/products/{product_id}/publish"),
    ("POST", "/v1/store/products/{product_id}/unpublish"),
    ("PUT", "/v1/store/products/{product_id}/tiers"),
    ("PUT", "/v1/store/products/{product_id}/specs"),
    ("POST", "/v1/store/products/{product_id}/images"),
    ("PUT", "/v1/store/products/{product_id}/images/order"),
    ("DELETE", "/v1/store/products/{product_id}/images/{image_id}"),
    ("POST", "/v1/store/products/{product_id}/documents"),
    ("DELETE", "/v1/store/products/{product_id}/documents/{document_id}"),
}
VERIFICATION = {  # owner or admin of any company
    ("GET", "/v1/store/verification"),
    ("POST", "/v1/store/verification/applications"),
    ("POST", "/v1/store/verification/applications/{application_id}/documents"),
    ("DELETE", "/v1/store/verification/applications/{application_id}/documents/{document_id}"),
    ("POST", "/v1/store/verification/applications/{application_id}/submit"),
    ("POST", "/v1/store/verification/applications/{application_id}/withdraw"),
}
STAFF = {
    ("GET", "/v1/staff/applications"),
    ("GET", "/v1/staff/applications/{application_id}"),
    ("POST", "/v1/staff/applications/{application_id}/decision"),
    ("POST", "/v1/staff/applications/{application_id}/documents/{document_id}/decision"),
    ("POST", "/v1/staff/applications/{application_id}/documents/{document_id}/link"),
    ("GET", "/v1/staff/certificates"),
    ("POST", "/v1/staff/certificates/{certificate_id}/decision"),
    ("GET", "/v1/staff/certificates/{certificate_id}/link"),
    ("GET", "/v1/staff/files/{token}"),
    ("POST", "/v1/staff/products/{product_id}/takedown"),
    ("GET", "/v1/staff/reports"),
    ("POST", "/v1/staff/reports/{report_id}/resolve"),
    ("POST", "/v1/staff/reviews/{review_id}/hide"),
    ("POST", "/v1/staff/stores/{slug}/restore"),
    ("POST", "/v1/staff/stores/{slug}/suspend"),
}
RFQ = {  # buyer side: members of any company; sellers and quotations: members of a company with a published store
    ("POST", "/v1/rfqs"),
    ("GET", "/v1/rfqs"),
    ("POST", "/v1/rfqs/match-preview"),
    ("GET", "/v1/rfqs/for-me"),
    ("GET", "/v1/rfqs/{rfq_id}"),
    ("PATCH", "/v1/rfqs/{rfq_id}"),
    ("POST", "/v1/rfqs/{rfq_id}/attachments"),
    ("DELETE", "/v1/rfqs/{rfq_id}/attachments/{attachment_id}"),
    ("GET", "/v1/rfqs/{rfq_id}/attachments/{attachment_id}/link"),
    ("POST", "/v1/rfqs/{rfq_id}/invites"),
    ("POST", "/v1/rfqs/{rfq_id}/publish"),
    ("POST", "/v1/rfqs/{rfq_id}/rotate-link"),
    ("POST", "/v1/rfqs/{rfq_id}/extend"),
    ("POST", "/v1/rfqs/{rfq_id}/close"),
    ("POST", "/v1/rfqs/{rfq_id}/cancel"),
    ("GET", "/v1/rfqs/{rfq_id}/quotes"),
    ("GET", "/v1/rfqs/{rfq_id}/compare"),
    ("GET", "/v1/rfqs/{rfq_id}/questions"),
    ("POST", "/v1/rfqs/{rfq_id}/questions"),
    ("POST", "/v1/rfqs/{rfq_id}/questions/{question_id}/answer"),
    ("GET", "/v1/rfqs/{rfq_id}/my-questions"),
    ("POST", "/v1/rfqs/{rfq_id}/quotes"),
    ("PATCH", "/v1/quotes/{quote_id}"),
    ("POST", "/v1/quotes/{quote_id}/withdraw"),
    ("POST", "/v1/quotes/{quote_id}/file"),
}
OWNER_OR_ADMIN = OWNER_OR_ADMIN | {("POST", "/v1/offers/{offer_id}/accept")}
CHAT = {  # threads, offers, samples, notifications: members of a company (the server checks the roles inside)
    ("DELETE", "/v1/companies/{company_id}/block"),
    ("DELETE", "/v1/threads/{thread_id}/messages/{message_id}"),
    ("DELETE", "/v1/threads/{thread_id}/mute"),
    ("GET", "/v1/deals/{deal_id}"),
    ("GET", "/v1/me/unread"),
    ("GET", "/v1/negotiations"),
    ("GET", "/v1/notifications"),
    ("GET", "/v1/samples"),
    ("GET", "/v1/samples/{sample_id}"),
    ("GET", "/v1/stream"),
    ("GET", "/v1/threads"),
    ("GET", "/v1/threads/{thread_id}"),
    ("GET", "/v1/threads/{thread_id}/files/{file_id}/link"),
    ("GET", "/v1/threads/{thread_id}/messages"),
    ("GET", "/v1/threads/{thread_id}/offers"),
    ("POST", "/v1/notifications/read"),
    ("POST", "/v1/offers/{offer_id}/withdraw"),
    ("POST", "/v1/rfqs/{rfq_id}/request-details"),
    ("POST", "/v1/samples"),
    ("POST", "/v1/samples/{sample_id}/accept"),
    ("POST", "/v1/samples/{sample_id}/cancel"),
    ("POST", "/v1/samples/{sample_id}/decline"),
    ("POST", "/v1/samples/{sample_id}/delivered"),
    ("POST", "/v1/samples/{sample_id}/ship"),
    ("POST", "/v1/threads"),
    ("POST", "/v1/threads/{thread_id}/files"),
    ("POST", "/v1/threads/{thread_id}/messages"),
    ("POST", "/v1/threads/{thread_id}/offers"),
    ("POST", "/v1/threads/{thread_id}/read"),
    ("POST", "/v1/threads/{thread_id}/typing"),
    ("PUT", "/v1/companies/{company_id}/block"),
    ("PUT", "/v1/threads/{thread_id}/mute"),
    ("GET", "/v1/staff/threads/{thread_id}/messages"),
}
ORDERS = {  # orders, payments, documents, disputes, reviews: members of a company (the server checks roles inside)
    ("GET", "/v1/disputes"),
    ("GET", "/v1/disputes/{dispute_id}"),
    ("PATCH", "/v1/disputes/{dispute_id}"),
    ("POST", "/v1/disputes/{dispute_id}/agree"),
    ("POST", "/v1/disputes/{dispute_id}/evidence"),
    ("DELETE", "/v1/disputes/{dispute_id}/evidence/{evidence_id}"),
    ("GET", "/v1/disputes/{dispute_id}/evidence/{evidence_id}/link"),
    ("POST", "/v1/disputes/{dispute_id}/proposal/decision"),
    ("POST", "/v1/disputes/{dispute_id}/reply"),
    ("POST", "/v1/disputes/{dispute_id}/request-review"),
    ("POST", "/v1/disputes/{dispute_id}/send"),
    ("POST", "/v1/disputes/{dispute_id}/withdraw"),
    ("POST", "/v1/me/reauth"),
    ("GET", "/v1/me/tasks"),
    ("GET", "/v1/order-document-files/{file_id}/link"),
    ("POST", "/v1/order-document-issues/{issue_id}/acknowledge"),
    ("POST", "/v1/order-documents/{document_id}/accept"),
    ("GET", "/v1/orders"),
    ("GET", "/v1/orders/{order_id}"),
    ("GET", "/v1/orders/{order_id}/activity"),
    ("POST", "/v1/orders/{order_id}/cancel"),
    ("POST", "/v1/orders/{order_id}/delivered"),
    ("POST", "/v1/orders/{order_id}/disputes"),
    ("GET", "/v1/orders/{order_id}/documents"),
    ("GET", "/v1/orders/{order_id}/documents.zip"),
    ("POST", "/v1/orders/{order_id}/documents/{code}/files"),
    ("POST", "/v1/orders/{order_id}/goods-received"),
    ("POST", "/v1/orders/{order_id}/inspection"),
    ("POST", "/v1/orders/{order_id}/payment-instructions"),
    ("POST", "/v1/orders/{order_id}/payment-instructions/ack"),
    ("POST", "/v1/orders/{order_id}/payment-instructions/reveal"),
    ("GET", "/v1/orders/{order_id}/payments"),
    ("PATCH", "/v1/orders/{order_id}/production"),
    ("GET", "/v1/orders/{order_id}/refunds"),
    ("GET", "/v1/orders/{order_id}/review"),
    ("PUT", "/v1/orders/{order_id}/review"),
    ("POST", "/v1/orders/{order_id}/review/publish"),
    ("POST", "/v1/orders/{order_id}/ship"),
    ("PUT", "/v1/orders/{order_id}/shipment"),
    ("POST", "/v1/orders/{order_id}/shipping-instructions"),
    ("DELETE", "/v1/payment-proofs/{proof_id}"),
    ("POST", "/v1/payment-proofs/{proof_id}/decision"),
    ("GET", "/v1/payment-proofs/{proof_id}/link"),
    ("GET", "/v1/payment-settings"),
    ("PUT", "/v1/payment-settings"),
    ("POST", "/v1/payment-steps/{step_id}/lc-paid"),
    ("POST", "/v1/payment-steps/{step_id}/proofs"),
    ("POST", "/v1/refunds/{refund_id}/confirm"),
    ("POST", "/v1/refunds/{refund_id}/dispute"),
    ("POST", "/v1/refunds/{refund_id}/sent"),
    ("PATCH", "/v1/reviews/{review_id}"),
    ("POST", "/v1/reviews/{review_id}/reply"),
    ("POST", "/v1/reviews/{review_id}/report"),
    ("POST", "/v1/uploads"),
}
STAFF = STAFF | {
    ("GET", "/v1/staff/disputes"),
    ("GET", "/v1/staff/disputes/{dispute_id}"),
    ("POST", "/v1/staff/disputes/{dispute_id}/close"),
    ("POST", "/v1/staff/disputes/{dispute_id}/proposal"),
    ("POST", "/v1/staff/disputes/{dispute_id}/request-evidence"),
    ("POST", "/v1/staff/disputes/{dispute_id}/start-review"),
    ("GET", "/v1/staff/outbox/dead"),
    ("POST", "/v1/staff/outbox/{outbox_id}/retry"),
}

# Module 5: invoices, plans, imports, referral, sharing, exports. Public pages need no sign-in; the rest are members
# of a company (the server checks roles and plan features inside), and the staff ones are staff only.
PUBLIC_M5 = {
    ("GET", "/v1/public/email-optout/{token}"),
    ("POST", "/v1/public/email-optout/{token}"),
    ("GET", "/v1/public/history-claims/confirm/{token}"),
    ("POST", "/v1/public/history-claims/confirm/{token}"),
    ("GET", "/v1/public/invoice-verify/{token}"),
    ("GET", "/v1/public/plans"),
    ("GET", "/v1/public/referral/{code}"),
    ("GET", "/v1/public/stores/{slug}/share-card"),
    ("POST", "/v1/public/stores/{slug}/view"),
}
INVOICING = {
    ("DELETE", "/v1/brand-assets/{kind}"),
    ("PUT", "/v1/brand-assets/{kind}"),
    ("GET", "/v1/exports/invoices.csv"),
    ("GET", "/v1/exports/orders.csv"),
    ("GET", "/v1/history-claims"),
    ("POST", "/v1/history-claims"),
    ("DELETE", "/v1/history-claims/{claim_id}"),
    ("GET", "/v1/history-claims/{claim_id}"),
    ("POST", "/v1/history-claims/{claim_id}/files"),
    ("GET", "/v1/invoice-settings"),
    ("PUT", "/v1/invoice-settings"),
    ("GET", "/v1/invoices"),
    ("POST", "/v1/invoices"),
    ("POST", "/v1/invoices/calculate"),
    ("GET", "/v1/invoices/eligible-orders"),
    ("GET", "/v1/invoices/received"),
    ("GET", "/v1/invoices/summary"),
    ("DELETE", "/v1/invoices/{invoice_id}"),
    ("GET", "/v1/invoices/{invoice_id}"),
    ("PATCH", "/v1/invoices/{invoice_id}"),
    ("POST", "/v1/invoices/{invoice_id}/accept"),
    ("POST", "/v1/invoices/{invoice_id}/credit-note"),
    ("POST", "/v1/invoices/{invoice_id}/duplicate"),
    ("GET", "/v1/invoices/{invoice_id}/events"),
    ("POST", "/v1/invoices/{invoice_id}/mark-paid"),
    ("POST", "/v1/invoices/{invoice_id}/pdf-link"),
    ("GET", "/v1/invoices/{invoice_id}/preview.pdf"),
    ("POST", "/v1/invoices/{invoice_id}/resend"),
    ("POST", "/v1/invoices/{invoice_id}/send"),
    ("POST", "/v1/invoices/{invoice_id}/void"),
    ("GET", "/v1/me/plan"),
    ("POST", "/v1/plan-requests"),
    ("DELETE", "/v1/plan-requests/{request_id}"),
    ("GET", "/v1/product-imports"),
    ("POST", "/v1/product-imports"),
    ("GET", "/v1/product-imports/template.csv"),
    ("GET", "/v1/product-imports/template.xlsx"),
    ("DELETE", "/v1/product-imports/{job_id}"),
    ("GET", "/v1/product-imports/{job_id}"),
    ("GET", "/v1/product-imports/{job_id}/errors.csv"),
    ("POST", "/v1/product-imports/{job_id}/publish"),
    ("GET", "/v1/product-imports/{job_id}/rows"),
    ("PATCH", "/v1/product-imports/{job_id}/rows/{row_no}"),
    ("POST", "/v1/product-imports/{job_id}/rows/{row_no}/skip"),
    ("GET", "/v1/referral"),
    ("GET", "/v1/referral/invitations"),
    ("POST", "/v1/referral/invitations"),
    ("DELETE", "/v1/referral/invitations/{invitation_id}"),
    ("POST", "/v1/referral/invitations/{invitation_id}/resend"),
    ("GET", "/v1/referral/share-text"),
    ("GET", "/v1/staff/history-claims"),
    ("PATCH", "/v1/staff/history-claims/{claim_id}"),
    ("POST", "/v1/staff/plan-grants"),
    ("DELETE", "/v1/staff/plan-grants/{grant_id}"),
    ("GET", "/v1/staff/plan-requests"),
    ("PATCH", "/v1/staff/plan-requests/{request_id}"),
    ("GET", "/v1/stores/me/share"),
    ("PUT", "/v1/stores/me/share"),
    ("GET", "/v1/stores/me/share/qr.png"),
    ("GET", "/v1/stores/me/share/qr.svg"),
    ("GET", "/v1/stores/me/share/stats"),
}
# Module 6: public reference data, the calculator, support and feedback need no sign in. Prefills, preferences,
# consent and saved estimates need a signed in user (estimates also a company, the server checks roles inside).
PUBLIC_M6 = {
    ("GET", "/v1/public/site-config"),
    ("GET", "/v1/public/fx-rates"),
    ("GET", "/v1/public/incoterms"),
    ("GET", "/v1/public/glossary"),
    ("GET", "/v1/public/glossary/{slug}"),
    ("GET", "/v1/public/faqs"),
    ("GET", "/v1/public/help/topics"),
    ("GET", "/v1/public/help/search"),
    ("GET", "/v1/public/help/articles/{slug}"),
    ("GET", "/v1/public/hs/groups"),
    ("GET", "/v1/public/hs/search"),
    ("GET", "/v1/public/hs/suggest"),
    ("GET", "/v1/public/hs/{code}"),
    ("GET", "/v1/public/tariffs/countries"),
    ("GET", "/v1/public/ports"),
    ("GET", "/v1/public/content-index"),
    ("GET", "/v1/public/tools/landed-cost/options"),
    ("POST", "/v1/public/tools/landed-cost/calculate"),
    ("POST", "/v1/public/tools/prefills"),
    ("POST", "/v1/public/support/attachments"),
    ("POST", "/v1/public/support/tickets"),
    ("POST", "/v1/public/feedback"),
}
TOOLS_M6 = {
    ("GET", "/v1/prefills/{token}"),
    ("GET", "/v1/me/preferences"),
    ("PUT", "/v1/me/preferences"),
    ("PUT", "/v1/me/consent"),
    ("GET", "/v1/me/landed-cost-estimates"),
    ("POST", "/v1/me/landed-cost-estimates"),
    ("GET", "/v1/me/landed-cost-estimates/{estimate_id}"),
    ("DELETE", "/v1/me/landed-cost-estimates/{estimate_id}"),
}
PUBLIC = PUBLIC | PUBLIC_M5 | PUBLIC_M6
SIGNED_IN = (
    TOOLS_M6
    | INVOICING
    | RFQ
    | CHAT
    | ORDERS
    | ANY_MEMBER
    | OWNER_OR_ADMIN
    | OWNER_ONLY
    | ENGAGE
    | STORE
    | VERIFICATION
    | STAFF
)


def _all_routes(api: Api) -> set[tuple[str, str]]:
    spec = api.client.get("/openapi.json").json()
    return {
        (method.upper(), path)
        for path, item in spec["paths"].items()
        for method in item
        if method in {"get", "post", "put", "patch", "delete"}
    }


def _call(api: Api, method: str, path: str, headers: dict[str, str] | None = None) -> Any:
    url = re.sub(r"\{[^}]+\}", UUID, path)
    body: dict[str, Any] = (
        {"legal_name": "X Ltd", "kind": "both", "country": "PK"} if (method, path) == ("PUT", "/v1/company") else {}
    )
    if path == "/v1/company/invitations" and method == "POST":
        body = {"email": "new@example.com", "role": "viewer"}
    if path == "/v1/company/members/{user_id}" and method == "PATCH":
        body = {"role": "viewer"}
    if path == "/v1/me/notification-preferences" and method == "PUT":
        body = {"preferences": []}
    if path == "/v1/auth/change-password":
        body = {"current_password": "x", "new_password": PASSWORD}
    return api.client.request(method, url, json=body if method in {"POST", "PUT", "PATCH"} else None, headers=headers)


def test_every_route_is_classified(api: Api) -> None:
    """A new URL fails this test until someone decides who may call it (deny by default)."""
    assert _all_routes(api) == PUBLIC | BROWSE | SIGNED_IN


@pytest.mark.parametrize(("method", "path"), sorted(SIGNED_IN))
def test_every_signed_in_url_answers_401_without_a_valid_token(api: Api, method: str, path: str) -> None:
    for headers in (None, {"Authorization": "Bearer not.a.token"}, {"Authorization": "Basic abc"}):
        response = _call(api, method, path, headers)
        assert response.status_code == 401, (method, path, headers, response.text)
        assert response.json()["error"]["code"].startswith("AUTH_")
        assert "traceback" not in response.text.lower()


@pytest.mark.parametrize(("method", "path"), sorted(OWNER_OR_ADMIN | OWNER_ONLY))
@pytest.mark.parametrize("role", ["viewer", "sales"])
def test_low_roles_get_403_on_every_edit_url(api: Api, method: str, path: str, role: str) -> None:
    owner = api.register("amina@example.com")
    person = api.member(owner, f"{role}@example.com", role)
    response = _call(api, method, path, Api.bearer(person))
    assert response.status_code == 403, (method, path, response.text)
    assert response.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PATCH", "/v1/company/members/{user_id}"),
        ("DELETE", "/v1/company/members/{user_id}"),
        ("DELETE", "/v1/company/invitations/{invitation_id}"),
    ],
)
def test_ids_of_another_company_answer_404_like_missing_ones(api: Api, method: str, path: str) -> None:
    a = api.register("a@example.com", company_name="Alpha Trading")
    b = api.register("b@example.com", company_name="Bravo Exports")
    b_member = api.client.get("/v1/company/members", headers=Api.bearer(b)).json()[0]["user_id"]
    api.client.post("/v1/company/invitations", json={"email": "x@example.com", "role": "viewer"}, headers=Api.bearer(b))
    b_invite = api.client.get("/v1/company/invitations", headers=Api.bearer(b)).json()[0]["id"]
    foreign = b_member if "members" in path else b_invite
    url = path.replace("{user_id}", foreign).replace("{invitation_id}", foreign)
    body = {"role": "viewer"} if method == "PATCH" else None
    foreign_answer = api.client.request(method, url, json=body, headers=Api.bearer(a))
    missing_answer = api.client.request(
        method, path.replace("{user_id}", UUID).replace("{invitation_id}", UUID), json=body, headers=Api.bearer(a)
    )
    assert foreign_answer.status_code == missing_answer.status_code == 404
    assert foreign_answer.json()["error"]["code"] == missing_answer.json()["error"]["code"] == "NOT_FOUND"
    assert foreign_answer.json()["error"]["message"] == missing_answer.json()["error"]["message"]
    # and B's data is untouched
    assert len(api.client.get("/v1/company/members", headers=Api.bearer(b)).json()) == 1


def test_a_non_uuid_id_is_a_clean_422_not_a_500(api: Api) -> None:
    owner = api.register("amina@example.com")
    response = api.client.delete("/v1/company/members/not-a-uuid", headers=Api.bearer(owner))
    assert response.status_code in {404, 422}
    assert "error" in response.json() and "request_id" in response.json()["error"]


def test_passwords_and_tokens_never_reach_the_logs(api: Api, capfd: pytest.CaptureFixture[str]) -> None:
    secret = "Zebra-Quartz-Lantern-8842"  # a test-only password
    api.client.post("/v1/auth/signup", json=api.signup_body("leak@example.com", password=secret))
    link = api.auth.make_link("leak@example.com", "email")
    session = api.client.post("/v1/auth/verify-email", json={"token_hash": link}).json()
    api.client.post("/v1/auth/login", json={"email": "leak@example.com", "password": "wrong-password-123"})
    api.client.post("/v1/auth/forgot-password", json={"email": "leak@example.com"})
    api.client.post(
        "/v1/auth/change-password",
        json={"current_password": secret, "new_password": secret + "-new"},
        headers=Api.bearer(session),
    )
    api.client.post("/v1/auth/refresh", json={"refresh_token": session["refresh_token"]})
    out = capfd.readouterr()
    text = out.out + out.err
    assert text, "the check is meaningless if nothing was logged"
    for needle in (
        secret,
        secret + "-new",
        "wrong-password-123",
        session["access_token"],
        session["refresh_token"],
        link,
    ):
        assert needle not in text

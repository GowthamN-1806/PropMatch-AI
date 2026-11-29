import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { SessionProvider } from "../context/SessionContext";
import { AccountPage } from "../pages/AccountPage";
import { AuthCallbackPage } from "../pages/AuthCallbackPage";
import { SignInPage } from "../pages/SignInPage";
import { UnsubscribePage } from "../pages/UnsubscribePage";
import * as authService from "../services/authService";
import type { CustomerProfile } from "../types/auth";

const sampleCustomer: CustomerProfile = {
  id: "cust-1",
  auth_user_id: "local:alice",
  linked_user_id: "user-1",
  email: "alice@example.com",
  display_name: "Alice",
  email_verified: true,
  welcome_email_sent: true,
  property_preferences: {
    preferred_listing_purpose: "buy",
    preferred_communities: ["Dubai Marina"],
    budget_min: 1500000,
    budget_max: 3500000,
    preferred_property_types: [],
    preferred_bedrooms: 2,
  },
  email_preferences: {
    pref_essential_account: true,
    pref_personalized_recommendations: true,
    pref_saved_search_updates: true,
    pref_ai_summaries: true,
    unsubscribed_all_marketing: false,
  },
  created_at: "2026-11-29T10:00:00Z",
  last_sign_in_at: "2026-11-29T10:05:00Z",
};

function renderWithProviders(initialRoute: string) {
  return render(
    <MemoryRouter initialEntries={[initialRoute]}>
      <SessionProvider>
        <AuthProvider>
          <Routes>
            <Route path="/signin" element={<SignInPage />} />
            <Route path="/auth/callback" element={<AuthCallbackPage />} />
            <Route path="/account" element={<AccountPage />} />
            <Route path="/unsubscribe" element={<UnsubscribePage />} />
          </Routes>
        </AuthProvider>
      </SessionProvider>
    </MemoryRouter>,
  );
}

describe("Customer Authentication & Personalized Emails", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("validates email, sends magic link, and supports resend on SignInPage", async () => {
    const reqSpy = vi.spyOn(authService, "requestMagicLink").mockResolvedValue({
      status: "dry_run",
      message: "Verification link ready.",
      auth_provider: "local_magic_link",
      email: "alice@example.com",
      expires_in_seconds: 900,
      delivery_status: "dry_run",
      dev_magic_link: "http://localhost:5173/auth/callback?token=abc1234567890",
    });

    renderWithProviders("/signin");

    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: "not-an-email" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send Sign-In Link/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/valid email address/i);

    fireEvent.change(screen.getByLabelText(/Email Address/i), {
      target: { value: "alice@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Send Sign-In Link/i }));

    expect(
      await screen.findByRole("heading", { name: /Verification Link Ready/i }),
    ).toBeInTheDocument();
    expect(reqSpy).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: /Resend Verification Link/i }));
    await waitFor(() => expect(reqSpy).toHaveBeenCalledTimes(2));
  });

  it("handles missing or invalid verification token on AuthCallbackPage", async () => {
    renderWithProviders("/auth/callback");
    expect(await screen.findByText(/Verification Failed/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Request a New Sign-In Link/i })).toBeInTheDocument();
  });

  it("completes verification on AuthCallbackPage and persists session", async () => {
    vi.spyOn(authService, "verifyMagicLink").mockResolvedValue({
      session_token: "sess_token_abc",
      token_type: "bearer",
      expires_at: "2026-12-06T10:00:00Z",
      is_new_account: true,
      welcome_email_status: "dry_run",
      migrated_saved_count: 2,
      customer: sampleCustomer,
    });
    vi.spyOn(authService, "fetchCurrentCustomer").mockResolvedValue(sampleCustomer);
    vi.spyOn(authService, "fetchCustomerEmailLogs").mockResolvedValue([]);

    renderWithProviders("/auth/callback?token=validtoken1234567890");
    expect(await screen.findByText(/Email Verified/i)).toBeInTheDocument();
    expect(localStorage.getItem("propmatch_customer_session_token")).toBe("sess_token_abc");
  });

  it("allows authenticated customer to update preferences, trigger recommendations email, and sign out", async () => {
    localStorage.setItem("propmatch_customer_session_token", "sess_token_abc");
    vi.spyOn(authService, "fetchCurrentCustomer").mockResolvedValue(sampleCustomer);
    vi.spyOn(authService, "fetchCustomerEmailLogs").mockResolvedValue([]);
    const updateSpy = vi.spyOn(authService, "updateCustomerPreferences").mockResolvedValue({
      ...sampleCustomer,
      property_preferences: {
        ...sampleCustomer.property_preferences,
        preferred_listing_purpose: "rent",
      },
    });
    const recSpy = vi.spyOn(authService, "sendRecommendationsEmail").mockResolvedValue({
      email_log_id: "log-1",
      email_type: "recommendations",
      recipient_email: "alice@example.com",
      status: "dry_run",
      provider: "resend",
      message: "Recorded dry_run for 5 buy recommendations.",
      created_at: "2026-11-29T10:10:00Z",
    });
    const signOutSpy = vi.spyOn(authService, "signOutCustomer").mockResolvedValue();

    renderWithProviders("/account");
    expect(await screen.findByText("Alice")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Save Preferences/i }));
    await waitFor(() => expect(updateSpy).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole("button", { name: /Email My Recommendations/i }));
    await waitFor(() => expect(recSpy).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole("button", { name: /Sign Out/i }));
    await waitFor(() => expect(signOutSpy).toHaveBeenCalledTimes(1));
  });

  it("confirms unsubscribe on UnsubscribePage", async () => {
    vi.spyOn(authService, "unsubscribeWithToken").mockResolvedValue({
      status: "unsubscribed",
      email: "alice@example.com",
      scope: "marketing",
      message: "Your email notification preferences have been updated.",
    });

    renderWithProviders("/unsubscribe?token=signedtoken1234567890");
    expect(await screen.findByText(/Unsubscribed from Marketing Emails/i)).toBeInTheDocument();
    expect(screen.getByText("alice@example.com")).toBeInTheDocument();
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AssistantChatPanel } from "../components/assistant/AssistantChatPanel";
import { SessionProvider } from "../context/SessionContext";
import { AppLayout } from "../layouts/AppLayout";
import { ComparePage } from "../pages/ComparePage";
import { PropertyDetailsPage } from "../pages/PropertyDetailsPage";
import { RecommendationsPage } from "../pages/RecommendationsPage";
import * as assistantService from "../services/assistantService";
import * as comparisonService from "../services/comparisonService";
import * as healthService from "../services/healthService";
import * as propertyService from "../services/propertyService";
import * as recommendationService from "../services/recommendationService";
import {
  SAMPLE_ASSISTANT_VERIFIED,
  SAMPLE_CHUNK_SOURCE,
  SAMPLE_COMPARE_RESPONSE,
  SAMPLE_PROP_1,
  SAMPLE_PROP_2,
} from "./fixtures";

function renderWithAppProviders(ui: React.ReactNode, initialRoute = "/") {
  localStorage.setItem("propmatch_anonymous_user_id", "22222222-2222-4222-8222-222222222222");
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <SessionProvider>
        <MemoryRouter initialEntries={[initialRoute]}>{ui}</MemoryRouter>
      </SessionProvider>
    </QueryClientProvider>,
  );
}

describe("PropertyDetails, Compare, Recommendations, Assistant & Responsive Nav", () => {
  it("renders valid PropertyDetailsPage and error alert on invalid ID", async () => {
    const getPropSpy = vi
      .spyOn(propertyService, "getPropertyById")
      .mockResolvedValueOnce(SAMPLE_PROP_1)
      .mockRejectedValueOnce(new Error("Property 'pm-dxb-999' was not found."));

    renderWithAppProviders(
      <Routes>
        <Route path="/properties/:propertyId" element={<PropertyDetailsPage />} />
      </Routes>,
      "/properties/pm-dxb-008",
    );

    expect(await screen.findByText(SAMPLE_PROP_1.title)).toBeInTheDocument();
    expect(getPropSpy).toHaveBeenCalledWith("pm-dxb-008");

    renderWithAppProviders(
      <Routes>
        <Route path="/properties/:propertyId" element={<PropertyDetailsPage />} />
      </Routes>,
      "/properties/pm-dxb-999",
    );

    expect(await screen.findByText("Property could not be loaded")).toBeInTheDocument();
  });

  it("renders ComparePage matrix when 2+ properties selected", async () => {
    localStorage.setItem(
      "propmatch_compare_ids",
      JSON.stringify([SAMPLE_PROP_1.id, SAMPLE_PROP_2.id]),
    );
    vi.spyOn(propertyService, "fetchAllPortfolioProperties").mockResolvedValue([
      SAMPLE_PROP_1,
      SAMPLE_PROP_2,
    ]);
    vi.spyOn(comparisonService, "compareProperties").mockResolvedValue(SAMPLE_COMPARE_RESPONSE);

    renderWithAppProviders(<ComparePage />);

    expect(await screen.findByText(SAMPLE_COMPARE_RESPONSE.verdict)).toBeInTheDocument();
    expect(screen.getAllByText(/Dubai Marina/i).length).toBeGreaterThan(0);
  });

  it("renders RecommendationsPage cold-start and warm modes", async () => {
    const recSpy = vi.spyOn(recommendationService, "getPersonalizedRecommendations");
    recSpy.mockResolvedValueOnce({
      user_id: "22222222-2222-4222-8222-222222222222",
      is_cold_start: true,
      liked_count: 0,
      disliked_count: 0,
      saved_count: 0,
      excluded_disliked_ids: [],
      recommendations: [
        {
          property: SAMPLE_PROP_1,
          personalization_score: 0.72,
          match_percentage: 72,
          explanation: "Cold-start yield-ordered recommendation.",
        },
      ],
      total_recommendations: 1,
    });

    renderWithAppProviders(<RecommendationsPage />);
    expect(await screen.findByText(SAMPLE_PROP_1.title)).toBeInTheDocument();
    expect(screen.getByText(/Cold-Start Mode:/i)).toBeInTheDocument();

    recSpy.mockResolvedValueOnce({
      user_id: "22222222-2222-4222-8222-222222222222",
      is_cold_start: false,
      liked_count: 2,
      disliked_count: 1,
      saved_count: 1,
      excluded_disliked_ids: ["pm-dxb-110"],
      recommendations: [
        {
          property: SAMPLE_PROP_2,
          personalization_score: 0.89,
          match_percentage: 89,
          explanation: "Matches your liked Dubai Marina 1BR profile.",
        },
      ],
      total_recommendations: 1,
    });

    renderWithAppProviders(<RecommendationsPage />);
    expect(await screen.findByText(SAMPLE_PROP_2.title)).toBeInTheDocument();
  });

  it("handles Assistant chat, Citation Drawer opening, abstention, and deterministic fallback", async () => {
    const chatSpy = vi.spyOn(assistantService, "sendAssistantMessage");
    const sourceSpy = vi
      .spyOn(assistantService, "getChunkSource")
      .mockResolvedValue(SAMPLE_CHUNK_SOURCE);

    chatSpy.mockResolvedValueOnce(SAMPLE_ASSISTANT_VERIFIED);

    renderWithAppProviders(<AssistantChatPanel initialPropertyId="pm-dxb-008" />);
    const user = userEvent.setup();

    const input = screen.getByPlaceholderText(/ask about a property/i);
    await user.type(input, "What is the price and yield of pm-dxb-008?");
    await user.click(screen.getByRole("button", { name: /send/i }));

    expect(await screen.findByText("Verified Grounded Response")).toBeInTheDocument();

    // Open citation drawer by clicking [S1]
    await user.click(screen.getByRole("button", { name: "[S1]" }));
    expect(
      await screen.findByRole("dialog", { name: "Evidence Source Inspection" }),
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(sourceSpy).toHaveBeenCalledWith("prop:pm-dxb-008#facts", expect.any(String));
    });
    expect(await screen.findByText(SAMPLE_CHUNK_SOURCE.content)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Close source drawer" }));
    expect(
      screen.queryByRole("dialog", { name: "Evidence Source Inspection" }),
    ).not.toBeInTheDocument();

    // Abstention badge
    chatSpy.mockResolvedValueOnce({
      ...SAMPLE_ASSISTANT_VERIFIED,
      turn_id: "turn-002",
      answer: "Not available in the PropMatch AI knowledge base.",
      citations: [],
      grounding_metadata: {
        guard_status: "abstained",
        citation_validation: "valid",
        fallback_used: false,
        abstained: true,
        rejected_statements_count: 0,
        rejection_reasons: [],
      },
    });
    await user.type(input, "What is the seller mortgage rate?");
    await user.click(screen.getByRole("button", { name: /send/i }));
    expect(await screen.findByText("Abstained (Insufficient Evidence)")).toBeInTheDocument();

    // Deterministic fallback badge
    chatSpy.mockResolvedValueOnce({
      ...SAMPLE_ASSISTANT_VERIFIED,
      turn_id: "turn-003",
      grounding_metadata: {
        guard_status: "repaired_with_fallback",
        citation_validation: "valid",
        fallback_used: true,
        abstained: false,
        rejected_statements_count: 1,
        rejection_reasons: ["unverified_number"],
      },
    });
    await user.type(input, "Summarize pm-dxb-008");
    await user.click(screen.getByRole("button", { name: /send/i }));
    expect(await screen.findByText("Deterministic Grounded Fallback")).toBeInTheDocument();
  });

  it("provides accessible mobile navigation toggle in AppLayout", async () => {
    vi.spyOn(healthService, "fetchHealthStatus").mockResolvedValue({
      status: "healthy",
      application: "PropMatch AI",
      version: "1.0.0",
    });

    renderWithAppProviders(
      <AppLayout>
        <div>Page Content</div>
      </AppLayout>,
    );

    const toggleBtn = screen.getByRole("button", { name: "Toggle navigation menu" });
    expect(toggleBtn).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByRole("navigation", { name: "Primary Navigation" })).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(toggleBtn);
    expect(toggleBtn).toHaveAttribute("aria-expanded", "true");
  });
});

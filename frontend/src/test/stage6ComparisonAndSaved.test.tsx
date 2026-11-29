import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { FeedbackControls } from "../components/feedback/FeedbackControls";
import { SessionProvider } from "../context/SessionContext";
import { ThemeProvider } from "../context/ThemeContext";
import { ComparePage } from "../pages/ComparePage";
import { RecommendationsPage } from "../pages/RecommendationsPage";
import { SavedPropertiesPage } from "../pages/SavedPropertiesPage";
import * as comparisonService from "../services/comparisonService";
import * as feedbackService from "../services/feedbackService";
import * as propertyService from "../services/propertyService";
import * as recommendationService from "../services/recommendationService";
import type { PropertyCompareResponse } from "../types/comparison";
import {
  SAMPLE_PROP_1,
  SAMPLE_PROP_2,
  SAMPLE_RENT_PROP_1,
  SAMPLE_SEARCH_RESPONSE,
} from "./fixtures";

function renderWithProviders(ui: React.ReactNode, initialRoute = "/") {
  localStorage.setItem(
    "propmatch_anonymous_user_id",
    "33333333-3333-4333-8333-333333333333",
  );
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return render(
    <QueryClientProvider client={queryClient}>
      <ThemeProvider>
        <SessionProvider>
          <MemoryRouter initialEntries={[initialRoute]}>{ui}</MemoryRouter>
        </SessionProvider>
      </ThemeProvider>
    </QueryClientProvider>,
  );
}

const SAMPLE_RENT_PROP_2 = {
  ...SAMPLE_RENT_PROP_1,
  id: "pm-rent-004",
  title: "Spacious Corner Furnished 2BR Apartment for Rent in Al Marsa Street (Demo)",
  bedrooms: 2,
  monthly_rent: 15000,
  annual_rent: 175000,
  size_sqft: 1280,
  metro_distance_m: 410,
  furnishing_status: "semi_furnished" as const,
  payment_frequency: "annual" as const,
};

const SAMPLE_RENT_COMPARE_RESPONSE: PropertyCompareResponse = {
  search_id: null,
  properties: [
    {
      id: SAMPLE_RENT_PROP_1.id,
      listing_purpose: "rent",
      title: SAMPLE_RENT_PROP_1.title,
      community: SAMPLE_RENT_PROP_1.community,
      location: SAMPLE_RENT_PROP_1.location,
      property_type: SAMPLE_RENT_PROP_1.property_type,
      bedrooms: SAMPLE_RENT_PROP_1.bedrooms,
      bathrooms: SAMPLE_RENT_PROP_1.bathrooms,
      price_aed: null,
      monthly_rent: SAMPLE_RENT_PROP_1.monthly_rent,
      annual_rent: SAMPLE_RENT_PROP_1.annual_rent,
      price_per_sqft: null,
      size_sqft: SAMPLE_RENT_PROP_1.size_sqft,
      metro_distance_m: SAMPLE_RENT_PROP_1.metro_distance_m,
      rental_yield: null,
      estimated_annual_rent: null,
      lease_duration_type: SAMPLE_RENT_PROP_1.lease_duration_type,
      minimum_lease_months: 12,
      maximum_lease_months: 12,
      furnishing_status: SAMPLE_RENT_PROP_1.furnishing_status,
      payment_frequency: SAMPLE_RENT_PROP_1.payment_frequency,
      noise_level: SAMPLE_RENT_PROP_1.noise_level,
      nearby_facilities: SAMPLE_RENT_PROP_1.nearby_facilities,
      property_image: SAMPLE_RENT_PROP_1.property_image,
      recommendation_score: null,
    },
    {
      id: SAMPLE_RENT_PROP_2.id,
      listing_purpose: "rent",
      title: SAMPLE_RENT_PROP_2.title,
      community: SAMPLE_RENT_PROP_2.community,
      location: SAMPLE_RENT_PROP_2.location,
      property_type: SAMPLE_RENT_PROP_2.property_type,
      bedrooms: SAMPLE_RENT_PROP_2.bedrooms,
      bathrooms: SAMPLE_RENT_PROP_2.bathrooms,
      price_aed: null,
      monthly_rent: SAMPLE_RENT_PROP_2.monthly_rent,
      annual_rent: SAMPLE_RENT_PROP_2.annual_rent,
      price_per_sqft: null,
      size_sqft: SAMPLE_RENT_PROP_2.size_sqft,
      metro_distance_m: SAMPLE_RENT_PROP_2.metro_distance_m,
      rental_yield: null,
      estimated_annual_rent: null,
      lease_duration_type: SAMPLE_RENT_PROP_2.lease_duration_type,
      minimum_lease_months: 12,
      maximum_lease_months: 12,
      furnishing_status: SAMPLE_RENT_PROP_2.furnishing_status,
      payment_frequency: SAMPLE_RENT_PROP_2.payment_frequency,
      noise_level: SAMPLE_RENT_PROP_2.noise_level,
      nearby_facilities: SAMPLE_RENT_PROP_2.nearby_facilities,
      property_image: SAMPLE_RENT_PROP_2.property_image,
      recommendation_score: null,
    },
  ],
  winners: {
    best_value: [],
    best_yield: [],
    closest_to_metro: [SAMPLE_RENT_PROP_1.id],
    quietest: [SAMPLE_RENT_PROP_1.id, SAMPLE_RENT_PROP_2.id],
    lowest_monthly_rent: [SAMPLE_RENT_PROP_1.id],
    lowest_annual_rent: [SAMPLE_RENT_PROP_1.id],
  },
  verdict: `Lowest monthly rent: ${SAMPLE_RENT_PROP_1.title} (AED 12,500/mo). Closest to metro: ${SAMPLE_RENT_PROP_1.title} (240m).`,
};

describe("Stage 6: Advanced Comparison, Saved Favourites & Personalization", () => {
  it("renders Rent comparison matrix with lease, furnishing, cheques, similarities and differences", async () => {
    localStorage.setItem(
      "propmatch_compare_ids",
      JSON.stringify([SAMPLE_RENT_PROP_1.id, SAMPLE_RENT_PROP_2.id]),
    );
    localStorage.setItem("propmatch_compare_purpose", "rent");

    vi.spyOn(propertyService, "fetchAllPortfolioProperties").mockResolvedValue([
      SAMPLE_PROP_1,
      SAMPLE_RENT_PROP_1,
      SAMPLE_RENT_PROP_2,
    ]);
    vi.spyOn(comparisonService, "compareProperties").mockResolvedValue(
      SAMPLE_RENT_COMPARE_RESPONSE,
    );

    renderWithProviders(<ComparePage />);

    expect(
      await screen.findByText(/Lowest monthly rent:/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Shared Similarities/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Key Differences/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/AED 12,500\/mo/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/AED 145,000\/yr/i)).toBeInTheDocument();
    expect(screen.getByText(/Quarterly \(4 Cheques\)/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Semi-Furnished/i).length).toBeGreaterThan(0);
  });

  it("blocks mixing Buy and Rent properties in a comparison session", async () => {
    localStorage.setItem(
      "propmatch_compare_ids",
      JSON.stringify([SAMPLE_PROP_1.id]),
    );
    localStorage.setItem("propmatch_compare_purpose", "buy");

    renderWithProviders(
      <FeedbackControls
        propertyId={SAMPLE_RENT_PROP_1.id}
        listingPurpose="rent"
      />,
    );

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /compare/i }));

    expect(
      screen.getByText(/cannot mix buy and rent properties in a comparison/i),
    ).toBeInTheDocument();
  });

  it("renders SavedPropertiesPage with persistent local shortlist, purpose filters, and save feedback", async () => {
    localStorage.setItem(
      "propmatch_feedback_map",
      JSON.stringify({
        [SAMPLE_PROP_1.id]: { reaction: null, bookmark: "save" },
        [SAMPLE_RENT_PROP_1.id]: { reaction: "like", bookmark: "save" },
      }),
    );
    localStorage.removeItem("propmatch_compare_ids");
    localStorage.removeItem("propmatch_compare_purpose");

    vi.spyOn(propertyService, "fetchAllPortfolioProperties").mockResolvedValue([
      SAMPLE_PROP_1,
      SAMPLE_PROP_2,
      SAMPLE_RENT_PROP_1,
    ]);
    vi.spyOn(feedbackService, "submitFeedback").mockResolvedValue({
      feedback_id: "fb-save-01",
      user_id: "33333333-3333-4333-8333-333333333333",
      property_id: SAMPLE_PROP_1.id,
      signal: "unsave",
      search_id: null,
      preference_vector_updated: false,
      liked_count: 0,
      disliked_count: 0,
      saved_count: 1,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    });

    renderWithProviders(<SavedPropertiesPage />);

    expect(await screen.findByText(SAMPLE_PROP_1.title)).toBeInTheDocument();
    expect(screen.getByText(SAMPLE_RENT_PROP_1.title)).toBeInTheDocument();
    expect(screen.getByText(/not account-synced/i)).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /for rent/i }));
    expect(screen.queryByText(SAMPLE_PROP_1.title)).not.toBeInTheDocument();
    expect(screen.getByText(SAMPLE_RENT_PROP_1.title)).toBeInTheDocument();
  });

  it("displays recent search preference context and Rent recommendations on RecommendationsPage", async () => {
    sessionStorage.setItem(
      "propmatch_latest_search",
      JSON.stringify(SAMPLE_SEARCH_RESPONSE),
    );
    localStorage.removeItem("propmatch_feedback_map");

    const recSpy = vi
      .spyOn(recommendationService, "getPersonalizedRecommendations")
      .mockResolvedValueOnce({
        user_id: "33333333-3333-4333-8333-333333333333",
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
            explanation: "Cold-start highlight in Dubai Marina offering a 6.61% estimated gross rental yield.",
          },
        ],
        total_recommendations: 1,
      })
      .mockResolvedValueOnce({
        user_id: "33333333-3333-4333-8333-333333333333",
        is_cold_start: true,
        liked_count: 0,
        disliked_count: 0,
        saved_count: 0,
        excluded_disliked_ids: [],
        recommendations: [
          {
            property: SAMPLE_RENT_PROP_1,
            personalization_score: 0.92,
            match_percentage: 92,
            explanation: "Cold-start rental highlight in Dubai Marina (240m to metro).",
          },
        ],
        total_recommendations: 1,
      });

    renderWithProviders(<RecommendationsPage />);

    expect(await screen.findByText(/Recent Search Context:/i)).toBeInTheDocument();
    expect(screen.getByText(/Communities: Dubai Marina/i)).toBeInTheDocument();
    expect(await screen.findByText(/Cold-start highlight in Dubai Marina/i)).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /for rent/i }));

    await waitFor(() => {
      expect(recSpy).toHaveBeenLastCalledWith(
        "33333333-3333-4333-8333-333333333333",
        12,
        "rent",
      );
    });
    expect(await screen.findByText(SAMPLE_RENT_PROP_1.title)).toBeInTheDocument();
  });
});

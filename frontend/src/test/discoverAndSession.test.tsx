import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { FeedbackControls } from "../components/feedback/FeedbackControls";
import { SessionProvider, useSession } from "../context/SessionContext";
import { DiscoverPage } from "../pages/DiscoverPage";
import * as feedbackService from "../services/feedbackService";
import * as propertyService from "../services/propertyService";
import * as searchService from "../services/searchService";
import { SAMPLE_PROP_1, SAMPLE_PROP_2, SAMPLE_SEARCH_RESPONSE } from "./fixtures";

function createTestWrapper(initialRoute = "/") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

  return function Wrapper({ children }: { children: React.ReactNode }) {
    return (
      <QueryClientProvider client={queryClient}>
        <SessionProvider>
          <MemoryRouter initialEntries={[initialRoute]}>{children}</MemoryRouter>
        </SessionProvider>
      </QueryClientProvider>
    );
  };
}

function CompareLimitProbe() {
  const { comparisonIds, toggleComparisonId } = useSession();
  return (
    <div>
      <span data-testid="compare-count">{comparisonIds.length}</span>
      {["id-1", "id-2", "id-3", "id-4", "id-5"].map((id) => (
        <button
          key={id}
          type="button"
          onClick={() => {
            const res = toggleComparisonId(id);
            if (res.limitReached) {
              document.body.dataset.limitReached = "true";
            }
          }}
        >
          Toggle {id}
        </button>
      ))}
    </div>
  );
}

describe("DiscoverPage, Session persistence, Feedback & Compare limits", () => {
  it("persists anonymous user ID from localStorage and renders catalog", async () => {
    localStorage.setItem("propmatch_anonymous_user_id", "11111111-1111-4111-8111-111111111111");
    const createSpy = vi.spyOn(feedbackService, "createAnonymousUser");
    vi.spyOn(propertyService, "listProperties").mockResolvedValue({
      items: [SAMPLE_PROP_1, SAMPLE_PROP_2],
      total: 2,
      page: 1,
      page_size: 6,
      total_pages: 1,
    });

    const Wrapper = createTestWrapper();
    render(<DiscoverPage />, { wrapper: Wrapper });

    expect(await screen.findByText(SAMPLE_PROP_1.title)).toBeInTheDocument();
    expect(createSpy).not.toHaveBeenCalled();
  });

  it("handles loading state, successful hybrid search, empty state, and error state", async () => {
    localStorage.setItem("propmatch_anonymous_user_id", "11111111-1111-4111-8111-111111111111");
    vi.spyOn(propertyService, "listProperties").mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 6,
      total_pages: 1,
    });

    let resolveSearch!: (val: typeof SAMPLE_SEARCH_RESPONSE) => void;
    const searchSpy = vi.spyOn(searchService, "runHybridSearch").mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveSearch = resolve;
        }),
    );

    const Wrapper = createTestWrapper();
    render(<DiscoverPage />, { wrapper: Wrapper });
    const user = userEvent.setup();

    const input = screen.getByLabelText(/describe your ideal property/i);
    await user.type(input, "1 bedroom apartment in Dubai Marina");
    await user.click(screen.getByRole("button", { name: /search properties/i }));

    expect(
      screen.getByText(/extracting preferences, applying sql filters, and scoring matches/i),
    ).toBeInTheDocument();

    resolveSearch(SAMPLE_SEARCH_RESPONSE);
    expect(await screen.findByText("Ranked Property Matches")).toBeInTheDocument();
    expect(screen.getByText(/91% Match/i)).toBeInTheDocument();
    // Simplified card must NOT render full score breakdown bars or cautions inline
    expect(screen.queryByText(/Weighted Score Breakdown/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Moderate street noise along Marina promenade/i)).not.toBeInTheDocument();
    // Primary positive highlight IS shown
    expect(screen.getByText(/Within AED 2,500,000 budget ceiling/i)).toBeInTheDocument();

    // Test empty results
    searchSpy.mockResolvedValueOnce({
      ...SAMPLE_SEARCH_RESPONSE,
      results: [],
      total_results: 0,
    });
    await user.click(screen.getByRole("button", { name: /clear search/i }));
    await user.type(screen.getByLabelText(/describe your ideal property/i), "Villa under AED 100");
    await user.click(screen.getByRole("button", { name: /search properties/i }));
    expect(await screen.findByText(/no properties matched/i)).toBeInTheDocument();

    // Test search error state
    searchSpy.mockRejectedValueOnce(new Error("Search service offline"));
    await user.click(screen.getByRole("button", { name: /search properties/i }));
    expect(await screen.findByText("Search could not be completed")).toBeInTheDocument();
  });

  it("submits feedback actions and enforces maximum 4 comparison limit", async () => {
    localStorage.setItem("propmatch_anonymous_user_id", "11111111-1111-4111-8111-111111111111");
    const feedbackSpy = vi.spyOn(feedbackService, "submitFeedback").mockResolvedValue({
      feedback_id: "fb-001",
      user_id: "11111111-1111-4111-8111-111111111111",
      property_id: SAMPLE_PROP_1.id,
      signal: "like",
      search_id: null,
      preference_vector_updated: true,
      liked_count: 1,
      disliked_count: 0,
      saved_count: 0,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    });

    const Wrapper = createTestWrapper();
    render(
      <>
        <FeedbackControls propertyId={SAMPLE_PROP_1.id} />
        <CompareLimitProbe />
      </>,
      { wrapper: Wrapper },
    );

    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /^like$/i }));

    await waitFor(() => {
      expect(feedbackSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          property_id: SAMPLE_PROP_1.id,
          signal: "like",
        }),
      );
    });

    delete document.body.dataset.limitReached;
    await user.click(screen.getByRole("button", { name: "Toggle id-1" }));
    await user.click(screen.getByRole("button", { name: "Toggle id-2" }));
    await user.click(screen.getByRole("button", { name: "Toggle id-3" }));
    await user.click(screen.getByRole("button", { name: "Toggle id-4" }));
    await user.click(screen.getByRole("button", { name: "Toggle id-5" }));

    expect(screen.getByTestId("compare-count")).toHaveTextContent("4");
    expect(document.body.dataset.limitReached).toBe("true");
  });
});

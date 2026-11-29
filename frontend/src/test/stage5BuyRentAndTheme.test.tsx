import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AppLayout } from "../layouts/AppLayout";
import { SessionProvider, useSession } from "../context/SessionContext";
import { ThemeProvider, useTheme } from "../context/ThemeContext";
import { DiscoverPage } from "../pages/DiscoverPage";
import * as propertyService from "../services/propertyService";
import * as searchService from "../services/searchService";
import {
  SAMPLE_PROP_1,
  SAMPLE_RENT_PROP_1,
  SAMPLE_RENT_SEARCH_RESPONSE,
} from "./fixtures";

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
        <ThemeProvider>
          <SessionProvider>
            <MemoryRouter initialEntries={[initialRoute]}>
              {children}
            </MemoryRouter>
          </SessionProvider>
        </ThemeProvider>
      </QueryClientProvider>
    );
  };
}

function ThemeTestProbe() {
  const { theme, toggleTheme } = useTheme();
  return (
    <div>
      <span data-testid="current-theme">{theme}</span>
      <button type="button" onClick={toggleTheme}>
        Toggle Mode
      </button>
    </div>
  );
}

function PurposeTestProbe() {
  const { activePurpose, setActivePurpose } = useSession();
  return (
    <div>
      <span data-testid="active-purpose">{activePurpose}</span>
      <button type="button" onClick={() => setActivePurpose("rent")}>
        Set Rent
      </button>
      <button type="button" onClick={() => setActivePurpose("buy")}>
        Set Buy
      </button>
    </div>
  );
}

describe("Stage 5: Buy & Rent Dual-Purpose Frontend, Curation & Theme Integration", () => {
  it("toggles light and dark theme mode and persists in html class", async () => {
    const Wrapper = createTestWrapper();
    render(<ThemeTestProbe />, { wrapper: Wrapper });
    const user = userEvent.setup();

    const themeSpan = screen.getByTestId("current-theme");
    expect(themeSpan).toHaveTextContent("light");

    await user.click(screen.getByRole("button", { name: /toggle mode/i }));
    expect(screen.getByTestId("current-theme")).toHaveTextContent("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);

    await user.click(screen.getByRole("button", { name: /toggle mode/i }));
    expect(screen.getByTestId("current-theme")).toHaveTextContent("light");
    expect(document.documentElement.classList.contains("dark")).toBe(false);
  });

  it("switches purpose state between buy and rent seamlessly", async () => {
    const Wrapper = createTestWrapper();
    render(<PurposeTestProbe />, { wrapper: Wrapper });
    const user = userEvent.setup();

    expect(screen.getByTestId("active-purpose")).toHaveTextContent("buy");
    await user.click(screen.getByRole("button", { name: /set rent/i }));
    expect(screen.getByTestId("active-purpose")).toHaveTextContent("rent");
    await user.click(screen.getByRole("button", { name: /set buy/i }));
    expect(screen.getByTestId("active-purpose")).toHaveTextContent("buy");
  });

  it("renders purpose-specific header tabs in AppLayout", async () => {
    const Wrapper = createTestWrapper();
    render(
      <AppLayout>
        <div>Content</div>
      </AppLayout>,
      { wrapper: Wrapper },
    );

    expect(screen.getAllByRole("link", { name: /^buy$/i }).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("link", { name: /^rent$/i }).length).toBeGreaterThan(0);
  });

  it("handles rental property search with lease duration, cheques, and rental cards", async () => {
    localStorage.setItem("propmatch_anonymous_user_id", "12345678-1234-4234-8234-123456789abc");
    const listSpy = vi.spyOn(propertyService, "listProperties").mockResolvedValue({
      items: [SAMPLE_RENT_PROP_1],
      total: 1,
      page: 1,
      page_size: 8,
      total_pages: 1,
    });

    const searchSpy = vi
      .spyOn(searchService, "runHybridSearch")
      .mockResolvedValue(SAMPLE_RENT_SEARCH_RESPONSE);

    const Wrapper = createTestWrapper();
    render(<DiscoverPage />, { wrapper: Wrapper });
    const user = userEvent.setup();

    // Switch to Rent mode
    const rentTabs = screen.getAllByRole("tab", { name: /rent a home/i });
    await user.click(rentTabs[0]);

    // Verify rental search heading and placeholder
    expect(
      screen.getByText(/find your dream home to rent in dubai/i),
    ).toBeInTheDocument();

    const input = screen.getByLabelText(/describe your ideal property/i);
    await user.type(input, "Furnished 1BR in Dubai Marina under 15,000 monthly");
    await user.click(screen.getByRole("button", { name: /search properties/i }));

    await waitFor(() => {
      expect(searchSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          listing_purpose: "rent",
          query: "Furnished 1BR in Dubai Marina under 15,000 monthly",
        }),
      );
    });

    // Check rental search results rendering
    expect(await screen.findByText("Ranked Property Matches")).toBeInTheDocument();
    expect(screen.getByText(/93% Match/i)).toBeInTheDocument();
    expect(screen.getByText(/AED 12,500\/mo/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Long-Term \(12\+ mos\)/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Furnished/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Quarterly \(4 Cheques\)/i).length).toBeGreaterThan(0);
  });
});

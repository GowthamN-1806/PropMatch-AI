import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { createAnonymousUser } from "../services/feedbackService";
import { extractApiErrorMessage } from "../services/apiClient";
import type { AssistantChatResponse } from "../types/assistant";
import type { FeedbackResponse, PropertyFeedbackState } from "../types/feedback";
import type { ListingPurpose } from "../types/property";
import type { HybridSearchResponse, RankedPropertyResult } from "../types/search";

const USER_ID_KEY = "propmatch_anonymous_user_id";
const COMPARE_IDS_KEY = "propmatch_compare_ids";
const FEEDBACK_MAP_KEY = "propmatch_feedback_map";
const LATEST_SEARCH_KEY = "propmatch_latest_search";
const ASSISTANT_TURNS_KEY = "propmatch_assistant_turns";
const ASSISTANT_SESSION_KEY = "propmatch_assistant_session_id";
const ACTIVE_PURPOSE_KEY = "propmatch_active_purpose";
const COMPARE_PURPOSE_KEY = "propmatch_compare_purpose";

function inferPurposeFromId(propertyId: string): ListingPurpose | null {
  if (propertyId.startsWith("pm-rent-")) return "rent";
  if (propertyId.startsWith("pm-dxb-")) return "buy";
  return null;
}

export interface AssistantMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  response?: AssistantChatResponse;
  error?: string;
}

interface SessionContextValue {
  userId: string | null;
  isInitializingUser: boolean;
  userInitError: string | null;
  ensureUserId: () => Promise<string>;
  refreshUserId: () => Promise<string>;
  activePurpose: ListingPurpose;
  setActivePurpose: (purpose: ListingPurpose) => void;
  assistantSessionId: string;
  assistantMessages: AssistantMessageItem[];
  appendAssistantMessage: (msg: AssistantMessageItem) => void;
  clearAssistantMessages: () => void;
  latestSearch: HybridSearchResponse | null;
  setLatestSearch: (search: HybridSearchResponse | null) => void;
  getRankedResultForProperty: (propertyId: string) => RankedPropertyResult | undefined;
  comparisonIds: string[];
  comparisonPurpose: ListingPurpose | null;
  toggleComparisonId: (
    propertyId: string,
    listingPurpose?: ListingPurpose,
  ) => { added: boolean; limitReached: boolean; purposeMismatch: boolean };
  setComparisonIds: (ids: string[], purpose?: ListingPurpose | null) => void;
  clearComparison: () => void;
  savedPropertyIds: string[];
  feedbackByProperty: Record<string, PropertyFeedbackState>;
  applyConfirmedFeedback: (response: FeedbackResponse) => void;
}

const SessionContext = createContext<SessionContextValue | null>(null);

function safeReadJson<T>(storage: Storage, key: string, fallback: T): T {
  try {
    const raw = storage.getItem(key);
    if (!raw) {
      return fallback;
    }
    return JSON.parse(raw) as T;
  } catch {
    return fallback;
  }
}

function createBrowserSessionUuid(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  // RFC 4122 v4 fallback for non-secure local contexts
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (char) => {
    const rand = (Math.random() * 16) | 0;
    const val = char === "x" ? rand : (rand & 0x3) | 0x8;
    return val.toString(16);
  });
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const [userId, setUserId] = useState<string | null>(() => {
    try {
      return localStorage.getItem(USER_ID_KEY);
    } catch {
      return null;
    }
  });
  const [isInitializingUser, setIsInitializingUser] = useState<boolean>(!userId);
  const [userInitError, setUserInitError] = useState<string | null>(null);

  const [assistantSessionId] = useState<string>(() => {
    try {
      const existing = sessionStorage.getItem(ASSISTANT_SESSION_KEY);
      if (existing) {
        return existing;
      }
      const created = createBrowserSessionUuid();
      sessionStorage.setItem(ASSISTANT_SESSION_KEY, created);
      return created;
    } catch {
      return createBrowserSessionUuid();
    }
  });

  const [assistantMessages, setAssistantMessages] = useState<AssistantMessageItem[]>(() =>
    safeReadJson<AssistantMessageItem[]>(sessionStorage, ASSISTANT_TURNS_KEY, []),
  );

  const [latestSearch, setLatestSearchState] = useState<HybridSearchResponse | null>(() => {
    const fromSession = safeReadJson<HybridSearchResponse | null>(
      sessionStorage,
      LATEST_SEARCH_KEY,
      null,
    );
    if (fromSession) return fromSession;
    return safeReadJson<HybridSearchResponse | null>(localStorage, LATEST_SEARCH_KEY, null);
  });

  const [activePurpose, setActivePurposeState] = useState<ListingPurpose>(() => {
    try {
      const saved = localStorage.getItem(ACTIVE_PURPOSE_KEY);
      if (saved === "buy" || saved === "rent") {
        return saved;
      }
    } catch {
      // Ignore storage errors
    }
    return "buy";
  });

  const setActivePurpose = useCallback((purpose: ListingPurpose) => {
    setActivePurposeState(purpose);
    try {
      localStorage.setItem(ACTIVE_PURPOSE_KEY, purpose);
    } catch {
      // Ignore storage errors
    }
  }, []);

  const [comparisonIds, setComparisonIdsState] = useState<string[]>(() =>
    Array.from(
      new Set(safeReadJson<string[]>(localStorage, COMPARE_IDS_KEY, [])),
    ).slice(0, 4),
  );

  const [comparisonPurpose, setComparisonPurposeState] = useState<ListingPurpose | null>(() => {
    try {
      const saved = localStorage.getItem(COMPARE_PURPOSE_KEY);
      if (saved === "buy" || saved === "rent") {
        return saved;
      }
    } catch {
      // Ignore storage errors
    }
    return null;
  });

  useEffect(() => {
    try {
      localStorage.setItem(COMPARE_IDS_KEY, JSON.stringify(comparisonIds));
      if (comparisonIds.length === 0) {
        localStorage.removeItem(COMPARE_PURPOSE_KEY);
        setComparisonPurposeState(null);
      } else if (comparisonPurpose) {
        localStorage.setItem(COMPARE_PURPOSE_KEY, comparisonPurpose);
      }
    } catch {
      // Ignore storage errors
    }
  }, [comparisonIds, comparisonPurpose]);

  const [feedbackByProperty, setFeedbackByProperty] = useState<
    Record<string, PropertyFeedbackState>
  >(() => safeReadJson<Record<string, PropertyFeedbackState>>(localStorage, FEEDBACK_MAP_KEY, {}));

  const registerFreshUser = useCallback(async (): Promise<string> => {
    setIsInitializingUser(true);
    setUserInitError(null);
    try {
      const created = await createAnonymousUser();
      setUserId(created.user_id);
      try {
        localStorage.setItem(USER_ID_KEY, created.user_id);
      } catch {
        // Ignore storage quota errors
      }
      return created.user_id;
    } catch (error) {
      const message = extractApiErrorMessage(error);
      setUserInitError(message);
      throw error;
    } finally {
      setIsInitializingUser(false);
    }
  }, []);

  useEffect(() => {
    if (!userId) {
      void registerFreshUser().catch(() => undefined);
    }
  }, [userId, registerFreshUser]);

  const ensureUserId = useCallback(async (): Promise<string> => {
    if (userId) {
      return userId;
    }
    return registerFreshUser();
  }, [userId, registerFreshUser]);

  const refreshUserId = useCallback(async (): Promise<string> => {
    try {
      localStorage.removeItem(USER_ID_KEY);
      localStorage.removeItem(FEEDBACK_MAP_KEY);
    } catch {
      // Ignore storage errors
    }
    setFeedbackByProperty({});
    return registerFreshUser();
  }, [registerFreshUser]);

  const setLatestSearch = useCallback((search: HybridSearchResponse | null) => {
    setLatestSearchState(search);
    try {
      if (search) {
        const serialized = JSON.stringify(search);
        sessionStorage.setItem(LATEST_SEARCH_KEY, serialized);
        localStorage.setItem(LATEST_SEARCH_KEY, serialized);
      } else {
        sessionStorage.removeItem(LATEST_SEARCH_KEY);
        localStorage.removeItem(LATEST_SEARCH_KEY);
      }
    } catch {
      // Ignore storage errors
    }
  }, []);

  const getRankedResultForProperty = useCallback(
    (propertyId: string): RankedPropertyResult | undefined => {
      return latestSearch?.results.find((item) => item.property.id === propertyId);
    },
    [latestSearch],
  );

  const setComparisonIds = useCallback(
    (ids: string[], purpose?: ListingPurpose | null) => {
      const deduped = Array.from(new Set(ids)).slice(0, 4);
      setComparisonIdsState(deduped);
      if (deduped.length === 0) {
        setComparisonPurposeState(null);
      } else if (purpose) {
        setComparisonPurposeState(purpose);
      } else {
        const inferred = inferPurposeFromId(deduped[0]);
        if (inferred) {
          setComparisonPurposeState(inferred);
        }
      }
    },
    [],
  );

  const toggleComparisonId = useCallback(
    (
      propertyId: string,
      listingPurpose?: ListingPurpose,
    ): { added: boolean; limitReached: boolean; purposeMismatch: boolean } => {
      const isAlreadySelected = comparisonIds.includes(propertyId);
      if (isAlreadySelected) {
        const nextIds = comparisonIds.filter((id) => id !== propertyId);
        setComparisonIdsState(nextIds);
        if (nextIds.length === 0) {
          setComparisonPurposeState(null);
        }
        return { added: false, limitReached: false, purposeMismatch: false };
      }

      if (comparisonIds.length >= 4) {
        return { added: false, limitReached: true, purposeMismatch: false };
      }

      const incomingPurpose = listingPurpose ?? inferPurposeFromId(propertyId);
      const activeComparePurpose =
        comparisonPurpose ??
        (comparisonIds.length > 0 ? inferPurposeFromId(comparisonIds[0]) : null);

      if (
        comparisonIds.length > 0 &&
        activeComparePurpose &&
        incomingPurpose &&
        incomingPurpose !== activeComparePurpose
      ) {
        return { added: false, limitReached: false, purposeMismatch: true };
      }

      setComparisonIdsState((prev) => {
        if (prev.includes(propertyId) || prev.length >= 4) {
          return prev;
        }
        return [...prev, propertyId];
      });
      if (incomingPurpose && !activeComparePurpose) {
        setComparisonPurposeState(incomingPurpose);
      }
      return { added: true, limitReached: false, purposeMismatch: false };
    },
    [comparisonIds, comparisonPurpose],
  );

  const clearComparison = useCallback(() => {
    setComparisonIds([], null);
  }, [setComparisonIds]);

  const savedPropertyIds = useMemo(() => {
    return Array.from(
      new Set(
        Object.entries(feedbackByProperty)
          .filter(([, state]) => state.bookmark === "save")
          .map(([id]) => id),
      ),
    );
  }, [feedbackByProperty]);

  const applyConfirmedFeedback = useCallback((response: FeedbackResponse) => {
    setFeedbackByProperty((prev) => {
      const next: Record<string, PropertyFeedbackState> = {
        ...prev,
        [response.property_id]: {
          reaction: response.reaction_state,
          bookmark: response.bookmark_state,
        },
      };
      try {
        localStorage.setItem(FEEDBACK_MAP_KEY, JSON.stringify(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  }, []);

  const appendAssistantMessage = useCallback((msg: AssistantMessageItem) => {
    setAssistantMessages((prev) => {
      const next = [...prev, msg];
      try {
        sessionStorage.setItem(ASSISTANT_TURNS_KEY, JSON.stringify(next));
      } catch {
        // Ignore storage errors
      }
      return next;
    });
  }, []);

  const clearAssistantMessages = useCallback(() => {
    setAssistantMessages([]);
    try {
      sessionStorage.removeItem(ASSISTANT_TURNS_KEY);
    } catch {
      // Ignore storage errors
    }
  }, []);

  const value = useMemo<SessionContextValue>(
    () => ({
      userId,
      isInitializingUser,
      userInitError,
      ensureUserId,
      refreshUserId,
      activePurpose,
      setActivePurpose,
      assistantSessionId,
      assistantMessages,
      appendAssistantMessage,
      clearAssistantMessages,
      latestSearch,
      setLatestSearch,
      getRankedResultForProperty,
      comparisonIds,
      comparisonPurpose,
      toggleComparisonId,
      setComparisonIds,
      clearComparison,
      savedPropertyIds,
      feedbackByProperty,
      applyConfirmedFeedback,
    }),
    [
      userId,
      isInitializingUser,
      userInitError,
      ensureUserId,
      refreshUserId,
      activePurpose,
      setActivePurpose,
      assistantSessionId,
      assistantMessages,
      appendAssistantMessage,
      clearAssistantMessages,
      latestSearch,
      setLatestSearch,
      getRankedResultForProperty,
      comparisonIds,
      comparisonPurpose,
      toggleComparisonId,
      setComparisonIds,
      clearComparison,
      savedPropertyIds,
      feedbackByProperty,
      applyConfirmedFeedback,
    ],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionContextValue {
  const ctx = useContext(SessionContext);
  if (!ctx) {
    throw new Error("useSession must be used inside a SessionProvider.");
  }
  return ctx;
}

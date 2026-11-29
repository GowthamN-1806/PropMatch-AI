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
import type { HybridSearchResponse, RankedPropertyResult } from "../types/search";

const USER_ID_KEY = "propmatch_anonymous_user_id";
const COMPARE_IDS_KEY = "propmatch_compare_ids";
const FEEDBACK_MAP_KEY = "propmatch_feedback_map";
const LATEST_SEARCH_KEY = "propmatch_latest_search";
const ASSISTANT_TURNS_KEY = "propmatch_assistant_turns";
const ASSISTANT_SESSION_KEY = "propmatch_assistant_session_id";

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
  assistantSessionId: string;
  assistantMessages: AssistantMessageItem[];
  appendAssistantMessage: (msg: AssistantMessageItem) => void;
  clearAssistantMessages: () => void;
  latestSearch: HybridSearchResponse | null;
  setLatestSearch: (search: HybridSearchResponse | null) => void;
  getRankedResultForProperty: (propertyId: string) => RankedPropertyResult | undefined;
  comparisonIds: string[];
  toggleComparisonId: (propertyId: string) => { added: boolean; limitReached: boolean };
  setComparisonIds: (ids: string[]) => void;
  clearComparison: () => void;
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

  const [latestSearch, setLatestSearchState] = useState<HybridSearchResponse | null>(() =>
    safeReadJson<HybridSearchResponse | null>(sessionStorage, LATEST_SEARCH_KEY, null),
  );

  const [comparisonIds, setComparisonIdsState] = useState<string[]>(() =>
    safeReadJson<string[]>(localStorage, COMPARE_IDS_KEY, []).slice(0, 4),
  );

  useEffect(() => {
    try {
      localStorage.setItem(COMPARE_IDS_KEY, JSON.stringify(comparisonIds));
    } catch {
      // Ignore storage errors
    }
  }, [comparisonIds]);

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
        sessionStorage.setItem(LATEST_SEARCH_KEY, JSON.stringify(search));
      } else {
        sessionStorage.removeItem(LATEST_SEARCH_KEY);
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

  const setComparisonIds = useCallback((ids: string[]) => {
    const deduped = Array.from(new Set(ids)).slice(0, 4);
    setComparisonIdsState(deduped);
  }, []);

  const toggleComparisonId = useCallback(
    (propertyId: string): { added: boolean; limitReached: boolean } => {
      const willReachLimit =
        !comparisonIds.includes(propertyId) && comparisonIds.length >= 4;
      const willAdd = !comparisonIds.includes(propertyId) && !willReachLimit;
      setComparisonIdsState((prev) => {
        if (prev.includes(propertyId)) {
          return prev.filter((id) => id !== propertyId);
        }
        if (prev.length >= 4) {
          return prev;
        }
        return [...prev, propertyId];
      });
      return { added: willAdd, limitReached: willReachLimit };
    },
    [comparisonIds],
  );

  const clearComparison = useCallback(() => {
    setComparisonIds([]);
  }, [setComparisonIds]);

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
      assistantSessionId,
      assistantMessages,
      appendAssistantMessage,
      clearAssistantMessages,
      latestSearch,
      setLatestSearch,
      getRankedResultForProperty,
      comparisonIds,
      toggleComparisonId,
      setComparisonIds,
      clearComparison,
      feedbackByProperty,
      applyConfirmedFeedback,
    }),
    [
      userId,
      isInitializingUser,
      userInitError,
      ensureUserId,
      refreshUserId,
      assistantSessionId,
      assistantMessages,
      appendAssistantMessage,
      clearAssistantMessages,
      latestSearch,
      setLatestSearch,
      getRankedResultForProperty,
      comparisonIds,
      toggleComparisonId,
      setComparisonIds,
      clearComparison,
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

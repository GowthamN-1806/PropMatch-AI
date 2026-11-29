import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useSession } from "./SessionContext";
import {
  fetchCurrentCustomer,
  signOutCustomer,
  updateCustomerPreferences,
  verifyMagicLink,
} from "../services/authService";
import type {
  AuthSessionResponse,
  CustomerProfile,
  UpdateCustomerPreferencesPayload,
} from "../types/auth";

const AUTH_TOKEN_KEY = "propmatch_customer_session_token";

interface AuthContextValue {
  customer: CustomerProfile | null;
  sessionToken: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  completeVerification: (params: {
    token?: string;
    supabaseAccessToken?: string;
  }) => Promise<AuthSessionResponse>;
  refreshProfile: () => Promise<void>;
  updatePreferences: (payload: UpdateCustomerPreferencesPayload) => Promise<CustomerProfile>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const { userId, savedPropertyIds } = useSession();
  const [sessionToken, setSessionToken] = useState<string | null>(() => {
    try {
      return localStorage.getItem(AUTH_TOKEN_KEY);
    } catch {
      return null;
    }
  });
  const [customer, setCustomer] = useState<CustomerProfile | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(() => Boolean(sessionToken));

  const persistToken = useCallback((token: string | null) => {
    setSessionToken(token);
    try {
      if (token) {
        localStorage.setItem(AUTH_TOKEN_KEY, token);
      } else {
        localStorage.removeItem(AUTH_TOKEN_KEY);
      }
    } catch {
      // Ignore storage errors
    }
  }, []);

  const refreshProfile = useCallback(async () => {
    if (!sessionToken) {
      setCustomer(null);
      setIsLoading(false);
      return;
    }
    setIsLoading(true);
    try {
      const profile = await fetchCurrentCustomer(sessionToken);
      setCustomer(profile);
    } catch {
      persistToken(null);
      setCustomer(null);
    } finally {
      setIsLoading(false);
    }
  }, [persistToken, sessionToken]);

  useEffect(() => {
    void refreshProfile();
  }, [refreshProfile]);

  const completeVerification = useCallback(
    async ({ token, supabaseAccessToken }: { token?: string; supabaseAccessToken?: string }) => {
      const result = await verifyMagicLink({
        token,
        supabase_access_token: supabaseAccessToken,
        anonymous_user_id: userId,
        local_saved_property_ids: savedPropertyIds,
      });
      persistToken(result.session_token);
      setCustomer(result.customer);
      return result;
    },
    [persistToken, savedPropertyIds, userId],
  );

  const updatePreferences = useCallback(
    async (payload: UpdateCustomerPreferencesPayload) => {
      if (!sessionToken) {
        throw new Error("Please sign in to update preferences.");
      }
      const updated = await updateCustomerPreferences(sessionToken, payload);
      setCustomer(updated);
      return updated;
    },
    [sessionToken],
  );

  const signOut = useCallback(async () => {
    const activeToken = sessionToken;
    persistToken(null);
    setCustomer(null);
    if (activeToken) {
      try {
        await signOutCustomer(activeToken);
      } catch {
        // Session cleared client-side regardless
      }
    }
  }, [persistToken, sessionToken]);

  const value = useMemo<AuthContextValue>(
    () => ({
      customer,
      sessionToken,
      isAuthenticated: Boolean(customer && sessionToken),
      isLoading,
      completeVerification,
      refreshProfile,
      updatePreferences,
      signOut,
    }),
    [
      completeVerification,
      customer,
      isLoading,
      refreshProfile,
      sessionToken,
      signOut,
      updatePreferences,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

const DEFAULT_GUEST_AUTH: AuthContextValue = {
  customer: null,
  sessionToken: null,
  isAuthenticated: false,
  isLoading: false,
  completeVerification: async () => {
    throw new Error("AuthProvider is not mounted.");
  },
  refreshProfile: async () => {},
  updatePreferences: async () => {
    throw new Error("AuthProvider is not mounted.");
  },
  signOut: async () => {},
};

export function useAuth(): AuthContextValue {
  return useContext(AuthContext) ?? DEFAULT_GUEST_AUTH;
}

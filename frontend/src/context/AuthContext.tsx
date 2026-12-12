import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, getStoredSession, saveStoredSession, setOnUnauthorized } from "../api/client";
import type { UserResponse, UserRole } from "../types/api";

export interface AppNotification {
  id: string;
  title: string;
  detail: string;
  kind: "info" | "warning" | "error";
  timestamp: string;
  read: boolean;
}

interface AuthContextValue {
  user: UserResponse | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (username: string, password: string) => Promise<UserResponse>;
  register: (payload: {
    username: string;
    full_name: string;
    email?: string;
    password: string;
    role: Exclude<UserRole, "admin">;
    invitation_token?: string;
  }) => Promise<UserResponse>;
  logout: () => Promise<void>;
  notifications: AppNotification[];
  pushNotification: (n: Omit<AppNotification, "id" | "timestamp" | "read">) => void;
  markAllNotificationsRead: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [notifications, setNotifications] = useState<AppNotification[]>([]);

  const pushNotification = useCallback(
    (n: Omit<AppNotification, "id" | "timestamp" | "read">) => {
      setNotifications((prev) => [
        {
          ...n,
          id: `notif_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
          timestamp: new Date().toISOString(),
          read: false,
        },
        ...prev.slice(0, 29),
      ]);
    },
    []
  );

  const markAllNotificationsRead = useCallback(() => {
    setNotifications((prev) => prev.map((item) => ({ ...item, read: true })));
  }, []);

  useEffect(() => {
    setOnUnauthorized(() => {
      setUser(null);
      pushNotification({
        title: "Session Expired",
        detail: "Your session expired. Sign in again to continue.",
        kind: "warning",
      });
    });

    const sess = getStoredSession();
    if (!sess) {
      setIsLoading(false);
      return;
    }
    api
      .me()
      .then((me) => setUser(me))
      .catch(() => {
        saveStoredSession(null);
        setUser(null);
      })
      .finally(() => setIsLoading(false));
  }, [pushNotification]);

  const login = useCallback(async (username: string, password: string) => {
    const res = await api.login(username, password);
    setUser(res.user);
    return res.user;
  }, []);

  const register = useCallback(
    async (payload: {
      username: string;
      full_name: string;
      email?: string;
      password: string;
      role: Exclude<UserRole, "admin">;
      invitation_token?: string;
    }) => {
      return api.register(payload);
    },
    []
  );

  const logout = useCallback(async () => {
    await api.logout();
    setUser(null);
    setNotifications([]);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        isAuthenticated: user !== null,
        isLoading,
        login,
        register,
        logout,
        notifications,
        pushNotification,
        markAllNotificationsRead,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

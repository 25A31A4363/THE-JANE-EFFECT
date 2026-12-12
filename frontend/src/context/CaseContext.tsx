import React, { createContext, useContext, useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { CaseResponse } from "../types/api";
import { useAuth } from "./AuthContext";

const ACTIVE_CASE_KEY = "jane_effect_active_case_id";

interface CaseContextValue {
  cases: CaseResponse[];
  activeCaseId: string | null;
  activeCase: CaseResponse | null;
  setActiveCaseId: (caseId: string | null) => void;
  isLoadingCases: boolean;
  refetchCases: () => void;
}

const CaseContext = createContext<CaseContextValue | null>(null);

export const CaseProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { isAuthenticated } = useAuth();
  const location = useLocation();
  const [activeCaseId, setActiveCaseIdState] = useState<string | null>(() => {
    try {
      return window.sessionStorage.getItem(ACTIVE_CASE_KEY);
    } catch {
      return null;
    }
  });

  const setActiveCaseId = (id: string | null) => {
    setActiveCaseIdState(id);
    try {
      if (id) window.sessionStorage.setItem(ACTIVE_CASE_KEY, id);
      else window.sessionStorage.removeItem(ACTIVE_CASE_KEY);
    } catch {
      // Ignore storage error
    }
  };

  const { data: rawCases, isLoading, refetch } = useQuery({
    queryKey: ["cases"],
    queryFn: api.listCases,
    enabled: isAuthenticated,
    refetchInterval: 20000,
  });
  const cases = Array.isArray(rawCases) ? rawCases : [];

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const requestedCaseId = params.get("case");
    if (requestedCaseId && cases.some((c) => c.id === requestedCaseId) && activeCaseId !== requestedCaseId) {
      setActiveCaseId(requestedCaseId);
    }
  }, [location.search, cases, activeCaseId]);

  useEffect(() => {
    if (!isAuthenticated) {
      setActiveCaseIdState(null);
      return;
    }
    const params = new URLSearchParams(location.search);
    const requestedCaseId = params.get("case");
    if (requestedCaseId && cases.some((c) => c.id === requestedCaseId)) {
      if (activeCaseId !== requestedCaseId) setActiveCaseId(requestedCaseId);
      return;
    }
    if (cases.length > 0 && (!activeCaseId || !cases.some((c) => c.id === activeCaseId))) {
      setActiveCaseId(cases[0].id);
    } else if (cases.length === 0 && activeCaseId) {
      setActiveCaseId(null);
    }
  }, [cases, activeCaseId, isAuthenticated, location.search]);

  const activeCase = cases.find((c) => c.id === activeCaseId) ?? null;

  return (
    <CaseContext.Provider
      value={{
        cases,
        activeCaseId,
        activeCase,
        setActiveCaseId,
        isLoadingCases: isLoading,
        refetchCases: () => {
          void refetch();
        },
      }}
    >
      {children}
    </CaseContext.Provider>
  );
};

export function useCaseContext(): CaseContextValue {
  const ctx = useContext(CaseContext);
  if (!ctx) throw new Error("useCaseContext must be used inside CaseProvider");
  return ctx;
}

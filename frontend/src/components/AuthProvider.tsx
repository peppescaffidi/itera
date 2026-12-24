"use client";

import React from "react";
import {
  extensions,
  type AuthContextValue,
  type AuthStatus,
} from "@/lib/extensions";

export type { AuthContextValue, AuthStatus };

export function useAuth(): AuthContextValue {
  return extensions.useAuth();
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const Impl = extensions.AuthProvider;
  return <Impl>{children}</Impl>;
}

export function AuthGate({ children }: { children: React.ReactNode }) {
  const Impl = extensions.AuthGate;
  return <Impl>{children}</Impl>;
}

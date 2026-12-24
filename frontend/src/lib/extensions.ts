import React from "react";
import type { TaskOut } from "./types";

export interface SidebarExtraNavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: string;
  activeMatch?: (pathname: string) => boolean;
}

export type AuthStatus =
  | "loading"
  | "unauthenticated"
  | "authorized"
  | "forbidden";

export interface AuthContextValue {
  user: { email?: string | null } | null;
  status: AuthStatus;
  signOut: () => Promise<void>;
  errorMessage: string | null;
}

export interface IteraExtensions {
  sidebarExtraNavItems: SidebarExtraNavItem[];
  TaskRowExtraBadge: React.ComponentType<{ task: TaskOut }> | null;
  ProjectHeaderExtra: React.ComponentType<{ projectId: string }> | null;
  useProjectTaskExtra: (
    projectId: string
  ) => ((task: TaskOut) => React.ReactNode) | undefined;
  SettingsAccountSection: React.ComponentType | null;
  getAuthHeaderToken: () => Promise<string | null>;
  isAuthEnabled: () => boolean;
  AuthProvider: React.ComponentType<{ children: React.ReactNode }>;
  AuthGate: React.ComponentType<{ children: React.ReactNode }>;
  useAuth: () => AuthContextValue;
}

const DEFAULT_AUTH_CONTEXT: AuthContextValue = {
  user: null,
  status: "authorized",
  signOut: async () => {},
  errorMessage: null,
};

function PassthroughWrapper({ children }: { children: React.ReactNode }) {
  return React.createElement(React.Fragment, null, children);
}

/**
 * Core Community extension registry.
 * Cloud/Pro overlays replace this module with active extensions.
 */
export const extensions: IteraExtensions = {
  sidebarExtraNavItems: [],
  TaskRowExtraBadge: null,
  ProjectHeaderExtra: null,
  useProjectTaskExtra: () => undefined,
  SettingsAccountSection: null,
  getAuthHeaderToken: async () => null,
  isAuthEnabled: () => false,
  AuthProvider: PassthroughWrapper,
  AuthGate: PassthroughWrapper,
  useAuth: () => DEFAULT_AUTH_CONTEXT,
};

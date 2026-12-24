export interface IteraRuntimeConfig {
  apiUrl: string; // "" means same-origin relative requests (e.g. all-in-one Docker)
}

declare global {
  interface Window {
    __ITERA_CONFIG__?: Partial<IteraRuntimeConfig>;
  }
}

/**
 * Reads runtime configuration on the server from ITERA_* env vars,
 * falling back to NEXT_PUBLIC_* env vars and safe defaults.
 */
export function getServerRuntimeConfig(): IteraRuntimeConfig {
  const apiUrl =
    process.env.ITERA_API_URL !== undefined
      ? process.env.ITERA_API_URL
      : (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000");

  return {
    apiUrl,
  };
}

/**
 * Returns the active runtime configuration.
 * On the client, prefers window.__ITERA_CONFIG__ injected by RootLayout,
 * falling back to NEXT_PUBLIC_* env vars.
 * Preserves explicit empty string apiUrl ("" for same-origin requests).
 */
export function getRuntimeConfig(): IteraRuntimeConfig {
  if (typeof window === "undefined") {
    return getServerRuntimeConfig();
  }

  const injected = window.__ITERA_CONFIG__;
  const apiUrl =
    injected?.apiUrl !== undefined
      ? injected.apiUrl
      : (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000");

  return {
    apiUrl,
  };
}

/**
 * Serializes runtime config for inline <script> injection, escaping '<'
 * to prevent XSS / script-tag breakouts.
 */
export function serializeRuntimeConfig(config: IteraRuntimeConfig): string {
  return JSON.stringify(config).replace(/</g, "\\u003c");
}

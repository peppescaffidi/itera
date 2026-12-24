import type { Metadata } from "next";
import { AppShell } from "@/components/AppShell";
import { AuthGate, AuthProvider } from "@/components/AuthProvider";
import { Providers } from "@/components/Providers";
import {
  getServerRuntimeConfig,
  serializeRuntimeConfig,
} from "@/lib/runtime-config";
import "./globals.css";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Itera — Life OS",
  description:
    "Itera — Sistema GTD personale veloce, keyboard-first, con Quick Add naturale",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  const runtimeConfig = getServerRuntimeConfig();
  const runtimeConfigScript = `window.__ITERA_CONFIG__=${serializeRuntimeConfig(runtimeConfig)};`;

  return (
    <html lang="it">
      <head>
        <script dangerouslySetInnerHTML={{ __html: runtimeConfigScript }} />
      </head>
      <body>
        <Providers>
          <AuthProvider>
            <AuthGate>
              <AppShell>{children}</AppShell>
            </AuthGate>
          </AuthProvider>
        </Providers>
      </body>
    </html>
  );
}

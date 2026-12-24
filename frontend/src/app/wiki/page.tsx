import React, { Suspense } from "react";
import { WikiWorkspace } from "@/components/wiki/WikiWorkspace";

export default function WikiPage() {
  return (
    <Suspense
      fallback={
        <div
          data-wiki-wide="true"
          className="flex h-full w-full items-center justify-center bg-white text-sm text-zinc-400"
        >
          Caricamento Wiki...
        </div>
      }
    >
      <WikiWorkspace />
    </Suspense>
  );
}

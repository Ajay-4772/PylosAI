"use client";

import Link from "next/link";
import { Button, Card } from "@/components/ui";

export default function GlobalError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#f6efe4] p-4">
      <Card className="max-w-md text-center">
        <h1 className="text-xl font-bold text-[#111111]">Something went wrong</h1>
        <p className="mt-2 text-sm text-[#5a5247]">
          An unexpected UI error occurred. Please try again or return home.
        </p>
        <div className="mt-6 flex justify-center gap-3">
          <Button onClick={reset}>Try again</Button>
          <Link
            href="/"
            className="rounded-lg border border-[#111111] px-4 py-2 text-sm font-medium hover:bg-[#ede3d2]"
          >
            Home
          </Link>
        </div>
      </Card>
    </div>
  );
}

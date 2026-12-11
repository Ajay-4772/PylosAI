import Link from "next/link";
import { Card } from "@/components/ui";

export default function NotFound() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#f6efe4] p-4">
      <Card className="max-w-md text-center">
        <p className="text-xs font-semibold uppercase tracking-wider text-[#5a5247]">404</p>
        <h1 className="mt-2 text-2xl font-bold text-[#111111]">Page not found</h1>
        <p className="mt-2 text-sm text-[#5a5247]">
          The page you are looking for does not exist or has been moved.
        </p>
        <Link
          href="/"
          className="mt-6 inline-block rounded-lg bg-[#111111] px-5 py-2.5 text-sm font-medium text-[#fcf9f4]"
        >
          Return to PylosAI
        </Link>
      </Card>
    </div>
  );
}

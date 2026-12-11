import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: Array<string | undefined | false | null>): string {
  return twMerge(clsx(inputs));
}

export function Card({
  className,
  children,
}: {
  className?: string;
  children: ReactNode;
}) {
  return (
    <div
      className={cn(
        "rounded-xl border border-[#d8ccb8] bg-[#fcf9f4] p-5 shadow-sm",
        className,
      )}
    >
      {children}
    </div>
  );
}

export function Button({
  className,
  variant = "primary",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "outline" | "danger";
}) {
  const styles =
    variant === "primary"
      ? "bg-[#111111] text-[#fcf9f4] hover:bg-[#2a2a2a]"
      : variant === "danger"
        ? "bg-[#991b1b] text-[#fcf9f4] hover:bg-[#7f1d1d]"
        : "border border-[#111111] bg-transparent text-[#111111] hover:bg-[#ede3d2]";

  return (
    <button
      className={cn(
        "inline-flex items-center justify-center rounded-lg px-4 py-2 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-50",
        styles,
        className,
      )}
      {...props}
    />
  );
}

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "w-full rounded-lg border border-[#d8ccb8] bg-[#fcf9f4] px-3 py-2 text-sm text-[#111111] placeholder:text-[#7c7265] focus:border-[#111111] focus:outline-none",
        className,
      )}
      {...props}
    />
  );
}

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "success" | "danger" | "warning";
}) {
  const colors = {
    neutral: "bg-[#ede3d2] text-[#111111]",
    success: "bg-[#111111] text-[#fcf9f4]",
    danger: "bg-[#991b1b] text-[#fcf9f4]",
    warning: "bg-[#d97706] text-[#fcf9f4]",
  }[tone];

  return (
    <span className={cn("inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium", colors)}>
      {children}
    </span>
  );
}

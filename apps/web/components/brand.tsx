import Link from "next/link";

/** Two lanes, one divergence tick: the product in one mark. */
export function Mark({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden>
      <rect width="24" height="24" rx="7" fill="var(--primary)" />
      <path d="M5 9h6.5l1.5-2 1.5 2H19" fill="none" stroke="var(--ref-line)" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M5 15h8.5l1.5 2 1.5-2H19" fill="none" stroke="var(--kiro-line)" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Brand({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="inline-flex items-center gap-2.5 text-[16px] font-semibold tracking-[-0.02em]">
      <Mark />
      Wiretrace
    </Link>
  );
}
